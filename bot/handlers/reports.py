"""Hisobotlar va Excel/PDF eksport."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from bot import keyboards as kb
from bot import render
from bot import texts as T
from bot.db import Database
from bot.exports import model
from bot.exports.pdf import to_pdf
from bot.exports.xlsx import to_xlsx
from bot.formatting import fmt_money
from bot.handlers.period import ask_period, period_handler
from bot.handlers.utils import send_long
from bot.middlewares import RoleFilter
from bot.services import reports
from bot.services.auth import ROLE_ADMIN, User
from bot.services.periods import Period
from bot.states import ExportFlow

router = Router(name="reports")
router.message.filter(RoleFilter(ROLE_ADMIN))
router.callback_query.filter(RoleFilter(ROLE_ADMIN))


# ---------- Hisobotni ko‘rish ----------

@router.message(F.text == T.BTN_REPORT_VIEW, StateFilter("*"))
async def report_view(message: Message, state: FSMContext) -> None:
    await state.clear()
    await ask_period(message, state, "admin_report")


@period_handler("admin_report", ROLE_ADMIN)
async def report_done(message: Message, user: User, period: Period, db: Database, **_) -> None:
    r = reports.admin_report(db, user.id, period)
    await send_long(message, render.admin_report_text(r), reply_markup=kb.admin_report_menu_kb())


# ---------- Eksport (Excel / PDF) ----------

@router.message(F.text == T.BTN_EXPORT_OWN, StateFilter("*"))
async def export_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(ExportFlow.fmt)
    await message.answer("Fayl formatini tanlang:", reply_markup=kb.format_kb())


@router.callback_query(ExportFlow.fmt, F.data.startswith("fmt:"))
async def export_fmt(callback: CallbackQuery, state: FSMContext) -> None:
    fmt = callback.data.split(":")[1]
    if fmt not in ("xlsx", "pdf"):
        await callback.answer()
        return
    await callback.answer()
    await callback.message.edit_text(f"Format: <b>{'Excel (.xlsx)' if fmt == 'xlsx' else 'PDF'}</b>")
    await ask_period(callback.message, state, "export", {"fmt": fmt}, prompt="🗓 Hisobot davrini tanlang:")


@period_handler("export", ROLE_ADMIN)
async def export_done(message: Message, user: User, period: Period, db: Database, ctx: dict, **_) -> None:
    r = reports.admin_report(db, user.id, period, with_debts=True)
    doc = model.own_document(r)
    if ctx.get("fmt") == "xlsx":
        data, ext = to_xlsx(doc), "xlsx"
    else:
        data, ext = to_pdf(doc), "pdf"
    await message.answer_document(
        BufferedInputFile(data, filename=f"{doc.filename}.{ext}"),
        caption=(f"📥 {doc.title}\n🗓 {period.label}\n"
                 f"Jami kirim: {fmt_money(r.total_income)}\n"
                 f"Jami chiqim: {fmt_money(r.total_expense)}\n"
                 f"Yakuniy balans: {fmt_money(r.closing_balance)}"),
        parse_mode=None,
    )
    await message.answer("✅ Hisobot yuborildi.", reply_markup=kb.admin_report_menu_kb())
