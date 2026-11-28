"""SQLite (kompyuterdagi data/finance.db) ma’lumotlarini PostgreSQL'ga ko‘chirish."""
from __future__ import annotations

from bot.db import Database

# Jadval -> ustunlar (tartib muhim: avval users, keyin ularga bog‘langanlar)
TABLES: dict[str, list[str]] = {
    "users": ["id", "login", "password_hash", "role", "full_name", "is_active", "created_at"],
    "debts": ["id", "owner_id", "kind", "counterparty", "amount", "paid_amount", "comment", "status",
              "created_at"],
    "operations": ["id", "owner_id", "op_type", "category", "amount", "delta", "comment", "debt_id",
                   "created_at", "created_by_tg", "client_key"],
    "audit_log": ["id", "entity", "entity_id", "action", "actor_user_id", "details", "created_at"],
    "sessions": ["telegram_id", "user_id", "logged_in_at"],
    "kv": ["key", "value"],
}
WHERE = {"users": " WHERE role = 'admin'",
         "sessions": " WHERE user_id IN (SELECT id FROM users WHERE role = 'admin')"}


class MigrationError(Exception):
    pass


def copy_database(src: Database, dst: Database) -> dict[str, int]:
    """src dagi barcha yozuvlarni dst ga ID'lari bilan ko‘chiradi. dst bo‘sh bo‘lishi shart."""
    if not dst.is_postgres:
        raise MigrationError("Maqsad PostgreSQL bo‘lishi kerak (postgresql://...)")
    if dst.conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
        raise MigrationError("PostgreSQL bazasida allaqachon ma’lumot bor. Ko‘chirish faqat bo‘sh bazaga, botni Railway'da birinchi marta ishga tushirishdan OLDIN qilinadi.")
    counts: dict[str, int] = {}
    with dst.transaction() as conn:
        for table, cols in TABLES.items():
            rows = src.conn.execute(f"SELECT {', '.join(cols)} FROM {table}{WHERE.get(table, '')}"
                                    " ORDER BY 1").fetchall()
            sql = f"INSERT INTO {table}({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
            for row in rows:
                conn.execute(sql, tuple(row))
            counts[table] = len(rows)
        for table in ("users", "debts", "operations", "audit_log"):
            conn.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'),"
                         f" COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)")
    return counts
