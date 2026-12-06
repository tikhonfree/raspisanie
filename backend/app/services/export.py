"""Экспорт расписания в Excel и PDF (PDF подходит для печати)."""

from __future__ import annotations

import io
import os
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from .common import AppError, KIND_RU, WEEKDAYS, school_year, today
from .views import all_names, classes, schedule, students_view

STATUS_RU = {"done": "проведено", "cancelled": "отменено", "planned": "по плану"}


def _people(d: dict) -> list[str]:
    out = []
    for s in d["slots"]:
        if d["status"] == "cancelled":
            out.append(s["planned_name"])
            continue
        if s["attendance"] == "absent":
            sub = s["actual_name"] or "никто"
            out.append(f"{sub} (вместо {s['planned_name']})")
        else:
            kind = s["actual_kind"] or s["planned_kind"]
            note = " (отработка)" if kind == "makeup" else (" (вручную)" if s["pinned"] else "")
            out.append(s["planned_name"] + note)
    return out


async def _rows(session: AsyncSession, class_id, date_from, date_to):
    t = await today(session)
    ys, ye = await school_year(session)
    date_from = date_from or date(t.year, t.month, 1)
    date_to = date_to or ye
    cls_list = [c for c in await classes(session) if not class_id or c.id == class_id]
    if not cls_list:
        raise AppError("Нет классов для выгрузки")
    data = await schedule(session, date_from, date_to, class_id)
    return cls_list, data["dates"], date_from, date_to


async def build_export(session: AsyncSession, fmt: str, class_id, date_from, date_to) -> tuple[str, bytes]:
    cls_list, dates, df, dt = await _rows(session, class_id, date_from, date_to)
    period = f"{df.strftime('%d.%m.%Y')}–{dt.strftime('%d.%m.%Y')}"
    stem = f"grafik_dezhurstv_{df.strftime('%Y%m%d')}_{dt.strftime('%Y%m%d')}"
    if fmt == "xlsx":
        return stem + ".xlsx", await _xlsx(session, cls_list, dates, period)
    return stem + ".pdf", _pdf(cls_list, dates, period)


async def _xlsx(session, cls_list, dates, period) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    wb.remove(wb.active)
    head = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="2F7CF6")
    for cls in cls_list:
        ws = wb.create_sheet(cls.name[:30])
        ws.append([f"График дежурств {cls.name}, {period}"])
        ws["A1"].font = Font(bold=True, size=14)
        ws.append([])
        ws.append(["Дата", "День", "Дежурные", "Статус", "Подпись"])
        for c in ws[3]:
            c.font, c.fill = head, fill
        for d in dates:
            if d["class_id"] != cls.id:
                continue
            dd = date.fromisoformat(d["date"])
            ws.append([dd.strftime("%d.%m.%Y"), WEEKDAYS[dd.weekday()], "\n".join(_people(d)),
                       STATUS_RU.get(d["status"], "") + (f" ({d['cancel_reason']})" if d["cancel_reason"] else ""), ""])
        for col, w in zip("ABCDE", (13, 6, 48, 22, 16)):
            ws.column_dimensions[col].width = w
        for row in ws.iter_rows(min_row=4):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")

        st = wb.create_sheet(f"{cls.name[:20]} статистика")
        st.append(["№", "Ученик", "Дежурств", "Пропусков", "Отработок", "Замен", "Должен отработать", "Следующее"])
        for c in st[1]:
            c.font, c.fill = head, fill
        for i, s in enumerate(await students_view(session, cls), 1):
            nd = date.fromisoformat(s["next_duty"]).strftime("%d.%m.%Y") if s["next_duty"] else ""
            st.append([i, s["full_name"], s["duties"], s["absences"], s["makeups"], s["substitutions"], s["debt"], nd])
        for col, w in zip("ABCDEFGH", (5, 32, 11, 11, 11, 9, 18, 13)):
            st.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pdf(cls_list, dates, period) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from ..config import get_settings

    s = get_settings()
    font, bold = "Helvetica", "Helvetica-Bold"
    if os.path.exists(s.pdf_font):
        pdfmetrics.registerFont(TTFont("DejaVu", s.pdf_font))
        font = bold = "DejaVu"
        if os.path.exists(s.pdf_font_bold):
            pdfmetrics.registerFont(TTFont("DejaVu-Bold", s.pdf_font_bold))
            bold = "DejaVu-Bold"
    title = ParagraphStyle("t", fontName=bold, fontSize=16, leading=20, spaceAfter=4)
    sub = ParagraphStyle("s", fontName=font, fontSize=10, textColor=colors.grey, spaceAfter=10)
    cell = ParagraphStyle("c", fontName=font, fontSize=10, leading=13)
    head = ParagraphStyle("h", fontName=bold, fontSize=10, textColor=colors.white)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm, title="График дежурств")
    story = []
    for n, cls in enumerate(cls_list):
        if n:
            story.append(PageBreak())
        story.append(Paragraph(f"График дежурств — {cls.name}", title))
        story.append(Paragraph(f"Период: {period}", sub))
        rows = [[Paragraph(x, head) for x in ("Дата", "День", "Дежурные", "Отметка")]]
        for d in dates:
            if d["class_id"] != cls.id:
                continue
            dd = date.fromisoformat(d["date"])
            status = STATUS_RU.get(d["status"], "") if d["status"] != "planned" else ""
            rows.append([Paragraph(dd.strftime("%d.%m.%Y"), cell), Paragraph(WEEKDAYS[dd.weekday()], cell),
                         Paragraph("<br/>".join(_people(d)), cell), Paragraph(status, cell)])
        t = Table(rows, colWidths=[26 * mm, 14 * mm, 105 * mm, 35 * mm], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2F7CF6")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D0D4DC")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F6FA")]),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(t)
        story.append(Spacer(1, 12 * mm))
        story.append(Paragraph("Ответственный учитель: ____________________", cell))
    doc.build(story)
    return buf.getvalue()


__all__ = ["build_export", "KIND_RU", "all_names"]
