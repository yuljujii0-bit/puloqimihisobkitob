"""Hisobot ma’lumotlarini hisoblash (bot matni va Excel/PDF eksport uchun yagona manba)."""
from __future__ import annotations

from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field

from bot.db import Database
from bot.services import debts as debts_service
from bot.services.ledger import balance, list_operations
from bot.services.periods import Period


@dataclass
class AdminReport:
    period: Period
    opening_balance: int
    closing_balance: int
    totals: dict[str, int]                      # op_type -> summa
    by_category: "OrderedDict[str, dict]"       # category -> {"total": int, "days": {date: int}}
    operations: list[dict]
    debts: list[dict] = field(default_factory=list)
    debt_summary: dict = field(default_factory=dict)
    period_debts: list[dict] = field(default_factory=list)  # shu davrda harakat bo‘lgan qarzlar

    @property
    def total_income(self) -> int:
        return self.totals.get("income", 0)

    @property
    def total_expense(self) -> int:
        return self.totals.get("expense", 0)

    @property
    def net_change(self) -> int:
        return sum(op["delta"] for op in self.operations)


def admin_report(db: Database, owner_id: int, period: Period, *, with_debts: bool = False) -> AdminReport:
    ops = list_operations(db, owner_id, period.start_ts, period.end_ts)
    totals: dict[str, int] = defaultdict(int)
    by_cat: dict[str, dict] = {}
    for op in ops:
        totals[op["op_type"]] += op["amount"]
        if op["op_type"] == "expense":
            cat = by_cat.setdefault(op["category"], {"total": 0, "days": OrderedDict()})
            cat["total"] += op["amount"]
            day_key = op["created_at"][:10]
            cat["days"][day_key] = cat["days"].get(day_key, 0) + op["amount"]
    ordered = OrderedDict(sorted(by_cat.items(), key=lambda kv: -kv[1]["total"]))
    report = AdminReport(
        period=period,
        opening_balance=balance(db, owner_id, until=period.start_ts),
        closing_balance=balance(db, owner_id, until=period.end_ts),
        totals=dict(totals),
        by_category=ordered,
        operations=ops,
    )
    debt_ids = sorted({op["debt_id"] for op in ops if op["debt_id"]})
    report.period_debts = [debts_service.get_debt(db, owner_id, i) for i in debt_ids]
    if with_debts:
        report.debts = debts_service.list_debts(db, owner_id)
        report.debt_summary = debts_service.summary(db, owner_id)
    return report

