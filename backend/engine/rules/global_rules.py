"""Global qoidalar — har bir shablonga avtomatik qo'llanadi:

required          — majburiy katak bo'sh (None); ball alohida "to'liqlik" savatida
non_negative      — manfiy son
format (raqam)    — sonli katakka matn / "28/17" kiritilgan (bloklovchi)
computed_mismatch — import qilingan qiymat formula natijasidan farq qiladi (ma'lumot)
not_empty         — shakl umuman bo'sh: birorta ko'rsatkich kiritilmagan (bloklovchi)
min_fill          — ko'rsatkich qatorlarining yarmidan kami to'ldirilgan VA oldingi davrdagidan
                    ikki barobardan ko'proq kam (ogohlantirish — izoh bilan asoslash mumkin)
"""

from __future__ import annotations

import math

from ..context import Finding, Rule, RuleContext, make_finding
from ..fill import fill_stats
from ..jscompat import is_number, js_items, js_round
from ..model import cell_kind, cell_value_type
from ..values import format_value, is_empty, is_na, is_numeric_type, looks_composite


def required(rule: Rule, ctx: RuleContext) -> list[Finding]:
    model = ctx.cur.model
    req_cols = [c for c in model.leaf_columns if c.required]
    if not req_cols:
        return []
    out = []
    for r in model.rows:
        if r.is_auto or r.is_formula:
            continue
        row_values = ctx.cur.raw.get(r.code) or {}
        for c in req_cols:
            if cell_kind(model, r.code, c.path) != "input":
                continue
            if not is_empty(row_values.get(c.path)):
                continue
            out.append(
                make_finding(
                    rule,
                    ctx,
                    where=f"{r.code}/{c.path}",
                    cells=[{"row": r.code, "col": c.path}],
                    actual=None,
                    expected=None,
                )
            )
    return out


def _lt0(x: object) -> bool:
    return is_number(x) and x < 0  # type: ignore[operator]


def non_negative(rule: Rule, ctx: RuleContext) -> list[Finding]:
    model = ctx.cur.model
    out = []
    for row, cols in js_items(ctx.cur.raw):
        for col, v in js_items(cols):
            neg = _lt0(v) or (isinstance(v, dict) and (_lt0(v.get("a")) or _lt0(v.get("b"))))
            if not neg:
                continue
            if row not in model.row_by_code or col not in model.column_by_path:
                continue
            out.append(make_finding(rule, ctx, where=f"{row}/{col}", cells=[{"row": row, "col": col}], actual=v, expected=0))
    return out


def numeric_format(rule: Rule, ctx: RuleContext) -> list[Finding]:
    model = ctx.cur.model
    out = []
    for row, cols in js_items(ctx.cur.raw):
        for col, v in js_items(cols):
            if not isinstance(v, str) or is_na(v) or is_empty(v):
                continue
            if row not in model.row_by_code or col not in model.column_by_path:
                continue
            t = cell_value_type(model, row, col)
            if not is_numeric_type(t) or t == "pair":
                continue
            if cell_kind(model, row, col) == "disabled":
                continue
            message = (
                f"Bitta katakka \"{v}\" ko'rinishida ikki qiymat yozilgan — gazeta va jurnalni (ikki ko'rsatkichni) alohida kiriting"
                if looks_composite(v)
                else f'Sonli katakka matn kiritilgan: "{v}"'
            )
            out.append(
                make_finding(
                    rule,
                    ctx,
                    where=f"{row}/{col}",
                    cells=[{"row": row, "col": col}],
                    actual=v,
                    expected=None,
                    message=message,
                )
            )
    return out


def computed_mismatch(rule: Rule, ctx: RuleContext) -> list[Finding]:
    return [
        make_finding(
            rule,
            ctx,
            where=f"{m.row}/{m.col}",
            cells=[{"row": m.row, "col": m.col}],
            actual=m.computed,
            expected=m.stored,
            message=f"{rule.get('message')}: hisoblangan {format_value(m.computed)}, kiritilgan {format_value(m.stored)}",
        )
        for m in ctx.cur.grid.mismatches
    ]


def not_empty(rule: Rule, ctx: RuleContext) -> list[Finding]:
    s = fill_stats(ctx.cur.model, ctx.cur.raw)
    if not s.cells or s.filled_cells > 0:
        return []
    return [
        make_finding(
            rule,
            ctx,
            where="*",
            cells=[s.first_cell] if s.first_cell else [],
            actual=0,
            expected=1,
            message=rule.get("message"),
        )
    ]


#: Qatorlarning shu ulushidan kami to'ldirilsa — ogohlantirish (agar oldingi davrda ham shunday bo'lmagan bo'lsa)
MIN_FILL_SHARE = 0.5
#: Oldingi davrga nisbatan shuncha martadan ko'p kamaygan bo'lsa — "ancha kam"
MIN_FILL_VS_PREV = 0.5


def min_fill(rule: Rule, ctx: RuleContext) -> list[Finding]:
    s = fill_stats(ctx.cur.model, ctx.cur.raw)
    # bo'sh shakl — not_empty qoidasi (bloklovchi) ushlaydi
    if not s.rows or s.filled_cells == 0:
        return []
    need = math.ceil(s.rows * MIN_FILL_SHARE)
    if s.filled_rows >= need:
        return []
    # shakl tabiatan siyrak bo'lishi mumkin (masalan, faqat Telegram kanali bor tashkilot):
    # oldingi davrda ham shuncha to'ldirilgan bo'lsa — ogohlantirilmaydi.
    # Oldingi davr bo'lmasa (birinchi hisobot) — solishtirish asosi yo'q, faqat bo'sh shakl bloklanadi.
    prev = fill_stats(ctx.prev.model, ctx.prev.raw) if ctx.prev else None
    if prev is None or prev.filled_rows == 0 or s.filled_rows >= math.ceil(prev.filled_rows * MIN_FILL_VS_PREV):
        return []
    pct = js_round((s.filled_rows / s.rows) * 100)
    tail = f" (oldingi davrda {prev.filled_rows} ta)"
    return [
        make_finding(
            rule,
            ctx,
            where="*",
            cells=[],
            actual=s.filled_rows,
            expected=need,
            message=(
                f"Shakl kam to'ldirilgan: {s.rows} ta ko'rsatkich qatoridan {s.filled_rows} tasi kiritilgan "
                f"({pct}%){tail}. Kamida {need} tasini to'ldiring yoki izoh bilan asoslang"
            ),
        )
    ]
