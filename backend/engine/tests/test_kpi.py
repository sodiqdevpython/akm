"""`frontend/lib/kpi/kpi.test.ts` ning Python versiyasi.

`toBeCloseTo(x, n)` → |farq| < 0.5 × 10^-n.
"""

from __future__ import annotations

import pytest

from engine import KpiContext, TemplateInput, compute_kpis, prepare, subscription_years

from ._helpers import H1, all_samples, seed_tpl


def close(expected: float, digits: int):
    return pytest.approx(expected, abs=0.5 * 10**-digits)


# ───────────────────────── KPI — Nodirabegim AKM 2026-H1 (11-bo'lim jadvali) ─────────────────────────


@pytest.fixture(scope="module")
def k() -> dict:
    data = {}
    for s in all_samples():
        if s["period"] != H1:
            continue
        inp = TemplateInput(template=seed_tpl(s["code"]), values=s["values"], dynamic_rows=s.get("dynamicRows"))
        data[s["code"]] = prepare(inp).grid.values
    return compute_kpis(KpiContext(data=data))


def test_visits_per_user_70860_div_12953_is_5_47(k):
    assert k["visits_per_user"] == close(5.47, 2)


def test_turnover_266837_div_634227_is_0_42(k):
    assert k["turnover"] == close(0.42, 2)


def test_renewal_is_0_33_percent(k):
    assert k["renewal"] == close(0.33, 2)


def test_remote_share_is_2_3_percent(k):
    assert k["remote_share"] == close(2.3, 1)


def test_online_share_is_0_percent(k):
    assert k["online_share"] == 0


def test_digitized_1574_items_430113_pages(k):
    assert k["digitized"] == 1574
    assert k["pages"] == 430113


def test_vacancy_rate_is_5_6_percent(k):
    assert k["vacancy"] == close(5.56, 1)


def test_specialists_share_is_50_4_percent(k):
    assert k["specialists"] == close(50.4, 1)


def test_social_audience_is_14900(k):
    assert k["social"] == 14900


# ───────────────────────── Obuna dinamikasi — faqat teng oraliqlar (Y7) ─────────────────────────

J10 = {"org": {"y2027.mahalliy.gazeta": 121, "y2026.mahalliy.gazeta": 110, "y2025.mahalliy.gazeta": 100}}


def _subs(period: str | None = None) -> float | None:
    return compute_kpis(KpiContext(data={"J10": J10}, period=period))["subscriptions"]


def test_subscriptions_period_ending_at_year_end_takes_years_from_period():
    assert _subs("2026-H2") == close(10, 10)
    assert _subs("2027-Y") == close(10, 10)
    assert _subs("2026-Q4") == close(10, 10)
    assert subscription_years("2026-H2") == {"cur": "y2026", "prev": "y2025"}


def test_subscriptions_year_to_date_vs_full_year_not_compared():
    assert _subs("2026-H1") is None
    assert _subs("2026-Q2") is None
    assert _subs() is None
