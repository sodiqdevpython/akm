"""Kiritilgan qiymatlardan "samarali" qiymatlar jadvalini quradi:

  1) auto-yig'indi qatorlar (bolalardan pastdan yuqoriga),
  2) formula qatorlar (J6 "T" = 1 + 2 + 3),
  3) hisoblanadigan ustunlar (J1 "jami.nomda" = kitob.nomda + …).

Import qilingan (Excel) qiymat hisoblangandan farq qilsa — `mismatches` ga yoziladi.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from .expr import eval_expr, resolve_column_ident
from .jscompat import JS_WS, canon, is_number, js_items, js_trim, round6
from .model import TemplateModel
from .values import ValueGrid, is_empty, is_na, is_numeric_type, is_pair, values_equal


@dataclass
class ComputedMismatch:
    row: str
    col: str
    stored: Any
    computed: Any


@dataclass
class ResolvedGrid:
    values: ValueGrid
    mismatches: list[ComputedMismatch] = field(default_factory=list)


def _round_or_none(v: Any) -> Any:
    if v is None:
        return None
    return canon(round6(float(v)))


def _normalize(v: Any) -> Any:
    if v is None or isinstance(v, bool):
        return None
    if is_number(v):
        return canon(round6(float(v))) if math.isfinite(v) else None
    if is_pair(v):
        return {"a": _round_or_none(v["a"]), "b": _round_or_none(v["b"])}
    return None


def _plus(x: Any, y: Any) -> Any:
    if x is None and y is None:
        return None
    return (0.0 if x is None else float(x)) + (0.0 if y is None else float(y))


def _sum_values(vals: list[Any]) -> Any:
    acc: Any = None
    for v in vals:
        if v is None or isinstance(v, (str, bool)):
            continue
        if not is_number(v) and not is_pair(v):
            continue
        if acc is None:
            acc = {"a": v["a"], "b": v["b"]} if is_pair(v) else float(v)
            continue
        if is_pair(acc) and is_pair(v):
            acc = {"a": _plus(acc["a"], v["a"]), "b": _plus(acc["b"], v["b"])}
        elif is_number(acc) and is_number(v):
            acc = acc + float(v)
    return _normalize(acc)


def clone_grid(g: ValueGrid) -> ValueGrid:
    out: ValueGrid = {}
    for r, cols in js_items(g):
        out[r] = {c: ({**v} if is_pair(v) else v) for c, v in js_items(cols)}
    return out


def get_value(g: ValueGrid, row: str, col: str) -> Any:
    return (g.get(row) or {}).get(col)


def _cell(g: ValueGrid, row: str, col: str) -> Any:
    cols = g.get(row)
    return cols.get(col) if cols else None


def _negate(v: Any) -> Any:
    if is_number(v):
        return -v
    if is_pair(v):
        return {"a": None if v["a"] is None else -v["a"], "b": None if v["b"] is None else -v["b"]}
    return v


def resolve_grid(model: TemplateModel, raw: ValueGrid) -> ResolvedGrid:
    values = clone_grid(raw)
    mismatches: list[ComputedMismatch] = []

    def put(row: str, col: str, computed: Any) -> None:
        if computed is None:
            return  # hisoblab bo'lmadi — kiritilgan (import) qiymat qoladi
        stored = _cell(raw, row, col)
        if not is_empty(stored) and not is_na(stored) and not values_equal(stored, computed):
            mismatches.append(ComputedMismatch(row, col, stored, computed))
        values.setdefault(row, {})[col] = computed

    base_cols = [c for c in model.leaf_columns if not c.computed and is_numeric_type(c.value_type)]

    # 1) auto-yig'indi qatorlar — teskari tartibda (bolalar otadan oldin hisoblanadi)
    for r in reversed(model.rows):
        if not r.is_auto:
            continue
        for c in base_cols:
            put(r.code, c.path, _sum_values([_cell(values, cc, c.path) for cc in r.child_codes]))

    # 2) formula qatorlar
    for r in model.rows:
        formula = r.node.get("computed")
        if not formula:
            continue
        terms = parse_row_formula(formula)
        for c in base_cols:
            acc: Any = None
            for sign, code in terms:
                v = _cell(values, code, c.path)
                acc = _sum_values([acc, _negate(v) if sign < 0 else v])
            put(r.code, c.path, acc)

    # 3) hisoblanadigan ustunlar
    computed_cols = [c for c in model.leaf_columns if c.computed]
    if computed_cols:

        def exists(p: str) -> bool:
            return p in model.column_by_path

        for r in model.rows:
            for c in computed_cols:
                if f"{r.code}/{c.path}" in model.disabled:
                    continue

                def lookup(ident: str, _row: str = r.code, _parent: str = c.parent_path) -> Any:
                    path = resolve_column_ident(ident, _parent, exists)
                    return _cell(values, _row, path) if path else None

                put(r.code, c.path, _normalize(eval_expr(c.computed, lookup)))  # type: ignore[arg-type]

    return ResolvedGrid(values, mismatches)


_FORMULA_SPLIT = re.compile(rf"[{JS_WS}]*([+-])[{JS_WS}]*")


def parse_row_formula(src: str) -> list[tuple[int, str]]:
    """Qator formulasi "1 + 2 - 3" → [(1, "1"), (1, "2"), (-1, "3")]"""
    out: list[tuple[int, str]] = []
    sign = 1
    for tok in _FORMULA_SPLIT.split(src):
        t = js_trim(tok)
        if not t:
            continue
        if t == "+":
            sign = 1
        elif t == "-":
            sign = -1
        else:
            out.append((sign, t))
            sign = 1
    return out
