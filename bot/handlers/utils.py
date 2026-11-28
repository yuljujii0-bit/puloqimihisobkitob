"""Handler'lar uchun umumiy yordamchilar."""
from __future__ import annotations

from datetime import date, datetime

from aiogram import F
from aiogram.types import Message, ReplyKeyboardMarkup, ReplyKeyboardRemove

from bot import keyboards as kb
from bot import texts as T
from bot.config import Config
from bot.formatting import split_message
from bot.services.auth import User

# Menyudagi tugma matnlari: matn kutilayotgan qadamlarda bular javob sifatida qabul qilinmaydi,
# balki tegishli menyu bo‘limini ochadi.
MENU_TEXTS = {
    T.BTN_CANCEL, T.BTN_BACK,
    T.BTN_INCOME, T.BTN_EXPENSE,
    T.BTN_DEBTS, T.BTN_BALANCE, T.BTN_REPORT, T.BTN_DEBT_TAKE, T.BTN_DEBT_GIVE, T.BTN_DEBT_PAY,
    T.BTN_DEBT_LIST, T.BTN_REPORT_VIEW, T.BTN_EXPORT_OWN,
}

# Erkin matn (menyu tugmasi emas)
FREE_TEXT = F.text & ~F.text.in_(MENU_TEXTS)


def today(config: Config) -> date:
    return datetime.now(config.tz).date()


def main_menu_kb(user: User | None) -> ReplyKeyboardMarkup | ReplyKeyboardRemove:
    if user is None:
        return ReplyKeyboardRemove()
    return kb.admin_menu_kb()


async def send_long(message: Message, text: str, reply_markup=None) -> None:
    parts = split_message(text)
    for i, part in enumerate(parts):
        await message.answer(part, reply_markup=reply_markup if i == len(parts) - 1 else None)


def client_key(prefix: str, message: Message) -> str:
    """Bir xabar/tasdiq uchun yagona kalit — takror yozilishdan himoya."""
    return f"{prefix}:{message.chat.id}:{message.message_id}"
