"""conditional_required, pair_compare, value_type, format."""

from __future__ import annotations

import re
from typing import Any

from ..context import Finding, Rule, RuleContext, make_finding, val
from ..expr import eval_expr, is_truthy, resolve_column_ident
from ..jscompat import JS_WS, is_integer, js_trim
from ..model import cell_kind, cell_value_type, match_columns, match_rows
from ..values import is_empty, is_na, is_numeric_type, is_pair, looks_composite, num


def conditional_required(rule: Rule, ctx: RuleContext) -> list[Finding]:
    """Shart bajarilsa maydon majburiy. "then" — "link" yoki "a|b" (biri yetarli).
    Qo'llanish sohasi — barg qatorlar: guruh qatorining mazmuni uning bolalarida yoziladi."""
    model = ctx.cur.model
    cond_src, then = rule.get("if"), rule.get("then")
    if not cond_src or not then:
        return []
    targets = [js_trim(s) for s in then.split("|")]

    def exists(p: str) -> bool:
        return p in model.column_by_path

    attachments = ctx.cur.attachments or []
    out = []
    for r in match_rows(model, rule.get("rows"), leaf_only=True):
        live = [t for t in targets if cell_kind(model, r.code, t) != "disabled"]
        if not live:
            continue

        def lookup(ident: str, _row: str = r.code) -> Any:
            p = resolve_column_ident(ident, "", exists)
            return val(ctx.cur, _row, p) if p else None

        if not is_truthy(eval_expr(cond_src, lookup)):
            continue

        def filled(t: str, _row: str = r.code) -> bool:
            if not is_empty(val(ctx.cur, _row, t)):
                return True
            col = model.column_by_path.get(t)
            if col is not None and col.value_type == "file":
                return any(a.get("rowCode") == _row for a in attachments)
            return False

        if any(filled(t) for t in live):
            continue
        out.append(
            make_finding(
                rule,
                ctx,
                where=f"{r.code}/{live[0]}",
                cells=[{"row": r.code, "col": t} for t in live],
                actual=None,
                expected=None,
            )
        )
    return out


def pair_compare(rule: Rule, ctx: RuleContext) -> list[Finding]:
    """Juftlikda a ≤ b (masalan J3 "7/64": qo'llanma ≤ adabiyot)."""
    model = ctx.cur.model
    out = []
    cols = match_columns(model, rule.get("columns"))
    for r in match_rows(model, rule.get("rows")):
        for c in cols:
            v = val(ctx.cur, r.code, c.path)
            if not is_pair(v) or v["a"] is None or v["b"] is None:
                continue
            ok = v["a"] >= v["b"] if rule.get("op") == "a>=b" else v["a"] <= v["b"]
            if ok:
                continue
            out.append(
                make_finding(
                    rule,
                    ctx,
                    where=f"{r.code}/{c.path}",
                    cells=[{"row": r.code, "col": c.path}],
                    actual=v["a"],
                    expected=v["b"],
                )
            )
    return out


def value_type(rule: Rule, ctx: RuleContext) -> list[Finding]:
    """Butun son bo'lishi shart bo'lgan kataklar."""
    model = ctx.cur.model
    out = []
    cols = match_columns(model, rule.get("columns"))
    want_integer = bool(rule.get("integer"))
    for r in match_rows(model, rule.get("rows")):
        for c in cols:
            if cell_kind(model, r.code, c.path) == "disabled":
                continue
            v = val(ctx.cur, r.code, c.path)
            nums = [v["a"], v["b"]] if is_pair(v) else [num(v)]
            bad = any(n is not None and want_integer and not is_integer(n) for n in nums)
            if not bad:
                continue
            out.append(
                make_finding(
                    rule,
                    ctx,
                    where=f"{r.code}/{c.path}",
                    cells=[{"row": r.code, "col": c.path}],
                    actual=v,
                    expected=None,
                )
            )
    return out


# /^https?:\/\/[^\s/$.?#][^\s]*\.[^\s]+$/i — re.I ishlatilmaydi: Python'da u "ſ"/"K" kabi belgilarni ham moslaydi
_URL_RE = re.compile(rf"^[hH][tT][tT][pP][sS]?://[^{JS_WS}/$.?#][^{JS_WS}]*\.[^{JS_WS}]+\Z")
_EMAIL_RE = re.compile(rf"^[^{JS_WS}@]+@[^{JS_WS}@]+\.[^{JS_WS}@]+\Z")
_LEADING_SLASHES = re.compile(r"^/+")
_HOST_UPPER = re.compile(r"^https://([A-Z])")


def fmt_rule(rule: Rule, ctx: RuleContext) -> list[Finding]:
    """URL / e-pochta formati; "28/17" kabi ikki qiymatni bitta katakka yozishni taqiqlash."""
    model = ctx.cur.model
    out = []
    cols = match_columns(model, rule.get("columns"))
    kind = rule.get("format")
    for r in match_rows(model, rule.get("rows")):
        row_values = ctx.cur.raw.get(r.code) or {}
        for c in cols:
            if cell_kind(model, r.code, c.path) == "disabled":
                continue
            raw = row_values.get(c.path)
            if not isinstance(raw, str) or is_na(raw) or is_empty(raw):
                continue
            where = f"{r.code}/{c.path}"
            cells = [{"row": r.code, "col": c.path}]
            if kind == "url":
                trimmed = js_trim(raw)
                if _URL_RE.match(trimmed):
                    continue
                fixed = "https://" + _LEADING_SLASHES.sub("", trimmed)
                auto_fix = None
                if _URL_RE.match(fixed):
                    value = _HOST_UPPER.sub(lambda m: "https://" + m.group(1).lower(), fixed)
                    auto_fix = {"label": "https:// qo'shish", "patches": [{"row": r.code, "col": c.path, "value": value}]}
                out.append(make_finding(rule, ctx, where=where, cells=cells, actual=raw, expected=None, auto_fix=auto_fix))
            elif kind == "no_composite":
                t = cell_value_type(model, r.code, c.path)
                if not is_numeric_type(t) or t == "pair":
                    continue
                if not looks_composite(raw):
                    continue
                out.append(make_finding(rule, ctx, where=where, cells=cells, actual=raw, expected=None))
            elif kind == "email":
                if _EMAIL_RE.match(js_trim(raw)):
                    continue
                out.append(make_finding(rule, ctx, where=where, cells=cells, actual=raw, expected=None))
    return out
