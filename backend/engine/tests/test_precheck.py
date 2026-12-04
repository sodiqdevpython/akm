"""`frontend/lib/validation/precheck.test.ts` ning Python versiyasi — e'lon oldi tekshiruvi (Y15)."""

from __future__ import annotations

import re

import pytest

from engine import TemplateInput, issues_by_rule, new_issues, precheck_errors, template_precheck, validate

from ._helpers import H1, all_samples, all_templates, default_settings

SETTINGS = default_settings()
PUBLISHED = [t["code"] for t in all_templates() if t["status"] == "published"]


def base() -> dict:
    return {
        "id": "tpl-x",
        "familyId": "fam-x",
        "code": "X1",
        "title": "Sinov shakli",
        "kind": "matrix",
        "periodicity": "quarter",
        "version": 1,
        "status": "draft",
        "columns": [
            {"key": "a", "label": "A"},
            {"key": "b", "label": "B"},
        ],
        "rows": [
            {
                "code": "1",
                "label": "Jami",
                "childrenRelation": "sum",
                "children": [{"code": "1.1", "label": "Birinchi"}, {"code": "1.2", "label": "Ikkinchi"}],
            },
            {"code": "2", "label": "Boshqa"},
        ],
        "rules": [],
        "scoring": {"maxScore": 100, "weight": 10},
        "appliesTo": ["region"],
        "createdAt": "2026-01-01T00:00:00+05:00",
        "updatedAt": "2026-01-01T00:00:00+05:00",
    }


def _rule(rule_id: str, rule_type: str, **extra) -> dict:
    return {"id": rule_id, "type": rule_type, "severity": "error", "message": "m", **extra}


def _find(issues: list[dict], key: str) -> dict | None:
    return next((i for i in issues if i["key"] == key), None)


# ───────────────────────── e'lon oldi tekshiruvi (Y15) ─────────────────────────


@pytest.mark.parametrize("code", PUBLISHED)
def test_published_seed_templates_have_no_errors(code):
    templates = all_templates()
    t = next(x for x in templates if x["code"] == code)
    s = next((x for x in all_samples() if x["code"] == code and x["period"] == H1), None)
    issues = template_precheck(
        t,
        templates=templates,
        settings=SETTINGS,
        values=s["values"] if s else None,
        dynamic_rows=s.get("dynamicRows") if s else None,
    )
    errors = precheck_errors(issues)
    assert errors == [], f"{code}: {'; '.join(e['message'] for e in errors)}"


def test_published_seed_list_is_not_empty():
    # 9 ta Namangan shakli + J7 (2026-11-22, Buxoro 7-ilovasidan)
    assert len(PUBLISHED) == 10


def test_correct_template_has_no_issues():
    assert template_precheck(base(), settings=SETTINGS) == []


def test_empty_applies_to_is_error_pointing_to_general_tab():
    issues = template_precheck({**base(), "appliesTo": []})
    assert len(issues) == 1
    assert issues[0]["level"] == "error"
    assert issues[0]["target"]["tab"] == "scoring"


def test_duplicate_row_code_empty_label_duplicate_column_key():
    t = base()
    t["rows"] = [*t["rows"], {"code": "2", "label": ""}]
    t["columns"] = [*t["columns"], {"key": "a", "label": "A2"}]
    msgs = [i["message"] for i in template_precheck(t)]
    assert "Qator kodi takrorlangan: «2»" in msgs
    assert "Qator 2 nomi bo'sh" in msgs
    assert "Ustun kaliti takrorlangan: «a»" in msgs


def test_formulas_unparsable_column_formula_and_reference_to_missing_row():
    t = base()
    t["columns"] = [*t["columns"], {"key": "c", "label": "C", "computed": "a + (b"}, {"key": "d", "label": "D", "computed": "a + zz"}]
    t["rows"] = [*t["rows"], {"code": "3", "label": "Formula", "computed": "1 + 9"}]
    issues = precheck_errors(template_precheck(t))
    col_c = _find(issues, "col-f:c")
    col_d = _find(issues, "col-f:d")
    row_3 = _find(issues, "row-f:3")
    assert col_c is not None and re.search(r"formulasi xato", col_c["message"])
    assert col_d is not None and re.search(r"zz", col_d["message"])
    assert row_3 is not None
    assert {k: row_3["target"].get(k) for k in ("tab", "kind", "id")} == {"tab": "structure", "kind": "row", "id": "3"}


def test_rules_missing_row_or_column_other_template_disabled_rule_is_warning():
    t = base()
    t["rules"] = [
        _rule("X1-R01", "row_equals", left="1", right="9", columns="*"),
        _rule("X1-R02", "col_compare", left="a", right="b * 2 + q", rows="*", op="<="),
        _rule("X1-R03", "cross_table", left="X1:1/a", right="J1:999/kitob.nomda", op="=="),
        _rule("X1-R04", "cross_table", left="X1:1/a", right="NOPE:1/a", op="=="),
        _rule("X1-R05", "row_equals", left="1", right="8", columns="*", enabled=False),
        {**_rule("X1-R06", "row_equals", left="1", right="2", columns=["a", "nope"]), "message": ""},
    ]
    issues = template_precheck(t, templates=all_templates())
    by = issues_by_rule(issues)
    assert re.search(r"9-qator mavjud emas", by["X1-R01"][0]["message"])
    assert re.search(r"q", by["X1-R02"][0]["message"])
    assert re.search(r"J1:999-qator", by["X1-R03"][0]["message"])
    assert re.search(r"NOPE", by["X1-R04"][0]["message"])
    assert by["X1-R05"], "yoqilmagan qoida ham tekshiriladi"
    assert all(i["level"] == "warning" for i in by["X1-R05"])
    assert sorted(i["level"] for i in by["X1-R06"]) == ["error", "warning"]
    r01 = next(i for i in issues if i.get("ruleId") == "X1-R01")
    assert r01["target"] == {"tab": "rules", "ruleId": "X1-R01"}


def test_deleting_row_reveals_bound_rule_as_new_issue():
    t = base()
    t["rules"] = [_rule("X1-R01", "row_equals", left="2", right="1", columns="*")]
    before = template_precheck(t)
    after = template_precheck({**t, "rows": [r for r in t["rows"] if r["code"] != "2"]})
    added = new_issues(before, after)
    assert [i.get("ruleId") for i in added] == ["X1-R01"]


# ───────────────────────── dvigatel qoida xatolarini yashirmaydi ─────────────────────────


def test_failed_rule_is_returned_in_rule_errors_and_is_precheck_error():
    t = base()
    # tahlil qilinmaydigan ifoda — baholovchi istisno otadi
    t["rules"] = [_rule("X1-R01", "col_compare", left="a", right="b +", rows="*", op="<=")]
    values = {"1.1": {"a": 1, "b": 2}, "2": {"a": 1, "b": 2}}
    res = validate(TemplateInput(template=t, values=values), SETTINGS)
    assert [e.rule_id for e in res.rule_errors] == ["X1-R01"]
    assert all(e.message for e in res.rule_errors)
    issues = template_precheck(t, settings=SETTINGS, values=values)
    assert any(i["key"] == "rule:X1-R01:run" and i["level"] == "error" for i in issues)
