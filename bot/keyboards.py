"""Reply va inline klaviaturalar."""
from __future__ import annotations

from aiogram.types import (InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
                           ReplyKeyboardMarkup)

from bot import texts as T
from bot.formatting import fmt_money


def _reply(rows: list[list[str]]) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t) for t in row] for row in rows],
        resize_keyboard=True,
    )


def _inline(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows]
    )


def cancel_kb() -> ReplyKeyboardMarkup:
    return _reply([[T.BTN_CANCEL]])


def skip_cancel_kb() -> ReplyKeyboardMarkup:
    return _reply([[T.BTN_SKIP], [T.BTN_CANCEL]])


def admin_menu_kb() -> ReplyKeyboardMarkup:
    return _reply([
        [T.BTN_INCOME, T.BTN_EXPENSE],
        [T.BTN_DEBTS, T.BTN_BALANCE],
        [T.BTN_REPORT],
    ])


def debts_menu_kb() -> ReplyKeyboardMarkup:
    return _reply([[T.BTN_DEBT_TAKE, T.BTN_DEBT_GIVE], [T.BTN_DEBT_PAY, T.BTN_DEBT_LIST], [T.BTN_BACK]])


def admin_report_menu_kb() -> ReplyKeyboardMarkup:
    return _reply([[T.BTN_REPORT_VIEW], [T.BTN_EXPORT_OWN], [T.BTN_BACK]])


def admin_expense_categories_kb() -> InlineKeyboardMarkup:
    items = list(T.ADMIN_EXPENSE_CATEGORIES.items())
    rows = [[(label, f"acat:{key}") for key, label in items[i:i + 2]] for i in range(0, len(items), 2)]
    return _inline(rows)


def period_kb() -> InlineKeyboardMarkup:
    return _inline([
        [("Bugun", "per:today"), ("Kunni tanlash", "per:day")],
        [("Oy boshidan bugungacha", "per:mtd")],
        [("Oy o‘rtasigacha (1–15)", "per:half")],
        [("To‘liq oy", "per:month"), ("Sana oralig‘i", "per:range")],
    ])


def month_kb() -> InlineKeyboardMarkup:
    return _inline([[("Joriy oy (to‘liq)", "per:curmonth"), ("O‘tgan oy", "per:prevmonth")]])


def format_kb() -> InlineKeyboardMarkup:
    return _inline([[("📗 Excel (.xlsx)", "fmt:xlsx"), ("📕 PDF", "fmt:pdf")]])


def debts_pick_kb(debts: list[dict], prefix: str) -> InlineKeyboardMarkup:
    rows = []
    for d in debts:
        if d["kind"] == "taken":
            text = f"⬇️ {d['counterparty']}dan — qoldiq {fmt_money(d['remaining'])}"
        else:
            text = f"⬆️ {d['counterparty']}ga — qoldiq {fmt_money(d['remaining'])}"
        rows.append([(text[:60], f"{prefix}:{d['id']}")])
    return _inline(rows)
