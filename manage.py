"""Boshqaruv CLI.

Kirish login-parolsiz, Telegram ID orqali (.env dagi ADMIN_ID).

Misollar:
    python manage.py init-db
    python manage.py copy-to-postgres "postgresql://..."   # SQLite -> PostgreSQL
"""
from __future__ import annotations

import argparse
import os
import sys

from bot.config import load_config
from bot.db import Database
from bot.services import auth


def _copy_to_postgres(url: str, config) -> None:
    from bot.config import PROJECT_ROOT
    from bot.migrate import MigrationError, copy_database
    sqlite_path = os.environ.get("DB_PATH") or str(PROJECT_ROOT / "data" / "finance.db")
    if not os.path.exists(sqlite_path):
        sys.exit(f"Xato: SQLite baza topilmadi: {sqlite_path}")
    src = Database(sqlite_path, config.tz)
    try:
        dst = Database(url, config.tz)
    except Exception as e:
        src.close()
        sys.exit(f"Xato: PostgreSQL'ga ulanib bo'lmadi: {e}")
    try:
        counts = copy_database(src, dst)
    except MigrationError as e:
        sys.exit(f"Xato: {e}")
    finally:
        src.close()
        dst.close()
    print("Ko'chirildi:")
    for table, n in counts.items():
        print(f"  {table}: {n} ta")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Moliya boti boshqaruvi")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="Ma'lumotlar bazasini yaratish")
    p = sub.add_parser("copy-to-postgres", help="SQLite ma'lumotlarini PostgreSQL'ga ko'chirish")
    p.add_argument("url", help="PostgreSQL manzili (Railway: DATABASE_PUBLIC_URL)")
    args = parser.parse_args(argv)

    config = load_config(require_token=False)
    if args.cmd == "copy-to-postgres":
        _copy_to_postgres(args.url, config)
        return
    db = Database(config.db_path, config.tz)
    try:
        auth.ensure_owner(db)
        print(f"Baza tayyor: {db.kind}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
