"""Har bir update uchun db, config va tizimga kirgan foydalanuvchini (user) uzatadi."""
from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.filters import Filter
from aiogram.types import TelegramObject

from bot.config import Config
from bot.db import Database
from bot.services.auth import User, user_for_telegram


class ContextMiddleware(BaseMiddleware):
    def __init__(self, db: Database, config: Config):
        self.db = db
        self.config = config

    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
                       event: TelegramObject, data: dict[str, Any]) -> Any:
        data["db"] = self.db
        data["config"] = self.config
        tg_user = data.get("event_from_user")
        data["user"] = user_for_telegram(self.db, self.config.admin_ids, tg_user.id if tg_user else None)
        return await handler(event, data)


class RoleFilter(Filter):
    """Faqat ko‘rsatilgan roldagi, tizimga kirgan foydalanuvchi uchun."""

    def __init__(self, role: str):
        self.role = role

    async def __call__(self, event: TelegramObject, user: User | None = None) -> bool:
        return user is not None and user.role == self.role
