"""period_cumulative, period_change, period_unchanged.

flow ko'rsatkichlar: yig'ma davr (H1, Y) qiymati uning ichidagi har bir chorakdan kichik bo'lmaydi.
stock ko'rsatkichlar: "davr oxiriga holatiga" — oldingi davr bilan solishtiriladi.
"""

from __future__ import annotations

import re
from typing import Any

from ..context import Finding, Rule, RuleContext, make_finding, val
from ..jscompat import is_number, to_fixed
from ..model import cell_kind, cell_measure, match_columns, match_rows
from ..refs import parse_ref
from ..values import format_number, is_pair, js_string, num, pct_change
from .compare import compare

_PERIOD_RE = re.compile(r"^([0-9]{4})-(Q|H|Y)([0-9])?\Z")


def period_label(p: str | None) -> str:
    if not p:
        return ""
    m = _PERIOD_RE.match(p)
    if not m:
        return p
    if m.group(2) == "Q":
        return f"{m.group(3) if m.group(3) is not None else 'undefined'}-chorak"
    if m.group(2) == "H":
        return "yarim yillik" if m.group(3) == "1" else "2-yarim yillik"
    return "yillik"


def _ge(a: Any, b: Any) -> bool | None:
    na, nb = num(a), num(b)
    if na is not None and nb is not None:
        return compare(">=", na, nb)
    if is_pair(a) and is_pair(b):
        parts: list[bool] = []
        if a["a"] is not None and b["a"] is not None:
            parts.append(compare(">=", a["a"], b["a"]))
        if a["b"] is not None and b["b"] is not None:
            parts.append(compare(">=", a["b"], b["b"]))
        return all(parts) if parts else None
    return None


def _fmt(v: Any) -> str:
    if is_number(v):
        return format_number(v)
    if is_pair(v):
        a, b = v["a"], v["b"]
        return f"{'' if a is None else js_string(a)}/{'' if b is None else js_string(b)}"
    return "" if v is None else js_string(v)


def period_cumulative(rule: Rule, ctx: RuleContext) -> list[Finding]:
    if not ctx.sub_periods:
        return []
    model = ctx.cur.model
    cols = match_columns(model, rule.get("columns"))
    rows_pattern = rule.get("rows")
    has_rows = rows_pattern is not None and rows_pattern != ""
    rows = match_rows(model, rows_pattern) if has_rows else [r for r in model.rows if not r.is_auto]
    out = []
    for r in rows:
        for c in cols:
            if cell_measure(model, r.code, c.path) != "flow":
                continue
            if cell_kind(model, r.code, c.path) == "disabled":
                continue
            cur = val(ctx.cur, r.code, c.path)
            for sub in ctx.sub_periods:
                q = val(sub, r.code, c.path)
                ok = _ge(cur, q)
                if ok is None or ok:
                    continue
                out.append(
                    make_finding(
                        rule,
                        ctx,
                        where=f"{r.code}/{c.path}",
                        cells=[{"row": r.code, "col": c.path}],
                        actual=cur,
                        expected=q,
                        message=(
                            f"{rule.get('message')}: {period_label(ctx.cur.period)} {_fmt(cur)} < {period_label(sub.period)} {_fmt(q)}"
                        ),
                    )
                )
    return out


def _cells_of(rule: Rule, ctx: RuleContext) -> list[tuple[str, str]]:
    model = ctx.cur.model
    cell = rule.get("cell")
    if not cell:
        return []
    ref = parse_ref(cell, model.code)
    rows = [r for r in model.rows if not r.is_auto] if ref.row == "*" else match_rows(model, ref.row)
    cols = match_columns(model, ref.col if ref.col is not None else "*")
    return [(r.code, c.path) for r in rows for c in cols if cell_kind(model, r.code, c.path) != "disabled"]


def period_change(rule: Rule, ctx: RuleContext) -> list[Finding]:
    """Oldingi davrga nisbatan keskin o'zgarish (±maxChange)."""
    if ctx.prev is None:
        return []
    max_change = rule.get("maxChange")
    if max_change is None:
        max_change = 0.1
    out = []
    for row, col in _cells_of(rule, ctx):
        cur = num(val(ctx.cur, row, col))
        prev = num(val(ctx.prev, row, col))
        if cur is None or prev is None:
            continue
        ch = pct_change(cur, prev)
        if ch is None or abs(ch) <= max_change + 1e-9:
            continue
        pct = to_fixed(ch * 100, 1).replace(".", ",", 1)
        out.append(
            make_finding(
                rule,
                ctx,
                where=f"{row}/{col}",
                cells=[{"row": row, "col": col}],
                actual=cur,
                expected=prev,
                message=(f"{rule.get('message')} ({'+' if ch > 0 else ''}{pct}%: {format_number(prev)} → {format_number(cur)})"),
            )
        )
    return out


def period_unchanged(rule: Rule, ctx: RuleContext) -> list[Finding]:
    """Qiymat oldingi davrdagidan umuman o'zgarmagan (nol bo'lmagan holda)."""
    if ctx.prev is None:
        return []
    out = []
    for row, col in _cells_of(rule, ctx):
        cur = num(val(ctx.cur, row, col))
        prev = num(val(ctx.prev, row, col))
        if cur is None or prev is None or cur == 0:
            continue
        if cur != prev:
            continue
        out.append(make_finding(rule, ctx, where=f"{row}/{col}", cells=[{"row": row, "col": col}], actual=cur, expected=prev))
    return out
