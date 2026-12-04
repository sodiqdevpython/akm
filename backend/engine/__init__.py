"""AKM MONITORING — tekshiruv va ball dvigateli (Django'siz sof Python paket).

Frontenddagi TS dvigatel (`frontend/lib/validation`, `lib/scoring`, `lib/kpi`, `lib/aggregation`) ning Python
versiyasi. Natija TS versiyasi bilan AYNAN bir xil bo'lishi shart — bu `fixtures/expected-findings.json` va
`fixtures/golden/engine-parity.json` (TS dvigatel hosil qilgan) bilan tekshiriladi.

QOIDA: bu paket ichida Django, baza yoki tarmoq import qilinmaydi (`engine/tests/test_no_django.py`).

Asosiy kirish nuqtalari:

    from engine import TemplateInput, validate, validate_set, template_score, campaign_score

    res = validate(TemplateInput(template=tpl, values=grid, period="2026-H1"), settings,
                   previous=..., sub_periods=[...], related=[...])
    score = template_score(res.findings, settings, justifications)
"""

from __future__ import annotations

from .aggregation import TEMPLATE_DEFAULT_MEASURE, aggregate_grids, combine_periods
from .autorules import apply_overrides, effective_rules, global_rules, tree_rules
from .context import RuleContext, TemplateData, effective_penalty, finding_stamp, make_finding, val
from .describe import rule_expression
from .expr import ExprError, check_expr, eval_expr, expr_identifiers, is_truthy, parse_expr, resolve_column_ident
from .fill import FillStats, fill_share, fill_stats
from .kpi import KPI_BY_CODE, KPIS, KpiContext, KpiDef, compute_kpis, delta_of, delta_unit_of, kpi_delta, subscription_years
from .model import (
    FlatRow,
    HeaderCell,
    LeafColumn,
    TemplateModel,
    build_header_rows,
    build_leaf_columns,
    build_model,
    cell_kind,
    cell_measure,
    cell_value_type,
    column_label,
    descendants,
    expand_column_pattern,
    flatten_rows,
    match_columns,
    match_rows,
    merge_dynamic_rows,
    row_label,
)
from .periods import (
    Period,
    compare_periods,
    parse_period,
    period_end_index,
    period_short,
    period_title,
    periodicity_of,
    previous_stock_period,
    quarter_key,
    sub_quarters,
    suggest_campaign_title,
)
from .precheck import issues_by_rule, new_issues, precheck_errors, template_precheck
from .pyramid import build_pyramid
from .refactor import rename_template_code
from .refs import CellRef, cell_key, format_ref, is_wildcard, parse_ref, split_cell_key, strip_template
from .resolve import ComputedMismatch, ResolvedGrid, clone_grid, get_value, parse_row_formula, resolve_grid
from .rules import REGISTRY, RULE_TYPE_LABELS, RULE_TYPES, evaluator_for
from .rules.period import period_label
from .scoring import (
    campaign_score,
    justification_state,
    late_days,
    quality_index,
    round1,
    score_impacts,
    score_tone,
    template_score,
    weighted_score,
)
from .validate import (
    RuleError,
    TemplateInput,
    ValidateResult,
    get_model,
    prepare,
    rules_for,
    validate,
    validate_set,
    validate_set_full,
)
from .values import (
    EPS,
    approx_equal,
    format_number,
    format_value,
    is_empty,
    is_na,
    is_numeric_type,
    is_pair,
    looks_composite,
    num,
    parse_input,
    pct_change,
    to_number_or_none,
    value_to_input,
    values_equal,
)

__version__ = "1.0.0"

SEVERITIES: tuple[str, ...] = ("block", "error", "warning", "info")

__all__ = [
    "EPS",
    "KPIS",
    "KPI_BY_CODE",
    "REGISTRY",
    "RULE_TYPES",
    "RULE_TYPE_LABELS",
    "SEVERITIES",
    "TEMPLATE_DEFAULT_MEASURE",
    "CellRef",
    "ComputedMismatch",
    "ExprError",
    "FillStats",
    "FlatRow",
    "HeaderCell",
    "KpiContext",
    "KpiDef",
    "LeafColumn",
    "Period",
    "ResolvedGrid",
    "RuleContext",
    "RuleError",
    "TemplateData",
    "TemplateInput",
    "TemplateModel",
    "ValidateResult",
    "__version__",
    "aggregate_grids",
    "apply_overrides",
    "approx_equal",
    "build_header_rows",
    "build_leaf_columns",
    "build_model",
    "build_pyramid",
    "campaign_score",
    "cell_key",
    "cell_kind",
    "cell_measure",
    "cell_value_type",
    "check_expr",
    "clone_grid",
    "column_label",
    "combine_periods",
    "compare_periods",
    "compute_kpis",
    "delta_of",
    "delta_unit_of",
    "descendants",
    "effective_penalty",
    "effective_rules",
    "eval_expr",
    "evaluator_for",
    "expand_column_pattern",
    "expr_identifiers",
    "fill_share",
    "fill_stats",
    "finding_stamp",
    "flatten_rows",
    "format_number",
    "format_ref",
    "format_value",
    "get_model",
    "get_value",
    "global_rules",
    "is_empty",
    "is_na",
    "is_numeric_type",
    "is_pair",
    "is_truthy",
    "is_wildcard",
    "issues_by_rule",
    "justification_state",
    "kpi_delta",
    "late_days",
    "looks_composite",
    "make_finding",
    "match_columns",
    "match_rows",
    "merge_dynamic_rows",
    "new_issues",
    "num",
    "parse_expr",
    "parse_input",
    "parse_period",
    "parse_ref",
    "parse_row_formula",
    "pct_change",
    "period_end_index",
    "period_label",
    "period_short",
    "period_title",
    "periodicity_of",
    "precheck_errors",
    "prepare",
    "previous_stock_period",
    "quality_index",
    "quarter_key",
    "rename_template_code",
    "resolve_column_ident",
    "resolve_grid",
    "round1",
    "row_label",
    "rule_expression",
    "rules_for",
    "score_impacts",
    "score_tone",
    "split_cell_key",
    "strip_template",
    "sub_quarters",
    "subscription_years",
    "suggest_campaign_title",
    "template_precheck",
    "template_score",
    "to_number_or_none",
    "tree_rules",
    "val",
    "validate",
    "validate_set",
    "validate_set_full",
    "value_to_input",
    "values_equal",
    "weighted_score",
]
