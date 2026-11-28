"""Dispatcher'ni yig‘ish (main.py va testlar uchun)."""
from __future__ import annotations

from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import Config
from bot.db import Database
from bot.handlers import admin, admin_debts, common, period, reports
from bot.middlewares import ContextMiddleware


def build_dispatcher(db: Database, config: Config) -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    middleware = ContextMiddleware(db, config)
    dp.message.outer_middleware(middleware)
    dp.callback_query.outer_middleware(middleware)
    # Tartib muhim: umumiy -> Rahbar bo‘limlari -> davr tanlash -> fallback
    dp.include_routers(
        common.router,
        admin.router,
        admin_debts.router,
        reports.router,
        period.router,
        common.fallback_router,
    )
    return dp
