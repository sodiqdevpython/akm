"""`frontend/lib/validation/fill.test.ts` ning Python versiyasi (inkremental test ko'chirilmagan — faqat frontend)."""

from __future__ import annotations

import copy
import re

import pytest

from engine import TemplateInput, fill_share, fill_stats, get_model, template_score, validate

from ._helpers import default_settings, seed_sample, seed_tpl

SETTINGS = default_settings()


def _validate(values: dict, *, dynamic_rows: dict | None = None, previous: dict | None = None) -> list[dict]:
    prev = TemplateInput(template=seed_tpl("J1"), values=previous) if previous is not None else None
    return validate(TemplateInput(template=seed_tpl("J1"), values=values, dynamic_rows=dynamic_rows), SETTINGS, previous=prev).findings


def only_first_row(values: dict) -> dict:
    """Namunaning faqat birinchi to'ldirilgan qatori qoldirilgan nusxasi."""
    for r, cols in values.items():
        if any(v is not None and v != "" for v in cols.values()):
            return {r: copy.deepcopy(cols)}
    return {}


def _not_empty(findings: list[dict]) -> list[dict]:
    return [f for f in findings if f["ruleType"] == "not_empty"]


def _min_fill(findings: list[dict]) -> list[dict]:
    return [f for f in findings if f["ruleType"] == "min_fill"]


# ───────────────────────── bo'sh shakl (not_empty, bloklovchi) ─────────────────────────


def test_form_with_nothing_entered_is_blocker_and_zero_score():
    f = _validate({})
    empty = _not_empty(f)
    assert len(empty) == 1
    assert empty[0]["severity"] == "block"
    assert re.search(r"Shakl bo'sh", empty[0]["message"])
    # "katakka o'tish" birinchi kiritiladigan katakka olib boradi
    assert len(empty[0]["cells"]) == 1
    s = template_score(f, SETTINGS)
    assert s["blockers"] >= 1
    assert s["total"] == 0
    assert s["deductions"][0]["ruleId"] == "J1-G-EMPTY"


@pytest.mark.parametrize("value", [0, "NA"])
def test_single_indicator_or_dash_means_not_empty(value):
    first = fill_stats(get_model(seed_tpl("J1")), {}).first_cell
    assert first is not None
    f = _validate({first["row"]: {first["col"]: value}})
    assert _not_empty(f) == []


def test_blank_string_counts_as_not_entered():
    first = fill_stats(get_model(seed_tpl("J1")), {}).first_cell
    assert first is not None
    f = _validate({first["row"]: {first["col"]: "  "}})
    assert len(_not_empty(f)) == 1


# ───────────────────────── kam to'ldirilgan shakl (min_fill, ogohlantirish) ─────────────────────────


@pytest.fixture(scope="module")
def j1() -> dict:
    return seed_sample("J1")


@pytest.fixture(scope="module")
def sparse(j1) -> dict:
    out = only_first_row(j1["values"])
    assert len(out) == 1, "namunada kamida bitta to'ldirilgan qator bo'lishi kerak"
    return out


def test_full_sample_j1_has_no_min_fill_warning(j1):
    f = _validate(j1["values"], dynamic_rows=j1.get("dynamicRows"), previous=j1["values"])
    assert _min_fill(f) == []


def test_previous_full_now_single_row_gives_justifiable_warning(j1, sparse):
    f = _validate(sparse, previous=j1["values"])
    hits = _min_fill(f)
    assert len(hits) == 1
    w = hits[0]
    assert w["severity"] == "warning"
    assert w["where"] == "*"
    assert re.search(r"kam to'ldirilgan", w["message"])
    assert re.search(r"oldingi davrda", w["message"])
    assert template_score(f, SETTINGS)["total"] < 100


def test_no_previous_or_previous_also_sparse_gives_no_warning(sparse):
    # tabiatan siyrak shakllar (masalan J5)
    assert _min_fill(_validate(sparse)) == []
    assert _min_fill(_validate(sparse, previous=sparse)) == []


def test_fill_stats_counts_rows_and_cells(j1):
    m = get_model(seed_tpl("J1"), j1.get("dynamicRows"))
    full = fill_stats(m, j1["values"])
    assert full.rows > 0
    assert full.filled_rows <= full.rows
    assert full.filled_cells <= full.cells
    assert fill_share(full) > 0.5
    assert fill_stats(m, {}).filled_cells == 0
