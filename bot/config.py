"""Konfiguratsiya: barcha maxfiy qiymatlar faqat environment / .env fayldan olinadi."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path | None = None) -> None:
    """Oddiy .env o‘quvchi. Mavjud environment o‘zgaruvchilarini ustidan yozmaydi."""
    path = path or PROJECT_ROOT / ".env"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "ha"}


@dataclass(frozen=True)
class Config:
    bot_token: str
    db_path: str
    tz: ZoneInfo
    allow_negative_balance: bool
    webapp_url: str = ""          # Rahbar ilovasining ommaviy HTTPS manzili (bo‘sh bo‘lsa «Ochish» chiqmaydi)
    webapp_host: str = "0.0.0.0"
    webapp_port: int = 8080
    daily_report_time: str = "22:00"  # har kuni shu vaqtda Excel hisobot; bo‘sh yoki "off" — o‘chirilgan
    admin_ids: frozenset[int] = frozenset()  # botdan foydalana oladigan Telegram ID(lar) — ADMIN_ID

    @property
    def webapp_enabled(self) -> bool:
        return self.webapp_url.startswith("https://")


def _admin_ids(value: str) -> frozenset[int]:
    from bot.services.auth import parse_admin_ids
    return parse_admin_ids(value)


def load_config(require_token: bool = True) -> Config:
    load_dotenv()
    token = os.environ.get("BOT_TOKEN", "").strip()
    if require_token and not token:
        raise RuntimeError(
            "BOT_TOKEN topilmadi. .env faylga yoki environment'ga BOT_TOKEN=... yozing."
        )
    # DATABASE_URL (PostgreSQL, masalan Railway) berilsa — u ishlatiladi, aks holda SQLite fayl.
    db_path = os.environ.get("DATABASE_URL", "").strip()
    if not db_path:
        db_path = os.environ.get("DB_PATH", str(PROJECT_ROOT / "data" / "finance.db"))
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    webapp_url = os.environ.get("WEBAPP_URL", "").strip().rstrip("/")
    railway_domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if not webapp_url and railway_domain:
        webapp_url = f"https://{railway_domain}"
    port = os.environ.get("WEBAPP_PORT") or os.environ.get("PORT") or "8080"
    return Config(
        bot_token=token,
        db_path=db_path,
        tz=ZoneInfo(os.environ.get("TIMEZONE", "Asia/Tashkent")),
        allow_negative_balance=_bool(os.environ.get("ALLOW_NEGATIVE_BALANCE"), False),
        webapp_url=webapp_url,
        webapp_host=os.environ.get("WEBAPP_HOST", "0.0.0.0"),
        webapp_port=int(port),
        daily_report_time=os.environ.get("DAILY_REPORT_TIME", "22:00").strip(),
        admin_ids=_admin_ids(os.environ.get("ADMIN_ID", "")),
    )
