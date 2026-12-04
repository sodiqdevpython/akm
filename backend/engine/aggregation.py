"""Tashkiliy piramida: tuman AKM → viloyat → respublika; choraklardan yig'ma davr.

Yig'ma qiymatlar qo'lda kiritilmaydi — qabul qilingan hisobotlarning samarali (hisoblangan) qiymatlaridan
yig'iladi. Nisbiy KPI'lar yig'ilgan son va maxrajdan qayta hisoblanadi (`engine.kpi`).
"""

from __future__ import annotations

from typing import Any

from .jscompat import canon, is_number, js_items, js_keys, round3
from .model import TemplateModel
from .values import ValueGrid, is_numeric_type, is_pair


def _add(cur: Any, v: Any) -> Any:
    return cur if v is None else (0.0 if cur is None else float(cur)) + float(v)


def aggregate_grids(model: TemplateModel, grids: list[ValueGrid]) -> ValueGrid:
    """Bir nechta tashkilot jadvalini katakma-katak qo'shadi (faqat sonli ustunlar)."""
    out: ValueGrid = {}
    numeric_cols = {c.path for c in model.leaf_columns if is_numeric_type(c.value_type)}
    for g in grids:
        for row, cols in js_items(g):
            for col, v in js_items(cols):
                if col not in numeric_cols:
                    continue
                cur = (out.get(row) or {}).get(col)
                if is_number(v):
                    base: float = float(cur) if is_number(cur) else 0.0  # type: ignore[arg-type]
                    nxt: Any = canon(round3(base + float(v)))  # type: ignore[arg-type]
                elif is_pair(v):
                    c: dict = cur if is_pair(cur) else {"a": None, "b": None}  # type: ignore[assignment]
                    nxt = {"a": canon(_add(c["a"], v["a"])), "b": canon(_add(c["b"], v["b"]))}
                else:
                    continue
                out.setdefault(row, {})[col] = nxt
    return out


#: Shablon bo'yicha standart o'lchov (qator/ustunda ko'rsatilmagan bo'lsa)
TEMPLATE_DEFAULT_MEASURE: dict[str, str] = {
    "J1": "stock",
    "J2": "stock",
    "J3": "flow",
    "J4": "flow",
    "J5": "flow",
    "J6": "stock",
    "J9": "stock",
    "J10": "stock",
    "IR": "flow",
}


def _measure_of(model: TemplateModel, row: str, col: str) -> str:
    c = model.column_by_path.get(col)
    if c is not None and c.measure is not None:
        return c.measure
    r = model.row_by_code.get(row)
    if r is not None and r.measure is not None:
        return r.measure
    return TEMPLATE_DEFAULT_MEASURE.get(model.code) or "stock"


def combine_periods(model: TemplateModel, grids: list[ValueGrid]) -> ValueGrid:
    """Choraklardan yig'ma davr (H1, Y) tuzish: flow — yig'iladi, stock — oxirgi chorak.
    `grids` — xronologik tartibda."""
    if len(grids) <= 1:
        return grids[0] if grids else {}
    out: ValueGrid = {}
    last = grids[-1]
    rows: dict[str, None] = {}
    for g in grids:
        for r in js_keys(g):
            rows.setdefault(r)
    for r in js_keys(rows):
        cols: dict[str, None] = {}
        for g in grids:
            for c in js_keys(g.get(r) or {}):
                cols.setdefault(c)
        for c in js_keys(cols):
            if _measure_of(model, r, c) == "stock":
                v = (last.get(r) or {}).get(c)
                if v is not None:
                    out.setdefault(r, {})[c] = v
                continue
            s: float | None = None
            for g in grids:
                v = (g.get(r) or {}).get(c)
                if is_number(v):
                    s = (s or 0.0) + float(v)  # type: ignore[arg-type]
            if s is not None:
                out.setdefault(r, {})[c] = canon(round3(s))
    return out
