import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.db import Database  # noqa: E402
from bot.services import auth  # noqa: E402


PG_URL = os.environ.get("TEST_DATABASE_URL", "")


def _reset_postgres(url: str) -> None:
    import psycopg
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")


@pytest.fixture(params=["sqlite", "postgres"])
def db(request, tmp_path):
    """Har bir test SQLite'da va (TEST_DATABASE_URL berilsa) PostgreSQL'da ishlaydi."""
    if request.param == "postgres":
        if not PG_URL:
            pytest.skip("TEST_DATABASE_URL berilmagan")
        _reset_postgres(PG_URL)
        target = PG_URL
    else:
        target = str(tmp_path / "test.db")
    database = Database(target, ZoneInfo("Asia/Tashkent"))
    yield database
    database.close()


@pytest.fixture
def setup(db):
    """Bitta foydalanuvchi (bot egasi)."""
    owner = auth.ensure_owner(db)
    return {"db": db, "admin_id": owner.id, "admin": owner}
