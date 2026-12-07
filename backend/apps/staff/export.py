"""Xodimlar ro'yxati — Excel (openpyxl), sinxron."""

from __future__ import annotations

import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .models import DismissalReason, Education, Gender

THIN = Side(style="thin", color="999999")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="E8EEF7")
WRAP = Alignment(vertical="top", wrap_text=True)

YES = "ha"
NO = "yo'q"

COLUMNS: list[tuple[str, int]] = [
    ("T/r", 6),
    ("Hudud", 16),
    ("Tashkilot", 28),
    ("F.I.Sh.", 32),
    ("Tug'ilgan sana", 13),
    ("Yoshi", 7),
    ("Jinsi", 8),
    ("Bo'limi", 30),
    ("Lavozimi", 26),
    ("Boshqaruv xodimi", 11),
    ("Ma'lumoti", 26),
    ("Stavka", 8),
    ("Ishga qabul qilingan", 13),
    ("Umumiy staj, yil", 10),
    ("Malaka oshirish (sana)", 13),
    ("Seminar", 9),
    ("Vebinar", 9),
    ("Sertifikat", 10),
    ("Kutubxona tizimlari", 11),
    ("Excel", 8),
    ("Elektron resurslar", 11),
    ("Ijtimoiy media", 10),
    ("Telefon", 15),
    ("Holati", 12),
    ("Bo'shatilgan sana", 13),
    ("Bo'shatish sababi", 20),
    ("Obyektivka", 11),
    ("Hujjatlar", 9),
]


def _yes(value: Any) -> str:
    return YES if value else NO


def workbook(rows: list[dict[str, Any]]) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Xodimlar"
    for col, (title, width) in enumerate(COLUMNS, start=1):
        cell = sheet.cell(row=1, column=col, value=title)
        cell.font = Font(bold=True)
        cell.fill = HEAD_FILL
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        sheet.column_dimensions[get_column_letter(col)].width = width
    sheet.freeze_panes = "E2"
    genders, education, reasons = dict(Gender.choices), dict(Education.choices), dict(DismissalReason.choices)
    for index, row in enumerate(rows, start=1):
        values = [
            index,
            row.get("regionName"),
            row.get("orgName"),
            row["fullName"],
            row["birthDate"],
            row["age"],
            genders.get(row["gender"], row["gender"]),
            row.get("departmentName") or "",
            row["positionName"],
            _yes(row["isManagement"]),
            education.get(row["education"], row["education"]),
            row["rate"],
            row["hiredAt"],
            row["experienceYears"],
            row["training"]["lastCourseAt"],
            _yes(row["training"]["seminars"]),
            _yes(row["training"]["webinars"]),
            _yes(row["training"]["certificates"]),
            _yes(row["skills"]["librarySystems"]),
            _yes(row["skills"]["excel"]),
            _yes(row["skills"]["eResources"]),
            _yes(row["skills"]["socialMedia"]),
            row["phone"],
            "bo'shatilgan" if row["status"] == "dismissed" else "ishlayapti",
            row["dismissedAt"],
            reasons.get(row["dismissalReason"] or "", ""),
            _yes(row.get("hasObjective")),
            row["documentCount"],
        ]
        for col, value in enumerate(values, start=1):
            cell = sheet.cell(row=index + 1, column=col, value=value)
            cell.border = BORDER
            cell.alignment = WRAP
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{max(len(rows) + 1, 1)}"
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
