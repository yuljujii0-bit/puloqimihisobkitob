"""Bot dialoglarini Telegram'siz, soxta session orqali end-to-end tekshirish."""
import asyncio
import io
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.methods import (AnswerCallbackQuery, DeleteMessage, EditMessageReplyMarkup,
                             EditMessageText, SendDocument, SendMessage)
from aiogram.types import CallbackQuery, Chat, Message, Update, User as TgUser
from openpyxl import load_workbook

from bot import texts as T
from bot.app import build_dispatcher
from bot.config import Config
from bot.services import ledger


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.requests = []
        self.next_id = 10_000

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):  # pragma: no cover
        raise NotImplementedError

    async def make_request(self, bot, method, timeout=None):
        self.requests.append(method)
        if isinstance(method, (SendMessage, SendDocument)):
            self.next_id += 1
            return Message(message_id=self.next_id, date=datetime.now(),
                           chat=Chat(id=method.chat_id, type="private"),
                           text=getattr(method, "text", None))
        return True


class Harness:
    def __init__(self, db, allow_negative=False, webapp_url="", admin_ids=frozenset({1})):
        self.db = db
        self.session = FakeSession()
        self.bot = Bot("123456:TEST-TOKEN", session=self.session,
                       default=DefaultBotProperties(parse_mode="HTML"))
        cfg = Config(bot_token="x", db_path=":memory:", tz=ZoneInfo("Asia/Tashkent"),
                     allow_negative_balance=allow_negative, webapp_url=webapp_url, admin_ids=admin_ids)
        # Modul darajasidagi router'lar faqat bir dispatcher'ga ulanadi — test uchun uzamiz
        from bot.handlers import admin, admin_debts, common, period, reports
        for r in (common.router, common.fallback_router, admin.router, admin_debts.router,
                  reports.router, period.router):
            r._parent_router = None
        self.dp = build_dispatcher(db, cfg)
        self.update_id = 0
        self.msg_id = 0

    def _user(self, uid):
        return TgUser(id=uid, is_bot=False, first_name="Test")

    def run(self, coro):
        return asyncio.get_event_loop().run_until_complete(coro)

    def send(self, text, uid=1):
        self.update_id += 1
        self.msg_id += 1
        msg = Message(message_id=self.msg_id, date=datetime.now(), chat=Chat(id=uid, type="private"),
                      from_user=self._user(uid), text=text)
        start = len(self.session.requests)
        self.run(self.dp.feed_update(self.bot, Update(update_id=self.update_id, message=msg)))
        return self.session.requests[start:]

    def press(self, data, uid=1, message_id=None):
        self.update_id += 1
        msg = Message(message_id=message_id or self.session.next_id, date=datetime.now(),
                      chat=Chat(id=uid, type="private"), text="...")
        cq = CallbackQuery(id=str(self.update_id), from_user=self._user(uid), chat_instance="c",
                           data=data, message=msg)
        start = len(self.session.requests)
        self.run(self.dp.feed_update(self.bot, Update(update_id=self.update_id, callback_query=cq)))
        return self.session.requests[start:]


def texts(reqs):
    return "\n".join(r.text for r in reqs if isinstance(r, (SendMessage, EditMessageText)))


def reply_buttons(reqs):
    for r in reversed(reqs):
        if isinstance(r, SendMessage) and r.reply_markup is not None and hasattr(r.reply_markup, "keyboard"):
            return [b.text for row in r.reply_markup.keyboard for b in row]
    return []


def inline_data(reqs):
    for r in reversed(reqs):
        markup = getattr(r, "reply_markup", None)
        if markup is not None and hasattr(markup, "inline_keyboard"):
            return [b.callback_data for row in markup.inline_keyboard for b in row]
    return []


@pytest.fixture
def h(setup):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    harness = Harness(setup["db"])
    yield harness
    loop.close()


def login(h, uid=1):
    """Login-parol yo‘q: ADMIN_ID dagi foydalanuvchi /start bosadi va menyu chiqadi."""
    return h.send("/start", uid)


def test_admin_by_telegram_id(h):
    reqs = login(h)
    buttons = reply_buttons(reqs)
    assert buttons == [T.BTN_INCOME, T.BTN_EXPENSE, T.BTN_DEBTS, T.BTN_BALANCE, T.BTN_REPORT]
    assert "Xush kelibsiz" in texts(reqs) and "Loginni" not in texts(reqs)
    assert "Filial" not in " ".join(buttons)


def test_stranger_denied(h, setup):
    reqs = h.send("/start", uid=5)
    out = texts(reqs)
    assert "Bu bot shaxsiy" in out and "<code>5</code>" in out
    assert "Bu bot shaxsiy" in texts(h.send(T.BTN_BALANCE, uid=5))
    assert "Bu bot shaxsiy" in texts(h.send("rahbar", uid=5))
    reqs = h.press("acat:food", uid=5)
    assert any(isinstance(r, AnswerCallbackQuery) and "shaxsiy" in (r.text or "") for r in reqs)
    h.send(T.BTN_INCOME, uid=5); h.send("1000", uid=5); h.send("x", uid=5)
    assert ledger.balance(setup["db"], setup["admin_id"]) == 0


def test_setup_mode_shows_id(setup):
    loop = asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    h = Harness(setup["db"], admin_ids=frozenset())
    try:
        out = texts(h.send("/start", uid=777))
        assert "Bot hali sozlanmagan" in out and "ADMIN_ID=777" in out
    finally:
        loop.close()


def test_income_and_expense_flow(h, setup):
    login(h)
    assert "Qancha kirim qo‘shiladi?" in texts(h.send(T.BTN_INCOME))
    assert "❗" in texts(h.send("abc"))
    assert "Izoh yozing" in texts(h.send("10 000 000"))
    out = texts(h.send("Oylik tushum"))
    assert "Kirim saqlandi" in out and "10 000 000 so‘m" in out

    reqs = h.send(T.BTN_EXPENSE)
    assert "acat:mother" in inline_data(reqs)
    assert "Qancha summa chiqim bo‘ldi?" in texts(h.press("acat:mother"))
    assert "yetarli emas" in texts(h.send("20 000 000"))  # balans yetarli emas
    h.send("1 500 000")
    out = texts(h.send("Dori uchun"))
    assert "Chiqim saqlandi" in out and "8 500 000 so‘m" in out
    assert ledger.balance(setup["db"], setup["admin_id"]) == 8_500_000

    out = texts(h.send(T.BTN_BALANCE))
    assert "10 000 000" in out and "1 500 000" in out and "8 500 000" in out


def test_cancel_returns_to_menu(h, setup):
    login(h)
    h.send(T.BTN_INCOME)
    h.send("1000")
    reqs = h.send(T.BTN_CANCEL)
    assert "bekor" in texts(reqs)
    assert ledger.balance(setup["db"], setup["admin_id"]) == 0


def test_debts_flow(h, setup):
    login(h)
    h.send(T.BTN_DEBTS)
    h.send(T.BTN_DEBT_TAKE)
    assert "Kimdan oldingiz?" in texts(h.send("5 000 000"))
    h.send("Alisher Karimov")
    out = texts(h.send(T.BTN_SKIP))
    assert "Alisher Karimovdan 5 000 000 so‘m qarz" in out and "5 000 000 so‘m" in out

    reqs = h.send(T.BTN_DEBT_PAY)
    debt_cb = inline_data(reqs)[0]
    h.press(debt_cb)
    assert "katta bo‘lishi mumkin emas" in texts(h.send("6 000 000"))
    out = texts(h.send("2 000 000"))
    assert "Qisman to‘langan" in out and "3 000 000" in out

    h.send(T.BTN_DEBT_GIVE)
    assert "Kimga berdingiz?" in texts(h.send("1 000 000"))
    h.send("Botir")
    out = texts(h.send("oyga qadar"))
    assert "Botirga 1 000 000 so‘m qarz berilgan" in out

    reqs = h.send(T.BTN_DEBT_LIST)
    out = texts(reqs)
    assert "Umumiy qarzdorligim" in out and "3 000 000" in out
    detail = texts(h.press(inline_data(reqs)[0]))
    assert "To‘lovlar tarixi" in detail
    assert ledger.balance(setup["db"], setup["admin_id"]) == 5_000_000 - 2_000_000 - 1_000_000


def test_admin_report_view(h):
    login(h)
    h.send(T.BTN_INCOME); h.send("1000"); h.send("x")
    h.send(T.BTN_EXPENSE); h.press("acat:mother"); h.send("300"); h.send("y")
    h.send(T.BTN_REPORT)
    reqs = h.send(T.BTN_REPORT_VIEW)
    assert "per:mtd" in inline_data(reqs)
    out = texts(h.press("per:today"))
    assert "Jami kirim" in out and "Onamga" in out and "Yakuniy balans" in out and "700 so‘m" in out
    # maxsus oraliq
    h.send(T.BTN_REPORT_VIEW)
    h.press("per:range")
    assert "❗" in texts(h.send("99.99.2026"))
    h.send("01.01.2026")
    out = texts(h.send("31.12.2026"))
    assert "Operatsiyalar (2 ta)" in out


def test_placeholders(h):
    login(h)
    buttons = reply_buttons(h.send("/start"))
    assert "SO bot" not in buttons and "Filiallar xarajatlari" not in buttons and "Filial nazorat" not in buttons


def test_closed_debt_hidden_from_list_but_in_report(h):
    login(h)
    h.send(T.BTN_DEBT_TAKE); h.send("1 000 000"); h.send("Sardor"); h.send(T.BTN_SKIP)
    h.send(T.BTN_DEBT_TAKE); h.send("300 000"); h.send("Jasur"); h.send(T.BTN_SKIP)
    h.send(T.BTN_DEBT_PAY)
    h.press(inline_data(h.send(T.BTN_DEBT_PAY))[0])
    out = texts(h.send("1 000 000"))
    assert "ro‘yxatidan olib tashlandi" in out
    out = texts(h.send(T.BTN_DEBT_LIST))
    assert "Sardor" not in out and "Jasur" in out
    h.send(T.BTN_REPORT_VIEW)
    out = texts(h.press("per:today"))
    assert "Sardordan 1 000 000 so‘m qarz" in out and "To‘langan / Yopilgan" in out


def test_open_button_for_owner(setup):
    from aiogram.methods import SetChatMenuButton
    from aiogram.types import MenuButtonWebApp
    loop = asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    h = Harness(setup["db"], webapp_url="https://app.example.org")
    try:
        reqs = login(h, uid=1)
        btn = [r for r in reqs if isinstance(r, SetChatMenuButton)]
        assert isinstance(btn[0].menu_button, MenuButtonWebApp) and btn[0].menu_button.text == "Ochish"
        assert any(isinstance(r, SendMessage) and "Ilovani ochish" in str(r.reply_markup) for r in reqs)
    finally:
        loop.close()


def test_export_xlsx_and_pdf(h):
    login(h)
    h.send(T.BTN_INCOME); h.send("5000"); h.send("x")
    h.send(T.BTN_REPORT)
    h.send(T.BTN_EXPORT_OWN)
    h.press("fmt:xlsx")
    docs = [r for r in h.press("per:today") if isinstance(r, SendDocument)]
    assert docs and docs[0].document.filename.endswith(".xlsx") and "5 000" in docs[0].caption
    wb = load_workbook(io.BytesIO(docs[0].document.data))
    assert "Operatsiyalar" in wb.sheetnames
    h.send(T.BTN_EXPORT_OWN)
    h.press("fmt:pdf")
    docs = [r for r in h.press("per:today") if isinstance(r, SendDocument)]
    assert docs[0].document.data.startswith(b"%PDF")


def test_daily_report_at_22(h, setup):
    from bot.daily_report import parse_report_time, run_due_reports
    db, aid = setup["db"], setup["admin_id"]
    tz = ZoneInfo("Asia/Tashkent")
    ledger.add_income(db, aid, 1_000_000, "oylik", now="2026-11-28 09:00:00")
    ledger.add_expense(db, aid, "food", 150_000, "bozor", allow_negative=False, now="2026-11-28 12:00:00")
    ledger.add_expense(db, aid, "car", 50_000, "benzin", allow_negative=False, now="2026-11-28 18:30:00")
    ledger.add_expense(db, aid, "food", 7, "kecha", allow_negative=False, now="2026-11-27 12:00:00")
    at = parse_report_time("22:00")
    assert parse_report_time("off") is None

    assert h.run(run_due_reports(h.bot, db, datetime(2026, 11, 28, 21, 59, tzinfo=tz), at, frozenset({1}))) == 0
    start = len(h.session.requests)
    assert h.run(run_due_reports(h.bot, db, datetime(2026, 11, 28, 22, 0, tzinfo=tz), at, frozenset({1}))) == 1
    reqs = h.session.requests[start:]
    text = texts(reqs)
    assert "Bugun sarflandi: <b>200 000 so‘m" in text and "Oziq-ovqat — 150 000" in text
    assert "Mashina — 50 000" in text
    docs = [r for r in reqs if isinstance(r, SendDocument)]
    assert docs and docs[0].document.filename == "kunlik_hisobot_20261128.xlsx"
    wb = load_workbook(io.BytesIO(docs[0].document.data))
    rows = [[c.value for c in row] for row in wb["Bugungi chiqimlar"].iter_rows()]
    data = [r for r in rows if isinstance(r[0], int)]
    assert [r[2] for r in data] == ["Oziq-ovqat", "Mashina"] and rows[-1][4] == 200_000
    # Bir kunda ikki marta yuborilmaydi
    assert h.run(run_due_reports(h.bot, db, datetime(2026, 11, 28, 23, 0, tzinfo=tz), at, frozenset({1}))) == 0
    # Keyingi kuni, chiqim bo‘lmasa — faqat qisqa xabar, fayl yo‘q
    start = len(h.session.requests)
    assert h.run(run_due_reports(h.bot, db, datetime(2026, 11, 29, 22, 5, tzinfo=tz), at, frozenset({1}))) == 1
    reqs = h.session.requests[start:]
    assert "chiqim bo‘lmadi" in texts(reqs) and not [r for r in reqs if isinstance(r, SendDocument)]


def test_railway_config(monkeypatch):
    from bot import config as cfgmod
    monkeypatch.setattr(cfgmod, "load_dotenv", lambda *a, **k: None)
    for k in ("WEBAPP_URL", "WEBAPP_PORT", "DB_PATH"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("BOT_TOKEN", "1:x")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@host:5432/db")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "finbot.up.railway.app")
    monkeypatch.setenv("PORT", "9123")
    monkeypatch.setenv("ADMIN_ID", "123456789")
    c = cfgmod.load_config()
    assert c.admin_ids == {123456789}
    assert c.db_path.startswith("postgresql://") and c.webapp_port == 9123
    assert c.webapp_url == "https://finbot.up.railway.app" and c.webapp_enabled
    assert c.daily_report_time == "22:00"


def test_expense_categories_charity_no_rent(h, setup):
    login(h)
    h.send(T.BTN_INCOME); h.send("100 000"); h.send("x")
    reqs = h.send(T.BTN_EXPENSE)
    data = inline_data(reqs)
    assert "acat:charity" in data and "acat:rent" not in data
    assert "Ehsonga" in str(reqs[-1].reply_markup) and "Arenda" not in str(reqs[-1].reply_markup)
    h.press("acat:charity"); h.send("20 000")
    assert "Kategoriya: Ehsonga" in texts(h.send("Masjidga"))
    h.send(T.BTN_EXPENSE)
    assert "Noma’lum kategoriya" in str(h.press("acat:rent"))  # eski «Arenda» tugmasi ishlamaydi
    assert ledger.balance(setup["db"], setup["admin_id"]) == 80_000
