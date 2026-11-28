"""Rahbar: Qarzlarim (oldim, berdim, to‘lash, ro‘yxat)."""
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
from bot.formatting import MAX_NAME, InputError, fmt_money, fmt_ts, parse_amount, parse_text
from bot.handlers.admin import insufficient_text
from bot.handlers.utils import FREE_TEXT, client_key, send_long
from bot.middlewares import RoleFilter
from bot.services import debts as debts_service
from bot.services import ledger
from bot.services.auth import ROLE_ADMIN, User
from bot.states import DebtGive, DebtPay, DebtTake

router = Router(name="admin_debts")
router.message.filter(RoleFilter(ROLE_ADMIN))
router.callback_query.filter(RoleFilter(ROLE_ADMIN))

FLOWS = {"take": DebtTake, "give": DebtGive}


# ---------- Qarz oldim / Qarz berdim ----------

@router.message(F.text.in_({T.BTN_DEBT_TAKE, T.BTN_DEBT_GIVE}), StateFilter("*"))
async def debt_new_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    kind = "take" if message.text == T.BTN_DEBT_TAKE else "give"
    await state.set_state(FLOWS[kind].amount)
    await state.update_data(kind=kind)
    await message.answer("Qarz summasini kiriting:\n<i>Masalan: 5 000 000</i>", reply_markup=kb.cancel_kb())


@router.message(StateFilter(DebtTake.amount, DebtGive.amount), FREE_TEXT)
async def debt_new_amount(message: Message, state: FSMContext, db: Database, user: User,
                          config: Config) -> None:
    try:
        amount = parse_amount(message.text)
    except InputError as e:
        await message.answer(f"❗ {e}")
        return
    kind = (await state.get_data())["kind"]
    if kind == "give" and not config.allow_negative_balance:
        bal = ledger.balance(db, user.id)
        if amount > bal:
            await message.answer(insufficient_text(bal, amount) +
                                 "\n\nBoshqa summa kiriting yoki «❌ Bekor qilish» ni bosing.")
            return
    await state.update_data(amount=amount)
    await state.set_state(FLOWS[kind].party)
    await message.answer("Kimdan oldingiz?" if kind == "take" else "Kimga berdingiz?")


@router.message(StateFilter(DebtTake.party, DebtGive.party), FREE_TEXT)
async def debt_new_party(message: Message, state: FSMContext) -> None:
    try:
        party = parse_text(message.text, field="Ism / nom", max_len=MAX_NAME)
    except InputError as e:
        await message.answer(f"❗ {e}")
        return
    kind = (await state.get_data())["kind"]
    await state.update_data(party=party)
    await state.set_state(FLOWS[kind].comment)
    await message.answer(f"Qarz haqida izoh yozing yoki «{T.BTN_SKIP}» tugmasini bosing:",
                         reply_markup=kb.skip_cancel_kb())


@router.message(StateFilter(DebtTake.comment, DebtGive.comment), F.text)
async def debt_new_comment(message: Message, state: FSMContext, db: Database, user: User,
                           config: Config) -> None:
    comment = None
    if message.text != T.BTN_SKIP:
        try:
            comment = parse_text(message.text)
        except InputError as e:
            await message.answer(f"❗ {e}")
            return
    data = await state.get_data()
    kind, amount, party = data["kind"], data["amount"], data["party"]
    key = client_key("dt" if kind == "take" else "dg", message)
    try:
        if kind == "take":
            res = debts_service.take_debt(db, user.id, amount, party, comment, client_key=key,
                                          tg_id=message.from_user.id)
        else:
            res = debts_service.give_debt(db, user.id, amount, party, comment,
                                          allow_negative=config.allow_negative_balance,
                                          client_key=key, tg_id=message.from_user.id)
    except ledger.InsufficientFunds as e:
        await state.clear()
        await message.answer(insufficient_text(e.balance, e.required) + "\n\nQarz saqlanmadi.",
                             reply_markup=kb.debts_menu_kb())
        return
    await state.clear()
    debt = debts_service.get_debt(db, user.id, res.debt_id)
    title = render.debt_title(debt)
    await message.answer(
        f"✅ <b>Qarz saqlandi!</b>\n\n{title}\n"
        f"Sana: {fmt_ts(debt['created_at'])}\n"
        f"Izoh: {escape(comment) if comment else '—'}\n"
        f"Qarz ID: {debt['id']}\n\n"
        f"💰 Yangi balans: <b>{fmt_money(res.balance)}</b>",
        reply_markup=kb.debts_menu_kb(),
    )


# ---------- Qarz to‘lash ----------

@router.message(F.text == T.BTN_DEBT_PAY, StateFilter("*"))
async def debt_pay_start(message: Message, state: FSMContext, db: Database, user: User) -> None:
    await state.clear()
    open_debts = debts_service.list_debts(db, user.id, only_open=True)
    if not open_debts:
        await message.answer("To‘lanmagan (ochiq) qarzlar yo‘q.", reply_markup=kb.debts_menu_kb())
        return
    await state.set_state(DebtPay.choose)
    await message.answer(
        "Qaysi qarz bo‘yicha to‘lov?\n⬇️ — siz olgan qarz (siz to‘laysiz)\n⬆️ — siz bergan qarz (sizga qaytadi)",
        reply_markup=kb.debts_pick_kb(open_debts, "dpay"),
    )


@router.callback_query(DebtPay.choose, F.data.startswith("dpay:"))
async def debt_pay_choose(callback: CallbackQuery, state: FSMContext, db: Database, user: User) -> None:
    debt = debts_service.get_debt(db, user.id, int(callback.data.split(":")[1]))
    if not debt or debt["status"] == "closed":
        await callback.answer("Qarz topilmadi yoki yopilgan.", show_alert=True)
        return
    await callback.answer()
    await state.update_data(debt_id=debt["id"])
    await state.set_state(DebtPay.amount)
    await callback.message.edit_text(
        f"Tanlandi: <b>{render.debt_title(debt)}</b>\n"
        f"To‘langan: {fmt_money(debt['paid_amount'])}\n"
        f"Qoldiq: <b>{fmt_money(debt['remaining'])}</b>"
    )
    await callback.message.answer("To‘lov summasini kiriting:", reply_markup=kb.cancel_kb())


@router.message(DebtPay.amount, FREE_TEXT)
async def debt_pay_amount(message: Message, state: FSMContext, db: Database, user: User,
                          config: Config) -> None:
    try:
        amount = parse_amount(message.text)
    except InputError as e:
        await message.answer(f"❗ {e}")
        return
    debt_id = (await state.get_data())["debt_id"]
    try:
        res = debts_service.pay_debt(db, user.id, debt_id, amount,
                                     allow_negative=config.allow_negative_balance,
                                     client_key=client_key("dp", message), tg_id=message.from_user.id)
    except debts_service.DebtError as e:
        await message.answer(f"❗ {e}\nBoshqa summa kiriting yoki «❌ Bekor qilish» ni bosing.")
        return
    except ledger.InsufficientFunds as e:
        await message.answer(insufficient_text(e.balance, e.required) +
                             "\n\nBoshqa summa kiriting yoki «❌ Bekor qilish» ni bosing.")
        return
    await state.clear()
    debt = debts_service.get_debt(db, user.id, debt_id)
    direction = "Qarz to‘landi (balansdan ayrildi)" if debt["kind"] == "taken" \
        else "Qarz qaytdi (balansga qo‘shildi)"
    await message.answer(
        f"✅ <b>To‘lov saqlandi!</b>\n\n{render.debt_title(debt)}\n"
        f"{direction}: <b>{fmt_money(amount)}</b>\n"
        f"Sana: {fmt_ts(debt['payments'][-1]['created_at'])}\n"
        f"Jami to‘langan: {fmt_money(debt['paid_amount'])}\n"
        f"Qoldiq: <b>{fmt_money(debt['remaining'])}</b>\n"
        f"Holati: {T.DEBT_STATUS[debt['status']]}\n"
        + ("✔️ Qarz to‘liq yopildi va qarzlar ro‘yxatidan olib tashlandi. "
           "U hisobotlarda saqlanib qoladi.\n" if debt["status"] == "closed" else "")
        + f"\n💰 Yangi balans: <b>{fmt_money(res.balance)}</b>",
        reply_markup=kb.debts_menu_kb(),
    )


# ---------- Qarzlar ro‘yxati ----------

@router.message(F.text == T.BTN_DEBT_LIST, StateFilter("*"))
async def debt_list(message: Message, state: FSMContext, db: Database, user: User) -> None:
    await state.clear()
    all_debts = debts_service.list_debts(db, user.id, only_open=True)  # to‘langanlar ko‘rinmaydi
    text = render.debts_list_text(all_debts, debts_service.summary(db, user.id, only_open=True))
    markup = kb.debts_pick_kb(all_debts[-90:], "dview") if all_debts else None
    await send_long(message, text, reply_markup=markup)


@router.callback_query(F.data.startswith("dview:"), StateFilter("*"))
async def debt_view(callback: CallbackQuery, db: Database, user: User) -> None:
    debt = debts_service.get_debt(db, user.id, int(callback.data.split(":")[1]))
    if not debt:
        await callback.answer("Qarz topilmadi.", show_alert=True)
        return
    await callback.answer()
    await callback.message.answer(render.debt_detail_text(debt))
