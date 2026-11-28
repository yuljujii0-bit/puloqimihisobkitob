"""Rahbar: kirim, chiqim, balans, bo‘limlar menyusi."""
from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot import keyboards as kb
from bot import render
from bot import texts as T
from bot.config import Config
from bot.db import Database
from bot.formatting import InputError, fmt_money, fmt_ts, parse_amount, parse_text
from bot.handlers.utils import FREE_TEXT, client_key
from bot.middlewares import RoleFilter
from bot.services import ledger
from bot.services.auth import ROLE_ADMIN, User
from bot.states import Expense, Income

router = Router(name="admin")
router.message.filter(RoleFilter(ROLE_ADMIN))
router.callback_query.filter(RoleFilter(ROLE_ADMIN))


def insufficient_text(balance: int, required: int) -> str:
    return (
        "⚠️ Balansingiz yetarli emas.\n"
        f"Joriy balans: <b>{fmt_money(balance)}</b>\n"
        f"Kerakli summa: <b>{fmt_money(required)}</b>\n"
        f"Yetishmaydi: {fmt_money(required - balance)}"
    )


# ---------- Bo‘lim tugmalari ----------

@router.message(F.text == T.BTN_BALANCE, StateFilter("*"))
async def show_balance(message: Message, state: FSMContext, db: Database, user: User) -> None:
    await state.clear()
    await message.answer(
        render.balance_text(ledger.balance(db, user.id), ledger.totals_by_type(db, user.id)),
        reply_markup=kb.admin_menu_kb(),
    )


@router.message(F.text == T.BTN_DEBTS, StateFilter("*"))
async def debts_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("📒 Qarzlar bo‘limi. Amalni tanlang:", reply_markup=kb.debts_menu_kb())


@router.message(F.text == T.BTN_REPORT, StateFilter("*"))
async def report_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("📊 Hisobot bo‘limi. Amalni tanlang:", reply_markup=kb.admin_report_menu_kb())


# ---------- Kirim qo‘shish ----------

@router.message(F.text == T.BTN_INCOME, StateFilter("*"))
async def income_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(Income.amount)
    await message.answer("Qancha kirim qo‘shiladi?\n<i>Masalan: 10 000 000</i>", reply_markup=kb.cancel_kb())


@router.message(Income.amount, FREE_TEXT)
async def income_amount(message: Message, state: FSMContext) -> None:
    try:
        amount = parse_amount(message.text)
    except InputError as e:
        await message.answer(f"❗ {e}")
        return
    await state.update_data(amount=amount)
    await state.set_state(Income.comment)
    await message.answer(f"Summa: <b>{fmt_money(amount)}</b>\n\nIzoh yozing:")


@router.message(Income.comment, FREE_TEXT)
async def income_comment(message: Message, state: FSMContext, db: Database, user: User) -> None:
    try:
        comment = parse_text(message.text)
    except InputError as e:
        await message.answer(f"❗ {e}")
        return
    data = await state.get_data()
    res = ledger.add_income(db, user.id, data["amount"], comment,
                            client_key=client_key("in", message), tg_id=message.from_user.id)
    await state.clear()
    op = db.conn.execute("SELECT created_at FROM operations WHERE id = ?", (res.op_id,)).fetchone()
    await message.answer(
        "✅ <b>Kirim saqlandi!</b>\n\n"
        f"Summa: <b>{fmt_money(data['amount'])}</b>\n"
        f"Izoh: {escape(comment)}\n"
        f"Sana: {fmt_ts(op['created_at'])}\n"
        f"Operatsiya ID: {res.op_id}\n\n"
        f"💰 Yangi balans: <b>{fmt_money(res.balance)}</b>",
        reply_markup=kb.admin_menu_kb(),
    )


# ---------- Chiqim qo‘shish ----------

@router.message(F.text == T.BTN_EXPENSE, StateFilter("*"))
async def expense_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(Expense.category)
    await message.answer("Chiqim kategoriyasini tanlang:", reply_markup=kb.admin_expense_categories_kb())


@router.callback_query(Expense.category, F.data.startswith("acat:"))
async def expense_category(callback: CallbackQuery, state: FSMContext) -> None:
    key = callback.data.split(":", 1)[1]
    if key not in T.ADMIN_EXPENSE_CATEGORIES:
        await callback.answer("Noma’lum kategoriya", show_alert=True)
        return
    await callback.answer()
    await state.update_data(category=key)
    await state.set_state(Expense.amount)
    await callback.message.edit_text(f"Kategoriya: <b>{T.ADMIN_EXPENSE_CATEGORIES[key]}</b>")
    await callback.message.answer("Qancha summa chiqim bo‘ldi?", reply_markup=kb.cancel_kb())


@router.message(Expense.amount, FREE_TEXT)
async def expense_amount(message: Message, state: FSMContext, db: Database, user: User,
                         config: Config) -> None:
    try:
        amount = parse_amount(message.text)
    except InputError as e:
        await message.answer(f"❗ {e}")
        return
    bal = ledger.balance(db, user.id)
    if amount > bal and not config.allow_negative_balance:
        await message.answer(insufficient_text(bal, amount) +
                             "\n\nBoshqa summa kiriting yoki «❌ Bekor qilish» ni bosing.")
        return
    await state.update_data(amount=amount)
    await state.set_state(Expense.comment)
    await message.answer(f"Summa: <b>{fmt_money(amount)}</b>\n\nIzoh yozing:")


@router.message(Expense.comment, FREE_TEXT)
async def expense_comment(message: Message, state: FSMContext, db: Database, user: User,
                          config: Config) -> None:
    try:
        comment = parse_text(message.text)
    except InputError as e:
        await message.answer(f"❗ {e}")
        return
    data = await state.get_data()
    try:
        res = ledger.add_expense(db, user.id, data["category"], data["amount"], comment,
                                 allow_negative=config.allow_negative_balance,
                                 client_key=client_key("ex", message), tg_id=message.from_user.id)
    except ledger.InsufficientFunds as e:
        await state.clear()
        await message.answer(insufficient_text(e.balance, e.required) + "\n\nChiqim saqlanmadi.",
                             reply_markup=kb.admin_menu_kb())
        return
    await state.clear()
    op = db.conn.execute("SELECT created_at FROM operations WHERE id = ?", (res.op_id,)).fetchone()
    text = (
        "✅ <b>Chiqim saqlandi!</b>\n\n"
        f"Kategoriya: {T.ADMIN_EXPENSE_CATEGORIES[data['category']]}\n"
        f"Summa: <b>{fmt_money(data['amount'])}</b>\n"
        f"Izoh: {escape(comment)}\n"
        f"Sana: {fmt_ts(op['created_at'])}\n"
        f"Operatsiya ID: {res.op_id}\n\n"
        f"💰 Yangi balans: <b>{fmt_money(res.balance)}</b>"
    )
    if res.balance < 0:
        text += "\n⚠️ Diqqat: balans manfiy."
    await message.answer(text, reply_markup=kb.admin_menu_kb())
