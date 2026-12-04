"""Shaklning to'ldirilganligi: kiritiladigan (input) kataklar va ko'rsatkich qatorlari bo'yicha.

"NA" (tatbiq etilmaydi) va 0 — kiritilgan qiymat; bo'sh satr va None — kiritilmagan.
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import TemplateModel, cell_kind
from .values import ValueGrid, is_empty


@dataclass
class FillStats:
    rows: int = 0  # kamida bitta kiritiladigan katagi bor qatorlar
    filled_rows: int = 0  # kamida bitta katagi to'ldirilgan qatorlar
    cells: int = 0  # kiritiladigan kataklar
    filled_cells: int = 0  # to'ldirilgan kiritiladigan kataklar
    first_cell: dict | None = None  # birinchi kiritiladigan katak: {"row", "col"}

    def to_dict(self) -> dict:
        return {
            "rows": self.rows,
            "filledRows": self.filled_rows,
            "cells": self.cells,
            "filledCells": self.filled_cells,
            "firstCell": self.first_cell,
        }


def fill_stats(model: TemplateModel, raw: ValueGrid) -> FillStats:
    """Qatorlar bo'yicha hisob katak bo'yicha hisobdan barqarorroq: ko'p shakllarda ustunlarning katta qismi
    tabiiy ravishda bo'sh (masalan, "Boshqalar" yoki faqat Telegram kanali bor tashkilot)."""
    out = FillStats()
    for r in model.rows:
        row_inputs = 0
        row_filled = 0
        row_values = raw.get(r.code) or {}
        for c in model.leaf_columns:
            if cell_kind(model, r.code, c.path) != "input":
                continue
            row_inputs += 1
            if out.first_cell is None:
                out.first_cell = {"row": r.code, "col": c.path}
            if not is_empty(row_values.get(c.path)):
                row_filled += 1
        if not row_inputs:
            continue
        out.rows += 1
        out.cells += row_inputs
        out.filled_cells += row_filled
        if row_filled:
            out.filled_rows += 1
    return out


def fill_share(s: FillStats) -> float:
    """Qatorlar bo'yicha to'ldirilganlik ulushi (0..1); kiritiladigan qatori yo'q shakl — 1."""
    return s.filled_rows / s.rows if s.rows else 1
