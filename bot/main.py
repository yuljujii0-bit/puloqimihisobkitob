"""Botni ishga tushirish: python -m bot.main"""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError, TelegramUnauthorizedError

from bot.app import build_dispatcher
from bot.config import load_config
from bot.daily_report import daily_report_loop
from bot.db import Database
from bot.handlers.common import set_app_button
from bot.services import auth
from bot.webapp.server import start_server


async def wait_for_telegram(bot: Bot) -> None:
    """Internet yoki Telegram vaqtincha ishlamasa, bot yiqilmaydi — ulanguncha qayta urinadi."""
    delay = 5
    while True:
        try:
            me = await bot.get_me()
            logging.info("Telegram'ga ulandi: @%s", me.username)
            return
        except TelegramUnauthorizedError:
            raise RuntimeError("BOT_TOKEN noto‘g‘ri. @BotFather bergan tokenni tekshiring.") from None
        except TelegramNetworkError as e:
            logging.warning("Telegram'ga ulanib bo‘lmadi (%s). %s soniyadan keyin qayta urinaman...", e, delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)


async def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = load_config()
    db = Database(config.db_path, config.tz)
    auth.ensure_owner(db)
    bot = Bot(config.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher(db, config)
    runner = await start_server(db, config)
    if not config.admin_ids:
        logging.warning("ADMIN_ID berilmagan: hech kim botdan foydalana olmaydi. Botga /start yozing — "
                        "u sizning Telegram ID ingizni ko‘rsatadi, uni ADMIN_ID ga yozing.")
    if not config.webapp_enabled:
        logging.warning("WEBAPP_URL (https://...) berilmagan: «Ochish» ilovasi tugmasi chiqmaydi.")
    logging.info("Bot ishga tushdi. Baza: %s, manfiy balans: %s", db.kind,
                 "ruxsat" if config.allow_negative_balance else "taqiqlangan")
    daily = None
    try:
        await wait_for_telegram(bot)
        if config.webapp_enabled:
            # Manzil o‘zgargan bo‘lishi mumkin: tizimga kirganlarning «Ochish» tugmasini yangilaymiz.
            for chat_id in sorted(config.admin_ids):
                await set_app_button(bot, chat_id, config, True)
        daily = asyncio.create_task(daily_report_loop(bot, db, config))
        await dp.start_polling(bot)
    finally:
        if daily is not None:
            daily.cancel()
        await runner.cleanup()
        await bot.session.close()
        db.close()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
