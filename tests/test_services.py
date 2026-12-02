import io
from zoneinfo import ZoneInfo
from datetime import date

import pytest
from openpyxl import load_workbook

from bot.db import integrity_errors
from bot.exports import model
from bot.exports.pdf import to_pdf
from bot.exports.xlsx import to_xlsx
from bot.formatting import InputError, fmt_money, parse_amount, parse_date, split_message
from bot.security import hash_password, verify_password
from bot.services import auth, debts, ledger, periods, reports


# ---------------- Formatting ----------------

@pytest.mark.parametrize("text,expected", [
    ("10 000 000", 10_000_000), ("10000000", 10_000_000), ("10.000.000", 10_000_000),
    ("10,000,000", 10_000_000), ("5 000 000 so‘m", 5_000_000), ("350000", 350_000),
])
def test_parse_amount_ok(text, expected):
    assert parse_amount(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "0", "-5", "10.5", "1 000,5", "12a"])
def test_parse_amount_errors(text):
    with pytest.raises(InputError):
        parse_amount(text)


def test_fmt_money():
    assert fmt_money(10_000_000) == "10 000 000 so‘m"
    assert fmt_money(-500, sign=True) == "−500 so‘m"
    assert fmt_money(500, sign=True) == "+500 so‘m"


def test_parse_date():
    assert parse_date("05.11.2026") == date(2026, 11, 5)
    with pytest.raises(InputError):
        parse_date("31.02.2026")


def test_split_message():
    text = "\n".join(f"line {i} " + "x" * 100 for i in range(200))
    parts = split_message(text)
    assert all(len(p) <= 3800 for p in parts)
    assert "\n".join(parts) == text


# ---------------- Auth ----------------

def test_password_hashing():
    stored = hash_password("secret123")
    assert "secret123" not in stored and stored.startswith("pbkdf2_sha256$")
    assert verify_password("secret123", stored) and not verify_password("wrong", stored)
    assert hash_password("a1b2c3") != hash_password("a1b2c3")  # salt


def test_parse_admin_ids():
    assert auth.parse_admin_ids("") == frozenset()
    assert auth.parse_admin_ids("123") == {123}
    assert auth.parse_admin_ids(" 123, 456 ;789") == {123, 456, 789}
    with pytest.raises(auth.AuthError):
        auth.parse_admin_ids("abc")


def test_access_by_telegram_id(setup):
    db, ids = setup["db"], frozenset({111})
    assert auth.user_for_telegram(db, ids, 111).id == setup["admin_id"]
    assert auth.user_for_telegram(db, ids, 222) is None
    assert auth.user_for_telegram(db, frozenset(), 111) is None
    assert auth.user_for_telegram(db, ids, None) is None
    assert auth.ensure_owner(db).id == setup["admin_id"]  # ikkinchi marta yangi yozuv yaratmaydi
    assert len(auth.list_users(db)) == 1


# ---------------- Ledger ----------------

def test_income_expense_balance(setup):
    db, aid = setup["db"], setup["admin_id"]
    r = ledger.add_income(db, aid, 10_000_000, "maosh")
    assert r.balance == 10_000_000
    r = ledger.add_expense(db, aid, "mother", 1_500_000, "dori", allow_negative=False)
    assert r.balance == 8_500_000
    assert ledger.balance(db, aid) == 8_500_000
    totals = ledger.totals_by_type(db, aid)
    assert totals["income"] == 10_000_000 and totals["expense"] == 1_500_000


def test_insufficient_funds_policy(setup):
    db, aid = setup["db"], setup["admin_id"]
    ledger.add_income(db, aid, 100, "x")
    with pytest.raises(ledger.InsufficientFunds):
        ledger.add_expense(db, aid, "gas", 200, "y", allow_negative=False)
    assert ledger.balance(db, aid) == 100  # hech narsa yozilmadi
    r = ledger.add_expense(db, aid, "gas", 200, "y", allow_negative=True)
    assert r.balance == -100


def test_idempotent_client_key(setup):
    db, aid = setup["db"], setup["admin_id"]
    r1 = ledger.add_income(db, aid, 500, "x", client_key="k1")
    r2 = ledger.add_income(db, aid, 500, "x", client_key="k1")
    assert r2.duplicate and r1.op_id == r2.op_id
    assert ledger.balance(db, aid) == 500


def test_operations_immutable(setup):
    db, aid = setup["db"], setup["admin_id"]
    r = ledger.add_income(db, aid, 500, "x")
    with pytest.raises(integrity_errors()):
        db.conn.execute("UPDATE operations SET amount = 1 WHERE id = ?", (r.op_id,))
    with pytest.raises(integrity_errors()):
        db.conn.execute("DELETE FROM operations WHERE id = ?", (r.op_id,))


def test_data_survives_restart(tmp_path):
    from zoneinfo import ZoneInfo
    from bot.db import Database
    path = str(tmp_path / "p.db")
    d1 = Database(path, ZoneInfo("Asia/Tashkent"))
    uid = auth.create_user(d1, "a")
    ledger.add_income(d1, uid, 777, "x")
    d1.close()
    d2 = Database(path, ZoneInfo("Asia/Tashkent"))
    assert ledger.balance(d2, uid) == 777
    d2.close()


# ---------------- Debts ----------------

def test_debt_taken_full_cycle(setup):
    db, aid = setup["db"], setup["admin_id"]
    r = debts.take_debt(db, aid, 5_000_000, "Alisher", "uy uchun")
    assert r.balance == 5_000_000
    p = debts.pay_debt(db, aid, r.debt_id, 2_000_000, allow_negative=False)
    assert p.balance == 3_000_000 and p.remaining == 3_000_000 and p.status == "partial"
    with pytest.raises(debts.DebtError):
        debts.pay_debt(db, aid, r.debt_id, 3_000_001, allow_negative=False)
    p = debts.pay_debt(db, aid, r.debt_id, 3_000_000, allow_negative=False)
    assert p.status == "closed" and p.remaining == 0 and p.balance == 0
    with pytest.raises(debts.DebtError):
        debts.pay_debt(db, aid, r.debt_id, 1, allow_negative=False)
    d = debts.get_debt(db, aid, r.debt_id)
    assert len(d["payments"]) == 2
    assert debts.verify_integrity(db, aid) == []


def test_debt_given_and_return(setup):
    db, aid = setup["db"], setup["admin_id"]
    with pytest.raises(ledger.InsufficientFunds):
        debts.give_debt(db, aid, 1_000, "Botir", None, allow_negative=False)
    assert debts.list_debts(db, aid) == []  # atomar: qarz ham yozilmadi
    ledger.add_income(db, aid, 10_000, "x")
    r = debts.give_debt(db, aid, 4_000, "Botir", None, allow_negative=False)
    assert r.balance == 6_000
    p = debts.pay_debt(db, aid, r.debt_id, 1_000, allow_negative=False)
    assert p.balance == 7_000 and p.status == "partial"
    s = debts.summary(db, aid)
    assert s["given_remaining"] == 3_000 and s["taken_remaining"] == 0


def test_debt_repay_insufficient_balance(setup):
    db, aid = setup["db"], setup["admin_id"]
    r = debts.take_debt(db, aid, 1_000, "A", None)
    ledger.add_expense(db, aid, "food", 900, "x", allow_negative=False)
    with pytest.raises(ledger.InsufficientFunds):
        debts.pay_debt(db, aid, r.debt_id, 500, allow_negative=False)
    assert debts.get_debt(db, aid, r.debt_id)["paid_amount"] == 0


def test_debt_belongs_to_owner(setup):
    db, aid = setup["db"], setup["admin_id"]
    other = auth.create_user(db, "rahbar2")
    r = debts.take_debt(db, aid, 1_000, "A", None)
    with pytest.raises(debts.DebtError):
        debts.pay_debt(db, other, r.debt_id, 100, allow_negative=True)


# ---------------- Reports ----------------

def test_admin_report(setup):
    db, aid = setup["db"], setup["admin_id"]
    ledger.add_income(db, aid, 1_000_000, "a", now="2026-10-31 10:00:00")
    ledger.add_income(db, aid, 10_000_000, "b", now="2026-11-01 09:00:00")
    ledger.add_expense(db, aid, "mother", 300_000, "c", allow_negative=False, now="2026-11-05 12:00:00")
    ledger.add_expense(db, aid, "mother", 200_000, "d", allow_negative=False, now="2026-11-12 12:00:00")
    ledger.add_expense(db, aid, "mother", 100_000, "d2", allow_negative=False, now="2026-11-12 18:00:00")
    ledger.add_expense(db, aid, "gas", 50_000, "e", allow_negative=False, now="2026-11-20 12:00:00")
    debts.take_debt(db, aid, 500_000, "Aka", None, now="2026-11-21 12:00:00")
    ledger.add_expense(db, aid, "gas", 1, "after", allow_negative=False, now="2026-12-01 00:00:00")
    r = reports.admin_report(db, aid, periods.full_month(2026, 11))
    assert r.opening_balance == 1_000_000
    assert r.total_income == 10_000_000 and r.total_expense == 650_000
    assert r.net_change == 10_000_000 - 650_000 + 500_000
    assert r.closing_balance == r.opening_balance + r.net_change
    mother = r.by_category["mother"]
    assert mother["total"] == 600_000
    assert mother["days"] == {"2026-11-05": 300_000, "2026-11-12": 300_000}


def test_periods():
    t = date(2026, 11, 25)
    assert periods.month_to_date(t).start == date(2026, 11, 1)
    assert periods.first_half(t).end == date(2026, 11, 15)
    assert periods.previous_month(t).end == date(2026, 10, 31)
    assert periods.full_month(2026, 2).end == date(2026, 2, 28)
    assert periods.day(t).end_ts == "2026-11-26 00:00:00"
    with pytest.raises(InputError):
        periods.custom(date(2026, 11, 5), date(2026, 11, 1))


# ---------------- Exports ----------------

def _sheet_rows(ws):
    return [[c.value for c in row] for row in ws.iter_rows()]


def test_own_export_xlsx(setup):
    db, aid = setup["db"], setup["admin_id"]
    ledger.add_income(db, aid, 1_000, "a", now="2026-11-01 09:00:00")
    ledger.add_expense(db, aid, "food", 300, "b", allow_negative=False, now="2026-11-02 09:00:00")
    debts.take_debt(db, aid, 500, "Aka", "izoh", now="2026-11-03 09:00:00")
    a = reports.admin_report(db, aid, periods.full_month(2026, 11), with_debts=True)
    own = model.own_document(a)
    wb = load_workbook(io.BytesIO(to_xlsx(own)))
    summary = {row[0]: row[1] for row in _sheet_rows(wb["Jamlanma"]) if row[0]}
    assert summary["Jami kirim"] == 1_000 and summary["Jami chiqim"] == 300
    assert summary["Yakuniy balans"] == ledger.balance(db, aid) == 1_200
    ws = wb["Operatsiyalar"]
    rows = _sheet_rows(ws)
    header_idx = next(i for i, row in enumerate(rows) if row[0] == "№")
    data = [row for row in rows[header_idx + 1:] if isinstance(row[0], int)]
    assert len(data) == 3 and data[0][1].year == 2026
    assert not any("Filial" in name for name in wb.sheetnames)


def test_pdf_export_readable(setup):
    pypdf = pytest.importorskip("pypdf")
    db, aid = setup["db"], setup["admin_id"]
    ledger.add_income(db, aid, 10_000_000, "start", now="2026-11-01 08:00:00")
    for i in range(80):  # bir necha sahifaga bo‘linishi uchun
        ledger.add_expense(db, aid, "food", 1_000 + i, "x", allow_negative=False,
                           now=f"2026-11-{(i % 28) + 1:02d} 10:00:00")
    r = reports.admin_report(db, aid, periods.full_month(2026, 11), with_debts=True)
    pdf = to_pdf(model.own_document(r))
    assert pdf.startswith(b"%PDF")
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) >= 2
    text = "".join(page.extract_text() for page in reader.pages)
    assert "Hisobot" in text and "Oziq-ovqat" in text
    assert f"{r.total_expense:,}".replace(",", " ") in text


def test_old_database_with_branches_still_works(tmp_path):
    """Filiallar bo‘lgan eski baza: Rahbar ishlaydi, filial rahbari sessiyasi yopiladi."""
    import sqlite3 as sq
    from zoneinfo import ZoneInfo
    from bot.db import Database
    path = str(tmp_path / "old.db")
    c = sq.connect(path)
    c.executescript("""
    CREATE TABLE branches (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
    CREATE TABLE users (id INTEGER PRIMARY KEY, login TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK (role IN ('admin', 'branch_manager')),
        branch_id INTEGER REFERENCES branches(id), full_name TEXT, is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL, CHECK (role = 'admin' OR branch_id IS NOT NULL));
    CREATE TABLE sessions (telegram_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
        logged_in_at TEXT NOT NULL);
    INSERT INTO branches VALUES (1, 'Olmazor', 'x');
    INSERT INTO users(id, login, password_hash, role, branch_id, created_at)
        VALUES (2, 'olmazor', 'x', 'branch_manager', 1, 'x');
    INSERT INTO sessions VALUES (99, 2, 'x');
    """)
    c.close()
    db = Database(path, ZoneInfo("Asia/Tashkent"))
    assert db.conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
    uid = auth.create_user(db, "rahbar")
    ledger.add_income(db, uid, 500, "x")
    assert ledger.balance(db, uid) == 500
    assert [u["login"] for u in auth.list_users(db)] == ["rahbar"]
    db.close()


def test_copy_sqlite_to_postgres(tmp_path):
    import os
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL berilmagan")
    from zoneinfo import ZoneInfo
    from bot.db import Database
    from bot.migrate import MigrationError, copy_database
    from tests.conftest import _reset_postgres
    tz = ZoneInfo("Asia/Tashkent")
    src = Database(str(tmp_path / "local.db"), tz)
    uid = auth.create_user(src, "rahbar")
    ledger.add_income(src, uid, 1_000_000, "a")
    ledger.add_expense(src, uid, "food", 100_000, "b", allow_negative=False)
    r = debts.take_debt(src, uid, 300_000, "Aka", None)
    debts.pay_debt(src, uid, r.debt_id, 100_000, allow_negative=False)
    _reset_postgres(url)
    dst = Database(url, tz)
    counts = copy_database(src, dst)
    assert counts["operations"] == 4 and counts["debts"] == 1 and counts["users"] == 1
    assert ledger.balance(dst, uid) == ledger.balance(src, uid) == 1_100_000
    assert auth.user_for_telegram(dst, frozenset({777}), 777).id == uid
    assert debts.verify_integrity(dst, uid) == []
    ledger.add_income(dst, uid, 5, "yangi")          # ID ketma-ketligi to‘g‘ri davom etadi
    with pytest.raises(MigrationError):
        copy_database(src, dst)                       # bo‘sh bo‘lmagan bazaga ko‘chirilmaydi
    src.close(); dst.close()


def test_old_rent_operations_still_labelled(setup):
    from bot.texts import admin_category_label
    db, aid = setup["db"], setup["admin_id"]
    with pytest.raises(ValueError):
        ledger.add_expense(db, aid, "rent", 1, "x", allow_negative=True)  # yangi Arenda chiqimi yo‘q
    assert admin_category_label("rent") == "Arenda" and admin_category_label("charity") == "Ehsonga"
