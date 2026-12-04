"""Excel eksport (openpyxl): rasmiy shakl ko'rinishi — har bir shakl alohida varaq (ko'p qavatli sarlavha, T/r, ko'rsatkich
nomi, qiymatlar) + «Natijalar» varag'i (tashkilotlar bali). Sinxron bajariladi (reja 9.1)."""

from __future__ import annotations

import io
import re
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from engine import build_header_rows, get_model

THIN = Side(style="thin", color="999999")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="E8EEF7")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
_BAD = re.compile(r"[\[\]\*\?/\\:]")


def _cell_text(value: Any) -> Any:
    if isinstance(value, dict):  # juftlik {a, b} → "23/19"
        a, b = value.get("a"), value.get("b")
        return f"{'' if a is None else a}/{'' if b is None else b}"
    if value == "NA":
        return "—"
    return value


def _sheet_title(text: str, used: set[str]) -> str:
    title = _BAD.sub(" ", text)[:31] or "Varaq"
    base, n = title, 2
    while title in used:
        title = f"{base[:28]} {n}"
        n += 1
    used.add(title)
    return title


def template_sheet(wb: Workbook, used: set[str], template: dict[str, Any], values: dict[str, Any], subtitle: str) -> None:
    model = get_model(template, None)
    ws = wb.create_sheet(_sheet_title(str(template.get("code")), used))
    header = build_header_rows(template.get("columns") or [])
    depth = len(header)
    width = 2 + len(model.leaf_columns)
    ws.cell(1, 1, f"{template.get('code')} — {template.get('title')}").font = Font(bold=True, size=12)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(2, width))
    ws.cell(2, 1, subtitle).font = Font(italic=True, color="555555")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max(2, width))

    top = 4
    for col, label in ((1, "T/r"), (2, "Ko'rsatkichlar")):
        ws.cell(top, col, label)
        if depth > 1:
            ws.merge_cells(start_row=top, start_column=col, end_row=top + depth - 1, end_column=col)
    # ko'p qavatli sarlavha: har darajada chapdan o'ngga, band joylar hisobga olinadi
    taken: set[tuple[int, int]] = set()
    for level, cells in enumerate(header):
        col = 3
        for cell in cells:
            while (level, col) in taken:
                col += 1
            ws.cell(top + level, col, cell.label)
            if cell.col_span > 1 or cell.row_span > 1:
                ws.merge_cells(
                    start_row=top + level, start_column=col, end_row=top + level + cell.row_span - 1, end_column=col + cell.col_span - 1
                )
            for dr in range(cell.row_span):
                for dc in range(cell.col_span):
                    taken.add((level + dr, col + dc))
            col += cell.col_span
    letters = top + depth  # A, B, 1, 2, 3 … qatori
    ws.cell(letters, 1, "A")
    ws.cell(letters, 2, "B")
    for index in range(len(model.leaf_columns)):
        ws.cell(letters, 3 + index, index + 1)
    for r in range(top, letters + 1):
        for c in range(1, width + 1):
            cell = ws.cell(r, c)
            cell.font, cell.fill, cell.alignment, cell.border = Font(bold=True), HEAD_FILL, CENTER, BORDER

    for offset, row in enumerate(model.rows):
        r = letters + 1 + offset
        ws.cell(r, 1, row.code).alignment = Alignment(horizontal="center")
        label = ws.cell(r, 2, row.node.get("label") or row.code)
        label.alignment = Alignment(indent=min(row.depth * 2, 12), wrap_text=True)
        if not row.is_leaf:
            label.font = Font(bold=True)
        cols = values.get(row.code) or {}
        for index, column in enumerate(model.leaf_columns):
            ws.cell(r, 3 + index, _cell_text(cols.get(column.path)))
        for c in range(1, width + 1):
            ws.cell(r, c).border = BORDER
    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 48
    for index in range(len(model.leaf_columns)):
        ws.column_dimensions[get_column_letter(3 + index)].width = 14
    ws.freeze_panes = ws.cell(letters + 1, 3)


def results_sheet(wb: Workbook, used: set[str], rows: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet(_sheet_title("Natijalar", used), 0)
    head = [
        "O'rin",
        "Tashkilot",
        "Daraja",
        "Ball",
        "Sifat indeksi",
        "To'ldirilganlik, %",
        "O'z vaqtida, %",
        "Yuborilgan",
        "Qabul qilingan",
        "Jami",
    ]
    for c, label in enumerate(head, 1):
        cell = ws.cell(1, c, label)
        cell.font, cell.fill, cell.alignment, cell.border = Font(bold=True), HEAD_FILL, CENTER, BORDER
    for r, row in enumerate(rows, 2):
        line = [
            row["rank"],
            row["name"],
            "Viloyat" if row["level"] == "region" else "Tuman (shahar)",
            row["score"],
            row["qualityIndex"],
            round(row["completeness"] * 100, 1),
            round(row["onTimeShare"] * 100, 1),
            row["submitted"],
            row["accepted"],
            row["total"],
        ]
        for c, value in enumerate(line, 1):
            ws.cell(r, c, value).border = BORDER
    ws.column_dimensions["B"].width = 52
    for letter in "CDEFGHIJ":
        ws.column_dimensions[letter].width = 16
    ws.freeze_panes = "A2"


def workbook(aggregates: list[dict[str, Any]], results: list[dict[str, Any]] | None, subtitle: str) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    used: set[str] = set()
    if results is not None:
        results_sheet(wb, used, results)
    for item in aggregates:
        note = f"{subtitle} · qabul qilingan hisobotlar: {item['organizations']} ta tashkilot"
        template_sheet(wb, used, item["_template"], item["values"], note)
    if not wb.sheetnames:
        wb.create_sheet("Bo'sh")
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
