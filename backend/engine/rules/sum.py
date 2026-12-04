"""row_sum, col_sum, tree_sum (Σ), tree_subset ("shundan").

Bo'sh qiymatlar:
  • nishon (ota/target) bo'sh bo'lsa — qoida ishlamaydi;
  • aniq nomlangan operand bo'sh bo'lsa — ishlamaydi (masalan J6 "amaldagi.stavka" hali to'ldirilmagan);
  • guruh (wildcard "toifa.*" yoki daraxt bolalari) ichidagi bo'sh kataklar 0 deb olinadi,
    hammasi bo'sh bo'lsa — ishlamaydi.
"""

from __future__ import annotations

from typing import Any

from ..context import Finding, Rule, RuleContext, make_finding, val
from ..jscompat import canon, round6
from ..model import LeafColumn, TemplateModel, cell_kind, expand_column_pattern, match_columns, match_rows
from ..refs import is_wildcard
from ..values import approx_equal, format_number, is_numeric_type, num
from .compare import compare


def group_sum(values: list[Any]) -> float | None:
    found = False
    s = 0.0
    for v in values:
        n = num(v)
        if n is not None:
            found = True
            s += n
    return round6(s) if found else None


def _numeric_cols(model: TemplateModel, pattern: Any) -> list[LeafColumn]:
    return [c for c in match_columns(model, pattern) if is_numeric_type(c.value_type) and c.value_type != "pair"]


def row_sum(rule: Rule, ctx: RuleContext) -> list[Finding]:
    model = ctx.cur.model
    target, of = rule.get("target"), rule.get("of")
    if not target or not of:
        return []
    out = []
    for c in _numeric_cols(model, rule.get("columns")):
        if cell_kind(model, target, c.path) == "disabled":
            continue
        t = num(val(ctx.cur, target, c.path))
        if t is None:
            continue
        parts = [num(val(ctx.cur, r, c.path)) for r in of]
        if any(p is None for p in parts):
            continue
        s = 0.0
        for p in parts:
            s += p  # type: ignore[operator]
        if approx_equal(t, s):
            continue
        expected = canon(round6(s))
        out.append(
            make_finding(
                rule,
                ctx,
                where=f"{target}/{c.path}",
                cells=[{"row": r, "col": c.path} for r in [target, *of]],
                actual=t,
                expected=expected,
                auto_fix={
                    "label": f"Yig'indini qo'yish ({format_number(s)})",
                    "patches": [{"row": target, "col": c.path, "value": expected}],
                },
            )
        )
    return out


def col_sum(rule: Rule, ctx: RuleContext) -> list[Finding]:
    model = ctx.cur.model
    target, of = rule.get("target"), rule.get("of")
    if not target or not of:
        return []
    out = []
    for r in match_rows(model, rule.get("rows")):
        if cell_kind(model, r.code, target) == "disabled":
            continue
        t = num(val(ctx.cur, r.code, target))
        if t is None:
            continue
        s = 0.0
        skip = False
        cols: list[str] = []
        for p in of:
            # "toifa.*" yoki "toifa" (guruh ustun) — guruh barglari yig'indisi
            if is_wildcard(p) or p not in model.column_by_path:
                group = [c.path for c in expand_column_pattern(model, p)]
                cols.extend(group)
                g = group_sum([val(ctx.cur, r.code, c) for c in group])
                if g is None:
                    skip = True
                    break
                s += g
            else:
                cols.append(p)
                v = num(val(ctx.cur, r.code, p))
                if v is None:
                    skip = True
                    break
                s += v
        if skip or approx_equal(t, s):
            continue
        out.append(
            make_finding(
                rule,
                ctx,
                where=r.code,
                cells=[{"row": r.code, "col": c} for c in [target, *cols]],
                actual=t,
                expected=round6(s),
            )
        )
    return out


def tree_sum(rule: Rule, ctx: RuleContext) -> list[Finding]:
    """Daraxt: ota qator (rule.target) = Σ bolalar, har bir barg ustun bo'yicha."""
    model = ctx.cur.model
    target = rule.get("target")
    parent = model.row_by_code.get(target) if isinstance(target, str) and target else None
    if parent is None or not parent.child_codes:
        return []
    out = []
    for c in _numeric_cols(model, rule.get("columns")):
        if c.computed:
            continue  # hisoblanadigan ustunlar barglardan kelib chiqadi — takroriy topilma bermaslik uchun
        if cell_kind(model, parent.code, c.path) == "disabled":
            continue
        p = num(val(ctx.cur, parent.code, c.path))
        if p is None:
            continue
        s = group_sum([val(ctx.cur, cc, c.path) for cc in parent.child_codes])
        if s is None or approx_equal(p, s):
            continue
        out.append(
            make_finding(
                rule,
                ctx,
                where=f"{parent.code}/{c.path}",
                cells=[{"row": r, "col": c.path} for r in [parent.code, *parent.child_codes]],
                actual=p,
                expected=s,
                message=(
                    f"{rule.get('message')}: kiritilgan {format_number(p)}, "
                    f"bolalar yig'indisi {format_number(s)}, farq {format_number(round6(p - s))}"
                ),
                auto_fix={
                    "label": f"Σ ni to'g'rilash ({format_number(s)})",
                    "patches": [{"row": parent.code, "col": c.path, "value": canon(s)}],
                },
            )
        )
    return out


def tree_subset(rule: Rule, ctx: RuleContext) -> list[Finding]:
    """Daraxt: "shundan" — har bir bola ≤ ota."""
    model = ctx.cur.model
    target = rule.get("target")
    parent = model.row_by_code.get(target) if isinstance(target, str) and target else None
    if parent is None:
        return []
    out = []
    for c in _numeric_cols(model, rule.get("columns")):
        if c.computed:
            continue
        p = num(val(ctx.cur, parent.code, c.path))
        if p is None:
            continue
        for cc in parent.child_codes:
            if cell_kind(model, cc, c.path) == "disabled":
                continue
            v = num(val(ctx.cur, cc, c.path))
            if v is None or compare("<=", v, p):
                continue
            out.append(
                make_finding(
                    rule,
                    ctx,
                    where=f"{cc}/{c.path}",
                    cells=[{"row": cc, "col": c.path}, {"row": parent.code, "col": c.path}],
                    actual=v,
                    expected=p,
                    message=f'{rule.get("message")}: "shundan" {format_number(v)} > umumiy {format_number(p)}',
                )
            )
    return out


def sum_status(ctx: RuleContext, parent_code: str, col_path: str) -> dict | None:
    parent = ctx.cur.model.row_by_code.get(parent_code)
    if parent is None:
        return None
    p = num(val(ctx.cur, parent_code, col_path))
    s = group_sum([val(ctx.cur, cc, col_path) for cc in parent.child_codes])
    return {"entered": p, "sum": s}
