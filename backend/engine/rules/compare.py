"""row_equals, row_compare, col_equals, col_compare, cross_table.

Umumiy qoida: ikkala operanddan biri bo'sh / NA bo'lsa qoida ishlamaydi.
"""

from __future__ import annotations

import re
from typing import Any

from ..context import Finding, Rule, RuleContext, make_finding, val
from ..expr import eval_expr, resolve_column_ident
from ..jscompat import is_number
from ..model import cell_kind, match_columns, match_rows
from ..refs import parse_ref
from ..values import EPS, is_pair, num


def compare(op: str, a: float, b: float) -> bool:
    if op == "==":
        return abs(a - b) <= EPS
    if op == "!=":
        return abs(a - b) > EPS
    if op == "<":
        return a < b - EPS
    if op == "<=":
        return a <= b + EPS
    if op == ">":
        return a > b + EPS
    if op == ">=":
        return a >= b - EPS
    # noma'lum operator: shart bajarilmagan hisoblanadi (TS versiyasida ham shunday — topilma chiqadi)
    return False


def compare_values(op: str, a: Any, b: Any) -> bool | None:
    """Sonli yoki juftlik qiymatlarni solishtiradi. Juftlikda har bir komponent alohida.
    None — solishtirib bo'lmaydi (bo'sh / NA / turlar mos emas) → qoida ishlamaydi."""
    na, nb = num(a), num(b)
    if na is not None and nb is not None:
        return compare(op, na, nb)
    if is_pair(a) and is_pair(b):
        parts: list[bool] = []
        if a["a"] is not None and b["a"] is not None:
            parts.append(compare(op, a["a"], b["a"]))
        if a["b"] is not None and b["b"] is not None:
            parts.append(compare(op, a["b"], b["b"]))
        return all(parts) if parts else None
    return None


def _row_compare(op: str, rule: Rule, ctx: RuleContext) -> list[Finding]:
    model = ctx.cur.model
    left, right = rule.get("left"), rule.get("right")
    if not left or not right:
        return []
    out = []
    for c in match_columns(model, rule.get("columns")):
        if cell_kind(model, left, c.path) == "disabled" or cell_kind(model, right, c.path) == "disabled":
            continue
        a = val(ctx.cur, left, c.path)
        b = val(ctx.cur, right, c.path)
        ok = compare_values(op, a, b)
        if ok is None or ok:
            continue
        out.append(
            make_finding(
                rule,
                ctx,
                where=f"{left}/{c.path}",
                cells=[{"row": left, "col": c.path}, {"row": right, "col": c.path}],
                actual=a,
                expected=b,
            )
        )
    return out


def row_equals(rule: Rule, ctx: RuleContext) -> list[Finding]:
    return _row_compare("==", rule, ctx)


def row_compare_rule(rule: Rule, ctx: RuleContext) -> list[Finding]:
    return _row_compare(rule.get("op") or "==", rule, ctx)


def eval_column_operand(ctx: RuleContext, row: str, operand: str) -> Any:
    """Ustun operandi — ustun yo'li yoki ifoda ("plan * 3")."""
    model = ctx.cur.model
    if operand in model.column_by_path:
        return val(ctx.cur, row, operand)

    def exists(p: str) -> bool:
        return p in model.column_by_path

    def lookup(ident: str) -> Any:
        path = resolve_column_ident(ident, "", exists)
        return val(ctx.cur, row, path) if path else None

    v = eval_expr(operand, lookup)
    if is_number(v) or is_pair(v):
        return v
    return None


_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")


def _operand_cols(ctx: RuleContext, operand: str) -> list[str]:
    model = ctx.cur.model
    if operand in model.column_by_path:
        return [operand]
    return [i for i in _IDENT_RE.findall(operand) if i in model.column_by_path]


def _col_compare(op: str, rule: Rule, ctx: RuleContext) -> list[Finding]:
    model = ctx.cur.model
    left, right = rule.get("left"), rule.get("right")
    if not left or not right:
        return []
    involved = [*_operand_cols(ctx, left), *_operand_cols(ctx, right)]
    out = []
    for r in match_rows(model, rule.get("rows")):
        if any(cell_kind(model, r.code, c) == "disabled" for c in involved):
            continue
        a = eval_column_operand(ctx, r.code, left)
        b = eval_column_operand(ctx, r.code, right)
        ok = compare_values(op, a, b)
        if ok is None or ok:
            continue
        out.append(
            make_finding(
                rule,
                ctx,
                where=r.code,
                cells=[{"row": r.code, "col": c} for c in involved],
                actual=a,
                expected=b,
            )
        )
    return out


def col_equals(rule: Rule, ctx: RuleContext) -> list[Finding]:
    return _col_compare("==", rule, ctx)


def col_compare_rule(rule: Rule, ctx: RuleContext) -> list[Finding]:
    return _col_compare(rule.get("op") or "==", rule, ctx)


def cross_table(rule: Rule, ctx: RuleContext) -> list[Finding]:
    """Jadvallararo: masalan J1 dagi fond J9 dagi fondga mos kelishi."""
    left, right = rule.get("left"), rule.get("right")
    if not left or not right:
        return []
    own = ctx.cur.template["code"]
    lref = parse_ref(left, own)
    rref = parse_ref(right, own)
    ld = ctx.related.get(lref.template) if lref.template else ctx.cur
    rd = ctx.related.get(rref.template) if rref.template else ctx.cur
    if ld is None or rd is None or not lref.col or not rref.col:
        return []
    a = val(ld, lref.row, lref.col)
    b = val(rd, rref.row, rref.col)
    ok = compare_values(rule.get("op") or "==", a, b)
    if ok is None or ok:
        return []
    own_ref = lref if lref.template == own else rref if rref.template == own else lref
    return [
        make_finding(
            rule,
            ctx,
            where=f"{own_ref.row}/{own_ref.col}",
            cells=[
                {"template": lref.template or own, "row": lref.row, "col": lref.col},
                {"template": rref.template or own, "row": rref.row, "col": rref.col},
            ],
            actual=a,
            expected=b,
        )
    ]
