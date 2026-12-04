"""Har bir qoida turi (21 ta) uchun alohida testlar: kamida bitta "ishladi" (fires) va bitta "jim" (silent).

Manba — spetsifikatsiya: `frontend/lib/validation/rules/*.ts` (qoida semantikasi), `autoRules.ts`, `context.ts`,
DRF-BACKEND-REJA.md 4.1 ("Bo'sh qiymat qoidalari") va LOYIHA-HAQIDA.md 7-bo'lim. Kutilgan qiymatlar qo'lda hisoblangan.

Nomlash qoidasi (oxiridagi meta-test tekshiradi): `test_<qoida_turi>_fires…` va `test_<qoida_turi>_silent…`.

Shablonlar kichik: sukut bo'yicha 2 sonli ustun (a, b) va bir nechta qator; kod — T1.
"""

from __future__ import annotations

import sys
from typing import Any

import pytest

from engine import RULE_TYPES, TemplateInput, period_label, template_score, validate, validate_set

from ._helpers import H1, col, default_settings, inp, make_template, of_rule, of_type, row, rule, run, seed_input

SETTINGS = default_settings()

EMPTIES = [None, "NA"]  # kiritilmagan va "tatbiq etilmaydi"


def tree_tpl(relation: str = "sum", *, rules: list[dict] | None = None, **parent_extra: Any) -> dict:
    """1 «Jami» → 1.1, 1.2 (munosabat: relation); 2 — alohida qator. Ustunlar: a, b."""
    parent = row("1", "Jami", [row("1.1", "Birinchi"), row("1.2", "Ikkinchi")], childrenRelation=relation, **parent_extra)
    return make_template(rows=[parent, row("2", "Boshqa")], rules=rules)


def only(findings: list[dict]) -> dict:
    assert len(findings) == 1, f"bitta topilma kutilgan edi, keldi: {[f['key'] for f in findings]}"
    return findings[0]


def nums(f: dict) -> tuple:
    return f["actual"], f["expected"], f["diff"]


# ═════════════════════════ tree_sum (daraxt: ota = Σ bolalar) ═════════════════════════


def test_tree_sum_fires_when_parent_differs_from_children_sum():
    f = run(tree_tpl("sum"), {"1": {"a": 10, "b": 5}, "1.1": {"a": 3, "b": 2}, "1.2": {"a": 4, "b": 3}})
    hit = only(f)  # b ustuni mos (5 = 2 + 3), faqat a
    assert hit["ruleId"] == "T1-AUTO-SUM-1"
    assert hit["ruleType"] == "tree_sum"
    assert hit["key"] == "T1-AUTO-SUM-1@1/a"
    assert hit["templateCode"] == "T1"
    assert hit["where"] == "1/a"
    assert (hit["severity"], hit["penalty"]) == ("error", 5)
    assert nums(hit) == (10, 7, 3)
    assert hit["cells"] == ["T1:1/a", "T1:1.1/a", "T1:1.2/a"]
    assert hit["auto"] is True
    assert hit["message"] == "\"1. Jami\" bolalar yig'indisiga teng emas: kiritilgan 10, bolalar yig'indisi 7, farq 3"
    assert hit["autoFix"] == {"label": "Σ ni to'g'rilash (7)", "patches": [{"row": "1", "col": "a", "value": 7}]}


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"1": {"a": 7}, "1.1": {"a": 3}, "1.2": {"a": 4}}, id="teng"),
        pytest.param({"1": {"a": None}, "1.1": {"a": 3}, "1.2": {"a": 4}}, id="ota-bo'sh"),
        pytest.param({"1": {"a": "NA"}, "1.1": {"a": 3}, "1.2": {"a": 4}}, id="ota-NA"),
        pytest.param({"1": {"a": 10}}, id="bolalar-hammasi-bo'sh"),
        pytest.param({"1": {"a": 10}, "1.1": {"a": None}, "1.2": {"a": "NA"}}, id="bolalar-bo'sh-va-NA"),
    ],
)
def test_tree_sum_silent(values):
    assert run(tree_tpl("sum"), values) == []


@pytest.mark.parametrize("empty", [*EMPTIES, "missing"])
def test_tree_sum_silent_empty_child_counts_as_zero(empty):
    child = {} if empty == "missing" else {"a": empty}
    assert run(tree_tpl("sum"), {"1": {"a": 3}, "1.1": {"a": 3}, "1.2": child}) == []


def test_tree_sum_fires_empty_child_counts_as_zero():
    hit = only(run(tree_tpl("sum"), {"1": {"a": 5}, "1.1": {"a": 3}, "1.2": {"a": None}}))
    assert hit["ruleId"] == "T1-AUTO-SUM-1"
    assert nums(hit) == (5, 3, 2)


def test_tree_sum_silent_within_tolerance():
    # kasrlar tolerantlik (0.001) bilan solishtiriladi
    assert run(tree_tpl("sum"), {"1": {"a": 0.3}, "1.1": {"a": 0.1}, "1.2": {"a": 0.2}}) == []
    assert run(tree_tpl("sum"), {"1": {"a": 10.0005}, "1.1": {"a": 4}, "1.2": {"a": 6}}) == []


def test_tree_sum_fires_just_outside_tolerance():
    hit = only(run(tree_tpl("sum"), {"1": {"a": 10.002}, "1.1": {"a": 4}, "1.2": {"a": 6}}))
    assert nums(hit) == (10.002, 10, 0.002)


def test_tree_sum_fires_message_formats_numbers_like_frontend():
    # formatNumber: o'nli vergul, manfiy belgisi «−» (U+2212), minglik ajratgich — tor uzilmas bo'shliq (U+202F)
    prefix = '"1. Jami" bolalar yig\'indisiga teng emas: '
    decimal = only(run(tree_tpl("sum"), {"1": {"a": 5.5}, "1.1": {"a": 2}, "1.2": {"a": 3}}))
    assert decimal["message"] == prefix + "kiritilgan 5,5, bolalar yig'indisi 5, farq 0,5"
    negative = only(run(tree_tpl("sum"), {"1": {"a": 4}, "1.1": {"a": 2}, "1.2": {"a": 3}}))
    assert negative["message"] == prefix + "kiritilgan 4, bolalar yig'indisi 5, farq −1"
    assert negative["diff"] == -1
    big = only(run(tree_tpl("sum"), {"1": {"a": 1234567}, "1.1": {"a": 1000000}, "1.2": {"a": 234000}}))
    assert big["message"] == prefix + "kiritilgan 1 234 567, bolalar yig'indisi 1 234 000, farq 567"
    assert big["autoFix"]["label"] == "Σ ni to'g'rilash (1 234 000)"


def test_tree_sum_silent_for_auto_aggregated_parent():
    # aggregateMode: auto — otani tizim hisoblaydi, tree_sum qoidasi yaratilmaydi
    f = run(tree_tpl("sum", aggregateMode="auto"), {"1.1": {"a": 3}, "1.2": {"a": 4}})
    assert f == []


def test_tree_sum_silent_for_text_columns():
    t = tree_tpl("sum")
    t["columns"] = [col("a"), col("izoh", valueType="text")]
    f = run(t, {"1": {"a": 7, "izoh": "jami"}, "1.1": {"a": 3, "izoh": "x"}, "1.2": {"a": 4, "izoh": "y"}})
    assert f == []


def test_tree_sum_fires_for_dynamic_children():
    # AKM qo'shgan dinamik qatorlar ham daraxt qoidasiga kiradi
    t = make_template(rows=[row("1", "Jami", childrenRelation="sum", allowDynamicRows=True), row("2")])
    dyn = {"1": [row("1.d1", "Qo'shilgan 1"), row("1.d2", "Qo'shilgan 2")]}
    f = run(t, {"1": {"a": 10}, "1.d1": {"a": 2}, "1.d2": {"a": 3}}, dynamic_rows=dyn)
    hit = only(f)
    assert hit["ruleId"] == "T1-AUTO-SUM-1"
    assert nums(hit) == (10, 5, 5)
    assert hit["cells"] == ["T1:1/a", "T1:1.d1/a", "T1:1.d2/a"]


# ═════════════════════════ tree_subset (daraxt: "shundan" ≤ ota) ═════════════════════════


def test_tree_subset_fires_when_child_exceeds_parent():
    hit = only(run(tree_tpl("subset"), {"1": {"a": 10}, "1.1": {"a": 12}, "1.2": {"a": 4}}))
    assert hit["ruleId"] == "T1-AUTO-SUB-1"
    assert hit["ruleType"] == "tree_subset"
    assert hit["where"] == "1.1/a"
    assert (hit["severity"], hit["penalty"]) == ("error", 5)
    assert nums(hit) == (12, 10, 2)
    assert hit["cells"] == ["T1:1.1/a", "T1:1/a"]
    assert hit["auto"] is True
    assert hit["message"] == '"Shundan" qatori "1. Jami" dan oshmasligi kerak: "shundan" 12 > umumiy 10'
    assert hit.get("autoFix") is None


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"1": {"a": 10}, "1.1": {"a": 6}, "1.2": {"a": 4}}, id="kichik"),
        pytest.param({"1": {"a": 10}, "1.1": {"a": 10}, "1.2": {"a": 0}}, id="teng"),
        pytest.param({"1": {"a": 10}, "1.1": {"a": 8}, "1.2": {"a": 9}}, id="yig'indi-katta-lekin-har-biri-kichik"),
        pytest.param({"1": {"a": None}, "1.1": {"a": 12}, "1.2": {"a": 4}}, id="ota-bo'sh"),
        pytest.param({"1": {"a": "NA"}, "1.1": {"a": 12}, "1.2": {"a": 4}}, id="ota-NA"),
        pytest.param({"1": {"a": 10}, "1.1": {"a": None}, "1.2": {"a": "NA"}}, id="bolalar-bo'sh"),
        pytest.param({"1": {"a": 10}, "1.1": {"a": 10.0005}}, id="tolerantlik"),
    ],
)
def test_tree_subset_silent(values):
    assert run(tree_tpl("subset"), values) == []


def test_tree_subset_fires_once_per_offending_child_and_column():
    f = run(tree_tpl("subset"), {"1": {"a": 10, "b": 1}, "1.1": {"a": 11, "b": 2}, "1.2": {"a": 12, "b": 1}})
    assert sorted(x["where"] for x in f) == ["1.1/a", "1.1/b", "1.2/a"]
    assert {x["ruleId"] for x in f} == {"T1-AUTO-SUB-1"}


def test_tree_none_relation_creates_no_tree_rules():
    f = run(tree_tpl("none"), {"1": {"a": 1}, "1.1": {"a": 50}, "1.2": {"a": 60}})
    assert f == []


# ═════════════════════════ row_equals (qatorlar tengligi) ═════════════════════════

ROW_EQ = rule("T1-R01", "row_equals", left="1", right="2", columns="*", message="1-qator 2-qatorga teng emas")


def test_row_equals_fires_per_differing_column():
    f = run(make_template(rules=[ROW_EQ]), {"1": {"a": 5, "b": 7}, "2": {"a": 5, "b": 9}})
    hit = only(f)
    assert hit["ruleId"] == "T1-R01"
    assert hit["ruleType"] == "row_equals"
    assert hit["key"] == "T1-R01@1/b"
    assert hit["where"] == "1/b"
    assert nums(hit) == (7, 9, -2)
    assert hit["cells"] == ["T1:1/b", "T1:2/b"]
    assert hit["message"] == "1-qator 2-qatorga teng emas"
    assert (hit["severity"], hit["penalty"]) == ("error", 5)
    assert not hit.get("auto")


def test_row_equals_silent_when_equal_or_within_tolerance():
    t = make_template(rules=[ROW_EQ])
    assert run(t, {"1": {"a": 5, "b": 7}, "2": {"a": 5, "b": 7}}) == []
    assert run(t, {"1": {"a": 5.0004}, "2": {"a": 5}}) == []


def test_row_equals_silent_outside_listed_columns():
    t = make_template(rules=[{**ROW_EQ, "columns": ["a"]}])
    assert run(t, {"1": {"a": 5, "b": 7}, "2": {"a": 5, "b": 9}}) == []


def test_row_equals_silent_for_disabled_cell():
    t = make_template(rules=[ROW_EQ], disabledCells=["1/b"])
    assert of_rule(run(t, {"1": {"a": 5, "b": 7}, "2": {"a": 5, "b": 9}}), "T1-R01") == []


def test_row_equals_fires_for_pair_component():
    t = make_template(columns=[col("p", valueType="pair")], rules=[ROW_EQ])
    f = run(t, {"1": {"p": {"a": 7, "b": 64}}, "2": {"p": {"a": 7, "b": 60}}})
    hit = only(f)
    assert hit["where"] == "1/p"
    assert hit["actual"] == {"a": 7, "b": 64}
    assert hit["expected"] == {"a": 7, "b": 60}
    assert hit["diff"] is None


def test_row_equals_fires_from_must_equal_row_auto_rule():
    t = make_template(rows=[row("1", "Umumiy"), row("2", "Sohalar", mustEqualRow="1")])
    hit = only(run(t, {"1": {"a": 5}, "2": {"a": 6}}))
    assert hit["ruleId"] == "T1-AUTO-EQ-2"
    assert hit["ruleType"] == "row_equals"
    assert hit["where"] == "2/a"
    assert nums(hit) == (6, 5, 1)
    assert hit["auto"] is True
    assert hit["message"] == '"2. Sohalar" 1-qatorga teng bo\'lishi kerak'


def test_row_equals_silent_auto_rule_not_duplicated_when_written_explicitly():
    t = make_template(rows=[row("1"), row("2", mustEqualRow="1")], rules=[ROW_EQ])
    f = run(t, {"1": {"a": 5}, "2": {"a": 6}})
    assert [x["ruleId"] for x in f] == ["T1-R01"]


# ═════════════════════════ row_sum (qator = qatorlar yig'indisi) ═════════════════════════

ROW_SUM = rule("T1-R01", "row_sum", target="3", of=["1", "2"], columns="*")


def test_row_sum_fires_when_target_differs_from_sum():
    f = run(make_template(rules=[ROW_SUM]), {"1": {"a": 2, "b": 1}, "2": {"a": 3, "b": 1}, "3": {"a": 6, "b": 2}})
    hit = only(f)
    assert hit["ruleType"] == "row_sum"
    assert hit["where"] == "3/a"
    assert nums(hit) == (6, 5, 1)
    assert hit["cells"] == ["T1:3/a", "T1:1/a", "T1:2/a"]
    assert hit["autoFix"] == {"label": "Yig'indini qo'yish (5)", "patches": [{"row": "3", "col": "a", "value": 5}]}


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"1": {"a": 2}, "2": {"a": 3}, "3": {"a": 5}}, id="teng"),
        pytest.param({"1": {"a": 2}, "2": {"a": 3}, "3": {"a": None}}, id="nishon-bo'sh"),
        pytest.param({"1": {"a": 2}, "2": {"a": 3}, "3": {"a": "NA"}}, id="nishon-NA"),
        pytest.param({"1": {"a": 2}, "2": {"a": None}, "3": {"a": 6}}, id="aniq-operand-bo'sh"),
        pytest.param({"1": {"a": 2}, "2": {"a": "NA"}, "3": {"a": 6}}, id="aniq-operand-NA"),
        pytest.param({"1": {"a": 0.1}, "2": {"a": 0.2}, "3": {"a": 0.3}}, id="kasr-tolerantlik"),
    ],
)
def test_row_sum_silent(values):
    # aniq nomlangan operand bo'sh bo'lsa qoida ishlamaydi (guruhdan farqli)
    assert run(make_template(rules=[ROW_SUM]), values) == []


# ═════════════════════════ row_compare (qatorlarni solishtirish) ═════════════════════════


def row_cmp(op: str | None = "<=", **extra: Any) -> dict:
    r = rule("T1-R01", "row_compare", left="1", right="2", columns="*", **extra)
    if op is not None:
        r["op"] = op
    return r


def test_row_compare_fires_when_relation_violated():
    f = run(make_template(rules=[row_cmp("<=")]), {"1": {"a": 5, "b": 1}, "2": {"a": 3, "b": 1}})
    hit = only(f)
    assert hit["ruleType"] == "row_compare"
    assert hit["where"] == "1/a"
    assert nums(hit) == (5, 3, 2)
    assert hit["cells"] == ["T1:1/a", "T1:2/a"]


def test_row_compare_silent_when_relation_holds():
    t = make_template(rules=[row_cmp("<=")])
    assert run(t, {"1": {"a": 3}, "2": {"a": 5}}) == []
    assert run(t, {"1": {"a": 5}, "2": {"a": 5}}) == []


@pytest.mark.parametrize(
    ("op", "left", "right", "fires"),
    [
        ("==", 5, 5, False),
        ("==", 5, 6, True),
        ("!=", 5, 5, True),
        ("!=", 5, 6, False),
        ("<", 4, 5, False),
        ("<", 5, 5, True),
        ("<=", 5, 5, False),
        ("<=", 6, 5, True),
        (">", 6, 5, False),
        (">", 5, 5, True),
        (">=", 5, 5, False),
        (">=", 4, 5, True),
    ],
)
def test_row_compare_fires_only_when_operator_is_violated(op, left, right, fires):
    f = of_rule(run(make_template(rules=[row_cmp(op)]), {"1": {"a": left}, "2": {"a": right}}), "T1-R01")
    assert bool(f) is fires


def test_row_compare_fires_with_default_operator_equals():
    t = make_template(rules=[row_cmp(None)])
    assert len(run(t, {"1": {"a": 5}, "2": {"a": 6}})) == 1
    assert run(t, {"1": {"a": 5}, "2": {"a": 5}}) == []


# ═════════════════════════ col_equals (ustunlar tengligi) ═════════════════════════

COL_EQ = rule("T1-R01", "col_equals", left="a", right="b", rows="*")


def test_col_equals_fires_per_differing_row():
    f = run(make_template(rules=[COL_EQ]), {"1": {"a": 5, "b": 5}, "2": {"a": 5, "b": 6}})
    hit = only(f)
    assert hit["ruleType"] == "col_equals"
    assert hit["key"] == "T1-R01@2"
    assert hit["where"] == "2"
    assert nums(hit) == (5, 6, -1)
    assert hit["cells"] == ["T1:2/a", "T1:2/b"]


def test_col_equals_silent_when_equal_or_row_not_listed():
    assert run(make_template(rules=[COL_EQ]), {"1": {"a": 5, "b": 5}, "2": {"a": 0, "b": 0}}) == []
    listed = make_template(rules=[{**COL_EQ, "rows": ["1"]}])
    assert run(listed, {"1": {"a": 5, "b": 5}, "2": {"a": 5, "b": 6}}) == []


def test_col_equals_fires_with_expression_operand():
    t = make_template(rules=[{**COL_EQ, "right": "b * 2"}])
    f = run(t, {"1": {"a": 10, "b": 5}, "2": {"a": 10, "b": 6}})
    hit = only(f)
    assert hit["where"] == "2"
    assert nums(hit) == (10, 12, -2)


def test_col_equals_silent_for_auto_aggregated_row_under_wildcard():
    # "*" — tizim yig'adigan (auto) qatorlar tekshirilmaydi: ular bolalar hosilasi, takroriy topilma bo'lardi
    t = tree_tpl("sum", rules=[COL_EQ], aggregateMode="auto")
    f = of_rule(run(t, {"1.1": {"a": 5, "b": 6}, "1.2": {"a": 1, "b": 1}}), "T1-R01")
    assert [x["where"] for x in f] == ["1.1"]


# ═════════════════════════ col_sum (ustun = ustunlar yig'indisi) ═════════════════════════

GROUP_COLUMNS = [col("jami"), col("g", children=[col("x"), col("y")])]


def col_sum_tpl(of: list[str]) -> dict:
    return make_template(columns=GROUP_COLUMNS, rules=[rule("T1-R01", "col_sum", target="jami", of=of, rows="*")])


@pytest.mark.parametrize("of", [["g.*"], ["g"], ["g.x", "g.y"]], ids=["wildcard", "guruh-nomi", "aniq-ustunlar"])
def test_col_sum_fires_when_target_differs_from_sum(of):
    f = run(col_sum_tpl(of), {"1": {"jami": 10, "g.x": 3, "g.y": 4}, "2": {"jami": 7, "g.x": 3, "g.y": 4}})
    hit = only(f)
    assert hit["ruleType"] == "col_sum"
    assert hit["where"] == "1"
    assert nums(hit) == (10, 7, 3)
    assert hit["cells"] == ["T1:1/jami", "T1:1/g.x", "T1:1/g.y"]


@pytest.mark.parametrize(
    "cells",
    [
        pytest.param({"jami": 7, "g.x": 3, "g.y": 4}, id="teng"),
        pytest.param({"jami": None, "g.x": 3, "g.y": 4}, id="nishon-bo'sh"),
        pytest.param({"jami": "NA", "g.x": 3, "g.y": 4}, id="nishon-NA"),
        pytest.param({"jami": 10}, id="guruh-hammasi-bo'sh"),
        pytest.param({"jami": 10, "g.x": None, "g.y": "NA"}, id="guruh-bo'sh-va-NA"),
        pytest.param({"jami": 3, "g.x": 3, "g.y": None}, id="guruhda-bo'sh=0"),
        pytest.param({"jami": 3, "g.x": 3, "g.y": "NA"}, id="guruhda-NA=0"),
    ],
)
def test_col_sum_silent_wildcard_group(cells):
    assert run(col_sum_tpl(["g.*"]), {"1": cells}) == []


def test_col_sum_fires_wildcard_group_empty_counts_as_zero():
    hit = only(run(col_sum_tpl(["g.*"]), {"1": {"jami": 5, "g.x": 3, "g.y": None}}))
    assert nums(hit) == (5, 3, 2)


def test_col_sum_silent_when_explicitly_named_operand_is_empty():
    # aniq nomlangan ustun bo'sh — qoida ishlamaydi (hali to'ldirilmagan), guruhda esa 0 deb olinardi
    assert run(col_sum_tpl(["g.x", "g.y"]), {"1": {"jami": 5, "g.x": 3, "g.y": None}}) == []
    assert run(col_sum_tpl(["g.x", "g.y"]), {"1": {"jami": 5, "g.x": 3, "g.y": "NA"}}) == []


# ═════════════════════════ col_compare (ustunlarni solishtirish) ═════════════════════════


def col_cmp(op: str = "<=", right: str = "b", **extra: Any) -> dict:
    return rule("T1-R01", "col_compare", left="a", op=op, right=right, rows="*", **extra)


def test_col_compare_fires_when_relation_violated():
    f = run(make_template(rules=[col_cmp("<=")]), {"1": {"a": 7, "b": 5}, "2": {"a": 5, "b": 7}})
    hit = only(f)
    assert hit["ruleType"] == "col_compare"
    assert hit["where"] == "1"
    assert nums(hit) == (7, 5, 2)
    assert hit["cells"] == ["T1:1/a", "T1:1/b"]


def test_col_compare_silent_when_relation_holds():
    assert run(make_template(rules=[col_cmp("<=")]), {"1": {"a": 5, "b": 5}, "2": {"a": 0, "b": 7}}) == []


def test_col_compare_fires_with_expression_operand():
    # IR-R03 kabi: fakt ≤ reja × 3
    t = make_template(rules=[col_cmp("<=", "b * 3")])
    f = run(t, {"1": {"a": 16, "b": 5}, "2": {"a": 15, "b": 5}})
    hit = only(f)
    assert hit["where"] == "1"
    assert nums(hit) == (16, 15, 1)


@pytest.mark.parametrize("empty", EMPTIES)
def test_col_compare_silent_when_expression_operand_is_empty(empty):
    t = make_template(rules=[col_cmp("<=", "b * 3")])
    assert of_rule(run(t, {"1": {"a": 16, "b": empty}}), "T1-R01") == []


def test_col_compare_broken_expression_is_reported_as_rule_error_not_hidden():
    t = make_template(rules=[col_cmp("<=", "b +"), {**ROW_EQ, "id": "T1-R02"}])
    res = validate(inp(t, {"1": {"a": 1, "b": 2}, "2": {"a": 3, "b": 2}}), SETTINGS)
    assert [e.rule_id for e in res.rule_errors] == ["T1-R01"]
    # buzuq qoida boshqa qoidalarni to'xtatmaydi
    assert [f["ruleId"] for f in res.findings] == ["T1-R02"]


# ═════════════════════════ cross_table (jadvallararo) ═════════════════════════


def cross_tpl(left: str = "T1:1/a", right: str = "T2:1/x", op: str | None = "==") -> dict:
    r = rule("T1-R01", "cross_table", left=left, right=right)
    if op is not None:
        r["op"] = op
    return make_template(rules=[r])


def other(x: Any) -> TemplateInput:
    return inp(make_template("T2", columns=[col("x")], rows=[row("1")]), {"1": {"x": x}})


def test_cross_table_fires_when_cells_differ():
    hit = only(run(cross_tpl(), {"1": {"a": 5}}, related=[other(7)]))
    assert hit["ruleType"] == "cross_table"
    assert hit["templateCode"] == "T1"
    assert hit["key"] == "T1-R01@1/a"
    assert hit["where"] == "1/a"
    assert nums(hit) == (5, 7, -2)
    assert hit["cells"] == ["T1:1/a", "T2:1/x"]


def test_cross_table_silent_when_equal_or_other_template_missing():
    assert run(cross_tpl(), {"1": {"a": 7}}, related=[other(7)]) == []
    # boshqa shakl berilmagan — solishtirib bo'lmaydi
    assert run(cross_tpl(), {"1": {"a": 5}}) == []


def test_cross_table_fires_and_points_to_own_cell_when_own_ref_is_on_the_right():
    hit = only(run(cross_tpl("T2:1/x", "T1:1/a", "<="), {"1": {"a": 5}}, related=[other(7)]))
    assert hit["where"] == "1/a"
    assert (hit["actual"], hit["expected"]) == (7, 5)
    assert hit["cells"] == ["T2:1/x", "T1:1/a"]


def test_cross_table_silent_when_operator_holds():
    assert run(cross_tpl(op="<="), {"1": {"a": 5}}, related=[other(7)]) == []
    assert len(run(cross_tpl(op=None), {"1": {"a": 5}}, related=[other(7)])) == 1  # sukut bo'yicha "=="


def test_cross_table_fires_in_validate_set():
    t1 = cross_tpl()
    by_code = validate_set([inp(t1, {"1": {"a": 5}}), other(7)], SETTINGS)
    assert [f["key"] for f in by_code["T1"]] == ["T1-R01@1/a"]
    assert by_code["T2"] == []


# ═════════════════════════ period_cumulative (yig'ma davr ≥ chorak, flow) ═════════════════════════

FLOW_COLUMNS = [col("a", measure="flow"), col("b", measure="stock")]
CUMULATIVE = rule("T1-R01", "period_cumulative", columns="*", message="Yarim yillik < chorak")


def cumulative_tpl() -> dict:
    return make_template(columns=FLOW_COLUMNS, rules=[CUMULATIVE])


def test_period_cumulative_fires_when_half_year_less_than_quarter():
    t = cumulative_tpl()
    q2 = inp(t, {"1": {"a": 8, "b": 9}}, "2026-Q2")
    hit = only(run(t, {"1": {"a": 5, "b": 5}}, period=H1, sub_periods=[q2]))
    assert hit["ruleType"] == "period_cumulative"
    assert hit["where"] == "1/a"  # b — stock, tekshirilmaydi
    assert nums(hit) == (5, 8, -3)
    assert hit["cells"] == ["T1:1/a"]
    assert hit["message"] == "Yarim yillik < chorak: yarim yillik 5 < 2-chorak 8"


@pytest.mark.parametrize(
    ("cur", "quarter"),
    [
        pytest.param(8, 8, id="teng"),
        pytest.param(9, 8, id="katta"),
        pytest.param(None, 8, id="joriy-bo'sh"),
        pytest.param("NA", 8, id="joriy-NA"),
        pytest.param(5, None, id="chorak-bo'sh"),
        pytest.param(5, "NA", id="chorak-NA"),
    ],
)
def test_period_cumulative_silent(cur, quarter):
    t = cumulative_tpl()
    q2 = inp(t, {"1": {"a": quarter, "b": 1}}, "2026-Q2")
    f = run(t, {"1": {"a": cur, "b": 1}}, period=H1, sub_periods=[q2])
    assert of_rule(f, "T1-R01") == []


def test_period_cumulative_silent_without_sub_periods():
    assert run(cumulative_tpl(), {"1": {"a": 5, "b": 5}}, period=H1) == []


def test_period_cumulative_fires_for_flow_rows_when_column_has_no_measure():
    t = make_template(rows=[row("1", measure="flow"), row("2", measure="stock")], rules=[CUMULATIVE])
    q2 = inp(t, {"1": {"a": 8}, "2": {"a": 8}}, "2026-Q2")
    f = run(t, {"1": {"a": 5}, "2": {"a": 5}}, period=H1, sub_periods=[q2])
    assert [x["where"] for x in of_rule(f, "T1-R01")] == ["1/a"]


def test_period_cumulative_fires_once_per_violated_quarter():
    t = cumulative_tpl()
    q1 = inp(t, {"1": {"a": 3}}, "2026-Q1")
    q2 = inp(t, {"1": {"a": 8}}, "2026-Q2")
    q3 = inp(t, {"1": {"a": 9}}, "2026-Q3")
    f = of_rule(run(t, {"1": {"a": 5}}, period="2026-Y", sub_periods=[q1, q2, q3]), "T1-R01")
    assert [x["expected"] for x in f] == [8, 9]
    assert [x["message"] for x in f] == ["Yarim yillik < chorak: yillik 5 < 2-chorak 8", "Yarim yillik < chorak: yillik 5 < 3-chorak 9"]


def test_period_cumulative_period_labels():
    assert period_label("2026-Q3") == "3-chorak"
    assert period_label("2026-H1") == "yarim yillik"
    assert period_label("2026-H2") == "2-yarim yillik"
    assert period_label("2026-Y") == "yillik"
    assert period_label(None) == ""


# ═════════════════════════ period_change (oldingi davrga nisbatan o'zgarish) ═════════════════════════


def change_tpl(cell: str = "1/a", **extra: Any) -> dict:
    return make_template(rules=[rule("T1-R01", "period_change", severity="warning", cell=cell, message="Keskin o'zgarish", **extra)])


def prev_of(t: dict, values: dict) -> TemplateInput:
    return inp(t, values, "2025-H2")


def test_period_change_fires_when_change_exceeds_threshold():
    t = change_tpl(maxChange=0.1)
    hit = only(run(t, {"1": {"a": 125}}, period=H1, previous=prev_of(t, {"1": {"a": 100}})))
    assert hit["ruleType"] == "period_change"
    assert hit["where"] == "1/a"
    assert (hit["severity"], hit["penalty"]) == ("warning", 2)
    assert nums(hit) == (125, 100, 25)
    assert hit["cells"] == ["T1:1/a"]
    assert hit["message"] == "Keskin o'zgarish (+25,0%: 100 → 125)"


def test_period_change_fires_on_decrease_too():
    t = change_tpl(maxChange=0.1)
    hit = only(run(t, {"1": {"a": 80}}, period=H1, previous=prev_of(t, {"1": {"a": 100}})))
    assert nums(hit) == (80, 100, -20)
    assert hit["message"] == "Keskin o'zgarish (-20,0%: 100 → 80)"


@pytest.mark.parametrize(
    ("cur", "prev"),
    [
        pytest.param(105, 100, id="chegara-ichida"),
        pytest.param(110, 100, id="aynan-chegara-+10%"),
        pytest.param(90, 100, id="aynan-chegara--10%"),
        pytest.param(100, 100, id="o'zgarmagan"),
        pytest.param(None, 100, id="joriy-bo'sh"),
        pytest.param("NA", 100, id="joriy-NA"),
        pytest.param(125, None, id="oldingi-bo'sh"),
        pytest.param(125, "NA", id="oldingi-NA"),
        pytest.param(5, 0, id="oldingi-0"),
    ],
)
def test_period_change_silent(cur, prev):
    t = change_tpl(maxChange=0.1)
    f = run(t, {"1": {"a": cur, "b": 1}}, period=H1, previous=prev_of(t, {"1": {"a": prev, "b": 1}}))
    assert of_rule(f, "T1-R01") == []


def test_period_change_silent_without_previous_period():
    assert run(change_tpl(maxChange=0.1), {"1": {"a": 125}}, period=H1) == []


def test_period_change_fires_with_default_threshold_10_percent():
    t = change_tpl()  # maxChange berilmagan
    prev = prev_of(t, {"1": {"a": 100}})
    assert len(of_rule(run(t, {"1": {"a": 111}}, previous=prev), "T1-R01")) == 1
    assert of_rule(run(t, {"1": {"a": 109}}, previous=prev), "T1-R01") == []


def test_period_change_fires_percent_is_rounded_half_up_like_js_to_fixed():
    # 1/16 = 6.25% (ikkilik sanoqda aniq): JS (6.25).toFixed(1) = "6.3", (-6.25).toFixed(1) = "-6.3" — bank yaxlitlashi emas
    t = change_tpl(maxChange=0.05)
    prev = prev_of(t, {"1": {"a": 16}})
    up = only(of_rule(run(t, {"1": {"a": 17}}, previous=prev), "T1-R01"))
    assert up["message"] == "Keskin o'zgarish (+6,3%: 16 → 17)"
    down = only(of_rule(run(t, {"1": {"a": 15}}, previous=prev), "T1-R01"))
    assert down["message"] == "Keskin o'zgarish (-6,3%: 16 → 15)"


def test_period_change_fires_for_wildcard_and_template_prefixed_cell():
    t = change_tpl("T1:*/a", maxChange=0.5)
    prev = prev_of(t, {"1": {"a": 100, "b": 100}, "2": {"a": 100, "b": 100}, "3": {"a": 100, "b": 100}})
    f = run(t, {"1": {"a": 151, "b": 500}, "2": {"a": 150, "b": 500}, "3": {"a": 40, "b": 500}}, previous=prev)
    assert [x["where"] for x in of_rule(f, "T1-R01")] == ["1/a", "3/a"]


# ═════════════════════════ period_unchanged (o'zgarmagan qiymat) ═════════════════════════


def unchanged_tpl() -> dict:
    return make_template(rules=[rule("T1-R01", "period_unchanged", severity="info", cell="*/a", message="Yangilanmagan")])


def test_period_unchanged_fires_when_value_identical_to_previous():
    t = unchanged_tpl()
    hit = only(of_rule(run(t, {"1": {"a": 50, "b": 1}}, previous=prev_of(t, {"1": {"a": 50, "b": 2}})), "T1-R01"))
    assert hit["ruleType"] == "period_unchanged"
    assert hit["where"] == "1/a"
    assert (hit["severity"], hit["penalty"]) == ("info", 0)
    assert nums(hit) == (50, 50, 0)
    assert hit["cells"] == ["T1:1/a"]
    assert hit["message"] == "Yangilanmagan"


@pytest.mark.parametrize(
    ("cur", "prev"),
    [
        pytest.param(51, 50, id="o'zgargan"),
        pytest.param(0, 0, id="nol-nol"),
        pytest.param(None, 50, id="joriy-bo'sh"),
        pytest.param("NA", "NA", id="NA-NA"),
        pytest.param(50, None, id="oldingi-bo'sh"),
    ],
)
def test_period_unchanged_silent(cur, prev):
    t = unchanged_tpl()
    f = run(t, {"1": {"a": cur, "b": 1}}, previous=prev_of(t, {"1": {"a": prev, "b": 2}}))
    assert of_rule(f, "T1-R01") == []


def test_period_unchanged_silent_without_previous_period():
    assert run(unchanged_tpl(), {"1": {"a": 50}}) == []


# ═════════════════════════ conditional_required (shartli majburiy maydon) ═════════════════════════

SOCIAL_COLUMNS = [col("link", valueType="url"), col("alt", valueType="text"), col("posts"), col("subs")]
SOCIAL_ROWS = [row("1", "Tarmoqlar", [row("1.1", "Birinchi"), row("1.2", "Ikkinchi")], childrenRelation="none"), row("2", "Sayt")]


def cond_tpl(then: str = "link", cond: str = "posts > 0", **extra: Any) -> dict:
    r = rule("T1-R01", "conditional_required", message="Havola kiritilmagan", then=then, **{"if": cond}, **extra)
    return make_template(columns=SOCIAL_COLUMNS, rows=SOCIAL_ROWS, rules=[r])


def test_conditional_required_fires_when_condition_met_and_field_empty():
    hit = only(run(cond_tpl(), {"2": {"posts": 5}}))
    assert hit["ruleType"] == "conditional_required"
    assert hit["key"] == "T1-R01@2/link"
    assert hit["where"] == "2/link"
    assert (hit["actual"], hit["expected"], hit["diff"]) == (None, None, None)
    assert hit["cells"] == ["T1:2/link"]
    assert hit["message"] == "Havola kiritilmagan"


@pytest.mark.parametrize(
    "cells",
    [
        pytest.param({"posts": 5, "link": "https://example.uz"}, id="to'ldirilgan"),
        pytest.param({"posts": 5, "link": "NA"}, id="NA-kiritilgan-hisoblanadi"),
        pytest.param({"posts": 0}, id="shart-bajarilmagan"),
        pytest.param({"posts": None, "subs": 3}, id="shart-noma'lum-bo'sh"),
        pytest.param({"posts": "NA", "subs": 3}, id="shart-noma'lum-NA"),
    ],
)
def test_conditional_required_silent(cells):
    assert of_rule(run(cond_tpl(), {"2": cells}), "T1-R01") == []


def test_conditional_required_fires_for_blank_string():
    assert len(of_rule(run(cond_tpl(), {"2": {"posts": 5, "link": "   "}}), "T1-R01")) == 1


def test_conditional_required_silent_for_group_rows_applies_to_leaf_rows_only():
    # guruh qatorining mazmuni bolalarida yoziladi — qoida faqat barg qatorlarga qo'llanadi
    assert of_rule(run(cond_tpl(), {"1": {"posts": 5}}), "T1-R01") == []
    with_rows = cond_tpl(rows="*")
    assert of_rule(run(with_rows, {"1": {"posts": 5}}), "T1-R01") == []


def test_conditional_required_fires_for_leaf_child_rows():
    f = of_rule(run(cond_tpl(), {"1": {"posts": 5}, "1.1": {"posts": 2}, "1.2": {"posts": 0}}), "T1-R01")
    assert [x["where"] for x in f] == ["1.1/link"]


def test_conditional_required_silent_when_one_of_alternatives_is_filled():
    t = cond_tpl("link|alt")
    assert of_rule(run(t, {"2": {"posts": 5, "alt": "@kanal"}}), "T1-R01") == []
    assert of_rule(run(t, {"2": {"posts": 5, "link": "https://example.uz"}}), "T1-R01") == []


def test_conditional_required_fires_when_all_alternatives_empty():
    hit = only(of_rule(run(cond_tpl("link | alt"), {"2": {"posts": 5}}), "T1-R01"))
    assert hit["where"] == "2/link"
    assert hit["cells"] == ["T1:2/link", "T1:2/alt"]


def test_conditional_required_fires_with_or_condition():
    t = cond_tpl(cond="posts > 0 || subs > 0")
    assert len(of_rule(run(t, {"2": {"subs": 10}}), "T1-R01")) == 1
    assert of_rule(run(t, {"2": {"posts": 0, "subs": 0}}), "T1-R01") == []


def test_conditional_required_silent_when_file_column_has_attachment_for_row():
    r = rule("T1-R01", "conditional_required", then="dalil", **{"if": "a > 0"})
    t = make_template(columns=[col("a"), col("dalil", valueType="file")], rules=[r])
    values = {"1": {"a": 3}}
    assert [x["where"] for x in of_rule(run(t, values), "T1-R01")] == ["1/dalil"]
    own = [{"id": "f1", "name": "dalil.pdf", "size": 10, "rowCode": "1"}]
    assert of_rule(run(t, values, attachments=own), "T1-R01") == []
    foreign = [{"id": "f2", "name": "boshqa.pdf", "size": 10, "rowCode": "2"}]
    assert len(of_rule(run(t, values, attachments=foreign), "T1-R01")) == 1


# ═════════════════════════ pair_compare (juftlikda a ≤ b) ═════════════════════════


def pair_tpl(op: str | None = None) -> dict:
    r = rule("T1-R01", "pair_compare", severity="warning", rows="*", columns=["p"], message="Qo'llanma adabiyotdan ko'p")
    if op is not None:
        r["op"] = op
    return make_template(columns=[col("p", valueType="pair"), col("a")], rules=[r])


def test_pair_compare_fires_when_a_greater_than_b():
    hit = only(run(pair_tpl(), {"1": {"p": {"a": 7, "b": 3}}}))
    assert hit["ruleType"] == "pair_compare"
    assert hit["where"] == "1/p"
    assert (hit["severity"], hit["penalty"]) == ("warning", 2)
    assert nums(hit) == (7, 3, 4)
    assert hit["cells"] == ["T1:1/p"]


@pytest.mark.parametrize(
    "value",
    [
        pytest.param({"a": 3, "b": 7}, id="a<b"),
        pytest.param({"a": 7, "b": 7}, id="a=b"),
        pytest.param({"a": None, "b": 3}, id="a-bo'sh"),
        pytest.param({"a": 7, "b": None}, id="b-bo'sh"),
        pytest.param(None, id="bo'sh"),
        pytest.param("NA", id="NA"),
    ],
)
def test_pair_compare_silent(value):
    assert of_rule(run(pair_tpl(), {"1": {"p": value, "a": 1}}), "T1-R01") == []


def test_pair_compare_fires_reversed_operator_a_ge_b():
    t = pair_tpl("a>=b")
    hit = only(run(t, {"1": {"p": {"a": 3, "b": 7}}}))
    assert nums(hit) == (3, 7, -4)
    assert run(t, {"1": {"p": {"a": 7, "b": 3}}}) == []


# ═════════════════════════ value_type (butun son) ═════════════════════════


def integer_tpl(columns: Any = None) -> dict:
    r = rule("T1-R01", "value_type", integer=True, rows="*", columns=columns or ["a"], message="Butun son bo'lishi kerak")
    return make_template(rules=[r])


def test_value_type_fires_for_fractional_number():
    hit = only(run(integer_tpl(), {"1": {"a": 5.5, "b": 2.5}}))  # b ustuni qoidaga kirmaydi
    assert hit["ruleType"] == "value_type"
    assert hit["where"] == "1/a"
    assert (hit["actual"], hit["expected"], hit["diff"]) == (5.5, None, None)
    assert hit["cells"] == ["T1:1/a"]


@pytest.mark.parametrize("value", [5, 5.0, 0, None, "NA"])
def test_value_type_silent_for_integers_and_empties(value):
    assert of_rule(run(integer_tpl(), {"1": {"a": value, "b": 1}}), "T1-R01") == []


def test_value_type_fires_for_fractional_pair_component():
    t = integer_tpl(["p"])
    t["columns"] = [col("p", valueType="pair")]
    f = run(t, {"1": {"p": {"a": 1.5, "b": 2}}, "2": {"p": {"a": 1, "b": 2}}})
    hit = only(f)
    assert hit["where"] == "1/p"
    assert hit["actual"] == {"a": 1.5, "b": 2}


# ═════════════════════════ format (url, email, no_composite) ═════════════════════════


def format_tpl(fmt: str = "url", **extra: Any) -> dict:
    extra.setdefault("severity", "warning")
    r = rule("T1-R01", "format", format=fmt, columns=["link"], message="Format noto'g'ri", **extra)
    return make_template(columns=[col("link", valueType="url"), col("a")], rules=[r])


def test_format_fires_for_url_without_scheme_and_offers_https_fix():
    hit = only(run(format_tpl(), {"1": {"link": "example.uz"}}))
    assert hit["ruleType"] == "format"
    assert hit["where"] == "1/link"
    assert (hit["severity"], hit["penalty"]) == ("warning", 2)
    assert (hit["actual"], hit["expected"], hit["diff"]) == ("example.uz", None, None)
    assert hit["cells"] == ["T1:1/link"]
    assert hit["autoFix"] == {"label": "https:// qo'shish", "patches": [{"row": "1", "col": "link", "value": "https://example.uz"}]}


@pytest.mark.parametrize(
    ("raw", "fixed"),
    [
        ("Namangan.natlib.uz", "https://namangan.natlib.uz"),  # bosh harf kichraytiriladi
        ("t.me/namanganakm", "https://t.me/namanganakm"),
        ("//example.uz/sahifa", "https://example.uz/sahifa"),
        ("  example.uz ", "https://example.uz"),
    ],
)
def test_format_fires_url_autofix_value(raw, fixed):
    hit = only(run(format_tpl(), {"1": {"link": raw}}))
    assert hit["actual"] == raw
    assert hit["autoFix"]["patches"] == [{"row": "1", "col": "link", "value": fixed}]


def test_format_fires_without_autofix_when_url_cannot_be_repaired():
    hit = only(run(format_tpl(), {"1": {"link": "bizning sayt"}}))
    assert hit.get("autoFix") is None


@pytest.mark.parametrize(
    "value", ["https://example.uz", "http://example.uz/a?b=1", "HTTPS://Example.UZ", " https://example.uz ", "NA", None, "", "   "]
)
def test_format_silent_for_valid_url_and_empties(value):
    assert of_rule(run(format_tpl(), {"1": {"link": value, "a": 1}}), "T1-R01") == []


def test_format_silent_outside_listed_columns():
    t = format_tpl()
    t["columns"] = [col("link", valueType="url"), col("boshqa", valueType="url"), col("a")]
    assert run(t, {"1": {"boshqa": "example.uz"}}) == []


def test_format_fires_for_invalid_email():
    t = format_tpl("email")
    hit = only(run(t, {"1": {"link": "akm-at-example.uz"}}))
    assert hit["actual"] == "akm-at-example.uz"
    assert hit.get("autoFix") is None


@pytest.mark.parametrize("value", ["akm@example.uz", " akm@example.uz ", "NA", None])
def test_format_silent_for_valid_email_and_empties(value):
    assert of_rule(run(format_tpl("email"), {"1": {"link": value, "a": 1}}), "T1-R01") == []


def composite_tpl() -> dict:
    r = rule("T1-R01", "format", severity="block", format="no_composite", columns=["*"], message="Ikki qiymat bitta katakda")
    return make_template(columns=[col("a"), col("izoh", valueType="text")], rules=[r])


def test_format_fires_no_composite_for_two_values_in_numeric_cell():
    f = run(composite_tpl(), {"1": {"a": "28/17"}})
    hit = only(f)  # global sonli-format topilmasi (T1-G-NUM) shu katak uchun takrorlanmaydi
    assert hit["ruleId"] == "T1-R01"
    assert hit["where"] == "1/a"
    assert (hit["severity"], hit["penalty"]) == ("block", 0)
    assert hit["actual"] == "28/17"


@pytest.mark.parametrize("value", [28, "NA", None])
def test_format_silent_no_composite_for_plain_values(value):
    assert of_rule(run(composite_tpl(), {"1": {"a": value}, "2": {"a": 1}}), "T1-R01") == []


def test_format_silent_no_composite_in_text_column():
    assert run(composite_tpl(), {"1": {"izoh": "28/17", "a": 1}}) == []


def test_format_fires_global_numeric_format_for_text_in_numeric_cell():
    # qo'lda yozilgan qoidasiz ham global T1-G-NUM (bloklovchi) ishlaydi
    f = run(make_template(), {"1": {"a": "abc", "b": "28/17"}, "2": {"a": 1}})
    assert [(x["ruleId"], x["ruleType"], x["where"], x["severity"], x["penalty"]) for x in f] == [
        ("T1-G-NUM", "format", "1/a", "block", 0),
        ("T1-G-NUM", "format", "1/b", "block", 0),
    ]
    assert f[0]["actual"] == "abc"
    assert f[0]["message"] == 'Sonli katakka matn kiritilgan: "abc"'
    assert (
        f[1]["message"]
        == "Bitta katakka \"28/17\" ko'rinishida ikki qiymat yozilgan — gazeta va jurnalni (ikki ko'rsatkichni) alohida kiriting"
    )
    assert all(x["auto"] is True for x in f)
    assert template_score(f, SETTINGS)["blockers"] == 2
    assert template_score(f, SETTINGS)["total"] == 100


def test_format_silent_global_numeric_format_for_numbers_na_and_text_columns():
    t = make_template(columns=[col("a"), col("izoh", valueType="text"), col("p", valueType="pair")])
    assert run(t, {"1": {"a": 12, "izoh": "abc", "p": {"a": 1, "b": 2}}, "2": {"a": "NA", "izoh": "28/17"}}) == []


# ═════════════════════════ required (majburiy katak — global) ═════════════════════════


def required_tpl(**extra: Any) -> dict:
    return make_template(columns=[col("a", required=True), col("b")], **extra)


def test_required_fires_for_empty_required_cell():
    f = run(required_tpl(), {"1": {"a": 5, "b": 1}, "2": {"b": 1}, "3": {"a": 0}})
    hit = only(f)
    assert hit["ruleId"] == "T1-G-REQ"
    assert hit["ruleType"] == "required"
    assert hit["key"] == "T1-G-REQ@2/a"
    assert hit["where"] == "2/a"
    assert hit["severity"] == "error"
    assert (hit["actual"], hit["expected"], hit["diff"]) == (None, None, None)
    assert hit["cells"] == ["T1:2/a"]
    assert hit["auto"] is True
    assert hit["message"] == "Majburiy katak to'ldirilmagan"
    # ball alohida "to'liqlik" savatida: katak boshiga 1
    s = template_score(f, SETTINGS)
    assert s["emptyRequired"] == {"count": 1, "penalty": 1}
    assert s["total"] == 99


@pytest.mark.parametrize("value", [None, "", "   "])
def test_required_fires_for_none_and_blank_string(value):
    f = of_rule(run(required_tpl(), {"1": {"a": value, "b": 1}, "2": {"a": 1}, "3": {"a": 1}}), "T1-G-REQ")
    assert [x["where"] for x in f] == ["1/a"]


@pytest.mark.parametrize("value", [0, "NA", 7])
def test_required_silent_when_filled_zero_and_na_count_as_entered(value):
    assert run(required_tpl(), {"1": {"a": value}, "2": {"a": value}, "3": {"a": value}}) == []


def test_required_silent_without_required_columns():
    assert of_type(run(make_template(), {"1": {"a": 1}}), "required") == []


def test_required_silent_for_disabled_and_auto_computed_cells():
    disabled = required_tpl(disabledCells=["2/a"])
    f = of_rule(run(disabled, {"1": {"a": 1}, "3": {"a": 1}}), "T1-G-REQ")
    assert f == []
    # avtomatik yig'iladigan ota qator — kiritilmaydi, majburiylik bolalarga tegishli
    parent = row("1", "Jami", [row("1.1"), row("1.2")], childrenRelation="sum", aggregateMode="auto")
    auto = required_tpl(rows=[parent])
    f = of_rule(run(auto, {"1.1": {"a": 1}}), "T1-G-REQ")
    assert [x["where"] for x in f] == ["1.2/a"]


def test_required_fires_for_leaves_of_required_column_group():
    t = make_template(columns=[col("g", required=True, children=[col("x"), col("y")]), col("b")], rows=[row("1")])
    f = of_rule(run(t, {"1": {"g.x": 1, "b": 1}}), "T1-G-REQ")
    assert [x["where"] for x in f] == ["1/g.y"]


# ═════════════════════════ non_negative (manfiy emas — global) ═════════════════════════


def test_non_negative_fires_for_negative_number():
    hit = only(run(make_template(), {"1": {"a": -3, "b": 2}}))
    assert hit["ruleId"] == "T1-G-NEG"
    assert hit["ruleType"] == "non_negative"
    assert hit["where"] == "1/a"
    assert (hit["severity"], hit["penalty"]) == ("error", 5)
    assert nums(hit) == (-3, 0, -3)
    assert hit["cells"] == ["T1:1/a"]
    assert hit["auto"] is True
    assert hit["message"] == "Manfiy qiymat bo'lishi mumkin emas"


@pytest.mark.parametrize("value", [0, 3, 0.5, "NA", None])
def test_non_negative_silent_for_zero_positive_and_empties(value):
    assert of_type(run(make_template(), {"1": {"a": value, "b": 1}}), "non_negative") == []


def test_non_negative_fires_for_negative_pair_component():
    t = make_template(columns=[col("p", valueType="pair")])
    f = run(t, {"1": {"p": {"a": -1, "b": 2}}, "2": {"p": {"a": 1, "b": None}}})
    hit = only(f)
    assert hit["ruleId"] == "T1-G-NEG"
    assert hit["where"] == "1/p"
    assert hit["actual"] == {"a": -1, "b": 2}
    assert hit["expected"] == 0


def test_non_negative_silent_for_unknown_rows_and_columns():
    f = run(make_template(), {"1": {"a": 1, "yoq": -5}, "999": {"a": -5}})
    assert of_type(f, "non_negative") == []


# ═════════════════════════ computed_mismatch (hisoblangan qiymat farqi — global) ═════════════════════════

CALC_COLUMNS = [col("a"), col("b"), col("jami", computed="a + b")]


def test_computed_mismatch_fires_when_stored_value_differs_from_formula():
    f = run(make_template(columns=CALC_COLUMNS), {"1": {"a": 2, "b": 3, "jami": 9}})
    hit = only(f)
    assert hit["ruleId"] == "T1-G-CALC"
    assert hit["ruleType"] == "computed_mismatch"
    assert hit["where"] == "1/jami"
    assert (hit["severity"], hit["penalty"]) == ("info", 0)
    assert nums(hit) == (5, 9, -4)  # actual — hisoblangan, expected — kiritilgan (import)
    assert hit["cells"] == ["T1:1/jami"]
    assert hit["auto"] is True
    assert hit["message"] == "Import qilingan jami formula natijasidan farq qiladi: hisoblangan 5, kiritilgan 9"
    assert template_score(f, SETTINGS)["total"] == 100  # ma'lumot — ball ayirmaydi


@pytest.mark.parametrize(
    "cells",
    [
        pytest.param({"a": 2, "b": 3, "jami": 5}, id="mos"),
        pytest.param({"a": 2, "b": 3}, id="kiritilmagan"),
        pytest.param({"a": 2, "b": 3, "jami": None}, id="bo'sh"),
        pytest.param({"a": 2, "b": 3, "jami": "NA"}, id="NA"),
        pytest.param({"a": 2, "b": 3, "jami": 5.0004}, id="tolerantlik"),
        pytest.param({"jami": 9, "a": None, "b": None}, id="hisoblab-bo'lmaydi"),
    ],
)
def test_computed_mismatch_silent(cells):
    f = run(make_template(columns=CALC_COLUMNS), {"1": cells, "2": {"a": 1}})
    assert of_type(f, "computed_mismatch") == []


def test_computed_mismatch_fires_for_auto_sum_row_and_row_formula():
    parent = row("1", "Jami", [row("1.1"), row("1.2")], childrenRelation="sum", aggregateMode="auto")
    t = make_template(rows=[parent, row("2"), row("T", "Hammasi", computed="1 + 2")])
    f = run(t, {"1": {"a": 99}, "1.1": {"a": 3}, "1.2": {"a": 4}, "2": {"a": 10}, "T": {"a": 20}})
    assert [(x["ruleId"], x["where"], x["actual"], x["expected"]) for x in f] == [
        ("T1-G-CALC", "1/a", 7, 99),
        ("T1-G-CALC", "T/a", 17, 20),
    ]


# ═════════════════════════ not_empty (bo'sh shakl — global, bloklovchi) ═════════════════════════


def test_not_empty_fires_for_form_with_nothing_entered():
    f = run(tree_tpl("sum"), {})
    hit = only(f)
    assert hit["ruleId"] == "T1-G-EMPTY"
    assert hit["ruleType"] == "not_empty"
    assert hit["where"] == "*"
    assert (hit["severity"], hit["penalty"]) == ("block", 0)
    assert nums(hit) == (0, 1, -1)
    assert hit["cells"] == ["T1:1/a"]  # birinchi kiritiladigan katak
    assert hit["auto"] is True
    assert hit["message"] == "Shakl bo'sh: kamida bitta ko'rsatkich kiritilishi kerak"
    s = template_score(f, SETTINGS)
    assert (s["total"], s["blockers"]) == (0, 1)


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"1": {"a": None}, "2": {"b": ""}}, id="None-va-bo'sh-satr"),
        pytest.param({"1": {"a": "   "}}, id="bo'shliqlar"),
        pytest.param({"999": {"a": 5}, "1": {"yoq": 5}}, id="mavjud-bo'lmagan-kataklar"),
    ],
)
def test_not_empty_fires_when_only_blank_or_unknown_cells(values):
    assert [x["ruleId"] for x in run(tree_tpl("sum"), values)] == ["T1-G-EMPTY"]


@pytest.mark.parametrize("value", [0, "NA", 5])
def test_not_empty_silent_once_single_cell_entered(value):
    # 0 va «—» (NA) — kiritilgan qiymat
    assert run(tree_tpl("sum"), {"2": {"b": value}}) == []


def test_not_empty_fires_first_cell_skips_auto_computed_parent():
    f = run(tree_tpl("sum", aggregateMode="auto"), {})
    assert only(f)["cells"] == ["T1:1.1/a"]


# ═════════════════════════ min_fill (kam to'ldirilgan shakl — global, ogohlantirish) ═════════════════════════


def fill_tpl() -> dict:
    return make_template(rows=[row(str(i)) for i in range(1, 5)])


FULL = {str(i): {"a": i} for i in range(1, 5)}


def test_min_fill_fires_when_under_half_filled_and_far_below_previous():
    t = fill_tpl()
    f = run(t, {"1": {"a": 1}}, period=H1, previous=prev_of(t, FULL))
    hit = only(f)
    assert hit["ruleId"] == "T1-G-FILL"
    assert hit["ruleType"] == "min_fill"
    assert hit["where"] == "*"
    assert (hit["severity"], hit["penalty"]) == ("warning", 2)
    assert nums(hit) == (1, 2, -1)  # 4 qatordan 1 tasi; kamida ceil(4 × 0.5) = 2
    assert hit["cells"] == []
    assert hit["auto"] is True
    assert hit["message"] == (
        "Shakl kam to'ldirilgan: 4 ta ko'rsatkich qatoridan 1 tasi kiritilgan (25%) (oldingi davrda 4 ta). "
        "Kamida 2 tasini to'ldiring yoki izoh bilan asoslang"
    )
    assert template_score(f, SETTINGS)["total"] == 98


@pytest.mark.parametrize(
    ("current", "previous"),
    [
        pytest.param({"1": {"a": 1}}, None, id="oldingi-davr-yo'q"),
        pytest.param({"1": {"a": 1}}, {"3": {"b": 7}}, id="oldingi-ham-siyrak"),
        pytest.param({"1": {"a": 1}}, {"1": {"a": 1}, "2": {"a": 1}}, id="oldingidan-2-barobardan-kam-emas"),
        pytest.param({"1": {"a": 1}, "4": {"b": 0}}, FULL, id="yarmi-to'ldirilgan"),
        pytest.param(FULL, FULL, id="to'liq"),
        pytest.param({"1": {"a": 1}}, {}, id="oldingi-bo'sh"),
    ],
)
def test_min_fill_silent(current, previous):
    t = fill_tpl()
    prev = prev_of(t, previous) if previous is not None else None
    assert of_type(run(t, current, period=H1, previous=prev), "min_fill") == []


def test_min_fill_silent_for_empty_form_not_empty_blocks_instead():
    t = fill_tpl()
    f = run(t, {}, period=H1, previous=prev_of(t, FULL))
    assert [x["ruleType"] for x in f] == ["not_empty"]


def test_min_fill_fires_percent_is_rounded_half_up_like_js_math_round():
    # 8 qatordan 1 tasi = 12,5% → JS Math.round(12.5) = 13 (Python round() 12 berardi)
    t = make_template(rows=[row(str(i)) for i in range(1, 9)])
    prev = prev_of(t, {str(i): {"a": 1} for i in range(1, 9)})
    hit = only(run(t, {"1": {"a": 1}}, period=H1, previous=prev))
    assert nums(hit) == (1, 4, -3)
    assert hit["message"] == (
        "Shakl kam to'ldirilgan: 8 ta ko'rsatkich qatoridan 1 tasi kiritilgan (13%) (oldingi davrda 8 ta). "
        "Kamida 4 tasini to'ldiring yoki izoh bilan asoslang"
    )


# ═════════════════════════ bo'sh qiymat qoidalari: solishtirishda operand bo'sh / NA ═════════════════════════

_ROWS_GRID = lambda left, right: {"1": {"a": left, "b": 1}, "2": {"a": right, "b": 1}}  # noqa: E731
_COLS_GRID = lambda left, right: {"1": {"a": left, "b": right}, "2": {"a": 1, "b": 1}}  # noqa: E731

COMPARISON_RULES = {
    "row_equals": (rule("T1-R01", "row_equals", left="1", right="2", columns=["a"]), _ROWS_GRID),
    "row_compare": (rule("T1-R01", "row_compare", left="1", right="2", op="<=", columns=["a"]), _ROWS_GRID),
    "col_equals": (rule("T1-R01", "col_equals", left="a", right="b", rows=["1"]), _COLS_GRID),
    "col_compare": (rule("T1-R01", "col_compare", left="a", right="b", op="<=", rows=["1"]), _COLS_GRID),
}


@pytest.mark.parametrize("rule_type", list(COMPARISON_RULES))
def test_comparison_rule_fires_in_control_case(rule_type):
    r, grid = COMPARISON_RULES[rule_type]
    assert len(of_rule(run(make_template(rules=[r]), grid(9, 1)), "T1-R01")) == 1


@pytest.mark.parametrize("rule_type", list(COMPARISON_RULES))
@pytest.mark.parametrize("empty", EMPTIES)
@pytest.mark.parametrize("side", ["left", "right", "both"])
def test_comparison_rule_does_nothing_when_operand_is_empty_or_na(rule_type, empty, side):
    r, grid = COMPARISON_RULES[rule_type]
    left = empty if side in ("left", "both") else 9
    right = empty if side in ("right", "both") else 1
    assert run(make_template(rules=[r]), grid(left, right)) == []


@pytest.mark.parametrize("empty", EMPTIES)
@pytest.mark.parametrize("side", ["own", "other"])
def test_cross_table_does_nothing_when_operand_is_empty_or_na(empty, side):
    own_value, other_value = (empty, 7) if side == "own" else (5, empty)
    f = run(cross_tpl(), {"1": {"a": own_value, "b": 1}}, related=[other(other_value)])
    assert f == []


def test_zero_is_a_real_value_in_comparisons():
    # 0 — haqiqatan nol: qoida ishlaydi (bo'sh emas)
    t = make_template(rules=[COMPARISON_RULES["row_equals"][0]])
    assert len(of_rule(run(t, _ROWS_GRID(0, 1)), "T1-R01")) == 1
    assert of_rule(run(t, _ROWS_GRID(0, 0)), "T1-R01") == []


# ═════════════════════════ jiddiylik va ayirma ═════════════════════════


def _severity_tpl(severity: str, **extra: Any) -> dict:
    return make_template(rules=[rule("T1-R01", "row_compare", severity=severity, left="1", right="2", op="<=", columns=["a"], **extra)])


VIOLATION = {"1": {"a": 9}, "2": {"a": 1}}


@pytest.mark.parametrize(("severity", "penalty"), [("block", 0), ("error", 5), ("warning", 2), ("info", 0)])
def test_severity_default_penalty(severity, penalty):
    f = run(_severity_tpl(severity), VIOLATION)
    hit = only(f)
    assert (hit["severity"], hit["penalty"]) == (severity, penalty)
    s = template_score(f, SETTINGS)
    assert s["total"] == 100 - penalty
    assert s["blockers"] == (1 if severity == "block" else 0)


@pytest.mark.parametrize("severity", ["block", "info"])
def test_block_and_info_carry_zero_penalty_even_with_rule_level_penalty(severity):
    assert only(run(_severity_tpl(severity, penalty=7), VIOLATION))["penalty"] == 0


def test_rule_level_penalty_overrides_severity_default():
    assert only(run(_severity_tpl("error", penalty=3), VIOLATION))["penalty"] == 3
    assert only(run(_severity_tpl("warning", penalty=1), VIOLATION))["penalty"] == 1
    assert only(run(_severity_tpl("error", penalty=0), VIOLATION))["penalty"] == 0


def test_template_level_severity_penalty_overrides_global_default_but_not_rule_level():
    t = _severity_tpl("error")
    t["scoring"] = {"maxScore": 100, "weight": 10, "severityPenalty": {"error": 4}}
    assert only(run(t, VIOLATION))["penalty"] == 4
    t = _severity_tpl("error", penalty=3)
    t["scoring"] = {"maxScore": 100, "weight": 10, "severityPenalty": {"error": 4}}
    assert only(run(t, VIOLATION))["penalty"] == 3
    # boshqa jiddiylik uchun — global sozlama
    t = _severity_tpl("warning")
    t["scoring"] = {"maxScore": 100, "weight": 10, "severityPenalty": {"error": 4}}
    assert only(run(t, VIOLATION))["penalty"] == 2


def test_global_severity_penalties_come_from_settings():
    custom = {**SETTINGS, "severity": {**SETTINGS["severity"], "error": {"penalty": 8}, "warning": {"penalty": 3}}}
    assert only(run(_severity_tpl("error"), VIOLATION, settings=custom))["penalty"] == 8
    assert only(run(_severity_tpl("warning"), VIOLATION, settings=custom))["penalty"] == 3


# ═════════════════════════ qiymatlar muhri (stamp) ═════════════════════════


def _sum_finding(values: dict) -> dict:
    return only(of_rule(run(tree_tpl("sum"), values), "T1-AUTO-SUM-1"))


def test_stamp_is_stable_for_same_values_and_changes_with_involved_values():
    base = _sum_finding({"1": {"a": 10}, "1.1": {"a": 3}, "1.2": {"a": 4}})
    again = _sum_finding({"1": {"a": 10}, "1.1": {"a": 3}, "1.2": {"a": 4}})
    child_changed = _sum_finding({"1": {"a": 10}, "1.1": {"a": 3}, "1.2": {"a": 5}})
    parent_changed = _sum_finding({"1": {"a": 11}, "1.1": {"a": 3}, "1.2": {"a": 4}})
    assert isinstance(base["stamp"], str) and base["stamp"]
    assert again["stamp"] == base["stamp"]
    assert child_changed["stamp"] != base["stamp"]
    assert parent_changed["stamp"] != base["stamp"]
    # kalit o'sha — asoslash shu topilmaga bog'langan, lekin muhr eskiradi
    assert {again["key"], child_changed["key"], parent_changed["key"]} == {base["key"]}


def test_stamp_changes_when_cells_change_even_if_actual_and_expected_stay():
    base = _sum_finding({"1": {"a": 10}, "1.1": {"a": 3}, "1.2": {"a": 4}})
    swapped = _sum_finding({"1": {"a": 10}, "1.1": {"a": 4}, "1.2": {"a": 3}})
    assert nums(swapped) == nums(base)
    assert swapped["stamp"] != base["stamp"]


def test_stamp_ignores_cells_not_involved_in_the_finding():
    base = _sum_finding({"1": {"a": 10}, "1.1": {"a": 3}, "1.2": {"a": 4}})
    other_cells = _sum_finding({"1": {"a": 10}, "1.1": {"a": 3, "b": 8}, "1.2": {"a": 4}, "2": {"a": 99, "b": 5}})
    assert other_cells["stamp"] == base["stamp"]


def test_stamp_of_manual_rule_follows_its_cells():
    t = make_template(rules=[ROW_EQ])

    def stamp(values: dict) -> str:
        return only(of_rule(run(t, values), "T1-R01"))["stamp"]

    base = stamp({"1": {"a": 5}, "2": {"a": 6}})
    assert stamp({"1": {"a": 5}, "2": {"a": 6}, "3": {"a": 1, "b": 1}}) == base
    assert stamp({"1": {"a": 5}, "2": {"a": 7}}) != base
    assert stamp({"1": {"a": 4}, "2": {"a": 6}}) != base


def test_every_finding_has_documented_keys_and_stamp():
    findings = validate_set(
        [seed_input(c) for c in ("J1", "J2", "J3", "J5", "J6", "IR")], SETTINGS, sub_periods={"J3": [seed_input("J3", "2026-Q2")]}
    )
    flat = [f for fs in findings.values() for f in fs]
    assert len(flat) > 20
    required_keys = {
        "key",
        "ruleId",
        "ruleType",
        "templateCode",
        "severity",
        "penalty",
        "cells",
        "where",
        "expected",
        "actual",
        "diff",
        "message",
        "stamp",
    }
    for f in flat:
        assert required_keys <= set(f), f["key"]
        assert f["key"] == f"{f['ruleId']}@{f['where']}"
        assert isinstance(f["stamp"], str) and f["stamp"]
        assert f["ruleType"] in RULE_TYPES
        assert f["severity"] in ("block", "error", "warning", "info")
        if f["severity"] in ("block", "info"):
            assert f["penalty"] == 0


# ═════════════════════════ avtomatik qoidalar va autoRuleOverrides ═════════════════════════

SUM_VIOLATION = {"1": {"a": 10}, "1.1": {"a": 3}, "1.2": {"a": 4}}


def _with_overrides(overrides: dict, relation: str = "sum") -> dict:
    t = tree_tpl(relation)
    t["autoRuleOverrides"] = overrides
    return t


def test_auto_rules_run_without_any_manual_rule():
    t = tree_tpl("sum")
    assert t["rules"] == []
    assert [f["ruleId"] for f in run(t, SUM_VIOLATION)] == ["T1-AUTO-SUM-1"]


def test_auto_rule_cannot_be_removed_via_overrides():
    # o'chirishga urinish e'tiborga olinmaydi — faqat jarima va jiddiylik o'zgaradi
    t = _with_overrides({"T1-AUTO-SUM-1": {"enabled": False}})
    hit = only(run(t, SUM_VIOLATION))
    assert (hit["ruleId"], hit["severity"], hit["penalty"]) == ("T1-AUTO-SUM-1", "error", 5)


def test_global_auto_rule_cannot_be_removed_via_overrides():
    t = _with_overrides({"T1-G-EMPTY": {"enabled": False}, "T1-G-NEG": {"enabled": False}})
    assert [f["ruleId"] for f in run(t, {})] == ["T1-G-EMPTY"]
    assert [f["ruleId"] for f in run(t, {"2": {"a": -1}})] == ["T1-G-NEG"]


@pytest.mark.parametrize(
    ("override", "severity", "penalty"),
    [
        ({"severity": "warning", "penalty": 1}, "warning", 1),
        ({"severity": "warning"}, "warning", 2),  # yangi jiddiylikning standart ayirmasi
        ({"penalty": 9}, "error", 9),
        ({"penalty": 0}, "error", 0),
        ({"severity": "info"}, "info", 0),
        ({"severity": "block", "penalty": 9}, "block", 0),
    ],
)
def test_auto_rule_overrides_change_severity_and_penalty(override, severity, penalty):
    hit = only(run(_with_overrides({"T1-AUTO-SUM-1": override}), SUM_VIOLATION))
    assert (hit["ruleId"], hit["severity"], hit["penalty"]) == ("T1-AUTO-SUM-1", severity, penalty)


def test_auto_rule_overrides_apply_to_subset_and_global_rules():
    sub = _with_overrides({"T1-AUTO-SUB-1": {"severity": "warning", "penalty": 3}}, "subset")
    hit = only(run(sub, {"1": {"a": 10}, "1.1": {"a": 12}}))
    assert (hit["ruleId"], hit["severity"], hit["penalty"]) == ("T1-AUTO-SUB-1", "warning", 3)
    neg = _with_overrides({"T1-G-NEG": {"severity": "warning"}})
    hit = only(run(neg, {"2": {"a": -1}}))
    assert (hit["ruleId"], hit["severity"], hit["penalty"]) == ("T1-G-NEG", "warning", 2)


def test_auto_rule_override_for_other_rule_does_not_leak():
    t = _with_overrides({"T1-AUTO-SUM-999": {"severity": "info"}})
    hit = only(run(t, SUM_VIOLATION))
    assert (hit["severity"], hit["penalty"]) == ("error", 5)


# ═════════════════════════ enabled: False ═════════════════════════


def test_disabled_manual_rule_does_not_run():
    values = {"1": {"a": 5}, "2": {"a": 6}}
    assert run(make_template(rules=[{**ROW_EQ, "enabled": False}]), values) == []
    assert len(run(make_template(rules=[{**ROW_EQ, "enabled": True}]), values)) == 1
    assert len(run(make_template(rules=[ROW_EQ]), values)) == 1  # "enabled" yo'q — yoqilgan


def test_disabled_rule_does_not_stop_other_rules():
    off = {**ROW_EQ, "enabled": False}
    on = rule("T1-R02", "row_compare", left="1", right="3", op="<=", columns=["a"])
    f = run(make_template(rules=[off, on]), {"1": {"a": 5}, "2": {"a": 6}, "3": {"a": 1}})
    assert [x["ruleId"] for x in f] == ["T1-R02"]


def test_findings_order_tree_rules_then_manual_then_global():
    t = tree_tpl("sum", rules=[rule("T1-R01", "row_compare", left="2", right="1", op="<=", columns=["a"])])
    f = run(t, {"1": {"a": 10}, "1.1": {"a": 3}, "1.2": {"a": 4}, "2": {"a": 50, "b": -1}})
    assert [x["ruleId"] for x in f] == ["T1-AUTO-SUM-1", "T1-R01", "T1-G-NEG"]


# ═════════════════════════ meta: har bir qoida turiga test bor ═════════════════════════


def _test_names() -> list[str]:
    return [name for name, obj in vars(sys.modules[__name__]).items() if name.startswith("test_") and callable(obj)]


def test_registry_has_exactly_the_21_documented_rule_types():
    assert sorted(RULE_TYPES) == sorted(
        [
            "tree_sum",
            "tree_subset",
            "row_equals",
            "row_sum",
            "row_compare",
            "col_equals",
            "col_sum",
            "col_compare",
            "cross_table",
            "period_cumulative",
            "period_change",
            "period_unchanged",
            "conditional_required",
            "pair_compare",
            "value_type",
            "format",
            "required",
            "non_negative",
            "computed_mismatch",
            "not_empty",
            "min_fill",
        ]
    )


@pytest.mark.parametrize("rule_type", RULE_TYPES)
def test_every_rule_type_has_fires_and_silent_tests(rule_type):
    """Yangi qoida turi qo'shilsa-yu, shu faylga `test_<tur>_fires…` va `test_<tur>_silent…` yozilmasa — yiqiladi."""
    names = _test_names()
    assert any(n.startswith(f"test_{rule_type}_fires") for n in names), f"{rule_type}: «ishladi» testi yo'q"
    assert any(n.startswith(f"test_{rule_type}_silent") for n in names), f"{rule_type}: «jim» testi yo'q"
