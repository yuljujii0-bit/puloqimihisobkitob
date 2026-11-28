"""Bot egasi (foydalanuvchi) va Telegram ID orqali kirish.

Login-parol yo‘q: xabar yuborgan Telegram ID `ADMIN_ID` ro‘yxatida bo‘lsa — bu bot egasi.
Bazada egasi uchun bitta foydalanuvchi yozuvi bor (operatsiyalar unga bog‘lanadi).
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass

from bot.db import Database
from bot.security import hash_password

ROLE_ADMIN = "admin"
OWNER_LOGIN = "rahbar"


@dataclass(frozen=True)
class User:
    id: int
    login: str
    role: str
    full_name: str | None

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN

    @property
    def display_name(self) -> str:
        return self.full_name or self.login


class AuthError(Exception):
    pass


def parse_admin_ids(value: str | None) -> frozenset[int]:
    """'123, 456' -> {123, 456}. Noto‘g‘ri qiymat bo‘lsa AuthError."""
    ids = set()
    for part in (value or "").replace(";", ",").replace(" ", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if not part.lstrip("-").isdigit():
            raise AuthError(f"ADMIN_ID noto'g'ri: {part!r} (faqat raqam bo'lishi kerak)")
        ids.add(int(part))
    return frozenset(ids)


def create_user(db: Database, login: str, *, full_name: str | None = None) -> int:
    login = login.strip()
    if not login:
        raise AuthError("Login bo'sh")
    now = db.now()
    with db.transaction() as conn:
        if conn.execute("SELECT 1 FROM users WHERE lower(login) = lower(?)", (login,)).fetchone():
            raise AuthError(f"'{login}' login allaqachon band")
        # Parol ishlatilmaydi (kirish Telegram ID orqali), lekin ustun bo‘sh qolmasligi uchun tasodifiy xesh.
        cur = conn.execute(
            "INSERT INTO users(login, password_hash, role, full_name, created_at) VALUES (?, ?, ?, ?, ?)",
            (login, hash_password(secrets.token_urlsafe(24)), ROLE_ADMIN, full_name, now),
        )
        db.audit(conn, "user", cur.lastrowid, "create", None, login, now)
        return cur.lastrowid


def get_owner(db: Database) -> User | None:
    """Bot egasining yozuvi (birinchi faol Rahbar)."""
    row = db.conn.execute(
        "SELECT id, login, role, full_name FROM users WHERE role = 'admin' AND is_active = 1"
        " ORDER BY id LIMIT 1").fetchone()
    return User(row["id"], row["login"], row["role"], row["full_name"]) if row else None


def ensure_owner(db: Database) -> User:
    """Egasi yozuvi bo‘lmasa yaratadi (birinchi ishga tushish)."""
    owner = get_owner(db)
    if owner is None:
        create_user(db, OWNER_LOGIN, full_name="Rahbar")
        owner = get_owner(db)
    return owner


def user_for_telegram(db: Database, admin_ids: frozenset[int], telegram_id: int | None) -> User | None:
    """Telegram ID ADMIN_ID ro‘yxatida bo‘lsa — bot egasi, aks holda None (ruxsat yo‘q)."""
    if telegram_id is None or telegram_id not in admin_ids:
        return None
    return get_owner(db)


def list_users(db: Database) -> list[dict]:
    rows = db.conn.execute("SELECT id, login, full_name, is_active FROM users WHERE role = 'admin'"
                           " ORDER BY id").fetchall()
    return [{"id": r["id"], "login": r["login"], "full_name": r["full_name"], "active": bool(r["is_active"])}
            for r in rows]
