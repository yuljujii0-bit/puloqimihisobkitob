"""/start, bekor qilish, orqaga va fallback. Kirish Telegram ID (ADMIN_ID) orqali."""
from __future__ import annotations

import logging
from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
                           MenuButtonDefault, MenuButtonWebApp, Message, ReplyKeyboardRemove,
                           WebAppInfo)

from bot import keyboards as kb
from bot import texts as T
from bot.config import Config
from bot.handlers.utils import main_menu_kb
from bot.services.auth import User

router = Router(name="common")
fallback_router = Router(name="fallback")

APP_BUTTON_TEXT = "Ochish"


async def set_app_button(bot: Bot, chat_id: int, config: Config | None, enabled: bool) -> None:
    """«Ochish» (ilova) tugmasini faqat bot egasining chatida ko‘rsatadi."""
    if config is None or not config.webapp_enabled:
        return
    button = (MenuButtonWebApp(text=APP_BUTTON_TEXT, web_app=WebAppInfo(url=config.webapp_url + "/"))
              if enabled else MenuButtonDefault())
    try:
        await bot.set_chat_menu_button(chat_id=chat_id, menu_button=button)
    except Exception:  # tugma qo‘yilmasa ham bot ishlashda davom etadi
        logging.getLogger(__name__).warning("Menu tugmasini o‘rnatib bo‘lmadi", exc_info=True)


async def show_main_menu(message: Message, user: User, config: Config | None = None,
                         bot: Bot | None = None) -> None:
    if bot is not None:
        await set_app_button(bot, message.chat.id, config, True)
    if bot is not None and config is not None and config.webapp_enabled:
        await message.answer(
            "📱 Balans, operatsiyalar tarixi va chiqimlarni ilovada ko‘ring:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
                text="📱 Ilovani ochish", web_app=WebAppInfo(url=config.webapp_url + "/"))]]),
        )
    await message.answer(f"👤 Xush kelibsiz, {escape(user.display_name)}!\nBo‘limni tanlang:",
                         reply_markup=kb.admin_menu_kb())


def denied_text(telegram_id: int, config: Config) -> str:
    if not config.admin_ids:
        return ("⚙️ Bot hali sozlanmagan.\n"
                f"Sizning Telegram ID: <code>{telegram_id}</code>\n\n"
                f"Shu raqamni <code>.env</code> fayliga (Railway'da Variables bo‘limiga) "
                f"<code>ADMIN_ID={telegram_id}</code> deb yozing va botni qayta ishga tushiring.")
    return f"⛔ Bu bot shaxsiy. Sizga ruxsat yo‘q.\nSizning Telegram ID: <code>{telegram_id}</code>"


@router.message(CommandStart(), StateFilter("*"))
async def cmd_start(message: Message, state: FSMContext, user: User | None, config: Config,
                    bot: Bot) -> None:
    await state.clear()
    if user is None:
        await message.answer(denied_text(message.from_user.id, config), reply_markup=ReplyKeyboardRemove())
        return
    await show_main_menu(message, user, config, bot)


@router.message(F.text == T.BTN_CANCEL, StateFilter("*"))
async def cancel(message: Message, state: FSMContext, user: User | None) -> None:
    await state.clear()
    await message.answer("Amal bekor qilindi.", reply_markup=main_menu_kb(user))


@router.message(F.text == T.BTN_BACK, StateFilter("*"))
async def back(message: Message, state: FSMContext, user: User | None, config: Config) -> None:
    await state.clear()
    if user is None:
        await message.answer(denied_text(message.from_user.id, config), reply_markup=ReplyKeyboardRemove())
    else:
        await show_main_menu(message, user)


# ---------- Fallback (eng oxirida ulanadi) ----------

@fallback_router.message(StateFilter("*"))
async def fallback_message(message: Message, state: FSMContext, user: User | None,
                           config: Config) -> None:
    if user is None:
        await state.clear()
        await message.answer(denied_text(message.from_user.id, config), reply_markup=ReplyKeyboardRemove())
        return
    if await state.get_state():
        await message.answer("Iltimos, javobni matn ko‘rinishida yuboring yoki «❌ Bekor qilish» ni bosing.")
        return
    await message.answer("Bu buyruq tushunarsiz yoki sizga ruxsat berilmagan. Menyudan tanlang:",
                         reply_markup=main_menu_kb(user))


@fallback_router.callback_query(StateFilter("*"))
async def fallback_callback(callback: CallbackQuery, user: User | None) -> None:
    if user is None:
        await callback.answer("⛔ Bu bot shaxsiy. Sizga ruxsat yo‘q.", show_alert=True)
        return
    await callback.answer("Bu tugma eskirgan yoki sizga ruxsat yo‘q. Menyudan qayta boshlang.",
                          show_alert=True)
