"""Summa va sanalarni kiritish/ko‘rsatish yordamchilari."""
from __future__ import annotations

import re
from datetime import date, datetime

MAX_AMOUNT = 10**13  # 10 trln so‘m — aqlga sig‘maydigan qiymatlardan himoya
MAX_TEXT = 500
MAX_NAME = 100


class InputError(ValueError):
    """Foydalanuvchiga ko‘rsatiladigan aniq xato matni."""


def fmt_money(amount: int, *, sign: bool = False) -> str:
    s = f"{abs(amount):,}".replace(",", " ")
    if sign:
        prefix = "+" if amount > 0 else ("−" if amount < 0 else "")
    else:
        prefix = "−" if amount < 0 else ""
    return f"{prefix}{s} so‘m"


def fmt_num(amount: int) -> str:
    s = f"{abs(amount):,}".replace(",", " ")
    return ("−" if amount < 0 else "") + s


def parse_amount(text: str | None) -> int:
    if text is None or not text.strip():
        raise InputError("Summa kiritilmadi. Iltimos, summani raqamda yozing (masalan: 10 000 000).")
    raw = text.strip().lower()
    raw = re.sub(r"\s*(so‘m|sum|so'm|som|sum|uzs)\.?$", "", raw)
    raw = re.sub(r"[\s  '’_]", "", raw)
    if not raw:
        raise InputError("Summa kiritilmadi. Iltimos, summani raqamda yozing (masalan: 10 000 000).")
    if raw.startswith("-"):
        raise InputError("Summa manfiy bo‘lishi mumkin emas. Musbat son kiriting.")
    if re.fullmatch(r"\d+", raw):
        value = int(raw)
    elif re.fullmatch(r"\d{1,3}([.,]\d{3})+", raw):
        value = int(re.sub(r"[.,]", "", raw))
    else:
        raise InputError(
            "Summa noto‘g‘ri kiritildi. Faqat butun son yozing, masalan: 10 000 000 yoki 10000000."
        )
    if value <= 0:
        raise InputError("Summa 0 dan katta bo‘lishi kerak.")
    if value > MAX_AMOUNT:
        raise InputError("Summa juda katta. Iltimos, tekshirib qayta kiriting.")
    return value


def parse_text(text: str | None, *, field: str = "Izoh", max_len: int = MAX_TEXT) -> str:
    value = (text or "").strip()
    if not value:
        raise InputError(f"{field} bo‘sh bo‘lmasligi kerak. Iltimos, matn yozing.")
    if len(value) > max_len:
        raise InputError(f"{field} juda uzun ({len(value)} belgi). Eng ko‘pi {max_len} belgi.")
    return value


def parse_date(text: str | None) -> date:
    value = (text or "").strip()
    m = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", value)
    if not m:
        raise InputError("Sana noto‘g‘ri. Format: KK.OO.YYYY (masalan: 05.11.2026).")
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        raise InputError("Bunday sana mavjud emas. Tekshirib qayta kiriting.") from None


def parse_month(text: str | None) -> tuple[int, int]:
    value = (text or "").strip()
    m = re.fullmatch(r"(\d{1,2})[./-](\d{4})", value)
    if not m or not 1 <= int(m.group(1)) <= 12:
        raise InputError("Oy noto‘g‘ri. Format: OO.YYYY (masalan: 11.2026).")
    return int(m.group(2)), int(m.group(1))


def fmt_date(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def fmt_ts(ts: str) -> str:
    """'2026-11-25 14:30:00' -> '25.11.2026 14:30'."""
    return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y %H:%M")


def ts_to_datetime(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")


def split_message(text: str, limit: int = 3800) -> list[str]:
    """Telegram 4096 belgi chegarasi uchun uzun matnni qatorlar bo‘yicha bo‘ladi."""
    parts: list[str] = []
    current = ""
    for line in text.split("\n"):
        while len(line) > limit:
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:limit])
            line = line[limit:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit:
            parts.append(current)
            current = line
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts or [""]
