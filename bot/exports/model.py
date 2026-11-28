"""Eksport uchun yagona hujjat modeli.

Excel va PDF bir xil `ExportDocument` dan quriladi — shuning uchun ikkala fayldagi
summalar va yozuvlar bir xil va bot ichidagi hisobotga (reports.py) mos.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from bot.formatting import ts_to_datetime
from bot.services.reports import AdminReport
from bot.texts import DEBT_STATUS, OP_TYPES, admin_category_label

CURRENCY = "so‘m"


@dataclass
class Table:
    name: str                       # Excel varaq nomi / PDF bo‘lim sarlavhasi
    headers: list[str]
    rows: list[list]                # qiymatlar: str | int (summa) | datetime
    money_cols: set[int] = field(default_factory=set)
    date_cols: set[int] = field(default_factory=set)
    widths: list[int] | None = None  # nisbiy kengliklar
    total_row: list | None = None    # yakuniy qator (jami)
    summary: bool = False            # PDF da "Yakuniy jamlanma" qismiga chiqadi


@dataclass
class ExportDocument:
    title: str
    meta: list[tuple[str, str]]
    tables: list[Table]
    filename: str


def _dt(ts: str) -> datetime:
    return ts_to_datetime(ts)


def _ops_table(r: AdminReport) -> Table:
    rows = []
    for i, op in enumerate(r.operations, 1):
        rows.append([
            i, _dt(op["created_at"]), OP_TYPES.get(op["op_type"], op["op_type"]),
            admin_category_label(op["category"]), op.get("counterparty") or "",
            op["comment"] or "", op["amount"], op["delta"],
        ])
    return Table(
        name="Operatsiyalar",
        headers=["№", "Sana-vaqt", "Operatsiya turi", "Kategoriya", "Qarz tomoni", "Izoh",
                 f"Summa ({CURRENCY})", f"Balansga ta’siri ({CURRENCY})"],
        rows=rows, money_cols={6, 7}, date_cols={1},
        widths=[5, 15, 14, 16, 16, 30, 14, 16],
        total_row=["", "", "", "", "", "Sof o‘zgarish", "", r.net_change],
    )


def _admin_summary_table(r: AdminReport) -> Table:
    rows = [
        ["Davr boshidagi balans", r.opening_balance],
        ["Jami kirim", r.total_income],
        ["Jami chiqim", r.total_expense],
    ]
    for key in ("debt_taken", "debt_given", "debt_repay", "debt_return"):
        rows.append([OP_TYPES[key], r.totals.get(key, 0)])
    rows += [["Sof o‘zgarish", r.net_change], ["Yakuniy balans", r.closing_balance]]
    return Table(name="Jamlanma", headers=["Ko‘rsatkich", f"Summa ({CURRENCY})"], rows=rows,
                 money_cols={1}, widths=[30, 18], summary=True)


def _admin_category_table(r: AdminReport) -> Table:
    rows = []
    for cat, data in r.by_category.items():
        rows.append([admin_category_label(cat), "", data["total"]])
        for day_key, amount in data["days"].items():
            rows.append(["", datetime.fromisoformat(day_key), amount])
    return Table(name="Chiqim kategoriyalari", headers=["Kategoriya", "Kun", f"Summa ({CURRENCY})"],
                 rows=rows, money_cols={2}, date_cols={1}, widths=[24, 14, 18],
                 total_row=["Jami chiqim", "", r.total_expense], summary=True)


def _debts_table(r: AdminReport) -> Table:
    rows = []
    for i, d in enumerate(r.debts, 1):
        rows.append([
            i, _dt(d["created_at"]), "Olingan (kimdan)" if d["kind"] == "taken" else "Berilgan (kimga)",
            d["counterparty"], d["amount"], d["paid_amount"], d["remaining"],
            DEBT_STATUS[d["status"]], d["comment"] or "",
        ])
    return Table(
        name="Qarzlar",
        headers=["№", "Sana", "Turi", "Tomon", f"Summa ({CURRENCY})", f"To‘langan ({CURRENCY})",
                 f"Qoldiq ({CURRENCY})", "Holati", "Izoh"],
        rows=rows, money_cols={4, 5, 6}, date_cols={1}, widths=[5, 15, 15, 18, 14, 14, 14, 16, 24],
    )


def _debts_summary_table(r: AdminReport) -> Table:
    s = r.debt_summary
    return Table(
        name="Qarzlar jamlanmasi", headers=["Ko‘rsatkich", f"Summa ({CURRENCY})"],
        rows=[["Olingan qarzlar jami", s.get("taken_total", 0)],
              ["Olingan qarzlardan to‘langan", s.get("taken_paid", 0)],
              ["Umumiy qarzdorligim (qaytarishim kerak)", s.get("taken_remaining", 0)],
              ["Berilgan qarzlar jami", s.get("given_total", 0)],
              ["Berilgan qarzlardan qaytgan", s.get("given_paid", 0)],
              ["Menga qaytarilishi kerak", s.get("given_remaining", 0)]],
        money_cols={1}, widths=[34, 18], summary=True,
    )


def _period_meta(period) -> list[tuple[str, str]]:
    return [("Davr", f"{period.label} ({period.title})"), ("Valyuta", CURRENCY)]


def own_document(r: AdminReport) -> ExportDocument:
    return ExportDocument(
        title="Hisobot (kirim-chiqim, balans, qarzlar)",
        meta=_period_meta(r.period),
        tables=[_ops_table(r), _debts_table(r), _admin_summary_table(r), _admin_category_table(r),
                _debts_summary_table(r)],
        filename=f"hisobot_{r.period.start:%Y%m%d}_{r.period.end:%Y%m%d}",
    )



def daily_document(r: AdminReport) -> ExportDocument:
    """Kunlik hisobot: bugun qancha sarflandi va nimalarga."""
    expenses = [op for op in r.operations if op["op_type"] == "expense"]
    items = Table(
        name="Bugungi chiqimlar",
        headers=["№", "Vaqt", "Kategoriya", "Izoh", f"Summa ({CURRENCY})"],
        rows=[[i, _dt(op["created_at"]), admin_category_label(op["category"]), op["comment"] or "",
               op["amount"]] for i, op in enumerate(expenses, 1)],
        money_cols={4}, date_cols={1}, widths=[5, 16, 20, 36, 16],
        total_row=["", "", "", "Jami chiqim", r.total_expense],
    )
    total = r.total_expense or 1
    cats = Table(
        name="Nimalarga sarflandi",
        headers=["Kategoriya", f"Summa ({CURRENCY})", "Ulushi"],
        rows=[[admin_category_label(cat), d["total"], f"{d['total'] * 100 / total:.0f}%"]
              for cat, d in r.by_category.items()],
        money_cols={1}, widths=[26, 18, 10], total_row=["Jami", r.total_expense, ""], summary=True,
    )
    day_summary = Table(
        name="Kun jamlanmasi", headers=["Ko‘rsatkich", f"Summa ({CURRENCY})"],
        rows=[["Kun boshidagi balans", r.opening_balance],
              ["Bugungi kirim", r.total_income],
              ["Bugungi chiqim", r.total_expense],
              ["Qarz harakatlari (balansga ta’siri)",
               r.net_change - r.total_income + r.total_expense],
              ["Kun oxiridagi balans", r.closing_balance]],
        money_cols={1}, widths=[34, 18], summary=True,
    )
    return ExportDocument(
        title=f"Kunlik hisobot: {r.period.start:%d.%m.%Y}",
        meta=[("Sana", f"{r.period.start:%d.%m.%Y}"), ("Valyuta", CURRENCY)],
        tables=[items, cats, day_summary, _ops_table(r)],
        filename=f"kunlik_hisobot_{r.period.start:%Y%m%d}",
    )
