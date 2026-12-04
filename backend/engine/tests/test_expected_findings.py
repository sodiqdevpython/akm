"""`frontend/lib/validation/engine.test.ts` ning Python versiyasi.

Kutilgan natijalar manbai: `fixtures/expected-findings.json` (Nodirabegim AKM, 2026-H1) va TS testdagi sonlar.
Ko'chirilmagan: IncrementalValidator (faqat frontend) va devor-soati tezlik testi.
"""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest

from engine import TemplateInput, campaign_score, is_pair, template_score, validate, validate_set, weighted_score
from engine.seed import load_expected_findings

from ._helpers import all_templates, default_settings, seed_input, seed_sample, seed_tpl

EXPECTED = load_expected_findings()
SETTINGS = default_settings()

H1_CODES = ["J1", "J2", "J3", "J4", "J5", "J6", "J9", "J10", "IR"]
SCORED_CODES = ["J1", "J2", "J3", "J4", "J5", "J6", "J9", "J10"]
ROW_KEYS = ("t", "rule", "sev", "pen", "where", "got", "exp")

FIXTURE_H1 = [f for f in EXPECTED["findings"] if f["rule"] != "COMPUTED"]
FIXTURE_Q2 = [f for f in EXPECTED["findings"] if f["rule"] == "COMPUTED"]


@pytest.fixture(scope="module")
def findings_h1() -> dict[str, list[dict]]:
    return validate_set(
        [seed_input(c) for c in H1_CODES],
        SETTINGS,
        sub_periods={"J3": [seed_input("J3", "2026-Q2")]},
    )


def _js_num(n: Any) -> str:
    """JS `${n}`: null → "null", 7.0 → "7"."""
    if n is None:
        return "null"
    if isinstance(n, float) and n.is_integer():
        return str(int(n))
    return str(n)


def _show(v: Any) -> Any:
    if is_pair(v):
        return f"{_js_num(v['a'])}/{_js_num(v['b'])}"
    return v


def _to_row(f: dict) -> dict:
    return {
        "t": f["templateCode"],
        "rule": f["ruleId"],
        "sev": f["severity"],
        "pen": f["penalty"],
        "where": f["where"],
        "got": _show(f.get("actual")),
        "exp": _show(f.get("expected")),
    }


def _sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (r["t"], r["rule"], r["where"], json.dumps(r["got"]), json.dumps(r["exp"])))


def _fixture_rows(items: list[dict]) -> list[dict]:
    return [{k: f[k] for k in ROW_KEYS} for f in items]


# ───────────────────────── seed importi ─────────────────────────


# J7 (moddiy-texnik baza) 2026-11-22 da Buxoro 2025 9-oylik hisobotining 7-ilovasidan qo'shildi; J8 hali noma'lum
def test_seed_10_published_templates_j7_included_j8_empty_draft():
    templates = all_templates()
    assert [t["code"] for t in templates if t["status"] == "published"] == ["J1", "J2", "J3", "J4", "J5", "J6", "J7", "J9", "J10", "IR"]
    assert [t["code"] for t in templates if t["status"] == "draft"] == ["J8"]


def test_seed_template_weights_namangan_9_sum_to_100_j7_is_5():
    published = [t for t in all_templates() if t["status"] == "published"]
    assert sum(t["scoring"]["weight"] for t in published if t["code"] != "J7") == 100
    assert next(t for t in published if t["code"] == "J7")["scoring"]["weight"] == 5


def test_seed_ir_duplicate_excel_rows_merged_sections_i_to_viii():
    ir = seed_sample("IR")
    assert list(ir["dynamicRows"].keys()) == ["I", "II", "III", "IV", "V", "VI", "VII", "VIII"]
    assert len(ir["importNotes"]) == 2  # 14.1 va 14.2 takrori
    assert ir["values"]["16"]["plan"] == 9000
    assert any(c["cell"] == "16/plan" for c in ir["comments"])


# ───────────────────────── expected-findings.json — Nodirabegim AKM 2026-H1 ─────────────────────────


@pytest.mark.parametrize("code", SCORED_CODES)
def test_score_matches_fixture(findings_h1, code):
    assert template_score(findings_h1[code], SETTINGS)["total"] == EXPECTED["scores"][code]


@pytest.mark.parametrize("code", SCORED_CODES)
def test_findings_match_fixture_exactly(findings_h1, code):
    got = _sorted([_to_row(f) for f in findings_h1[code]])
    want = _sorted(_fixture_rows([f for f in FIXTURE_H1 if f["t"] == code]))
    assert got == want


def test_messages_match_rule_text_j2_j5_j6(findings_h1):
    checked = 0
    for f in FIXTURE_H1:
        if f["t"] not in ("J2", "J5", "J6"):
            continue
        hit = next(g for g in findings_h1[f["t"]] if g["ruleId"] == f["rule"] and g["where"] == f["where"])
        assert hit["message"] == f["msg"]
        checked += 1
    assert checked > 0


def test_j3_r03_message_shows_periods(findings_h1):
    f = next(x for x in findings_h1["J3"] if x["ruleId"] == "J3-R03")
    assert "yarim yillik 1 < 2-chorak 2" in f["message"]


def test_j3_q2_total_pair_differs_from_formula_info_zero_penalty():
    q2 = validate(seed_input("J3", "2026-Q2"), SETTINGS).findings
    rows = []
    for r in map(_to_row, q2):
        rows.append({**r, "where": f"Q2 {r['where']}", "rule": "COMPUTED" if r["rule"].endswith("-G-CALC") else r["rule"]})
    assert _sorted(rows) == _sorted(_fixture_rows(FIXTURE_Q2))
    assert FIXTURE_Q2, "fixture'da COMPUTED yozuvi bo'lishi kerak"


def test_overall_weighted_score_is_92_6():
    parts = [{"code": code, "score": score} for code, score in EXPECTED["scores"].items()]
    assert weighted_score(parts, SETTINGS) == EXPECTED["overall"]
    assert campaign_score(parts, SETTINGS, late_days=0, return_count=0)["total"] == 92.6


def test_late_penalty_2_per_day_max_20_and_return_penalty_5():
    parts = [{"code": "J1", "score": 100}]
    assert campaign_score(parts, SETTINGS, late_days=3)["total"] == 94
    assert campaign_score(parts, SETTINGS, late_days=40)["total"] == 80
    assert campaign_score(parts, SETTINGS, return_count=2)["total"] == 90


# ───────────────────────── IR — ish reja ijrosi (fixture bu shaklni baholamagan) ─────────────────────────
# expected-findings.json IR uchun 100 ball beradi, lekin IR qoidalari namunada haqiqiy holatlarni topadi:
#   IR-R03: 20.2 "Qayta a'zolari" — reja 2600, fakt 11 663 (4,5 barobar);
#   IR-R02: namunada "Dalil" ustuni yo'q — fakti bor har bir tadbir uchun ogohlantirish.
# Hujjat (LOYIHA-HAQIDA.md 8-bo'lim): dvigatel IR'ga 84 beradi.


def test_ir_real_findings(findings_h1):
    f = findings_h1["IR"]
    assert [x["where"] for x in f if x["ruleId"] == "IR-R03"] == ["20.2"]
    assert [x for x in f if x["ruleId"] == "IR-R01"] == []
    assert len([x for x in f if x["ruleId"] == "IR-R02"]) > 15
    assert template_score(f, SETTINGS)["total"] == 84


def test_ir_accepted_justification_restores_warning_penalty(findings_h1):
    f = findings_h1["IR"]
    r03 = next(x for x in f if x["ruleId"] == "IR-R03")
    just = [
        {
            "id": "j1",
            "findingKey": r03["key"],
            "ruleId": r03["ruleId"],
            "text": "Reja xato kiritilgan",
            "author": "akm",
            "createdAt": "",
            "status": "accepted",
        }
    ]
    assert template_score(f, SETTINGS, just)["total"] == 85


# ───────────────────────── dvigatel semantikasi ─────────────────────────


def _findings(code: str, values: dict, **ctx: Any) -> list[dict]:
    return validate(TemplateInput(template=seed_tpl(code), values=values), SETTINGS, **ctx).findings


def test_sum_difference_found_and_autofix_offered():
    values = copy.deepcopy(seed_sample("J1")["values"])
    values["3.3"]["kitob.nusxada"] = 383693 - 54
    f = _findings("J1", values)
    s = next(x for x in f if x["ruleId"] == "J1-AUTO-SUM-3.3")
    assert s["where"] == "3.3/kitob.nusxada"
    assert s["diff"] == -54
    assert s["autoFix"]["patches"][0]["value"] == 383693


def test_subset_child_greater_than_total_is_error():
    values = copy.deepcopy(seed_sample("J1")["values"])
    values["1.s1"]["kitob.nusxada"] = 500000
    f = _findings("J1", values)
    assert any(x["ruleId"] == "J1-AUTO-SUB-1" and x["where"] == "1.s1/kitob.nusxada" for x in f)


def test_empty_zero_and_na_are_distinguished():
    values = copy.deepcopy(seed_sample("J2")["values"])
    values["2"]["yosh.y6_15"] = "NA"
    f = _findings("J2", values)
    assert not any(x["ruleId"] == "J2-R05" for x in f)  # NA — qoida ishlamaydi
    values["2"]["yosh.y6_15"] = None
    f = _findings("J2", values)
    assert not any(x["ruleId"] == "J2-R05" for x in f)  # bo'sh — qoida ishlamaydi
    values["2"]["yosh.y6_15"] = 0
    f = _findings("J2", values)
    assert not any(x["ruleId"] == "J2-R05" for x in f)  # 0 ≤ 366
    assert any(x["ruleId"] == "J2-AUTO-SUM-2" for x in f)  # 0 ≠ 406 (2.1)


def test_composite_28_17_in_plain_cell_is_blocker():
    values = copy.deepcopy(seed_sample("J10")["values"])
    values["org"]["y2025.mahalliy.gazeta"] = "28/17"
    f = _findings("J10", values)
    blockers = [x for x in f if x["severity"] == "block"]
    assert [x["ruleId"] for x in blockers] == ["J10-R02"]
    assert template_score(f, SETTINGS)["blockers"] == 1
    assert template_score(f, SETTINGS)["total"] == 100  # bloklovchi ball ayirmaydi


def test_period_change_stock_plus_minus_10_percent():
    cur = seed_input("J1")
    prev_values = copy.deepcopy(cur.values)
    prev_values["1"]["kitob.nusxada"] = 459756 - 100000
    f = validate(cur, SETTINGS, previous=TemplateInput(template=seed_tpl("J1"), values=prev_values)).findings
    hit = next((x for x in f if x["ruleId"] == "J1-R05"), None)
    assert hit is not None
    assert hit["severity"] == "warning"


def test_conditional_required_posts_without_link():
    values = copy.deepcopy(seed_sample("J5")["values"])
    values["2.3"] = {"posts": 5, "subs": 10}
    f = _findings("J5", values)
    assert any(x["ruleId"] == "J5-R02" and x["where"] == "2.3/link" for x in f)


def test_per_rule_cap_15_and_required_cells_1_each_max_10():
    t = copy.deepcopy(seed_tpl("J4"))
    t["columns"][0]["required"] = True  # kitob majburiy
    # bitta majburiy bo'lmagan katak — shakl bo'sh emas (bo'sh shakl 0 ball, alohida test)
    f = validate(TemplateInput(template=t, values={"2": {"gazeta": 1}}), SETTINGS).findings
    s = template_score(f, SETTINGS)
    assert s["emptyRequired"]["count"] > 10
    assert s["emptyRequired"]["penalty"] == 10
    assert s["total"] == 90
