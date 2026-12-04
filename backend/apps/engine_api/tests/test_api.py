"""Dvigatel API testlari: javob dvigatelning o'zi (va demak TS dvigatel) bergan natija bilan aynan bir xil,
noto'g'ri kirish — aniq o'zbekcha 400, ruxsat va cheklovlar ishlaydi."""

from __future__ import annotations

import json

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.engine_api.permissions import EngineThrottle
from engine import RULE_TYPES
from engine.seed import load_expected_findings, seed_samples, seed_scoring_settings, seed_templates
from engine.tests.golden.test_parity import CASE_NAMES, GOLDEN_PATH, diff, resolve_input

TEMPLATES = seed_templates()
SETTINGS = seed_scoring_settings()
SAMPLES = seed_samples(TEMPLATES)
EXPECTED = load_expected_findings()
H1 = ["J1", "J2", "J3", "J4", "J5", "J6", "J9", "J10", "IR"]


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def tpl(code: str) -> dict:
    return next(t for t in TEMPLATES if t["code"] == code)


def inp(code: str, period: str = "2026-H1", **over: object) -> dict:
    s = next(x for x in SAMPLES if x["code"] == code and x["period"] == period)
    return {"template": tpl(code), "values": s["values"], "dynamicRows": s.get("dynamicRows"), "period": period, **over}


def post(client: APIClient, path: str, body: object):
    return client.post(f"/api/engine/{path}", data=json.dumps(body), content_type="application/json")


# ───────────── meta ─────────────


def test_meta_lists_rule_types_kpis_and_default_settings(client: APIClient) -> None:
    r = client.get("/api/engine/meta")
    assert r.status_code == 200
    body = r.json()
    assert [x["type"] for x in body["ruleTypes"]] == list(RULE_TYPES)
    assert len(body["ruleTypes"]) == 21
    assert all(x["label"] for x in body["ruleTypes"])
    assert len(body["kpis"]) == 20
    assert body["severities"] == ["block", "error", "warning", "info"]
    assert body["defaultSettings"]["templateWeights"]["J1"] == 15


# ───────────── validate ─────────────


def test_validate_seed_j2_matches_expected_findings(client: APIClient) -> None:
    r = post(client, "validate", {"current": inp("J2")})
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["templateCode"] == "J2"
    assert body["score"]["total"] == EXPECTED["scores"]["J2"]
    assert [(f["ruleId"], f["where"], f["severity"], f["penalty"]) for f in body["findings"]] == [("J2-R05", "2/yosh.y6_15", "error", 3)]
    assert body["canSubmit"] is True
    assert body["counts"] == {"block": 0, "error": 1, "warning": 0, "info": 0}
    assert body["ruleErrors"] == []
    assert 0 < body["fill"]["share"] <= 1
    assert "resolved" not in body and "pyramid" not in body


def test_validate_uses_sub_periods_and_related(client: APIClient) -> None:
    r = post(
        client,
        "validate",
        {
            "current": inp("J3"),
            "subPeriods": [inp("J3", "2026-Q2")],
            "related": [inp(c) for c in H1 if c != "J3"],
            "include": ["resolved", "pyramid"],
        },
    )
    assert r.status_code == 200, r.content
    body = r.json()
    hit = [f for f in body["findings"] if f["ruleId"] == "J3-R03"]
    assert len(hit) == 1
    assert "yarim yillik 1 < 2-chorak 2" in hit[0]["message"]
    assert body["score"]["total"] == EXPECTED["scores"]["J3"]
    assert body["resolved"]["1"]  # hisoblangan jadval so'ralganda qaytadi
    assert isinstance(body["pyramid"], list) and body["pyramid"]


def test_validate_empty_form_cannot_be_submitted(client: APIClient) -> None:
    r = post(client, "validate", {"current": {"template": tpl("J1"), "values": {}}})
    body = r.json()
    assert r.status_code == 200
    assert body["canSubmit"] is False
    assert body["score"]["total"] == 0
    assert [f["ruleType"] for f in body["findings"] if f["severity"] == "block"] == ["not_empty"]


def test_validate_accepted_justification_restores_warning_penalty(client: APIClient) -> None:
    base = post(client, "validate", {"current": inp("IR")}).json()
    assert base["score"]["total"] == 84
    r03 = next(f for f in base["findings"] if f["ruleId"] == "IR-R03")
    just = [{"findingKey": r03["key"], "status": "accepted", "valueStamp": r03["stamp"]}]
    assert post(client, "validate", {"current": inp("IR"), "justifications": just}).json()["score"]["total"] == 85
    stale = [{"findingKey": r03["key"], "status": "accepted", "valueStamp": "eski"}]
    assert post(client, "validate", {"current": inp("IR"), "justifications": stale}).json()["score"]["total"] == 84


def test_validate_custom_settings_are_used(client: APIClient) -> None:
    custom = {**SETTINGS, "perRuleCap": 1}
    r = post(client, "validate", {"current": inp("J6"), "settings": custom})
    assert r.status_code == 200
    # J6 namunasida 4 ta qoida buzilgan (R01, R02, R03, R06 — expected-findings.json), har biri ko'pi bilan 1 ball
    assert r.json()["score"]["total"] == 96


# ───────────── validate-set ─────────────


def test_validate_set_scores_match_expected_findings(client: APIClient) -> None:
    r = post(client, "validate-set", {"inputs": [inp(c) for c in H1], "subPeriods": {"J3": [inp("J3", "2026-Q2")]}})
    assert r.status_code == 200, r.content
    body = r.json()
    scores = {code: res["score"]["total"] for code, res in body["results"].items()}
    # IR bo'yicha fixture 100 deydi, dvigatel namunadagi haqiqiy xatolarni topib 84 beradi (LOYIHA-HAQIDA.md, 8-bo'lim)
    assert scores == {**EXPECTED["scores"], "IR": 84}
    assert body["campaignScore"]["latePenalty"] == 0
    assert body["campaignScore"]["returnPenalty"] == 0
    assert body["campaignScore"]["weighted"] == 90.2
    assert body["canSubmit"] is True


def test_validate_set_campaign_penalties(client: APIClient) -> None:
    body = post(client, "validate-set", {"inputs": [inp("J1")], "campaign": {"lateDays": 3, "returnCount": 1}}).json()
    assert body["campaignScore"] == {
        "weighted": 100,
        "latePenalty": 6,
        "returnPenalty": 5,
        "total": 89,
        "parts": [{"code": "J1", "score": 100, "weight": 15}],
    }


def test_validate_set_rejects_duplicate_codes(client: APIClient) -> None:
    r = post(client, "validate-set", {"inputs": [inp("J1"), inp("J1")]})
    assert r.status_code == 400
    assert "takrorlangan" in r.json()["detail"]


# ───────────── golden: API orqali ham aynan TS natijasi ─────────────


def _request_from_spec(spec: dict) -> dict:
    def one(s: dict) -> dict:
        ti = resolve_input(s)
        return {
            "template": ti.template,
            "values": ti.values,
            "dynamicRows": ti.dynamic_rows,
            "attachments": ti.attachments,
            "period": ti.period,
        }

    body: dict = {"current": one(spec["current"]), "include": [] if spec.get("light") else ["resolved", "pyramid"]}
    if spec.get("previous"):
        body["previous"] = one(spec["previous"])
    body["subPeriods"] = [one(s) for s in spec.get("subPeriods") or []]
    body["related"] = [one(s) for s in spec.get("related") or []]
    if spec.get("settings"):
        body["settings"] = spec["settings"]
    if spec.get("justifications"):
        body["justifications"] = spec["justifications"]
    return body


@pytest.fixture(scope="module")
def golden_cases() -> list[dict]:
    with open(GOLDEN_PATH, encoding="utf-8") as f:
        return json.load(f)["cases"]


@pytest.mark.golden
@pytest.mark.parametrize("index", range(len(CASE_NAMES)), ids=CASE_NAMES)
def test_api_returns_exactly_the_ts_engine_result(client: APIClient, golden_cases: list[dict], index: int) -> None:
    case = golden_cases[index]
    r = post(client, "validate", _request_from_spec(case["spec"]))
    assert r.status_code == 200, r.content[:500]
    body, want = r.json(), case["out"]
    got = {
        "findings": body["findings"],
        "ruleErrors": body["ruleErrors"],
        "score": body["score"],
        "byKey": body["impacts"]["byKey"],
        "bySeverity": body["impacts"]["bySeverity"],
        "fill": {k: v for k, v in body["fill"].items() if k != "share"},
    }
    keys = list(got)
    if not case["spec"].get("light"):
        got["resolved"], got["pyramid"] = body["resolved"], body["pyramid"]
        keys += ["resolved", "pyramid"]
    problems = diff(got, {k: want[k] for k in keys})
    assert not problems, case["spec"]["name"] + "\n  " + "\n  ".join(problems)


# ───────────── noto'g'ri kirish ─────────────


@pytest.mark.parametrize(
    ("body", "fragment"),
    [
        ({}, "majburiy"),
        ({"current": "matn"}, "current"),
        ({"current": {"values": {}}}, "current.template"),
        ({"current": {"template": {"code": "X", "rows": []}, "values": {}}}, "columns"),
        ({"current": {"template": {"code": "", "columns": [], "rows": []}, "values": {}}}, "template.code"),
        ({"current": {"template": {"code": "X", "columns": [{"label": "kalitsiz"}], "rows": []}, "values": {}}}, "columns[0].key"),
        ({"current": {"template": {"code": "X", "columns": [{"key": "a", "valueType": "yoq"}], "rows": []}, "values": {}}}, "valueType"),
        ({"current": {"template": {"code": "X", "columns": [], "rows": [{"label": "kodsiz"}]}, "values": {}}}, "rows[0].code"),
        (
            {"current": {"template": {"code": "X", "columns": [], "rows": [], "rules": [{"id": "r", "type": "required"}]}, "values": {}}},
            "severity",
        ),
        (
            {
                "current": {
                    "template": {"code": "X", "columns": [], "rows": [], "rules": [{"id": "r", "type": "t", "severity": "og'ir"}]},
                    "values": {},
                }
            },
            "severity",
        ),
        ({"current": {"template": {"code": "X", "columns": [], "rows": []}, "values": {"1": {"a": True}}}}, "values.1/a"),
        ({"current": {"template": {"code": "X", "columns": [], "rows": []}, "values": {"1": {"a": [1, 2]}}}}, "values.1/a"),
        ({"current": {"template": {"code": "X", "columns": [], "rows": []}, "values": {"1": {"a": {"a": "x", "b": 1}}}}}, "values.1/a.a"),
        ({"current": {"template": {"code": "X", "columns": [], "rows": []}, "values": {"1": 5}}}, "values.1"),
        ({"current": {"template": {"code": "X", "columns": [], "rows": []}, "values": {}, "period": "2026-9M"}}, "davr"),
        ({"current": {"template": {"code": "X", "columns": [], "rows": []}, "values": {}}, "settings": {"base": 100}}, "settings"),
        ({"current": {"template": {"code": "X", "columns": [], "rows": []}, "values": {}}, "include": ["hammasi"]}, "tanlov"),
        (
            {
                "current": {"template": {"code": "X", "columns": [], "rows": []}, "values": {}},
                "justifications": [{"findingKey": "k", "status": "ha"}],
            },
            "status",
        ),
        ({"current": {"template": {"code": "X", "columns": [], "rows": []}, "values": {}}, "related": {"J1": {}}}, "related"),
    ],
)
def test_validate_rejects_bad_input_with_uzbek_message(client: APIClient, body: dict, fragment: str) -> None:
    r = post(client, "validate", body)
    assert r.status_code == 400, r.content
    data = r.json()
    assert data["code"] == "validation_error"
    assert isinstance(data["detail"], str) and data["detail"]
    assert fragment in json.dumps(data, ensure_ascii=False)


def test_too_deep_row_tree_is_rejected(client: APIClient) -> None:
    node: dict = {"code": "x", "label": "x"}
    for i in range(20):
        node = {"code": f"p{i}", "label": "p", "children": [node]}
    r = post(client, "validate", {"current": {"template": {"code": "X", "columns": [], "rows": [node]}, "values": {}}})
    assert r.status_code == 400
    assert "chuqur" in r.json()["detail"]


def test_invalid_json_body(client: APIClient) -> None:
    r = client.post("/api/engine/validate", data="{buzuq", content_type="application/json")
    assert r.status_code == 400
    assert r.json() == {"detail": "So'rov tanasi JSON formatida emas", "code": "parse_error"}


def test_nan_is_not_accepted(client: APIClient) -> None:
    r = client.post(
        "/api/engine/validate",
        data='{"current": {"template": {"code": "X", "columns": [], "rows": []}, "values": {"1": {"a": NaN}}}}',
        content_type="application/json",
    )
    assert r.status_code == 400


def test_wrong_method_and_unknown_path_are_json(client: APIClient) -> None:
    r = client.get("/api/engine/validate")
    assert r.status_code == 405
    assert r.json()["code"] == "method_not_allowed"
    r = client.get("/api/engine/yoq")
    assert r.status_code == 404
    assert r.json() == {"detail": "Topilmadi", "code": "not_found"}
    # oxirida "/" bo'lgan yo'l alohida manzil — avtomatik yo'naltirish yo'q
    assert client.get("/api/engine/meta/").status_code == 404


# ───────────── precheck ─────────────


def test_precheck_seed_templates_have_no_errors(client: APIClient) -> None:
    for code in H1:
        r = post(
            client,
            "precheck",
            {"template": tpl(code), "templates": TEMPLATES, "values": inp(code)["values"], "dynamicRows": inp(code)["dynamicRows"]},
        )
        assert r.status_code == 200, r.content
        body = r.json()
        assert body["ok"] is True and body["errors"] == 0, (code, body["issues"])


def test_precheck_reports_broken_template(client: APIClient) -> None:
    broken = {
        "code": "X1",
        "title": "Sinov",
        "appliesTo": [],
        "columns": [{"key": "a", "label": "A"}, {"key": "a", "label": "A2"}],
        "rows": [{"code": "1", "label": "Bir"}, {"code": "1", "label": ""}],
        "rules": [{"id": "X1-R01", "type": "row_equals", "left": "1", "right": "9", "columns": "*", "severity": "error", "message": "m"}],
    }
    r = post(client, "precheck", {"template": broken})
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["ok"] is False
    messages = [i["message"] for i in body["issues"]]
    assert "Qator kodi takrorlangan: «1»" in messages
    assert "Ustun kaliti takrorlangan: «a»" in messages
    assert any("9-qator mavjud emas" in m for m in messages)
    assert any(i["key"] == "appliesTo" for i in body["issues"])
    assert body["errors"] == len([i for i in body["issues"] if i["level"] == "error"])


def test_precheck_reports_rule_that_fails_to_run(client: APIClient) -> None:
    t = {
        "code": "X1",
        "title": "Sinov",
        "appliesTo": ["region"],
        "columns": [{"key": "a", "label": "A"}, {"key": "b", "label": "B"}],
        "rows": [{"code": "1", "label": "Bir"}],
        "rules": [
            {
                "id": "X1-R01",
                "type": "col_compare",
                "left": "a",
                "right": "b +",
                "rows": "*",
                "op": "<=",
                "severity": "error",
                "message": "m",
            }
        ],
    }
    body = post(client, "precheck", {"template": t, "values": {"1": {"a": 1, "b": 2}}}).json()
    assert any(i["key"] == "rule:X1-R01:run" and i["level"] == "error" for i in body["issues"])
    # run=false — qoidalar ishga tushirilmaydi, faqat tuzilma tekshiriladi
    body = post(client, "precheck", {"template": t, "run": False}).json()
    assert not any(i["key"].endswith(":run") for i in body["issues"])


# ───────────── KPI ─────────────


def test_kpi(client: APIClient) -> None:
    data = {
        "J2": {"1": {"jami": 12953}},
        "J3": {"1": {"jami": 70860}, "2": {"jami": 266837, "masofa": 6000}},
        "J1": {"1": {"jami.nusxada": 634227}},
    }
    r = post(
        client,
        "kpi",
        {"data": data, "population": 250000, "submissions": {"expected": 9, "onTime": 6}, "qualityIndex": 88.4, "period": "2026-H1"},
    )
    assert r.status_code == 200, r.content
    k = r.json()["kpis"]
    assert len(k) == 20
    assert k["users"] == 12953
    assert k["visits_per_user"] == pytest.approx(5.47, abs=0.005)
    assert k["turnover"] == pytest.approx(0.42, abs=0.005)
    assert k["coverage"] == pytest.approx(5.18, abs=0.005)
    assert k["discipline"] == pytest.approx(66.67, abs=0.005)
    assert k["quality"] == 88.4
    assert k["subscriptions"] is None  # H1 — to'liq yil emas
    assert k["staff"] is None


def test_kpi_rejects_bad_period(client: APIClient) -> None:
    r = post(client, "kpi", {"data": {}, "period": "yil"})
    assert r.status_code == 400
    assert "davr" in r.json()["detail"]


# ───────────── ruxsat va cheklov ─────────────


@override_settings(ENGINE_API_PUBLIC=False)
def test_engine_api_is_closed_unless_public(client: APIClient) -> None:
    for method, path in (("get", "meta"), ("post", "validate"), ("post", "validate-set"), ("post", "precheck"), ("post", "kpi")):
        r = getattr(client, method)(f"/api/engine/{path}")
        assert r.status_code in (401, 403), path
        assert r.json()["detail"] in ("Tizimga kirilmagan", "Bu amal uchun ruxsat yo'q")
    # holat endpointi har doim ochiq
    assert client.get("/api/health").status_code == 200


def test_throttle_returns_429_in_uzbek(client: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from django.core.cache import cache

    cache.clear()
    monkeypatch.setattr(EngineThrottle, "THROTTLE_RATES", {"engine": "2/min"})
    assert client.get("/api/engine/meta").status_code == 200
    assert client.get("/api/engine/meta").status_code == 200
    r = client.get("/api/engine/meta")
    assert r.status_code == 429
    assert r.json()["code"] == "throttled"
    assert r.json()["detail"].startswith("So'rovlar juda ko'p")
    cache.clear()
