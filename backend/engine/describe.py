"""Qoidani o'qiladigan ifodaga aylantiradi: J1:2/* == J1:1/*"""

from __future__ import annotations

from typing import Any

from .jscompat import js_round

Rule = dict


def _pattern(v: Any) -> str:
    if v is None:
        return "*"
    if isinstance(v, list):
        return v[0] if len(v) == 1 else "{" + ", ".join(v) + "}"
    return v


def _op_sym(op: Any) -> str:
    if op == "a<=b":
        return "a ≤ b"
    if op == "a>=b":
        return "a ≥ b"
    return op if op is not None else "=="


def rule_expression(rule: Rule, code: str) -> str | None:
    t = code
    kind = rule.get("type")
    cols = _pattern(rule.get("columns"))
    rows = _pattern(rule.get("rows"))
    of = ", ".join(rule.get("of") or [])
    if kind == "tree_sum":
        return f"{t}:{rule.get('target')}/* == Σ bolalar({rule.get('target')})/*"
    if kind == "tree_subset":
        return f"{t}:{rule.get('target')}.*/* ≤ {t}:{rule.get('target')}/*"
    if kind == "row_equals":
        return f"{t}:{rule.get('left')}/{cols} == {t}:{rule.get('right')}/{cols}"
    if kind == "row_compare":
        return f"{t}:{rule.get('left')}/{cols} {_op_sym(rule.get('op'))} {t}:{rule.get('right')}/{cols}"
    if kind == "row_sum":
        return f"{t}:{rule.get('target')}/{cols} == Σ({of})/{cols}"
    if kind == "col_equals":
        return f"{t}:{rows}/{rule.get('left')} == {t}:{rows}/{rule.get('right')}"
    if kind == "col_compare":
        return f"{t}:{rows}/{rule.get('left')} {_op_sym(rule.get('op'))} {rule.get('right')}"
    if kind == "col_sum":
        return f"{t}:{rows}/{rule.get('target')} == Σ({of})"
    if kind == "cross_table":
        return f"{rule.get('left')} {_op_sym(rule.get('op'))} {rule.get('right')}"
    if kind == "period_cumulative":
        return f"{t}: yig'ma davr (flow) ≥ har bir chorak"
    if kind == "period_change":
        max_change = rule.get("maxChange")
        pct = js_round((0.1 if max_change is None else max_change) * 100)
        return f"|Δ {rule.get('cell')}| ≤ {pct}% (oldingi davrga nisbatan)"
    if kind == "period_unchanged":
        return f"{rule.get('cell')} ≠ oldingi davr"
    if kind == "conditional_required":
        return f"agar ({rule.get('if')}) → {rule.get('then')} majburiy"
    if kind == "pair_compare":
        return f"{t}:{rows}/* juftlikda {_op_sym(rule.get('op'))}"
    if kind == "value_type":
        return f"butun son: {t}:{rows}/{cols}"
    if kind == "format":
        fmt = rule.get("format")
        if fmt == "url":
            return f"URL formati: {cols}"
        if fmt == "no_composite":
            return f"bitta katak — bitta qiymat: {cols}"
        return f"format {fmt}: {cols}"
    if kind == "required":
        return "majburiy kataklar ≠ bo'sh"
    if kind == "non_negative":
        return "barcha sonlar ≥ 0"
    if kind == "computed_mismatch":
        return "import qilingan jami == formula"
    if kind == "not_empty":
        return "to'ldirilgan kataklar ≥ 1"
    if kind == "min_fill":
        return "to'ldirilgan qatorlar ≥ 50% (yoki oldingi davr darajasida)"
    return None
