"""Har kuni belgilangan vaqtda (default 22:00) bugungi chiqimlar haqida Excel hisobot yuborish."""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, time

from aiogram import Bot
from aiogram.types import BufferedInputFile

from bot.config import Config
from bot.db import Database
from bot.exports import model
from bot.exports.xlsx import to_xlsx
from bot.formatting import fmt_date, fmt_money
from bot.services import auth, periods, reports
from bot.texts import admin_category_label

log = logging.getLogger(__name__)
CHECK_EVERY_SECONDS = 30


def parse_report_time(value: str) -> time | None:
    """'22:00' -> time(22, 0). Bo‘sh yoki 'off' — kunlik hisobot o‘chirilgan."""
    value = (value or "").strip().lower()
    if value in ("", "off", "0", "false", "no"):
        return None
    hh, mm = value.split(":")
    return time(int(hh), int(mm))


def daily_text(r: reports.AdminReport) -> str:
    lines = [f"📊 <b>Kunlik hisobot — {fmt_date(r.period.start)}</b>", ""]
    if r.total_expense:
        lines.append(f"💸 Bugun sarflandi: <b>{fmt_money(r.total_expense)}</b>")
        lines += ["", "📂 <b>Nimalarga:</b>"]
        for cat, d in r.by_category.items():
            lines.append(f"• {admin_category_label(cat)} — {fmt_money(d['total'])}")
    else:
        lines.append("💸 Bugun chiqim bo‘lmadi.")
    if r.total_income:
        lines += ["", f"➕ Bugungi kirim: {fmt_money(r.total_income)}"]
    lines += ["", f"🏦 Kun oxiridagi balans: <b>{fmt_money(r.closing_balance)}</b>"]
    if r.operations:
        lines += ["", "📎 Batafsil ma’lumot Excel faylda."]
    return "\n".join(lines)


async def send_daily_report(bot: Bot, db: Database, telegram_id: int, user_id: int, day: date) -> None:
    r = reports.admin_report(db, user_id, periods.day(day))
    await bot.send_message(telegram_id, daily_text(r))
    if r.operations:
        doc = model.daily_document(r)
        await bot.send_document(telegram_id, BufferedInputFile(to_xlsx(doc), filename=f"{doc.filename}.xlsx"))


async def run_due_reports(bot: Bot, db: Database, now: datetime, at: time,
                          admin_ids: frozenset[int]) -> int:
    """Vaqti kelgan va bugun hali yuborilmagan hisobotlarni ADMIN_ID larga yuboradi."""
    if now.time() < at:
        return 0
    today = now.date().isoformat()
    sent = 0
    owner = auth.get_owner(db)
    if owner is None:
        return 0
    for telegram_id in sorted(admin_ids):
        user_id = owner.id
        key = f"daily_report:{telegram_id}"
        if db.get_kv(key) == today:
            continue
        db.set_kv(key, today)  # avval belgilaymiz: xato bo‘lsa ham ikki marta yuborilmasin
        try:
            await send_daily_report(bot, db, telegram_id, user_id, now.date())
            sent += 1
        except Exception:
            log.warning("Kunlik hisobot yuborilmadi (chat %s)", telegram_id, exc_info=True)
    return sent


async def daily_report_loop(bot: Bot, db: Database, config: Config) -> None:
    at = parse_report_time(config.daily_report_time)
    if at is None:
        log.info("Kunlik hisobot o‘chirilgan (DAILY_REPORT_TIME=off)")
        return
    log.info("Kunlik Excel hisobot har kuni %s da yuboriladi (%s)", at.strftime("%H:%M"), config.tz.key)
    while True:
        try:
            await run_due_reports(bot, db, datetime.now(config.tz), at, config.admin_ids)
        except Exception:
            log.exception("Kunlik hisobot tekshiruvida xato")
        await asyncio.sleep(CHECK_EVERY_SECONDS)
