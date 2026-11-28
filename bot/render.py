"""Telegram uchun o‘qishga qulay matnlar (HTML parse mode)."""
from __future__ import annotations

from datetime import date
from html import escape

from bot.formatting import fmt_date, fmt_money, fmt_ts
from bot.services.reports import AdminReport
from bot.texts import DEBT_STATUS, OP_TYPES, admin_category_label


def _d(day_key: str) -> str:
    return fmt_date(date.fromisoformat(day_key))


def balance_text(current: int, totals: dict[str, int]) -> str:
    lines = [
        "💰 <b>Balans</b>",
        "",
        f"➕ Jami kirim: <b>{fmt_money(totals.get('income', 0))}</b>",
        f"➖ Jami chiqim: <b>{fmt_money(totals.get('expense', 0))}</b>",
    ]
    debt_lines = [
        ("debt_taken", "🤝 Olingan qarzlar", "+"),
        ("debt_repay", "💸 To‘langan qarzlar", "−"),
        ("debt_given", "🤝 Berilgan qarzlar", "−"),
        ("debt_return", "💰 Qaytgan qarzlar", "+"),
    ]
    for key, label, sign in debt_lines:
        if totals.get(key):
            lines.append(f"{label}: {sign}{fmt_money(totals[key])}")
    lines += ["", f"🏦 Hozirgi qoldiq: <b>{fmt_money(current)}</b>"]
    return "\n".join(lines)


def op_line(op: dict) -> str:
    kind = OP_TYPES.get(op["op_type"], op["op_type"])
    if op["op_type"] == "expense":
        kind += f" · {admin_category_label(op['category'])}"
    if op.get("counterparty"):
        kind += f" · {escape(op['counterparty'])}"
    line = f"{fmt_ts(op['created_at'])} | {kind} | <b>{fmt_money(op['delta'], sign=True)}</b>"
    if op.get("comment"):
        line += f"\n   Izoh: {escape(op['comment'])}"
    return line


def admin_report_text(r: AdminReport) -> str:
    lines = [
        f"📊 <b>{escape(r.period.title)}</b>",
        f"🗓 Davr: {r.period.label}",
        "",
        f"Davr boshidagi balans: {fmt_money(r.opening_balance)}",
        f"➕ Jami kirim: <b>{fmt_money(r.total_income)}</b>",
        f"➖ Jami chiqim: <b>{fmt_money(r.total_expense)}</b>",
    ]
    for key, sign in (("debt_taken", +1), ("debt_given", -1), ("debt_repay", -1), ("debt_return", +1)):
        if r.totals.get(key):
            lines.append(f"{OP_TYPES[key]}: {fmt_money(sign * r.totals[key], sign=True)}")
    lines += [
        f"Sof o‘zgarish: <b>{fmt_money(r.net_change, sign=True)}</b>",
        f"🏦 Yakuniy balans: <b>{fmt_money(r.closing_balance)}</b>",
    ]
    if r.by_category:
        lines += ["", "📂 <b>Chiqimlar kategoriyalar bo‘yicha:</b>"]
        for cat, data in r.by_category.items():
            lines.append(f"• <b>{admin_category_label(cat)}</b> — {fmt_money(data['total'])}")
            for day_key, amount in data["days"].items():
                lines.append(f"    {_d(day_key)} — {fmt_money(amount)}")
    if r.period_debts:
        lines += ["", "🤝 <b>Qarzlar (shu davrda harakat bo‘lganlar):</b>"]
        for d in r.period_debts:
            paid_word = "To‘langan" if d["kind"] == "taken" else "Qaytgan"
            lines.append(
                f"• {debt_title(d)}\n   {paid_word}: {fmt_money(d['paid_amount'])} | "
                f"Qoldiq: {fmt_money(d['remaining'])} | {DEBT_STATUS[d['status']]}"
            )
    lines += ["", f"📋 <b>Operatsiyalar ({len(r.operations)} ta):</b>"]
    if not r.operations:
        lines.append("Bu davrda operatsiyalar yo‘q.")
    for i, op in enumerate(r.operations, 1):
        lines.append(f"{i}. {op_line(op)}")
    return "\n".join(lines)


def debt_title(d: dict) -> str:
    who = escape(d["counterparty"])
    if d["kind"] == "taken":
        return f"{who}dan {fmt_money(d['amount'])} qarz"
    return f"{who}ga {fmt_money(d['amount'])} qarz berilgan"


def debts_list_text(debts: list[dict], summary: dict) -> str:
    taken = [d for d in debts if d["kind"] == "taken"]
    given = [d for d in debts if d["kind"] == "given"]
    lines = ["📒 <b>Qarzlar ro‘yxati</b>", ""]
    lines.append("⬇️ <b>Men olgan qarzlar (kimdan):</b>")
    if not taken:
        lines.append("Yo‘q.")
    for d in taken:
        lines.append(
            f"• {debt_title(d)}\n   To‘langan: {fmt_money(d['paid_amount'])} | "
            f"Qoldiq: <b>{fmt_money(d['remaining'])}</b> | {DEBT_STATUS[d['status']]}"
        )
    lines += ["", "⬆️ <b>Men bergan qarzlar (kimga):</b>"]
    if not given:
        lines.append("Yo‘q.")
    for d in given:
        lines.append(
            f"• {debt_title(d)}\n   Qaytdi: {fmt_money(d['paid_amount'])} | "
            f"Qoldiq: <b>{fmt_money(d['remaining'])}</b> | {DEBT_STATUS[d['status']]}"
        )
    lines += [
        "",
        "📌 <b>Jamlanma:</b>",
        f"Olingan qarzlar jami: {fmt_money(summary['taken_total'])}, to‘langan: "
        f"{fmt_money(summary['taken_paid'])}",
        f"🔴 Umumiy qarzdorligim (qaytarishim kerak): <b>{fmt_money(summary['taken_remaining'])}</b>",
        f"Berilgan qarzlar jami: {fmt_money(summary['given_total'])}, qaytgan: "
        f"{fmt_money(summary['given_paid'])}",
        f"🟢 Menga qaytarilishi kerak: <b>{fmt_money(summary['given_remaining'])}</b>",
        "",
        "<i>To‘liq to‘langan qarzlar bu ro‘yxatdan olib tashlanadi. Ular «Hisobot»da "
        "(qancha qarz bo‘lgani va qancha to‘langani bilan) ko‘rinib turadi.</i>",
    ]
    if debts:
        lines.append("Batafsil ko‘rish uchun quyidagi qarzni tanlang.")
    return "\n".join(lines)


def debt_detail_text(d: dict) -> str:
    kind = "Olingan qarz (kimdan)" if d["kind"] == "taken" else "Berilgan qarz (kimga)"
    lines = [
        f"📄 <b>{debt_title(d)}</b>",
        "",
        f"Turi: {kind}",
        f"Tomon: {escape(d['counterparty'])}",
        f"Sana: {fmt_ts(d['created_at'])}",
        f"Jami summa: {fmt_money(d['amount'])}",
        f"To‘langan: {fmt_money(d['paid_amount'])}",
        f"Qoldiq: <b>{fmt_money(d['remaining'])}</b>",
        f"Holati: {DEBT_STATUS[d['status']]}",
        f"Izoh: {escape(d['comment']) if d.get('comment') else '—'}",
        "",
        "💳 <b>To‘lovlar tarixi:</b>",
    ]
    if not d["payments"]:
        lines.append("Hali to‘lov bo‘lmagan.")
    for i, p in enumerate(d["payments"], 1):
        lines.append(f"{i}. {fmt_ts(p['created_at'])} — {fmt_money(p['amount'])}")
    return "\n".join(lines)

