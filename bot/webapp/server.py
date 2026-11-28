"""Ilova (Telegram Mini App) uchun aiohttp server.

GET /            -> ilova sahifasi (static/index.html)
GET  /api/data    -> tanlangan oy bo‘yicha ma’lumot.
POST /api/expense -> ilovadan chiqim qilish (botdagi «Chiqim qo‘shish» bilan bir xil qoidalar).
POST /api/income  -> ilovadan kirim qo‘shish (botdagi «Kirim qo‘shish» bilan bir xil: summa, izoh).
Ikkalasi ham faqat bot egasi (ADMIN_ID) uchun. Sarlavha: X-Telegram-Init-Data.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path

from aiohttp import web

from bot.config import Config
from bot.db import Database
from bot.services import auth, debts, ledger, periods, reports
from bot.formatting import InputError, fmt_money, parse_text
from bot.texts import ADMIN_EXPENSE_CATEGORIES, DEBT_STATUS, OP_TYPES, admin_category_label
from bot.webapp.auth import validate_init_data

STATIC = Path(__file__).resolve().parent / "static"
log = logging.getLogger(__name__)

DB_KEY = web.AppKey("db", Database)
CONFIG_KEY = web.AppKey("config", Config)


def _op(op: dict) -> dict:
    return {
        "id": op["id"],
        "ts": op["created_at"],
        "type": op["op_type"],
        "type_label": OP_TYPES.get(op["op_type"], op["op_type"]),
        "category": op["category"],
        "category_label": admin_category_label(op["category"]),
        "counterparty": op.get("counterparty"),
        "comment": op["comment"],
        "amount": op["amount"],
        "delta": op["delta"],
    }


def build_payload(db: Database, user: auth.User, year: int, month: int, today,
                  allow_negative: bool = False) -> dict:
    period = periods.full_month(year, month)
    r = reports.admin_report(db, user.id, period)
    open_debts = debts.list_debts(db, user.id, only_open=True)
    summary = debts.summary(db, user.id, only_open=True)
    daily: dict[str, int] = {}
    for op in r.operations:
        if op["op_type"] == "expense":
            day = op["created_at"][:10]
            daily[day] = daily.get(day, 0) + op["amount"]
    return {
        "user": {"name": user.display_name},
        "today": today.isoformat(),
        "month": f"{year:04d}-{month:02d}",
        "month_label": period.title.replace("To‘liq oy: ", ""),
        "is_current_month": (year, month) == (today.year, today.month),
        "balance": ledger.balance(db, user.id),
        "allow_negative": allow_negative,
        "expense_categories": [{"key": k, "label": v} for k, v in ADMIN_EXPENSE_CATEGORIES.items()],
        "period": {
            "opening": r.opening_balance,
            "closing": r.closing_balance,
            "income": r.total_income,
            "expense": r.total_expense,
            "net": r.net_change,
            "debt_taken": r.totals.get("debt_taken", 0),
            "debt_given": r.totals.get("debt_given", 0),
            "debt_repay": r.totals.get("debt_repay", 0),
            "debt_return": r.totals.get("debt_return", 0),
        },
        "categories": [
            {"key": k, "label": admin_category_label(k), "total": v["total"]}
            for k, v in r.by_category.items()
        ],
        "daily_expense": daily,
        "operations": [_op(op) for op in reversed(r.operations)],
        "debts": {
            "open": [
                {"id": d["id"], "kind": d["kind"], "counterparty": d["counterparty"], "amount": d["amount"],
                 "paid": d["paid_amount"], "remaining": d["remaining"], "status": DEBT_STATUS[d["status"]],
                 "ts": d["created_at"], "comment": d["comment"]}
                for d in open_debts
            ],
            "i_owe": summary["taken_remaining"],
            "owed_to_me": summary["given_remaining"],
        },
    }


async def index(request: web.Request) -> web.Response:
    return web.FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


def _admin_from_request(request: web.Request) -> tuple[auth.User | None, web.Response | None]:
    db, config = request.app[DB_KEY], request.app[CONFIG_KEY]
    tg_user = validate_init_data(request.headers.get("X-Telegram-Init-Data", ""), config.bot_token)
    if tg_user is None:
        return None, web.json_response({"error": "Ilovani Telegram ichidan oching."}, status=401)
    user = auth.user_for_telegram(db, config.admin_ids, int(tg_user["id"]))
    if user is None:
        return None, web.json_response({"error": "⛔ Bu ilova shaxsiy. Sizga ruxsat yo‘q."}, status=403)
    return user, None


async def api_data(request: web.Request) -> web.Response:
    db, config = request.app[DB_KEY], request.app[CONFIG_KEY]
    user, error = _admin_from_request(request)
    if error is not None:
        return error
    today = datetime.now(config.tz).date()
    try:
        year, month = map(int, request.query.get("month", f"{today.year}-{today.month}").split("-"))
        if not (2000 <= year <= 2100 and 1 <= month <= 12):
            raise ValueError
    except ValueError:
        return web.json_response({"error": "Noto‘g‘ri oy."}, status=400)
    return web.json_response(build_payload(db, user, year, month, today, config.allow_negative_balance),
                             headers={"Cache-Control": "no-store"})


KEY_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")
MAX_APP_AMOUNT = 10**13


async def api_expense(request: web.Request) -> web.Response:
    """Ilovadan chiqim: kategoriya (turi), summa, izoh. Balans siyosati botdagi bilan bir xil."""
    db, config = request.app[DB_KEY], request.app[CONFIG_KEY]
    user, error = _admin_from_request(request)
    if error is not None:
        return error
    try:
        body = await request.json()
    except ValueError:
        return web.json_response({"error": "Noto‘g‘ri so‘rov."}, status=400)
    category = body.get("category")
    amount = body.get("amount")
    key = str(body.get("client_key", ""))
    if category not in ADMIN_EXPENSE_CATEGORIES:
        return web.json_response({"error": "Chiqim turini tanlang."}, status=400)
    if not isinstance(amount, int) or isinstance(amount, bool) or not 0 < amount <= MAX_APP_AMOUNT:
        return web.json_response({"error": "Summa noto‘g‘ri. Musbat butun son kiriting."}, status=400)
    if not KEY_RE.match(key):
        return web.json_response({"error": "Noto‘g‘ri so‘rov."}, status=400)
    try:
        comment = parse_text(body.get("comment"))
    except InputError as e:
        return web.json_response({"error": str(e)}, status=400)
    try:
        res = ledger.add_expense(db, user.id, category, amount, comment,
                                 allow_negative=config.allow_negative_balance,
                                 client_key=f"app:{user.id}:{key}")
    except ledger.InsufficientFunds as e:
        return web.json_response({"error": f"Balans yetarli emas. Joriy balans: {fmt_money(e.balance)}."},
                                 status=409)
    op = db.conn.execute(
        "SELECT o.*, NULL AS counterparty FROM operations o WHERE id = ?", (res.op_id,)).fetchone()
    return web.json_response({"ok": True, "duplicate": res.duplicate, "balance": res.balance,
                              "operation": _op(dict(op))})


async def api_income(request: web.Request) -> web.Response:
    """Ilovadan kirim: summa va izoh (botdagi «Kirim qo‘shish» bilan bir xil)."""
    db = request.app[DB_KEY]
    user, error = _admin_from_request(request)
    if error is not None:
        return error
    try:
        body = await request.json()
    except ValueError:
        return web.json_response({"error": "Noto‘g‘ri so‘rov."}, status=400)
    amount = body.get("amount")
    key = str(body.get("client_key", ""))
    if not isinstance(amount, int) or isinstance(amount, bool) or not 0 < amount <= MAX_APP_AMOUNT:
        return web.json_response({"error": "Summa noto‘g‘ri. Musbat butun son kiriting."}, status=400)
    if not KEY_RE.match(key):
        return web.json_response({"error": "Noto‘g‘ri so‘rov."}, status=400)
    try:
        comment = parse_text(body.get("comment"))
    except InputError as e:
        return web.json_response({"error": str(e)}, status=400)
    res = ledger.add_income(db, user.id, amount, comment, client_key=f"appin:{user.id}:{key}")
    op = db.conn.execute(
        "SELECT o.*, NULL AS counterparty FROM operations o WHERE id = ?", (res.op_id,)).fetchone()
    return web.json_response({"ok": True, "duplicate": res.duplicate, "balance": res.balance,
                              "operation": _op(dict(op))})


def make_app(db: Database, config: Config) -> web.Application:
    app = web.Application()
    app[DB_KEY] = db
    app[CONFIG_KEY] = config
    app.router.add_get("/", index)
    app.router.add_get("/api/data", api_data)
    app.router.add_post("/api/expense", api_expense)
    app.router.add_post("/api/income", api_income)
    return app


async def start_server(db: Database, config: Config) -> web.AppRunner:
    runner = web.AppRunner(make_app(db, config), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, config.webapp_host, config.webapp_port).start()
    log.info("Ilova serveri: http://%s:%s (ommaviy manzil: %s)", config.webapp_host,
             config.webapp_port, config.webapp_url or "WEBAPP_URL berilmagan")
    return runner
