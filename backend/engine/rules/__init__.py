"""Qoida turlari reestri: tur → baholovchi funksiya."""

from __future__ import annotations

from ..context import Rule, RuleEvaluator
from .compare import col_compare_rule, col_equals, cross_table, row_compare_rule, row_equals
from .global_rules import computed_mismatch, min_fill, non_negative, not_empty, numeric_format, required
from .misc import conditional_required, fmt_rule, pair_compare, value_type
from .period import period_change, period_cumulative, period_unchanged
from .sum import col_sum, row_sum, tree_subset, tree_sum

REGISTRY: dict[str, RuleEvaluator] = {
    "tree_sum": tree_sum,
    "tree_subset": tree_subset,
    "row_equals": row_equals,
    "row_sum": row_sum,
    "row_compare": row_compare_rule,
    "col_equals": col_equals,
    "col_sum": col_sum,
    "col_compare": col_compare_rule,
    "cross_table": cross_table,
    "period_cumulative": period_cumulative,
    "period_change": period_change,
    "period_unchanged": period_unchanged,
    "conditional_required": conditional_required,
    "pair_compare": pair_compare,
    "value_type": value_type,
    "format": fmt_rule,
    "required": required,
    "non_negative": non_negative,
    "computed_mismatch": computed_mismatch,
    "not_empty": not_empty,
    "min_fill": min_fill,
}

RULE_TYPES: tuple[str, ...] = tuple(REGISTRY)


def evaluator_for(rule: Rule) -> RuleEvaluator | None:
    # global "sonli format" qoidasi format turi bilan saqlanadi, lekin barcha kataklarni ko'radi
    if rule.get("type") == "format" and rule.get("auto") and rule.get("format") == "no_composite":
        return numeric_format
    return REGISTRY.get(rule.get("type"))  # type: ignore[arg-type]


RULE_TYPE_LABELS: dict[str, str] = {
    "tree_sum": "Σ Yig'indi (daraxt)",
    "tree_subset": '⊂ "Shundan" (daraxt)',
    "row_equals": "Qatorlar tengligi",
    "row_sum": "Qator = qatorlar yig'indisi",
    "row_compare": "Qatorlarni solishtirish (≤ / ≥)",
    "col_equals": "Ustunlar tengligi",
    "col_sum": "Ustun = ustunlar yig'indisi",
    "col_compare": "Ustunlarni solishtirish (≤ / ≥)",
    "cross_table": "Jadvallararo solishtirish",
    "period_cumulative": "Yig'ma davr ≥ chorak (flow)",
    "period_change": "Oldingi davrga nisbatan o'zgarish (stock)",
    "period_unchanged": "O'zgarmagan qiymat",
    "conditional_required": "Shartli majburiy maydon",
    "pair_compare": "Juftlikda a ≤ b",
    "value_type": "Qiymat turi (butun son)",
    "format": "Format (URL, ikki qiymat)",
    "required": "Majburiy katak",
    "non_negative": "Manfiy emas",
    "computed_mismatch": "Hisoblangan qiymat farqi",
    "not_empty": "Bo'sh shakl",
    "min_fill": "Minimal to'ldirilganlik",
}
