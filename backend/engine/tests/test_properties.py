"""Xossa testlari (hypothesis): har qanday kirish uchun bajarilishi shart bo'lgan invariantlar.

Kutilgan xulq spetsifikatsiyadan: katak manzili sintaksisi (`refs.ts`), qiymat semantikasi (`values.ts`),
ball formulasi (LOYIHA-HAQIDA.md 8-bo'lim), kechikish — Toshkent kalendar kunlari.
"""

from __future__ import annotations

import math
import os
from datetime import datetime, timedelta, timezone

from hypothesis import given, settings
from hypothesis import strategies as st

from engine import (
    RULE_TYPES,
    campaign_score,
    eval_expr,
    format_ref,
    is_empty,
    late_days,
    num,
    parse_ref,
    template_score,
    values_equal,
    weighted_score,
)

from ._helpers import col, default_settings, make_template, of_rule, row, run

SETTINGS = default_settings()
#: misollar soni; chuqurroq qidiruv uchun: ENGINE_HYPOTHESIS_EXAMPLES=2000 (sukutda tez — butun fayl ~3 s)
FAST = settings(max_examples=int(os.environ.get("ENGINE_HYPOTHESIS_EXAMPLES", "60")), deadline=None)

# ───────────────────────── strategiyalar ─────────────────────────

template_codes = st.from_regex(r"[A-Z][A-Z0-9]{0,4}", fullmatch=True)
row_codes = st.from_regex(r"[0-9A-Za-z]{1,3}(\.[0-9a-z]{1,3}){0,3}", fullmatch=True)
col_paths = st.from_regex(r"[a-z][a-z0-9_]{0,6}(\.[a-z][a-z0-9_]{0,6}){0,2}", fullmatch=True)

finite = st.floats(allow_nan=False, allow_infinity=False, width=64, min_value=-1e12, max_value=1e12)
numbers = st.one_of(st.integers(min_value=-(10**9), max_value=10**9), finite)
pairs = st.fixed_dictionaries({"a": st.none() | st.integers(0, 1000), "b": st.none() | st.integers(0, 1000)})
cell_values = st.one_of(st.none(), numbers, st.just("NA"), st.text(max_size=5), pairs)


@st.composite
def findings(draw: st.DrawFn, max_size: int = 25) -> list[dict]:
    """Dvigatel chiqaradigan ko'rinishdagi topilmalar: bloklovchi/ma'lumot — 0 ayirma, kalitlar takrorlanmaydi."""
    n = draw(st.integers(0, max_size))
    out = []
    for i in range(n):
        severity = draw(st.sampled_from(["block", "error", "warning", "info"]))
        penalty = 0 if severity in ("block", "info") else draw(st.integers(0, 20) | st.sampled_from([0.5, 1.5, 2.5]))
        rule_id = draw(st.sampled_from(["R1", "R2", "R3", "R4", "X-G-REQ", "X-G-EMPTY"]))
        rule_type = {"X-G-REQ": "required", "X-G-EMPTY": "not_empty"}.get(rule_id) or draw(
            st.sampled_from([t for t in RULE_TYPES if t not in ("required", "not_empty")])
        )
        out.append(
            {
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
        )
    return out


# ───────────────────────── katak manzili ─────────────────────────


@FAST
@given(t=template_codes, r=row_codes, c=col_paths)
def test_parse_ref_round_trips_format_ref(t, r, c):
    ref = parse_ref(format_ref(t, r, c))
    assert (ref.template, ref.row, ref.col) == (t, r, c)
    assert format_ref(ref.template, ref.row, ref.col) == f"{t}:{r}/{c}"


@FAST
@given(t=template_codes, r=row_codes, c=col_paths)
def test_parse_ref_without_template_or_column(t, r, c):
    # shablonsiz manzil — sukutdagi shablon olinadi; ustunsiz — butun qator
    local = parse_ref(format_ref(None, r, c), t)
    assert (local.template, local.row, local.col) == (t, r, c)
    whole_row = parse_ref(format_ref(t, r))
    assert (whole_row.template, whole_row.row, whole_row.col) == (t, r, None)
    bare = parse_ref(format_ref(None, r, c))
    assert (bare.template, bare.row, bare.col) == (None, r, c)


# ───────────────────────── qiymatlar ─────────────────────────


@FAST
@given(a=cell_values, b=cell_values)
def test_values_equal_is_symmetric(a, b):
    assert values_equal(a, b) == values_equal(b, a)


@FAST
@given(a=cell_values)
def test_values_equal_is_reflexive_and_empty_equals_none(a):
    assert values_equal(a, a) is True
    if is_empty(a):
        assert values_equal(a, None) is True
    else:
        assert values_equal(a, None) is False


@FAST
@given(
    v=st.one_of(
        st.none(),
        st.text(max_size=8),
        st.booleans(),
        pairs,
        st.lists(st.integers(), max_size=3),
        st.just("NA"),
        st.sampled_from([math.nan, math.inf, -math.inf]),
    )
)
def test_num_is_none_for_non_numbers(v):
    assert num(v) is None


@FAST
@given(v=numbers)
def test_num_returns_finite_numbers_unchanged(v):
    assert num(v) == v


@FAST
@given(a=st.none() | st.integers(-1000, 1000), b=st.none() | st.integers(-1000, 1000))
def test_expr_addition_treats_single_empty_as_zero(a, b):
    r = eval_expr("a + b", {"a": a, "b": b}.get)
    if a is None and b is None:
        assert r is None
    else:
        assert r == (a or 0) + (b or 0)
    assert eval_expr("b + a", {"a": a, "b": b}.get) == r


# ───────────────────────── ball ─────────────────────────


@FAST
@given(fs=findings())
def test_template_score_total_is_within_zero_and_base(fs):
    s = template_score(fs, SETTINGS)
    assert 0 <= s["total"] <= s["base"] == SETTINGS["base"]
    assert s["blockers"] == sum(1 for f in fs if f["severity"] == "block")
    assert all(0 <= d["capped"] <= d["raw"] for d in s["deductions"])
    assert s["emptyRequired"]["penalty"] <= SETTINGS["emptyRequiredCell"]["cap"]


@FAST
@given(fs=findings(), extra=findings(max_size=3))
def test_template_score_never_increases_when_findings_are_added(fs, extra):
    before = template_score(fs, SETTINGS)["total"]
    more = [*fs, *({**f, "key": f"extra-{i}", "where": f"extra-{i}"} for i, f in enumerate(extra))]
    assert template_score(more, SETTINGS)["total"] <= before


@FAST
@given(fs=findings(), penalty=st.integers(1, 20), severity=st.sampled_from(["error", "warning"]))
def test_template_score_drops_by_at_most_the_added_penalty(fs, penalty, severity):
    added = {
        "key": "NEW@1/a",
        "ruleId": "NEW",
        "ruleType": "row_compare",
        "templateCode": "X",
        "severity": severity,
        "penalty": penalty,
        "where": "1/a",
        "message": "m",
    }
    before = template_score(fs, SETTINGS)["total"]
    after = template_score([*fs, added], SETTINGS)["total"]
    assert after <= before
    assert before - after <= min(penalty, SETTINGS["perRuleCap"]) + 1e-9
    if before >= SETTINGS["perRuleCap"]:
        assert before - after == min(penalty, SETTINGS["perRuleCap"])


@FAST
@given(fs=findings())
def test_accepted_justifications_never_lower_the_score(fs):
    justs = [{"id": f"j{i}", "findingKey": f["key"], "ruleId": f["ruleId"], "status": "accepted"} for i, f in enumerate(fs)]
    assert template_score(fs, SETTINGS, justs)["total"] >= template_score(fs, SETTINGS)["total"]


parts_strategy = st.lists(
    st.fixed_dictionaries(
        {
            "code": st.sampled_from(["J1", "J2", "J5", "IR", "ZZ"]),
            "score": st.integers(0, 100) | st.floats(0, 100).map(lambda x: round(x, 1)),
        }
    ),
    min_size=1,
    max_size=9,
)


@FAST
@given(parts=parts_strategy)
def test_weighted_score_lies_between_min_and_max_part(parts):
    w = weighted_score(parts, SETTINGS)
    scores = [p["score"] for p in parts]
    assert min(scores) - 0.05 <= w <= max(scores) + 0.05


@FAST
@given(parts=parts_strategy, late=st.integers(0, 60), returns=st.integers(0, 3))
def test_campaign_score_is_bounded_and_penalties_are_capped(parts, late, returns):
    s = campaign_score(parts, SETTINGS, late_days=late, return_count=returns)
    assert 0 <= s["total"] <= s["weighted"]
    assert s["latePenalty"] == min(late * SETTINGS["late"]["perDay"], SETTINGS["late"]["cap"])
    assert s["returnPenalty"] == returns * SETTINGS["returnedForRevision"]["penalty"]
    assert s["total"] <= campaign_score(parts, SETTINGS)["total"]


# ───────────────────────── kechikish ─────────────────────────

TASHKENT = timezone(timedelta(hours=5))
moments = st.datetimes(
    min_value=datetime(2025, 1, 1),
    max_value=datetime(2027, 12, 31),
    timezones=st.sampled_from([TASHKENT, timezone.utc, timezone(timedelta(hours=-8))]),
).map(lambda d: d.replace(microsecond=0))


@FAST
@given(submitted=moments, deadline=moments)
def test_late_days_zero_when_on_time_and_at_least_one_otherwise(submitted, deadline):
    days = late_days(submitted.isoformat(), deadline.isoformat())
    if submitted <= deadline:
        assert days == 0
    else:
        # mustaqil hisob: Toshkent (UTC+5) kalendar sanalari farqi, kamida 1
        calendar = (submitted.astimezone(TASHKENT).date() - deadline.astimezone(TASHKENT).date()).days
        assert days == max(1, calendar)
        assert days >= 1


@FAST
@given(deadline=moments, a=st.integers(0, 10**7), b=st.integers(0, 10**7))
def test_late_days_is_monotonic_in_submission_time(deadline, a, b):
    early, late = sorted([a, b])
    d_early = late_days((deadline + timedelta(seconds=early)).isoformat(), deadline.isoformat())
    d_late = late_days((deadline + timedelta(seconds=late)).isoformat(), deadline.isoformat())
    assert d_early <= d_late


# ───────────────────────── dvigatel: Σ qoidasi ─────────────────────────

TREE = make_template(rows=[row("1", "Jami", [row("1.1"), row("1.2"), row("1.3")], childrenRelation="sum")], columns=[col("a")])


@FAST
@given(kids=st.lists(st.none() | st.integers(0, 10**6), min_size=3, max_size=3), delta=st.integers(-1000, 1000))
def test_tree_sum_reports_exact_difference_or_nothing(kids, delta):
    values = {f"1.{i + 1}": {"a": k} for i, k in enumerate(kids)}
    filled = [k for k in kids if k is not None]
    total = sum(filled)
    values["1"] = {"a": total + delta}
    hits = of_rule(run(TREE, values), "T1-AUTO-SUM-1")
    if not filled or delta == 0:
        assert hits == []  # bolalar hammasi bo'sh — ishlamaydi; teng — topilma yo'q
    else:
        assert [(f["actual"], f["expected"], f["diff"]) for f in hits] == [(total + delta, total, delta)]
        assert hits[0]["autoFix"]["patches"] == [{"row": "1", "col": "a", "value": total}]
