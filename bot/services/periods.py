"""Hisobot davrlari: kunlik, oylik, oy o‘rtasi, sana oralig‘i."""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

from bot.formatting import InputError, fmt_date

MONTHS = ["", "Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust",
          "Sentyabr", "Oktyabr", "Noyabr", "Dekabr"]


@dataclass(frozen=True)
class Period:
    start: date  # kiritilgan kun
    end: date    # kiritilgan kun (inclusive)
    title: str

    @property
    def start_ts(self) -> str:
        return f"{self.start.isoformat()} 00:00:00"

    @property
    def end_ts(self) -> str:
        """Exclusive chegara: oxirgi kundan keyingi kun boshi."""
        return f"{(self.end + timedelta(days=1)).isoformat()} 00:00:00"

    @property
    def label(self) -> str:
        if self.start == self.end:
            return fmt_date(self.start)
        return f"{fmt_date(self.start)} — {fmt_date(self.end)}"

    def to_dict(self) -> dict:
        return {"start": self.start.isoformat(), "end": self.end.isoformat(), "title": self.title}

    @classmethod
    def from_dict(cls, d: dict) -> "Period":
        return cls(date.fromisoformat(d["start"]), date.fromisoformat(d["end"]), d["title"])


def day(d: date) -> Period:
    return Period(d, d, f"Kunlik hisobot: {fmt_date(d)}")


def month_to_date(today: date) -> Period:
    return Period(today.replace(day=1), today, f"Oy boshidan bugungacha ({MONTHS[today.month]})")


def first_half(today: date) -> Period:
    start = today.replace(day=1)
    return Period(start, today.replace(day=15), f"Oy o‘rtasigacha (1–15 {MONTHS[today.month]})")


def full_month(year: int, month: int) -> Period:
    last = calendar.monthrange(year, month)[1]
    return Period(date(year, month, 1), date(year, month, last), f"To‘liq oy: {MONTHS[month]} {year}")


def previous_month(today: date) -> Period:
    first = today.replace(day=1)
    prev_last = first - timedelta(days=1)
    return full_month(prev_last.year, prev_last.month)


def custom(start: date, end: date) -> Period:
    if end < start:
        raise InputError("Oxirgi sana boshlang‘ich sanadan oldin bo‘lishi mumkin emas.")
    if (end - start).days > 366 * 5:
        raise InputError("Davr juda uzun (5 yildan ko‘p). Qisqaroq oraliq tanlang.")
    return Period(start, end, "Tanlangan davr")
