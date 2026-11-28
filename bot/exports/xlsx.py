"""ExportDocument -> Excel (.xlsx)."""
from __future__ import annotations

import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from bot.exports.model import ExportDocument, Table

HEADER_FILL = PatternFill("solid", fgColor="DDE6F2")
TOTAL_FILL = PatternFill("solid", fgColor="F2F2F2")
THIN = Side(style="thin", color="B7B7B7")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
MONEY_FMT = '#,##0'
DATE_FMT = 'dd.mm.yyyy hh:mm'
DAY_FMT = 'dd.mm.yyyy'


def _sheet_title(name: str, used: set[str]) -> str:
    title = re.sub(r'[\[\]:*?/\\]', " ", name)[:31]
    base, n = title, 2
    while title in used:
        suffix = f" {n}"
        title = base[: 31 - len(suffix)] + suffix
        n += 1
    used.add(title)
    return title


def _write_table(ws, doc: ExportDocument, table: Table) -> None:
    ws.cell(row=1, column=1, value=doc.title).font = Font(bold=True, size=14)
    ws.cell(row=2, column=1, value=table.name).font = Font(bold=True, size=12)
    row = 3
    for key, value in doc.meta:
        ws.cell(row=row, column=1, value=f"{key}:").font = Font(bold=True)
        ws.cell(row=row, column=2, value=value)
        row += 1
    row += 1
    header_row = row
    for c, h in enumerate(table.headers, 1):
        cell = ws.cell(row=header_row, column=c, value=h)
        cell.font = Font(bold=True)
        cell.fill = HEADER_FILL
        cell.border = BORDER
        cell.alignment = Alignment(wrap_text=True, vertical="center")

    for r_i, values in enumerate(table.rows, header_row + 1):
        for c_i, value in enumerate(values):
            cell = ws.cell(row=r_i, column=c_i + 1, value=value)
            cell.border = BORDER
            if c_i in table.money_cols and isinstance(value, int):
                cell.number_format = MONEY_FMT
            elif c_i in table.date_cols and value != "":
                is_midnight = getattr(value, "hour", 0) == 0 and getattr(value, "minute", 0) == 0
                cell.number_format = DAY_FMT if is_midnight and table.headers[c_i] in ("Kun", "Sana") else DATE_FMT
            else:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    last_data_row = header_row + len(table.rows)
    ncols = len(table.headers)
    # Filtrlanadigan sarlavha
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(ncols)}{max(last_data_row, header_row)}"
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)

    if table.total_row is not None:
        tr = last_data_row + 1
        for c_i, value in enumerate(table.total_row):
            cell = ws.cell(row=tr, column=c_i + 1, value=value if value != "" else None)
            cell.font = Font(bold=True)
            cell.fill = TOTAL_FILL
            cell.border = BORDER
            if c_i in table.money_cols and isinstance(value, int):
                cell.number_format = MONEY_FMT

    widths = table.widths or [16] * ncols
    for c_i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(c_i)].width = max(w, 8) * 1.1
    ws.column_dimensions["A"].width = max(ws.column_dimensions["A"].width, 22)


def to_xlsx(doc: ExportDocument) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    used: set[str] = set()
    for table in doc.tables:
        ws = wb.create_sheet(_sheet_title(table.name, used))
        _write_table(ws, doc, table)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
