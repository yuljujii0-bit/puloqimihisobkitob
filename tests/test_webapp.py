import asyncio
import json
import time

import pytest
from aiohttp.test_utils import TestClient, TestServer

from bot.config import Config
from bot.services import auth, debts, ledger
from bot.webapp.auth import sign_init_data, validate_init_data
from bot.webapp.server import make_app

TOKEN = "123456:TEST-TOKEN"


def init_data(uid, token=TOKEN, age=0):
    return sign_init_data({"auth_date": str(int(time.time()) - age), "query_id": "AAA",
                           "user": json.dumps({"id": uid, "first_name": "T"})}, token)


def test_validate_init_data():
    assert validate_init_data(init_data(7), TOKEN)["id"] == 7
    assert validate_init_data(init_data(7), "999:OTHER") is None          # boshqa bot imzosi
    assert validate_init_data(init_data(7, age=2 * 86400), TOKEN) is None  # eskirgan
    tampered = init_data(7).replace("%22id%22%3A+7", "%22id%22%3A+8")
    assert validate_init_data(tampered, TOKEN) is None                     # soxtalashtirilgan
    assert validate_init_data("", TOKEN) is None


def _call(db, headers, query=""):
    cfg = Config(bot_token=TOKEN, db_path=":memory:", tz=__import__("zoneinfo").ZoneInfo("Asia/Tashkent"),
                 allow_negative_balance=False, webapp_url="https://example.org", admin_ids=frozenset({60}))

    async def go():
        async with TestClient(TestServer(make_app(db, cfg))) as client:
            resp = await client.get("/api/data" + query, headers=headers)
            page = await client.get("/")
            return resp.status, await resp.json(), page.status
    return asyncio.run(go())


def test_api_access_control(setup):
    db = setup["db"]
    status, body, page = _call(db, {})
    assert status == 401 and page == 200
    status, _, _ = _call(db, {"X-Telegram-Init-Data": init_data(50)})   # begona Telegram ID
    assert status == 403


def test_api_admin_data(setup):
    db, aid = setup["db"], setup["admin_id"]
    ledger.add_income(db, aid, 10_000_000, "tushum", now="2026-11-01 09:00:00")
    ledger.add_expense(db, aid, "mother", 500_000, "dori", allow_negative=False, now="2026-11-05 10:00:00")
    r = debts.take_debt(db, aid, 1_000_000, "Sardor", None, now="2026-11-06 10:00:00")
    debts.pay_debt(db, aid, r.debt_id, 1_000_000, allow_negative=False, now="2026-11-07 10:00:00")
    debts.take_debt(db, aid, 300_000, "Jasur", None, now="2026-11-08 10:00:00")
    status, d, _ = _call(db, {"X-Telegram-Init-Data": init_data(60)}, "?month=2026-11")
    assert status == 200
    assert d["balance"] == ledger.balance(db, aid) == 9_800_000
    assert d["period"]["income"] == 10_000_000 and d["period"]["expense"] == 500_000
    assert d["categories"][0]["key"] == "mother"
    assert d["operations"][0]["ts"] >= d["operations"][-1]["ts"]           # yangilari birinchi
    assert [x["counterparty"] for x in d["debts"]["open"]] == ["Jasur"]     # yopilgan qarz yo‘q
    assert d["debts"]["i_owe"] == 300_000
    assert "branches" not in d
    status, d, _ = _call(db, {"X-Telegram-Init-Data": init_data(60)}, "?month=2026-10")
    assert status == 200 and d["operations"] == [] and d["period"]["closing"] == 0
    status, _, _ = _call(db, {"X-Telegram-Init-Data": init_data(60)}, "?month=bad")
    assert status == 400


def _post(db, headers, body, allow_negative=False):
    cfg = Config(bot_token=TOKEN, db_path=":memory:", tz=__import__("zoneinfo").ZoneInfo("Asia/Tashkent"),
                 allow_negative_balance=allow_negative, webapp_url="https://example.org", admin_ids=frozenset({60}))

    async def go():
        async with TestClient(TestServer(make_app(db, cfg))) as client:
            resp = await client.post("/api/expense", json=body, headers=headers)
            return resp.status, await resp.json()
    return asyncio.run(go())


def test_api_expense(setup):
    db, aid = setup["db"], setup["admin_id"]
    ledger.add_income(db, aid, 1_000_000, "x")
    body = {"category": "food", "amount": 250_000, "comment": "Bozorlik", "client_key": "abcdef123456"}
    assert _post(db, {}, body)[0] == 401
    assert _post(db, {"X-Telegram-Init-Data": init_data(51)}, body)[0] == 403   # begona Telegram ID
    h = {"X-Telegram-Init-Data": init_data(60)}
    status, d = _post(db, h, body)
    assert status == 200 and d["balance"] == 750_000 and d["operation"]["category_label"] == "Oziq-ovqat"
    status, d = _post(db, h, body)                                               # takroriy bosish
    assert status == 200 and d["duplicate"] and ledger.balance(db, aid) == 750_000
    assert _post(db, h, dict(body, client_key="k2k2k2k2k2", amount=5_000_000))[0] == 409
    assert _post(db, h, dict(body, client_key="k3k3k3k3k3", comment="  "))[0] == 400
    assert _post(db, h, dict(body, client_key="k4k4k4k4k4", category="xxx"))[0] == 400
    assert _post(db, h, dict(body, client_key="k5k5k5k5k5", amount="100"))[0] == 400
    assert _post(db, h, dict(body, client_key="k6k6k6k6k6", amount=-5))[0] == 400
    assert ledger.balance(db, aid) == 750_000


def _post_to(db, path, headers, body):
    cfg = Config(bot_token=TOKEN, db_path=":memory:", tz=__import__("zoneinfo").ZoneInfo("Asia/Tashkent"),
                 allow_negative_balance=False, webapp_url="https://example.org", admin_ids=frozenset({60}))

    async def go():
        async with TestClient(TestServer(make_app(db, cfg))) as client:
            resp = await client.post(path, json=body, headers=headers)
            return resp.status, await resp.json()
    return asyncio.run(go())


def test_api_income(setup):
    db, aid = setup["db"], setup["admin_id"]
    body = {"amount": 2_500_000, "comment": "Oylik tushum", "client_key": "income12345"}
    assert _post_to(db, "/api/income", {}, body)[0] == 401
    assert _post_to(db, "/api/income", {"X-Telegram-Init-Data": init_data(51)}, body)[0] == 403
    h = {"X-Telegram-Init-Data": init_data(60)}
    status, d = _post_to(db, "/api/income", h, body)
    assert status == 200 and d["balance"] == 2_500_000
    assert d["operation"]["type"] == "income" and d["operation"]["comment"] == "Oylik tushum"
    status, d = _post_to(db, "/api/income", h, body)                     # takroriy bosish
    assert status == 200 and d["duplicate"] and ledger.balance(db, aid) == 2_500_000
    assert _post_to(db, "/api/income", h, dict(body, client_key="inc2inc2", comment=" "))[0] == 400
    assert _post_to(db, "/api/income", h, dict(body, client_key="inc3inc3", amount=0))[0] == 400
    assert _post_to(db, "/api/income", h, dict(body, client_key="inc4inc4", amount="5"))[0] == 400
    assert ledger.balance(db, aid) == 2_500_000
