"""Mustahkamlik: tuzilmasi to'g'ri, lekin mazmuni tasodifiy (hatto ma'nosiz) shablon, qoida va qiymatlarda
dvigatel API hech qachon 500 qaytarmaydi — yo natija (200), yo aniq xato (400)."""

from __future__ import annotations

import json

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from rest_framework.test import APIClient

from engine import RULE_TYPES
from engine.seed import seed_scoring_settings

CLIENT = APIClient()
BASE = seed_scoring_settings()["base"]

COL_KEYS = ["a", "b", "c", "jami", "2024", "link", "x_1"]
ROW_CODES = ["1", "2", "10", "1.1", "1.2", "T", "org", "I"]
COL_PATHS = [*COL_KEYS, "g.a", "g.b", "g.*", "*", "yoq", "g", ""]
VALUE_TYPES = [None, "int", "decimal", "pair", "text", "longtext", "url", "date", "enum", "file"]
FORMULAS = [
    "a + b",
    "a - b",
    "a / b * 100",
    "g.a + g.b",
    "a +",
    "(a",
    "a b",
    "1 + 2",
    "T",
    "1 + 1.1 - 2",
    "!a || b > 0",
    "",
    " + ",
    "a > 0 && yoq",
    "2024",
    "-(-a)",
    "a / 0",
]
REFS = ["1/a", "J1:1/a", "X1:2/g.a", "*/*", "*/a", "1", "T/jami", "", "::/", "YOQ:1/a", "10/2024", "1.1/g.*"]
OPS = [None, "==", "!=", "<", "<=", ">", ">=", "a<=b", "a>=b", "=>", ""]

texts = st.sampled_from(
    [
        "",
        " ",
        "NA",
        "matn",
        "28/17",
        "https://akm.uz",
        "akm.uz/x",
        "a@b.uz",
        "12",
        "1 234,5",
        "—",
        "O‘zbekiston «AKM»",
        "😀",
        "\x00",
        "x" * 300,
    ]
)
numbers = st.one_of(
    st.integers(-1000, 10**9),
    st.floats(allow_nan=False, allow_infinity=False, width=64),
    st.sampled_from([0, -0.0, 0.5, 0.1 + 0.2, 1e300, -1e300, 5e-324, 2**53, 1.0005]),
)
pairs = st.fixed_dictionaries({"a": st.one_of(st.none(), numbers), "b": st.one_of(st.none(), numbers)})
cells = st.one_of(st.none(), numbers, texts, pairs)


def _opt(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None}


@st.composite
def column(draw: st.DrawFn, depth: int = 0) -> dict:
    node = {
        "key": draw(st.sampled_from([*COL_KEYS, "g"])),
        "label": draw(st.sampled_from(["Ustun", "", "A › B"])),
        "valueType": draw(st.sampled_from(VALUE_TYPES)),
        "measure": draw(st.sampled_from([None, "stock", "flow"])),
        "computed": draw(st.one_of(st.none(), st.sampled_from(FORMULAS))),
        "required": draw(st.sampled_from([None, True, False])),
        "historical": draw(st.sampled_from([None, True, False])),
        "decimals": draw(st.sampled_from([None, 0, 2])),
    }
    if depth < 2 and draw(st.booleans()):
        node["children"] = draw(st.lists(column(depth + 1), max_size=3))
    return _opt(node)


@st.composite
def row(draw: st.DrawFn, depth: int = 0) -> dict:
    node = {
        "code": draw(st.sampled_from(ROW_CODES)),
        "label": draw(st.sampled_from(["Qator", "", "Jami"])),
        "childrenRelation": draw(st.sampled_from([None, "sum", "subset", "none"])),
        "aggregateMode": draw(st.sampled_from([None, "validate", "auto"])),
        "valueType": draw(st.sampled_from([None, "pair", "text", "int"])),
        "measure": draw(st.sampled_from([None, "stock", "flow"])),
        "computed": draw(st.one_of(st.none(), st.sampled_from(FORMULAS))),
        "mustEqualRow": draw(st.one_of(st.none(), st.sampled_from([*ROW_CODES, "yoq"]))),
    }
    if depth < 2 and draw(st.booleans()):
        node["children"] = draw(st.lists(row(depth + 1), max_size=3))
    return _opt(node)


pattern = st.one_of(st.none(), st.sampled_from(COL_PATHS), st.lists(st.sampled_from(COL_PATHS), max_size=3))
row_pattern = st.one_of(
    st.none(), st.sampled_from([*ROW_CODES, "*", "yoq", ""]), st.lists(st.sampled_from([*ROW_CODES, "yoq"]), max_size=3)
)


@st.composite
def rule(draw: st.DrawFn, index: int = 0) -> dict:
    operand = st.one_of(st.none(), st.sampled_from([*COL_PATHS, *ROW_CODES, *REFS, *FORMULAS]))
    return _opt(
        {
            "id": f"X1-R{draw(st.integers(0, 12)):02d}",
            "type": draw(st.sampled_from([*RULE_TYPES, "yoq_tur"])),
            "severity": draw(st.sampled_from(["block", "error", "warning", "info"])),
            "message": draw(st.sampled_from([None, "", "Xabar"])),
            "penalty": draw(st.sampled_from([None, 0, 1, 2.5, 100])),
            "enabled": draw(st.sampled_from([None, True, False])),
            "auto": draw(st.sampled_from([None, True, False])),
            "left": draw(operand),
            "right": draw(operand),
            "target": draw(operand),
            "cell": draw(st.one_of(st.none(), st.sampled_from(REFS))),
            "if": draw(st.one_of(st.none(), st.sampled_from(FORMULAS))),
            "then": draw(st.one_of(st.none(), st.sampled_from(["link", "a|b", "|", "", "yoq", " a | g.a "]))),
            "op": draw(st.sampled_from(OPS)),
            "of": draw(st.one_of(st.none(), st.lists(st.sampled_from([*COL_PATHS, *ROW_CODES]), max_size=3))),
            "columns": draw(pattern),
            "rows": draw(row_pattern),
            "maxChange": draw(st.sampled_from([None, 0, 0.1, 5])),
            "integer": draw(st.sampled_from([None, True, False])),
            "format": draw(st.sampled_from([None, "url", "email", "no_composite", "yoq"])),
        }
    )


@st.composite
def template(draw: st.DrawFn, code: str = "X1") -> dict:
    cols = draw(st.lists(column(), max_size=4))
    rows = draw(st.lists(row(), max_size=4))
    return _opt(
        {
            "code": code,
            "title": "Tasodifiy shakl",
            "columns": cols,
            "rows": rows,
            "rules": draw(st.lists(rule(), max_size=8)),
            "disabledCells": draw(st.one_of(st.none(), st.lists(st.sampled_from(["1/a", "T/jami", "yoq", "/", "1.1/g.a"]), max_size=3))),
            "scoring": draw(st.sampled_from([None, {}, {"severityPenalty": {"warning": 3, "error": 0}}])),
            "autoRuleOverrides": draw(
                st.sampled_from(
                    [
                        None,
                        {},
                        {
                            "X1-G-NEG": {"severity": "warning", "penalty": 4},
                            "X1-G-REQ": {"severity": "info"},
                            "X1-AUTO-SUM-1": {"penalty": 0},
                        },
                    ]
                )
            ),
        }
    )


grid = st.dictionaries(
    st.sampled_from([*ROW_CODES, "ZZ", ""]),
    st.dictionaries(st.sampled_from([*COL_KEYS, "g.a", "g.b", "yoq", ""]), cells, max_size=6),
    max_size=7,
)
dynamic_rows = st.one_of(st.none(), st.dictionaries(st.sampled_from([*ROW_CODES, "__root__"]), st.lists(row(1), max_size=2), max_size=2))
attachments = st.one_of(
    st.none(), st.lists(st.fixed_dictionaries({"rowCode": st.one_of(st.none(), st.sampled_from(ROW_CODES))}), max_size=3)
)
period = st.sampled_from([None, "2026-Q1", "2026-H1", "2026-Y", "2025-Q4"])


@st.composite
def template_input(draw: st.DrawFn, tpl: dict | None = None) -> dict:
    return _opt(
        {
            "template": tpl if tpl is not None else draw(template()),
            "values": draw(grid),
            "dynamicRows": draw(dynamic_rows),
            "attachments": draw(attachments),
            "period": draw(period),
        }
    )


@st.composite
def validate_request(draw: st.DrawFn) -> dict:
    tpl = draw(template())
    other = draw(template(code="J1"))
    return _opt(
        {
            "current": draw(template_input(tpl)),
            "previous": draw(st.one_of(st.none(), template_input(tpl))),
            "subPeriods": draw(st.lists(template_input(tpl), max_size=2)),
            "related": draw(st.lists(template_input(other), max_size=1)),
            "include": draw(st.sampled_from([None, [], ["resolved"], ["resolved", "pyramid"]])),
            "justifications": draw(
                st.lists(
                    st.fixed_dictionaries(
                        {
                            "findingKey": st.sampled_from(["X1-G-FILL@*", "X1-R01@1/a", "yoq"]),
                            "status": st.sampled_from(["pending", "accepted", "rejected"]),
                            "valueStamp": st.one_of(st.none(), st.sampled_from(["abc", ""])),
                        }
                    ),
                    max_size=2,
                )
            ),
        }
    )


def post(path: str, body: dict):
    return CLIENT.post(f"/api/engine/{path}", data=json.dumps(body), content_type="application/json")


FUZZ = settings(max_examples=250, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])


@FUZZ
@given(validate_request())
def test_validate_never_crashes(body: dict) -> None:
    r = post("validate", body)
    assert r.status_code in (200, 400), (r.status_code, r.content[:300])
    data = r.json()
    if r.status_code == 400:
        assert data["code"] == "validation_error" and data["detail"]
        return
    assert isinstance(data["findings"], list)
    assert 0 <= data["score"]["total"] <= BASE
    assert isinstance(data["canSubmit"], bool)
    for f in data["findings"]:
        assert f["key"] == f"{f['ruleId']}@{f['where']}"
        assert f["severity"] in ("block", "error", "warning", "info")
        assert isinstance(f["stamp"], str) and f["stamp"]
        if f["severity"] in ("block", "info"):
            assert f["penalty"] == 0


@FUZZ
@given(st.lists(template_input(), min_size=1, max_size=3))
def test_validate_set_never_crashes(inputs: list[dict]) -> None:
    for i, x in enumerate(inputs):
        x["template"] = {**x["template"], "code": f"X{i}"}
    r = post("validate-set", {"inputs": inputs, "campaign": {"lateDays": 2, "returnCount": 1}})
    assert r.status_code in (200, 400), (r.status_code, r.content[:300])
    if r.status_code == 200:
        data = r.json()
        assert set(data["results"]) == {x["template"]["code"] for x in inputs}
        assert 0 <= data["campaignScore"]["total"] <= BASE


@FUZZ
@given(template(), grid, st.booleans())
def test_precheck_never_crashes(tpl: dict, values: dict, run: bool) -> None:
    r = post("precheck", {"template": tpl, "values": values, "run": run, "templates": []})
    assert r.status_code in (200, 400), (r.status_code, r.content[:300])
    if r.status_code == 200:
        data = r.json()
        assert data["errors"] + data["warnings"] == len(data["issues"])
        assert data["ok"] is (data["errors"] == 0)


@FUZZ
@given(
    st.dictionaries(st.sampled_from(["J1", "J2", "J3", "J4", "J5", "J6", "J10"]), grid, max_size=4),
    st.one_of(st.none(), st.floats(0, 1e9)),
    period,
)
def test_kpi_never_crashes(data: dict, population: float | None, per: str | None) -> None:
    r = post("kpi", _opt({"data": data, "population": population, "period": per}))
    assert r.status_code == 200, r.content[:300]
    assert len(r.json()["kpis"]) == 20


# ───────────── aniq chegaraviy holatlar ─────────────


def _minimal(**over: object) -> dict:
    return {
        "current": {
            "template": {"code": "X1", "columns": [{"key": "a", "label": "A"}], "rows": [{"code": "1", "label": "Bir"}], **over},
            "values": {"1": {"a": 1}},
        }
    }


def test_broken_computed_column_formula_is_a_400_not_500() -> None:
    body = _minimal(columns=[{"key": "a", "label": "A"}, {"key": "c", "label": "C", "computed": "a + (a"}])
    r = post("validate", body)
    assert r.status_code == 400
    assert "formula" in r.json()["detail"].lower()


@pytest.mark.parametrize(
    "formula",
    # hammasi matn uzunligi chegarasi (20 000 belgi) ichida — bu yerda aynan formula chuqurligi/uzunligi sinaladi
    ["(" * 5000 + "a" + ")" * 5000, "-" * 15000 + "a", " + ".join(["a"] * 5000), "(" * 100 + "a" + ")" * 100, "-" * 100 + "a"],
    ids=["qavslar-5000", "minuslar-15000", "qoshiluvchilar-5000", "qavslar-100", "minuslar-100"],
)
def test_absurdly_deep_or_long_formula_is_rejected(formula: str) -> None:
    body = _minimal(columns=[{"key": "a", "label": "A"}, {"key": "c", "label": "C", "computed": formula}])
    r = post("validate", body)
    assert r.status_code == 400, r.content[:200]
    # qoida ichidagi shunday ifoda esa butun tekshiruvni to'xtatmaydi — ruleErrors'da qaytadi
    body = _minimal(rules=[{"id": "X1-R01", "type": "col_compare", "left": formula, "right": "a", "severity": "error", "message": "m"}])
    r = post("validate", body)
    assert r.status_code == 200, r.content[:200]
    assert [e["ruleId"] for e in r.json()["ruleErrors"]] == ["X1-R01"]


def test_huge_integer_is_rejected() -> None:
    body = _minimal()
    raw = json.dumps(body).replace('"a": 1', '"a": 1' + "0" * 400)
    r = CLIENT.post("/api/engine/validate", data=raw, content_type="application/json")
    assert r.status_code == 400
    assert "values.1/a" in r.json()["detail"]


def test_lone_surrogate_text_is_rejected() -> None:
    raw = json.dumps(_minimal()).replace('"a": 1', '"a": "\\ud800"')
    r = CLIENT.post("/api/engine/validate", data=raw, content_type="application/json")
    assert r.status_code == 400
    assert "surrogate" in r.json()["detail"]


def test_deeply_nested_json_is_a_400() -> None:
    raw = '{"current": ' + "[" * 100_000 + "]" * 100_000 + "}"
    r = CLIENT.post("/api/engine/validate", data=raw, content_type="application/json")
    assert r.status_code == 400
