"""`frontend/lib/scoring/scoring.test.ts` + `audit.test.ts` dagi "ball" bloki.

Qo'shimcha: hujjatdagi formulalar (LOYIHA-HAQIDA.md 8-bo'lim, DRF-BACKEND-REJA.md 4.1) bo'yicha bir nechta test.
"""

from __future__ import annotations

from typing import Any

import pytest

from engine import (
    TemplateInput,
    campaign_score,
    justification_state,
    late_days,
    quality_index,
    score_impacts,
    score_tone,
    template_score,
    validate,
    weighted_score,
)

from ._helpers import default_settings, seed_tpl

SETTINGS = default_settings()


def warn(i: int, **extra: Any) -> dict:
    return {
        "key": f"R-W@{i}/a",
        "ruleId": "R-W",
        "ruleType": "period_change",
        "templateCode": "J1",
        "severity": "warning",
        "penalty": 2,
        "cells": [f"J1:{i}/a"],
        "where": f"{i}/a",
        "expected": 100,
        "actual": 150,
        "diff": 50,
        "message": "O'zgarish katta",
        "stamp": "v1",
        **extra,
    }


def err(i: int) -> dict:
    f = {**warn(i), "key": f"R-E@{i}/a", "ruleId": "R-E", "ruleType": "tree_sum", "severity": "error", "penalty": 5}
    del f["stamp"]  # TS: stamp: undefined
    return f


def just(f: dict, status: str, value_stamp: str | None = None) -> dict:
    j = {
        "id": f"j-{f['key']}",
        "findingKey": f["key"],
        "ruleId": f["ruleId"],
        "text": "Fond hisobdan chiqarildi",
        "author": "AKM",
        "createdAt": "2026-09-01T10:00:00+05:00",
        "status": status,
    }
    if value_stamp is not None:
        j["valueStamp"] = value_stamp
    return j


# ───────────────────────── asoslash izohi va qiymat o'zgarishi (eskirish) ─────────────────────────


def test_accepted_justification_for_same_value_restores_penalty():
    f = warn(1)
    s = template_score([f], SETTINGS, [just(f, "accepted", "v1")])
    assert s["total"] == 100
    assert justification_state(just(f, "accepted", "v1"), f) == "accepted"


def test_justification_goes_stale_when_value_changes_and_penalty_stays():
    changed = warn(1, actual=170, stamp="v2")
    j = just(changed, "accepted", "v1")
    assert justification_state(j, changed) == "stale"
    assert template_score([changed], SETTINGS, [j])["total"] == 98
    # kutilayotgan izoh ham eskiradi
    assert justification_state(just(changed, "pending", "v1"), changed) == "stale"
    # rad etilgan izoh — rad etilganligicha
    assert justification_state(just(changed, "rejected", "v1"), changed) == "rejected"


def test_stampless_legacy_justification_or_finding_counts_as_valid():
    f = warn(1)
    assert template_score([f], SETTINGS, [just(f, "accepted")])["total"] == 100
    legacy = warn(1)
    del legacy["stamp"]
    assert template_score([legacy], SETTINGS, [just(legacy, "accepted", "v1")])["total"] == 100
    # JSON'dan null bo'lib kelgan muhr ham "muhrsiz"
    null_stamp = warn(1, stamp=None)
    assert template_score([null_stamp], SETTINGS, [just(null_stamp, "accepted", "v1")])["total"] == 100


def test_no_justification_has_no_state():
    assert justification_state(None, warn(1)) is None


def test_engine_stamp_same_key_different_stamp_when_value_changes():
    # J1: 3.1 = 3.1.1 + 3.1.2 (tree_sum)
    c = "kitob.nusxada"

    def run_with(child: int) -> dict:
        values = {"3.1": {c: 10}, "3.1.1": {c: child}, "3.1.2": {c: 1}}
        findings = validate(TemplateInput(template=seed_tpl("J1"), values=values), SETTINGS).findings
        return next(f for f in findings if f["ruleId"] == "J1-AUTO-SUM-3.1")

    a = run_with(3)
    b = run_with(4)
    same = run_with(3)
    assert a["key"] == b["key"]
    assert isinstance(a["stamp"], str)
    assert b["stamp"] != a["stamp"]
    assert same["stamp"] == a["stamp"]


# ───────────────────────── panel uchun ayirmalar ballga mos (qoida bo'yicha maks −15) ─────────────────────────


def test_ten_errors_of_one_rule_each_minus_5_total_minus_15():
    findings = [err(i) for i in range(10)]
    imp = score_impacts(findings, SETTINGS)
    assert imp["score"]["total"] == 85
    assert imp["bySeverity"]["error"] == 15
    one = imp["byKey"][findings[0]["key"]]
    assert one["penalty"] == 5
    assert one["capped"] is True
    assert one["cap"] == SETTINGS["perRuleCap"]
    assert one["ruleTotal"] == 15


def test_empty_required_cells_each_minus_1_total_max_10():
    def req(i: int) -> dict:
        return {**err(i), "key": f"G-REQ@{i}/a", "ruleId": "J1-G-REQ", "ruleType": "required", "penalty": 5}

    findings = [*(req(i) for i in range(14)), warn(1), warn(2)]
    imp = score_impacts(findings, SETTINGS)
    first = imp["byKey"][findings[0]["key"]]
    assert first["penalty"] == SETTINGS["emptyRequiredCell"]["penalty"]
    assert first["capped"] is True
    assert imp["bySeverity"]["error"] == 10
    assert imp["bySeverity"]["warning"] == 4
    assert sum(imp["bySeverity"].values()) == imp["score"]["base"] - imp["score"]["total"]


def test_accepted_fresh_justification_marks_warning_restored():
    f = warn(1)
    imp = score_impacts([f, warn(2)], SETTINGS, [just(f, "accepted", "v1")])
    assert imp["byKey"][f["key"]]["restored"] is True
    assert imp["bySeverity"]["warning"] == 2


def test_empty_form_minus_100_cap_not_applied():
    f = validate(TemplateInput(template=seed_tpl("J1"), values={}), SETTINGS).findings
    imp = score_impacts(f, SETTINGS)
    assert imp["score"]["total"] == 0
    assert imp["bySeverity"]["block"] == 100


# ───────────────────────── audit.test.ts: "ball" ─────────────────────────


def test_required_rule_changed_to_zero_penalty_not_counted_in_completeness_basket():
    f = {"ruleId": "X-G-REQ", "ruleType": "required", "severity": "error", "penalty": 0, "key": "k", "message": ""}
    assert template_score([f, f], SETTINGS)["emptyRequired"]["count"] == 0
    g = {**f, "penalty": 3}
    assert template_score([g, g], SETTINGS)["emptyRequired"]["count"] == 2


def test_late_days_in_asia_tashkent_calendar_days():
    assert late_days("2026-10-03T17:59:00+05:00", "2026-10-03T18:00:00+05:00") == 0
    assert late_days("2026-10-03T23:00:00+05:00", "2026-10-03T18:00:00+05:00") == 1
    # 5-oktabr 02:00 Toshkent = 4-oktabr 21:00 UTC — baribir 2 kun
    assert late_days("2026-10-05T02:00:00+05:00", "2026-10-03T18:00:00+05:00") == 2


def test_late_days_same_instant_in_other_timezone_gives_same_result():
    # 5-oktabr 02:00 Toshkent, UTC ko'rinishida yozilgan
    assert late_days("2026-10-04T21:00:00Z", "2026-10-03T13:00:00Z") == 2
    assert late_days("2026-10-04T21:00:00+00:00", "2026-10-03T18:00:00+05:00") == 2


def test_late_days_not_submitted_is_zero():
    assert late_days(None, "2026-10-03T18:00:00+05:00") == 0


# ───────────────────────── hujjatdagi formulalar ─────────────────────────


def _finding(rule_id: str, i: int, severity: str, penalty: float, rule_type: str = "row_compare") -> dict:
    return {
        "key": f"{rule_id}@{i}/a",
        "ruleId": rule_id,
        "ruleType": rule_type,
        "templateCode": "X",
        "severity": severity,
        "penalty": penalty,
        "cells": [],
        "where": f"{i}/a",
        "expected": None,
        "actual": None,
        "diff": None,
        "message": "m",
    }


def test_template_score_no_findings_is_base():
    s = template_score([], SETTINGS)
    assert s["total"] == 100
    assert s["base"] == 100
    assert s["deductions"] == []
    assert s["blockers"] == 0
    assert s["emptyRequired"] == {"count": 0, "penalty": 0}


def test_template_score_formula_sum_of_capped_rules_minus_empty_required():
    # 100 − min(4×5, 15) − min(2×2, 15) − min(3×1, 10) = 100 − 15 − 4 − 3 = 78
    findings = [
        *(_finding("A", i, "error", 5) for i in range(4)),
        *(_finding("B", i, "warning", 2) for i in range(2)),
        *(_finding("X-G-REQ", i, "error", 5, "required") for i in range(3)),
    ]
    s = template_score(findings, SETTINGS)
    assert s["total"] == 78
    assert s["emptyRequired"] == {"count": 3, "penalty": 3}
    assert [(d["ruleId"], d["raw"], d["capped"]) for d in s["deductions"]] == [("A", 20, 15), ("B", 4, 4)]


def test_template_score_never_below_zero():
    findings = [_finding(f"R{r}", i, "error", 5) for r in range(10) for i in range(3)]  # 10 qoida × 15
    assert template_score(findings, SETTINGS)["total"] == 0


def test_block_and_info_findings_do_not_deduct_but_blockers_are_counted():
    findings = [_finding("B", 1, "block", 0), _finding("B", 2, "block", 0), _finding("I", 1, "info", 0)]
    s = template_score(findings, SETTINGS)
    assert s["total"] == 100
    assert s["blockers"] == 2


def test_only_warnings_are_restored_by_accepted_justification():
    e = _finding("E", 1, "error", 5)
    w = _finding("W", 1, "warning", 2)
    justs = [just(e, "accepted"), just(w, "accepted")]
    assert template_score([e, w], SETTINGS, justs)["total"] == 95  # xato asoslanmaydi, ogohlantirish qaytariladi


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_undecided_or_rejected_justification_does_not_restore(status):
    w = _finding("W", 1, "warning", 2)
    assert template_score([w], SETTINGS, [just(w, status)])["total"] == 98


def test_weighted_score_uses_template_weights():
    # J1 vazni 15, J5 vazni 5: (100×15 + 60×5) / 20 = 90
    assert weighted_score([{"code": "J1", "score": 100}, {"code": "J5", "score": 60}], SETTINGS) == 90
    # aniq berilgan vazn sozlamadagidan ustun
    assert weighted_score([{"code": "J1", "score": 100, "weight": 1}, {"code": "J5", "score": 60, "weight": 1}], SETTINGS) == 80
    assert weighted_score([], SETTINGS) == 0


def test_campaign_score_weighted_minus_late_minus_returned():
    parts = [{"code": "J1", "score": 100}, {"code": "J5", "score": 60}]
    s = campaign_score(parts, SETTINGS, late_days=2, return_count=1)
    assert s["weighted"] == 90
    assert s["latePenalty"] == 4
    assert s["returnPenalty"] == 5
    assert s["total"] == 81


def test_campaign_score_never_below_zero_and_custom_late_policy():
    parts = [{"code": "J1", "score": 10}]
    assert campaign_score(parts, SETTINGS, late_days=30, return_count=1)["total"] == 0
    # e'londagi latePolicy: 1 kun imtiyoz, kuniga 3, maks 9
    policy = {"perDay": 3, "cap": 9, "graceDays": 1}
    full = [{"code": "J1", "score": 100}]
    assert campaign_score(full, SETTINGS, late_days=1, late_policy=policy)["total"] == 100
    assert campaign_score(full, SETTINGS, late_days=3, late_policy=policy)["total"] == 94
    assert campaign_score(full, SETTINGS, late_days=10, late_policy=policy)["total"] == 91


def test_quality_index_03_completeness_05_consistency_02_timeliness():
    assert quality_index(100, 80, 50, SETTINGS) == 80  # 30 + 40 + 10
    assert quality_index(100, 100, 100, SETTINGS) == 100
    assert quality_index(0, 0, 0, SETTINGS) == 0
    assert quality_index(90, 92.6, 75, SETTINGS) == pytest.approx(88.3)  # 27 + 46.3 + 15


def test_scores_round_half_up_to_one_decimal_like_js_math_round():
    # TS: round1(v) = Math.round(v * 10) / 10 — yarim yuqoriga; Python round() (bank yaxlitlashi) boshqa natija berardi.
    # Barcha oraliq qiymatlar ikkilik sanoqda aniq (x.25): 0.25 → 0.3, 90.25 → 90.3, 45.25 → 45.3, 99.25 → 99.3
    assert weighted_score([{"code": "A", "score": 0, "weight": 3}, {"code": "B", "score": 1, "weight": 1}], SETTINGS) == 0.3
    assert weighted_score([{"code": "A", "score": 90, "weight": 3}, {"code": "B", "score": 91, "weight": 1}], SETTINGS) == 90.3
    assert quality_index(0, 90.5, 0, SETTINGS) == 45.3
    assert template_score([_finding("A", 1, "error", 0.75)], SETTINGS)["total"] == 99.3
    policy = {"perDay": 0.75, "cap": 20, "graceDays": 0}
    assert campaign_score([{"code": "J1", "score": 100}], SETTINGS, late_days=1, late_policy=policy)["total"] == 99.3


@pytest.mark.parametrize(
    ("score", "tone"),
    [(100, "good"), (90, "good"), (89.9, "mid"), (70, "mid"), (69.9, "bad"), (0, "bad"), (None, "mid")],
)
def test_score_tone_thresholds(score, tone):
    assert score_tone(score) == tone
