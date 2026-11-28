"""Qarzlar: olish, berish, to‘lash (qisman ham), ro‘yxat."""
from __future__ import annotations

from dataclasses import dataclass

from bot.db import Database
from bot.services.ledger import OpResult, balance, find_by_client_key, insert_operation


class DebtError(Exception):
    """Foydalanuvchiga ko‘rsatiladigan qarz xatosi."""


@dataclass(frozen=True)
class PayResult(OpResult):
    remaining: int = 0
    status: str = "open"


def _status(amount: int, paid: int) -> str:
    if paid >= amount:
        return "closed"
    return "partial" if paid > 0 else "open"


def _create_debt(db: Database, owner_id: int, kind: str, amount: int, counterparty: str,
                 comment: str | None, *, allow_negative: bool, client_key: str | None,
                 tg_id: int | None, now: str | None) -> OpResult:
    now = now or db.now()
    with db.transaction() as conn:
        existing = find_by_client_key(conn, client_key)
        if existing:
            return OpResult(existing["id"], balance(conn, owner_id), duplicate=True,
                            debt_id=existing["debt_id"])
        cur = conn.execute(
            "INSERT INTO debts(owner_id, kind, counterparty, amount, comment, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (owner_id, kind, counterparty, amount, comment, now),
        )
        debt_id = cur.lastrowid
        db.audit(conn, "debt", debt_id, "create", owner_id, f"{kind} {amount} {counterparty}", now)
        op_id = insert_operation(
            db, conn, owner_id=owner_id, op_type="debt_taken" if kind == "taken" else "debt_given",
            amount=amount, comment=comment, created_at=now, debt_id=debt_id,
            client_key=client_key, tg_id=tg_id, allow_negative=allow_negative,
        )
        return OpResult(op_id, balance(conn, owner_id), debt_id=debt_id)


def take_debt(db: Database, owner_id: int, amount: int, counterparty: str, comment: str | None, *,
              client_key: str | None = None, tg_id: int | None = None,
              now: str | None = None) -> OpResult:
    """Rahbar qarz oldi: balans ortadi."""
    return _create_debt(db, owner_id, "taken", amount, counterparty, comment, allow_negative=True,
                        client_key=client_key, tg_id=tg_id, now=now)


def give_debt(db: Database, owner_id: int, amount: int, counterparty: str, comment: str | None, *,
              allow_negative: bool, client_key: str | None = None, tg_id: int | None = None,
              now: str | None = None) -> OpResult:
    """Rahbar qarz berdi: balans kamayadi."""
    return _create_debt(db, owner_id, "given", amount, counterparty, comment,
                        allow_negative=allow_negative, client_key=client_key, tg_id=tg_id, now=now)


def pay_debt(db: Database, owner_id: int, debt_id: int, amount: int, *, allow_negative: bool,
             client_key: str | None = None, tg_id: int | None = None,
             now: str | None = None) -> PayResult:
    now = now or db.now()
    with db.transaction() as conn:
        debt = conn.execute("SELECT * FROM debts WHERE id = ? AND owner_id = ?",
                            (debt_id, owner_id)).fetchone()
        if not debt:
            raise DebtError("Qarz topilmadi.")
        existing = find_by_client_key(conn, client_key)
        if existing:
            return PayResult(existing["id"], balance(conn, owner_id), duplicate=True,
                             debt_id=debt_id, remaining=debt["amount"] - debt["paid_amount"],
                             status=debt["status"])
        remaining = debt["amount"] - debt["paid_amount"]
        if remaining <= 0:
            raise DebtError("Bu qarz allaqachon to‘liq yopilgan.")
        if amount > remaining:
            raise DebtError(
                f"To‘lov summasi qarz qoldig‘idan katta bo‘lishi mumkin emas. "
                f"Qoldiq: {remaining:,} so‘m.".replace(",", " ")
            )
        op_type = "debt_repay" if debt["kind"] == "taken" else "debt_return"
        op_id = insert_operation(db, conn, owner_id=owner_id, op_type=op_type, amount=amount,
                                 comment=None, created_at=now, debt_id=debt_id,
                                 client_key=client_key, tg_id=tg_id, allow_negative=allow_negative)
        new_paid = debt["paid_amount"] + amount
        status = _status(debt["amount"], new_paid)
        conn.execute("UPDATE debts SET paid_amount = ?, status = ? WHERE id = ?",
                     (new_paid, status, debt_id))
        db.audit(conn, "debt", debt_id, "payment", owner_id, f"{amount} -> paid {new_paid}", now)
        return PayResult(op_id, balance(conn, owner_id), debt_id=debt_id,
                         remaining=debt["amount"] - new_paid, status=status)


def _debt_dict(row) -> dict:
    d = dict(row)
    d["remaining"] = d["amount"] - d["paid_amount"]
    return d


def list_debts(db: Database, owner_id: int, *, only_open: bool = False) -> list[dict]:
    sql = "SELECT * FROM debts WHERE owner_id = ?"
    if only_open:
        sql += " AND status != 'closed'"
    sql += " ORDER BY kind DESC, created_at, id"
    return [_debt_dict(r) for r in db.conn.execute(sql, (owner_id,))]


def get_debt(db: Database, owner_id: int, debt_id: int) -> dict | None:
    row = db.conn.execute("SELECT * FROM debts WHERE id = ? AND owner_id = ?",
                          (debt_id, owner_id)).fetchone()
    if not row:
        return None
    d = _debt_dict(row)
    d["payments"] = [
        dict(r) for r in db.conn.execute(
            "SELECT id, op_type, amount, created_at FROM operations WHERE debt_id = ?"
            " AND op_type IN ('debt_repay', 'debt_return') ORDER BY created_at, id",
            (debt_id,),
        )
    ]
    return d


def summary(db: Database, owner_id: int, *, only_open: bool = False) -> dict:
    """Umumiy qarzdorlik (rahbar qaytarishi kerak) va rahbarga qaytarilishi kerak bo‘lgan summalar."""
    res = {"taken_total": 0, "taken_paid": 0, "taken_remaining": 0,
           "given_total": 0, "given_paid": 0, "given_remaining": 0}
    for r in db.conn.execute(
        "SELECT kind, SUM(amount) a, SUM(paid_amount) p FROM debts WHERE owner_id = ?"
        + (" AND status != 'closed'" if only_open else "") + " GROUP BY kind",
        (owner_id,),
    ):
        res[f"{r['kind']}_total"] = int(r["a"])
        res[f"{r['kind']}_paid"] = int(r["p"])
        res[f"{r['kind']}_remaining"] = int(r["a"]) - int(r["p"])
    return res


def verify_integrity(db: Database, owner_id: int) -> list[str]:
    """Qarz qoldiqlari operatsiyalar tarixiga mosligini tekshiradi. Bo‘sh ro‘yxat = hammasi mos."""
    problems = []
    for d in db.conn.execute("SELECT * FROM debts WHERE owner_id = ?", (owner_id,)):
        paid = db.conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM operations WHERE debt_id = ?"
            " AND op_type IN ('debt_repay', 'debt_return')", (d["id"],),
        ).fetchone()[0]
        if paid != d["paid_amount"]:
            problems.append(f"debt {d['id']}: paid_amount={d['paid_amount']} ledger={paid}")
        if d["status"] != _status(d["amount"], d["paid_amount"]):
            problems.append(f"debt {d['id']}: status mismatch")
    return problems
