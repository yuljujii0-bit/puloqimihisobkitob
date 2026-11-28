"""ExportDocument -> PDF (DejaVu shrifti, sahifalarga bo‘linadigan jadvallar)."""
from __future__ import annotations

import io
import os
from datetime import datetime
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from bot.exports.model import ExportDocument, Table
from bot.formatting import fmt_num

FONT_DIR = Path(os.environ.get("PDF_FONT_DIR", Path(__file__).resolve().parent.parent / "assets" / "fonts"))
_registered = False


def _register_fonts() -> None:
    global _registered
    if _registered:
        return
    pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold",
                                  italic="DejaVu", boldItalic="DejaVu-Bold")
    _registered = True


def _styles():
    return {
        "title": ParagraphStyle("title", fontName="DejaVu-Bold", fontSize=15, leading=19, spaceAfter=4),
        "h2": ParagraphStyle("h2", fontName="DejaVu-Bold", fontSize=11.5, leading=15, spaceBefore=8,
                             spaceAfter=4),
        "meta": ParagraphStyle("meta", fontName="DejaVu", fontSize=9.5, leading=12),
        "cell": ParagraphStyle("cell", fontName="DejaVu", fontSize=7.5, leading=9.5),
        "cell_r": ParagraphStyle("cell_r", fontName="DejaVu", fontSize=7.5, leading=9.5, alignment=2),
        "head": ParagraphStyle("head", fontName="DejaVu-Bold", fontSize=7.5, leading=9.5),
        "total": ParagraphStyle("total", fontName="DejaVu-Bold", fontSize=7.5, leading=9.5),
        "total_r": ParagraphStyle("total_r", fontName="DejaVu-Bold", fontSize=7.5, leading=9.5, alignment=2),
    }


def _fmt(value, col: int, table: Table) -> str:
    if value is None or value == "":
        return ""
    if col in table.money_cols and isinstance(value, int):
        return fmt_num(value)
    if isinstance(value, datetime):
        if value.hour == 0 and value.minute == 0 and table.headers[col] in ("Kun", "Sana"):
            return value.strftime("%d.%m.%Y")
        return value.strftime("%d.%m.%Y %H:%M")
    return str(value)


def _table_flowable(table: Table, st: dict, width: float) -> LongTable:
    data = [[Paragraph(escape(h), st["head"]) for h in table.headers]]
    for values in table.rows:
        data.append([
            Paragraph(escape(_fmt(v, c, table)), st["cell_r"] if c in table.money_cols else st["cell"])
            for c, v in enumerate(values)
        ])
    if not table.rows:
        data.append([Paragraph("Ma’lumot yo‘q", st["cell"])] + [""] * (len(table.headers) - 1))
    if table.total_row is not None:
        data.append([
            Paragraph(escape(_fmt(v, c, table)), st["total_r"] if c in table.money_cols else st["total"])
            for c, v in enumerate(table.total_row)
        ])
    widths = table.widths or [1] * len(table.headers)
    total_w = sum(widths)
    col_widths = [width * w / total_w for w in widths]
    t = LongTable(data, colWidths=col_widths, repeatRows=1)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B7B7B7")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE6F2")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    if not table.rows:
        style.append(("SPAN", (0, 1), (-1, 1)))
    if table.total_row is not None:
        style.append(("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F2F2F2")))
    t.setStyle(TableStyle(style))
    return t


def to_pdf(doc: ExportDocument) -> bytes:
    _register_fonts()
    st = _styles()
    buf = io.BytesIO()
    pagesize = landscape(A4)
    margin = 12 * mm
    pdf = SimpleDocTemplate(buf, pagesize=pagesize, leftMargin=margin, rightMargin=margin,
                            topMargin=margin, bottomMargin=margin, title=doc.title)
    width = pagesize[0] - 2 * margin

    def on_page(canvas, document):
        canvas.saveState()
        canvas.setFont("DejaVu", 7.5)
        canvas.drawRightString(pagesize[0] - margin, 6 * mm, f"{doc.title} — {document.page}-bet")
        canvas.restoreState()

    story = [Paragraph(escape(doc.title), st["title"])]
    for key, value in doc.meta:
        story.append(Paragraph(f"<b>{escape(key)}:</b> {escape(value)}", st["meta"]))
    story.append(Spacer(1, 4 * mm))

    details = [t for t in doc.tables if not t.summary]
    summaries = [t for t in doc.tables if t.summary]
    for t in details:
        story.append(Paragraph(escape(t.name), st["h2"]))
        story.append(_table_flowable(t, st, width))
    if summaries:
        story.append(Paragraph("Yakuniy jamlanma", st["title"]))
        for t in summaries:
            story.append(Paragraph(escape(t.name), st["h2"]))
            story.append(_table_flowable(t, st, width * 0.6))
    pdf.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()
