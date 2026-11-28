"""Rahbar ledger'i: kirim, chiqim, balans.

Balans = rahbar operatsiyalaridagi `delta` lar yig‘indisi (operations tarixidan hisoblanadi).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from bot.db import Database
from bot.texts import ADMIN_EXPENSE_CATEGORIES

# Har bir operatsiya turi balans uchun qaysi ishoraga ega
SIGN = {
    "income": +1,
    "expense": -1,
    "debt_taken": +1,
    "debt_given": -1,
    "debt_repay": -1,   # rahbar olgan qarzini qaytardi
    "debt_return": +1,  # rahbar bergan qarz qaytdi
}


class InsufficientFunds(Exception):
    def __init__(self, balance: int, required: int):
        super().__init__(f"balance={balance}, required={required}")
        self.balance = balance
        self.required = required


@dataclass(frozen=True)
class OpResult:
    op_id: int
    balance: int
    duplicate: bool = False
    debt_id: int | None = None


def balance(db: Database | sqlite3.Connection, owner_id: int, until: str | None = None) -> int:
    """Joriy balans (yoki `until` (exclusive) vaqtgacha bo‘lgan balans)."""
    conn = db.conn if isinstance(db, Database) else db
    if until is None:
        row = conn.execute("SELECT COALESCE(SUM(delta), 0) FROM operations WHERE owner_id = ?",
                           (owner_id,)).fetchone()
    else:
        row = conn.execute(
            "SELECT COALESCE(SUM(delta), 0) FROM operations WHERE owner_id = ? AND created_at < ?",
            (owner_id, until),
        ).fetchone()
    return int(row[0])


def totals_by_type(db: Database, owner_id: int) -> dict[str, int]:
    result = {k: 0 for k in SIGN}
    for row in db.conn.execute(
        "SELECT op_type, SUM(amount) AS s FROM operations WHERE owner_id = ? GROUP BY op_type",
        (owner_id,),
    ):
        result[row["op_type"]] = int(row["s"])
    return result


def find_by_client_key(conn: sqlite3.Connection, client_key: str | None):
    if not client_key:
        return None
    return conn.execute("SELECT * FROM operations WHERE client_key = ?", (client_key,)).fetchone()


def insert_operation(db: Database, conn: sqlite3.Connection, *, owner_id: int, op_type: str,
                     amount: int, comment: str | None, created_at: str, category: str | None = None,
                     debt_id: int | None = None, client_key: str | None = None,
                     tg_id: int | None = None, allow_negative: bool = True) -> int:
    """Tranzaktsiya ichida chaqiriladi. Balansni tekshiradi va operatsiyani yozadi."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    delta = SIGN[op_type] * amount
    if delta < 0 and not allow_negative:
        current = balance(conn, owner_id)
        if current + delta < 0:
            raise InsufficientFunds(current, amount)
    cur = conn.execute(
        "INSERT INTO operations(owner_id, op_type, category, amount, delta, comment, debt_id,"
        " created_at, created_by_tg, client_key) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (owner_id, op_type, category, amount, delta, comment, debt_id, created_at, tg_id, client_key),
    )
    db.audit(conn, "operation", cur.lastrowid, "create", owner_id,
             f"{op_type} {amount} cat={category} debt={debt_id}", created_at)
    return cur.lastrowid


def add_income(db: Database, owner_id: int, amount: int, comment: str, *,
               client_key: str | None = None, tg_id: int | None = None,
               now: str | None = None) -> OpResult:
    now = now or db.now()
    with db.transaction() as conn:
        existing = find_by_client_key(conn, client_key)
        if existing:
            return OpResult(existing["id"], balance(conn, owner_id), duplicate=True)
        op_id = insert_operation(db, conn, owner_id=owner_id, op_type="income", amount=amount,
                                 comment=comment, created_at=now, client_key=client_key, tg_id=tg_id)
        return OpResult(op_id, balance(conn, owner_id))


def add_expense(db: Database, owner_id: int, category: str, amount: int, comment: str, *,
                allow_negative: bool, client_key: str | None = None, tg_id: int | None = None,
                now: str | None = None) -> OpResult:
    if category not in ADMIN_EXPENSE_CATEGORIES:
        raise ValueError(f"unknown category {category}")
    now = now or db.now()
    with db.transaction() as conn:
        existing = find_by_client_key(conn, client_key)
        if existing:
            return OpResult(existing["id"], balance(conn, owner_id), duplicate=True)
        op_id = insert_operation(db, conn, owner_id=owner_id, op_type="expense", amount=amount,
                                 comment=comment, created_at=now, category=category,
                                 client_key=client_key, tg_id=tg_id, allow_negative=allow_negative)
        return OpResult(op_id, balance(conn, owner_id))


def list_operations(db: Database, owner_id: int, start: str | None = None,
                    end: str | None = None) -> list[dict]:
    sql = "SELECT o.*, d.counterparty FROM operations o LEFT JOIN debts d ON d.id = o.debt_id" \
          " WHERE o.owner_id = ?"
    params: list = [owner_id]
    if start:
        sql += " AND o.created_at >= ?"
        params.append(start)
    if end:
        sql += " AND o.created_at < ?"
        params.append(end)
    sql += " ORDER BY o.created_at, o.id"
    return [dict(r) for r in db.conn.execute(sql, params)]
