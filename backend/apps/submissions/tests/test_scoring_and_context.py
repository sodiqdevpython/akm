"""Dvigatel konteksti va ballni qotirish.

Spetsifikatsiya: docs/submissions-spec.md — 6-bo'lim (kontekst jadvali: `current`, `related`, `previous`, `sub_periods`,
`settings`, asoslashlar; «faqat shu tashkilotning o'z hisobotlaridan»; natija dvigatelniki bilan aynan bir xil), 5-bo'lim
(«Serverda qotirish» — 7-invariant), 2.1 («butun sonli ball JSON'da butun son»), 2.6 («eskirgan qabul qilingan asoslash
ballni qaytarmaydi»), 1-bo'lim (ball sozlamalari — har doim `scoringSnapshot`), 14-bo'lim (12-qaror).

Har bir kontekst turi uchun shunday qoidali shakl olinadiki, kontekst HAQIQATAN ishlatilgandagina topilma chiqadi:
`cross_table` (qo'shni shakl), `period_change` (oldingi davr), `period_cumulative` (choraklar), fayl ustunli
`conditional_required` (biriktirmalar). Kutilgan natija — `engine.validate` / `engine.template_score` (orakul).
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

import engine
from apps.templates.models import Template

from .utils import (
    ERROR_KEY,
    PERIOD,
    WARNING_KEY,
    World,
    attach,
    change_settings,
    clean_values,
    close_campaign,
    delete_attachment,
    engine_input,
    error_values,
    fetch,
    fill_and_submit,
    force,
    form,
    get_settings,
    get_version,
    justify,
    next_version,
    only,
    open_campaign,
    oracle,
    results,
    save,
    stored,
    sub_id,
    submit,
    validate,
    warning_values,
    with_cells,
)

pytestmark = pytest.mark.django_db

CROSS_KEY = "K2-X01@2/a"
CHANGE_KEY = "P1-C01@2/a"
CUMULATIVE_KEY = "C1-Y01@1/a"
FILE_KEY = "D1-F01@1/dalil"
TWO_ROWS = [{"code": "1", "label": "Bir"}, {"code": "2", "label": "Ikki"}]


def keys(body: dict[str, Any]) -> list[str]:
    return [finding["key"] for finding in body["findings"]]


def decide(pk: int, status: str) -> None:
    """7-bosqich qarorini taqlid qiladi: asoslash holatini to'g'ridan-to'g'ri bazada o'rnatadi."""
    from apps.submissions.models import Justification

    Justification.objects.filter(pk=pk).update(status=status)


# ───────────── shakllar ─────────────


def cross_forms() -> tuple[Template, Template]:
    """K1 — oddiy shakl; K2 — `2/a` K1 dagi `2/a` ga teng bo'lishi kerak (`cross_table`, error)."""
    rule = {
        "id": "K2-X01",
        "type": "cross_table",
        "left": "2/a",
        "op": "==",
        "right": "K1:2/a",
        "severity": "error",
        "message": "K2 dagi 2/a K1 dagi 2/a ga teng bo'lishi kerak",
    }
    return form("K1", ["district"]), form("K2", ["district"], rules=[rule])


def change_form(**over: Any) -> Template:
    """P1 — `2/a` oldingi davrga nisbatan ±10% dan ko'p o'zgarmasligi kerak (`period_change`, warning)."""
    rule = {"id": "P1-C01", "type": "period_change", "cell": "2/a", "maxChange": 0.1, "severity": "warning", "message": "Keskin o'zgarish"}
    return form("P1", ["district"], rules=[rule], **over)


def cumulative_form() -> Template:
    """C1 — yig'ma davr qiymati har bir chorakdan kam bo'lmasligi kerak (`period_cumulative`, error; `flow` ustun)."""
    rule = {"id": "C1-Y01", "type": "period_cumulative", "columns": "*", "severity": "error", "message": "Yig'ma davr chorakdan kam"}
    return form("C1", ["district"], columns=[{"key": "a", "label": "A", "measure": "flow"}], rows=TWO_ROWS, rules=[rule])


def evidence_form() -> Template:
    """D1 — `a` > 0 bo'lsa `dalil` (fayl ustuni) majburiy: qatorga fayl biriktirilgan bo'lsa bajarilgan hisoblanadi."""
    rule = {
        "id": "D1-F01",
        "type": "conditional_required",
        "if": "a > 0",
        "then": "dalil",
        "severity": "error",
        "message": "Dalil fayli biriktirilishi kerak",
    }
    columns = [{"key": "a", "label": "A"}, {"key": "dalil", "label": "Dalil", "valueType": "file"}]
    return form("D1", ["district"], columns=columns, rows=TWO_ROWS, rules=[rule])


def campaign_for(manager: APIClient, world: World, templates: list[Template], period: str = PERIOD, *orgs: Any) -> dict[str, Any]:
    """Kosonsoy (va berilgan boshqa tashkilotlar) uchun ochiq e'lon."""
    return open_campaign(manager, templates, period=period, audience=only(world.tree.kosonsoy, *orgs))


# ───────────── related: shu e'londagi boshqa shakllar ─────────────


@pytest.fixture
def cross(manager: APIClient, world: World) -> dict[str, Any]:
    k1, k2 = cross_forms()
    campaign = campaign_for(manager, world, [k1, k2], PERIOD, world.tree.chust)
    t = world.tree
    return {
        "campaign": campaign,
        "k1": k1,
        "k2": k2,
        "own_k1": sub_id(campaign, t.kosonsoy, k1),
        "own_k2": sub_id(campaign, t.kosonsoy, k2),
        "chust_k1": sub_id(campaign, t.chust, k1),
        "chust_k2": sub_id(campaign, t.chust, k2),
    }


def test_related_qoshni_shakl_qiymati_haqiqatan_ishlatiladi(district_akm: APIClient, cross: dict[str, Any]) -> None:
    settings = cross["campaign"]["scoringSnapshot"]
    save(district_akm, cross["own_k1"], {"2": {"a": 7}})  # qoralama — joriy qiymatlari bilan kontekstga kiradi
    save(district_akm, cross["own_k2"], {"2": {"a": 5}})

    body = validate(district_akm, cross["own_k2"])
    related = [engine_input(cross["k1"], {"2": {"a": 7}})]
    findings, score = oracle(cross["k2"], {"2": {"a": 5}}, settings, related=related)
    assert keys(body) == [CROSS_KEY]
    assert (body["findings"], body["score"]) == (findings, score)
    assert body["score"]["total"] == 95

    save(district_akm, cross["own_k1"], {"2": {"a": 5}})  # qo'shni shakl tuzatildi
    assert keys(validate(district_akm, cross["own_k2"])) == []


def test_related_tanada_berilgan_qiymatlar_bilan_ham(district_akm: APIClient, cross: dict[str, Any]) -> None:
    save(district_akm, cross["own_k1"], {"2": {"a": 7}})
    assert keys(validate(district_akm, cross["own_k2"], values={"2": {"a": 5}})) == [CROSS_KEY]
    assert keys(validate(district_akm, cross["own_k2"], values={"2": {"a": 7}})) == []


@pytest.mark.parametrize("status", ["draft", "submitted", "in_review", "returned", "accepted"])
def test_related_ga_boshlanmagan_va_muddati_otgandan_boshqa_holatlar_kiradi(
    district_akm: APIClient, cross: dict[str, Any], status: str
) -> None:
    save(district_akm, cross["own_k2"], {"2": {"a": 5}})
    force(cross["own_k1"], status, values={"2": {"a": 7}})
    assert keys(validate(district_akm, cross["own_k2"])) == [CROSS_KEY]


@pytest.mark.parametrize("status", ["not_started", "missed"])
def test_related_ga_boshlanmagan_va_muddati_otgan_hisobot_kirmaydi(district_akm: APIClient, cross: dict[str, Any], status: str) -> None:
    """Qiymatlari bo'lsa ham (masalan qayta ochilgan `not_started` yoki `missed`) — kontekstga olinmaydi."""
    save(district_akm, cross["own_k2"], {"2": {"a": 5}})
    force(cross["own_k1"], status, values={"2": {"a": 7}})
    body = validate(district_akm, cross["own_k2"])
    assert keys(body) == []
    assert body["score"]["total"] == 100


def test_related_faqat_shu_tashkilotning_oz_hisobotlaridan(
    district_akm: APIClient, neighbour_akm: APIClient, cross: dict[str, Any]
) -> None:
    """Boshqa tashkilot ma'lumoti hech qachon aralashmaydi."""
    save(neighbour_akm, cross["chust_k1"], {"2": {"a": 7}})  # Chustning K1 i — boshqacha
    save(district_akm, cross["own_k1"], {"2": {"a": 5}})
    save(district_akm, cross["own_k2"], {"2": {"a": 5}})
    assert keys(validate(district_akm, cross["own_k2"])) == []  # Kosonsoyniki o'zaro mos

    save(neighbour_akm, cross["chust_k2"], {"2": {"a": 5}})
    assert keys(validate(neighbour_akm, cross["chust_k2"])) == ["K2-X01@2/a"]  # Chustniki esa — yo'q
    save(district_akm, cross["own_k1"], {"2": {"a": 7}})
    assert keys(validate(neighbour_akm, cross["chust_k2"])) == ["K2-X01@2/a"]
    assert keys(validate(district_akm, cross["own_k2"])) == [CROSS_KEY]


def test_related_faqat_shu_elondagi_shakllar(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """Boshqa davr e'lonidagi K1 «qo'shni shakl» emas."""
    k1, k2 = cross_forms()
    earlier = campaign_for(manager, world, [k1], "2026-Q2")
    current = campaign_for(manager, world, [k2], PERIOD)
    save(district_akm, sub_id(earlier, world.tree.kosonsoy, k1), {"2": {"a": 7}})
    own_k2 = sub_id(current, world.tree.kosonsoy, k2)
    save(district_akm, own_k2, {"2": {"a": 5}})
    assert keys(validate(district_akm, own_k2)) == []


def test_qoshni_shakl_tahriri_qotirilgan_natijaga_tasir_qilmaydi(district_akm: APIClient, cross: dict[str, Any]) -> None:
    """7-invariant: yuborishda kontekst bilan qotirilgan topilma keyin qo'shni shakl o'zgarsa ham joyida."""
    save(district_akm, cross["own_k1"], {"2": {"a": 7}})
    save(district_akm, cross["own_k2"], {"2": {"a": 5}})
    (submitted,) = submit(district_akm, cross["own_k2"])
    assert (keys(submitted), submitted["frozenScore"]) == ([CROSS_KEY], 95)

    save(district_akm, cross["own_k1"], {"2": {"a": 5}})  # qo'shni shakl endi mos
    after = fetch(district_akm, cross["own_k2"])
    assert (after["findings"], after["score"], after["frozenScore"]) == (submitted["findings"], submitted["score"], 95)
    assert keys(validate(district_akm, cross["own_k2"])) == []  # jonli tekshiruv esa yangi kontekst bilan


def test_birga_yuborilgan_shakllar_bir_birining_kontekstida(district_akm: APIClient, cross: dict[str, Any]) -> None:
    save(district_akm, cross["own_k1"], {"2": {"a": 7}})
    save(district_akm, cross["own_k2"], {"2": {"a": 5}})
    first, second = submit(district_akm, cross["own_k1"], cross["own_k2"])
    assert (first["frozenScore"], keys(first)) == (100, [])
    assert (second["frozenScore"], keys(second)) == (95, [CROSS_KEY])


# ───────────── previous: oldingi davr ─────────────


def previous_pair(manager: APIClient, world: World, cur_period: str = PERIOD, prev_period: str = "2026-Q2") -> dict[str, Any]:
    template = change_form()
    earlier = campaign_for(manager, world, [template], prev_period, world.tree.chust)
    current = campaign_for(manager, world, [template], cur_period, world.tree.chust)
    t = world.tree
    return {
        "template": template,
        "earlier": earlier,
        "current": current,
        "prev": sub_id(earlier, t.kosonsoy, template),
        "cur": sub_id(current, t.kosonsoy, template),
        "chust_prev": sub_id(earlier, t.chust, template),
        "chust_cur": sub_id(current, t.chust, template),
    }


def test_previous_oldingi_davr_hisoboti_haqiqatan_ishlatiladi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    pair = previous_pair(manager, world)
    save(district_akm, pair["prev"], {"2": {"a": 100}})
    save(district_akm, pair["cur"], {"2": {"a": 200}})

    body = validate(district_akm, pair["cur"])
    previous = engine_input(pair["template"], {"2": {"a": 100}}, "2026-Q2")
    findings, score = oracle(pair["template"], {"2": {"a": 200}}, pair["current"]["scoringSnapshot"], previous=previous)
    assert keys(body) == [CHANGE_KEY]
    assert (body["findings"], body["score"]) == (findings, score)
    assert body["score"]["total"] == 98
    assert "100 → 200" in body["findings"][0]["message"]

    save(district_akm, pair["prev"], {"2": {"a": 195}})  # endi o'zgarish 10% dan kam
    assert keys(validate(district_akm, pair["cur"])) == []


def test_oldingi_davr_eloni_bolmasa_previous_yoq(manager: APIClient, district_akm: APIClient, world: World) -> None:
    template = change_form()
    current = campaign_for(manager, world, [template])
    pk = sub_id(current, world.tree.kosonsoy, template)
    save(district_akm, pk, {"2": {"a": 200}})
    assert keys(validate(district_akm, pk)) == []


@pytest.mark.parametrize(
    ("cur_period", "prev_period"),
    [("2026-Q3", "2026-Q2"), ("2026-Q1", "2025-Q4"), ("2026-H2", "2026-Q2"), ("2026-H1", "2025-Q4"), ("2026-Y", "2025-Q4")],
)
def test_previous_davri_engine_previous_stock_period(
    manager: APIClient, district_akm: APIClient, world: World, cur_period: str, prev_period: str
) -> None:
    """Oldingi davr — davr boshidan oldingi chorak (`engine.previous_stock_period`)."""
    assert engine.previous_stock_period(cur_period) == prev_period
    pair = previous_pair(manager, world, cur_period, prev_period)
    save(district_akm, pair["prev"], {"2": {"a": 100}})
    save(district_akm, pair["cur"], {"2": {"a": 200}})
    assert keys(validate(district_akm, pair["cur"])) == [CHANGE_KEY]


def test_boshqa_davrdagi_elon_previous_emas(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """2026-Q3 uchun oldingi davr — 2026-Q2; 2026-Q1 dagi hisobot hisobga olinmaydi."""
    pair = previous_pair(manager, world, "2026-Q3", "2026-Q1")
    save(district_akm, pair["prev"], {"2": {"a": 100}})
    save(district_akm, pair["cur"], {"2": {"a": 200}})
    assert keys(validate(district_akm, pair["cur"])) == []


@pytest.mark.parametrize("status", ["not_started", "draft", "submitted", "in_review", "returned", "accepted"])
def test_previous_ga_muddati_otgandan_boshqa_har_qanday_holat_kiradi(
    manager: APIClient, district_akm: APIClient, world: World, status: str
) -> None:
    """14-bo'lim 12-qaror: `not_started` oldingi davr hisoboti ham `previous` ga kiradi — faqat `missed` chiqariladi."""
    pair = previous_pair(manager, world)
    force(pair["prev"], status, values={"2": {"a": 100}})
    save(district_akm, pair["cur"], {"2": {"a": 200}})
    assert keys(validate(district_akm, pair["cur"])) == [CHANGE_KEY]


def test_previous_ga_muddati_otgan_hisobot_kirmaydi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    pair = previous_pair(manager, world)
    save(district_akm, pair["prev"], {"2": {"a": 100}})
    save(district_akm, pair["cur"], {"2": {"a": 200}})
    assert keys(validate(district_akm, pair["cur"])) == [CHANGE_KEY]

    close_campaign(manager, pair["earlier"]["id"])  # yuborilmagan qoralama → `missed`
    assert stored(pair["prev"])["status"] == "missed"
    assert stored(pair["prev"])["values"] == {"2": {"a": 100}}  # qiymatlar saqlangan, lekin kontekstga kirmaydi
    assert keys(validate(district_akm, pair["cur"])) == []


def test_yopilgan_elondagi_yuborilgan_hisobot_previous_boladi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """«Davrdagi e'lon» — shu davr uchun `published` yoki `closed` e'lon."""
    pair = previous_pair(manager, world)
    save(district_akm, pair["prev"], {"2": {"a": 100}})
    submit(district_akm, pair["prev"])
    close_campaign(manager, pair["earlier"]["id"])
    assert stored(pair["prev"])["status"] == "submitted"
    save(district_akm, pair["cur"], {"2": {"a": 200}})
    assert keys(validate(district_akm, pair["cur"])) == [CHANGE_KEY]


def test_previous_faqat_shu_tashkilotning_hisoboti(
    manager: APIClient, district_akm: APIClient, neighbour_akm: APIClient, world: World
) -> None:
    pair = previous_pair(manager, world)
    save(neighbour_akm, pair["chust_prev"], {"2": {"a": 100}})  # Chustning oldingi davri
    save(district_akm, pair["cur"], {"2": {"a": 200}})  # Kosonsoyning oldingi davri — bo'sh
    force(pair["prev"], "draft")
    assert keys(validate(district_akm, pair["cur"])) == []

    save(neighbour_akm, pair["chust_cur"], {"2": {"a": 200}})
    assert keys(validate(neighbour_akm, pair["chust_cur"])) == [CHANGE_KEY]


def test_previous_shaklning_istalgan_versiyasi_boyicha(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """Oldingi davr hisoboti shakl KODI bo'yicha topiladi — o'sha paytdagi (eski) versiyada bo'lsa ham."""
    v1 = change_form()
    earlier = campaign_for(manager, world, [v1], "2026-Q2")
    v2 = next_version(v1)
    current = campaign_for(manager, world, [v2], PERIOD)
    prev, cur = sub_id(earlier, world.tree.kosonsoy, v1), sub_id(current, world.tree.kosonsoy, v2)
    assert (stored(prev)["template_id"], stored(cur)["template_id"]) == (v1.pk, v2.pk)

    save(district_akm, prev, {"2": {"a": 100}})
    save(district_akm, cur, {"2": {"a": 200}})
    body = validate(district_akm, cur)
    assert keys(body) == [CHANGE_KEY]
    previous = engine_input(v1, {"2": {"a": 100}}, "2026-Q2")
    assert body["findings"] == oracle(v2, {"2": {"a": 200}}, current["scoringSnapshot"], previous=previous)[0]


def test_previous_boshqa_kodli_shakl_emas(manager: APIClient, district_akm: APIClient, world: World) -> None:
    template = change_form()
    other = form("P2", ["district"])
    earlier = campaign_for(manager, world, [other], "2026-Q2")
    current = campaign_for(manager, world, [template], PERIOD)
    save(district_akm, sub_id(earlier, world.tree.kosonsoy, other), {"2": {"a": 100}})
    cur = sub_id(current, world.tree.kosonsoy, template)
    save(district_akm, cur, {"2": {"a": 200}})
    assert keys(validate(district_akm, cur)) == []


def test_oldingi_davr_tahriri_qotirilgan_natijaga_tasir_qilmaydi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    pair = previous_pair(manager, world)
    save(district_akm, pair["prev"], {"2": {"a": 100}})
    save(district_akm, pair["cur"], {"2": {"a": 200}})
    (submitted,) = submit(district_akm, pair["cur"])
    assert (keys(submitted), submitted["frozenScore"]) == ([CHANGE_KEY], 98)

    save(district_akm, pair["prev"], {"2": {"a": 200}})
    after = fetch(district_akm, pair["cur"])
    assert (after["findings"], after["frozenScore"]) == (submitted["findings"], 98)


# ───────────── sub_periods: yig'ma davr ichidagi choraklar ─────────────


def half_year(manager: APIClient, world: World) -> dict[str, Any]:
    template = cumulative_form()
    t = world.tree
    quarters = {period: campaign_for(manager, world, [template], period, t.chust) for period in ("2026-Q1", "2026-Q2")}
    half = campaign_for(manager, world, [template], "2026-H1", t.chust)
    return {
        "template": template,
        "half_campaign": half,
        "quarters": quarters,
        "q1": sub_id(quarters["2026-Q1"], t.kosonsoy, template),
        "q2": sub_id(quarters["2026-Q2"], t.kosonsoy, template),
        "half": sub_id(half, t.kosonsoy, template),
        "chust_q1": sub_id(quarters["2026-Q1"], t.chust, template),
        "chust_half": sub_id(half, t.chust, template),
    }


def test_sub_periods_choraklar_haqiqatan_ishlatiladi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """`2026-H1` → `2026-Q1`, `2026-Q2` (`engine.sub_quarters`)."""
    assert engine.sub_quarters("2026-H1") == ["2026-Q1", "2026-Q2"]
    scene = half_year(manager, world)
    save(district_akm, scene["q1"], {"1": {"a": 20}})
    save(district_akm, scene["q2"], {"1": {"a": 5}})
    save(district_akm, scene["half"], {"1": {"a": 10}})

    body = validate(district_akm, scene["half"])
    sub_periods = [
        engine_input(scene["template"], {"1": {"a": 20}}, "2026-Q1"),
        engine_input(scene["template"], {"1": {"a": 5}}, "2026-Q2"),
    ]
    findings, score = oracle(
        scene["template"], {"1": {"a": 10}}, scene["half_campaign"]["scoringSnapshot"], "2026-H1", sub_periods=sub_periods
    )
    assert keys(body) == [CUMULATIVE_KEY]
    assert (body["findings"], body["score"]) == (findings, score)
    assert "yarim yillik 10 < 1-chorak 20" in body["findings"][0]["message"]
    assert body["score"]["total"] == 95

    save(district_akm, scene["q2"], {"1": {"a": 30}})  # ikkinchi chorak ham kattaroq
    body = validate(district_akm, scene["half"])
    assert keys(body) == [CUMULATIVE_KEY, CUMULATIVE_KEY]
    assert body["score"]["total"] == 90

    save(district_akm, scene["half"], {"1": {"a": 50}})
    assert keys(validate(district_akm, scene["half"])) == []


@pytest.mark.parametrize("status", ["draft", "submitted", "in_review", "returned", "accepted"])
def test_sub_periods_ga_kiradigan_holatlar(manager: APIClient, district_akm: APIClient, world: World, status: str) -> None:
    scene = half_year(manager, world)
    force(scene["q1"], status, values={"1": {"a": 20}})
    save(district_akm, scene["half"], {"1": {"a": 10}})
    assert keys(validate(district_akm, scene["half"])) == [CUMULATIVE_KEY]


@pytest.mark.parametrize("status", ["not_started", "missed"])
def test_sub_periods_ga_boshlanmagan_va_muddati_otgan_chorak_kirmaydi(
    manager: APIClient, district_akm: APIClient, world: World, status: str
) -> None:
    scene = half_year(manager, world)
    force(scene["q1"], status, values={"1": {"a": 20}})
    save(district_akm, scene["half"], {"1": {"a": 10}})
    assert keys(validate(district_akm, scene["half"])) == []


def test_sub_periods_faqat_shu_tashkilotning_choraklari(
    manager: APIClient, district_akm: APIClient, neighbour_akm: APIClient, world: World
) -> None:
    scene = half_year(manager, world)
    save(neighbour_akm, scene["chust_q1"], {"1": {"a": 20}})  # Chustning choragi
    save(district_akm, scene["half"], {"1": {"a": 10}})
    assert keys(validate(district_akm, scene["half"])) == []
    save(neighbour_akm, scene["chust_half"], {"1": {"a": 10}})
    assert keys(validate(neighbour_akm, scene["chust_half"])) == [CUMULATIVE_KEY]


def test_chorak_elonida_sub_periods_bosh(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """Chorak uchun `sub_quarters` bo'sh — yig'ma davr qoidasi ishlamaydi (oldingi chorakda katta qiymat bo'lsa ham)."""
    assert engine.sub_quarters("2026-Q2") == []
    scene = half_year(manager, world)
    save(district_akm, scene["q1"], {"1": {"a": 20}})
    save(district_akm, scene["q2"], {"1": {"a": 5}})
    assert keys(validate(district_akm, scene["q2"])) == []


def test_yillik_elonda_tort_chorak(manager: APIClient, district_akm: APIClient, world: World) -> None:
    assert engine.sub_quarters("2026-Y") == ["2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4"]
    template = cumulative_form()
    q4 = campaign_for(manager, world, [template], "2026-Q4")
    year = campaign_for(manager, world, [template], "2026-Y")
    save(district_akm, sub_id(q4, world.tree.kosonsoy, template), {"1": {"a": 40}})
    pk = sub_id(year, world.tree.kosonsoy, template)
    save(district_akm, pk, {"1": {"a": 10}})
    body = validate(district_akm, pk)
    assert keys(body) == [CUMULATIVE_KEY]
    assert "yillik 10 < 4-chorak 40" in body["findings"][0]["message"]


# ───────────── current: fayllar (faqat `rowCode`, olib tashlanmaganlari) ─────────────


def test_biriktirilgan_fayl_dalil_talab_qiladigan_qoidani_bajaradi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    template = evidence_form()
    campaign = campaign_for(manager, world, [template])
    pk = sub_id(campaign, world.tree.kosonsoy, template)
    save(district_akm, pk, {"1": {"a": 10}})
    settings = campaign["scoringSnapshot"]

    body = validate(district_akm, pk)
    assert keys(body) == [FILE_KEY]
    assert body["findings"] == oracle(template, {"1": {"a": 10}}, settings)[0]

    attach(district_akm, pk)  # butun hisobotga (qatorsiz) — bu qatorni qoplamaydi
    wrong = attach(district_akm, pk, row_code="2")  # boshqa qatorga
    assert keys(validate(district_akm, pk)) == [FILE_KEY]
    assert oracle(template, {"1": {"a": 10}}, settings, attachments=[{}, {"rowCode": "2"}])[0] == body["findings"]

    right = attach(district_akm, pk, row_code="1")
    assert keys(validate(district_akm, pk)) == []
    assert oracle(template, {"1": {"a": 10}}, settings, attachments=[{"rowCode": "1"}])[0] == []

    # olib tashlangan fayl kontekstga kirmaydi
    assert delete_attachment(district_akm, pk, right["id"]).status_code == 204
    assert keys(validate(district_akm, pk)) == [FILE_KEY]
    assert wrong["rowCode"] == "2"


def test_yuborishda_fayllar_hisobga_olinadi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    template = evidence_form()
    campaign = campaign_for(manager, world, [template])
    pk = sub_id(campaign, world.tree.kosonsoy, template)
    save(district_akm, pk, {"1": {"a": 10}})
    attach(district_akm, pk, row_code="1")
    (body,) = submit(district_akm, pk)
    assert (body["findings"], body["frozenScore"]) == ([], 100)


def test_fayl_boshqa_tashkilot_hisobotiga_biriktirilgan_bolsa_hisobga_olinmaydi(
    manager: APIClient, district_akm: APIClient, neighbour_akm: APIClient, world: World
) -> None:
    template = evidence_form()
    campaign = campaign_for(manager, world, [template], PERIOD, world.tree.chust)
    own, theirs = sub_id(campaign, world.tree.kosonsoy, template), sub_id(campaign, world.tree.chust, template)
    attach(neighbour_akm, theirs, row_code="1")
    save(district_akm, own, {"1": {"a": 10}})
    assert keys(validate(district_akm, own)) == [FILE_KEY]


# ───────────── current: dinamik qatorlar va davr ─────────────


def test_dinamik_qatorlar_dvigatelga_beriladi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    rows = [{"code": "1", "label": "Bo'lim", "childrenRelation": "sum", "allowDynamicRows": True}, {"code": "2", "label": "Boshqa"}]
    template = form("Y2", ["district"], rows=rows)
    campaign = campaign_for(manager, world, [template])
    pk = sub_id(campaign, world.tree.kosonsoy, template)
    dynamic = {"1": [{"code": "1.d1", "label": "Birinchi"}, {"code": "1.d2", "label": "Ikkinchi"}]}
    values = {"1": {"a": 10}, "1.d1": {"a": 3}, "1.d2": {"a": 4}}  # 10 ≠ 3 + 4
    save(district_akm, pk, values, dynamicRows=dynamic)

    body = validate(district_akm, pk)
    findings, score = oracle(template, values, campaign["scoringSnapshot"], dynamic_rows=dynamic)
    assert keys(body) == ["Y2-AUTO-SUM-1@1/a"]
    assert (body["findings"], body["score"]) == (findings, score)
    (submitted,) = submit(district_akm, pk)
    assert (submitted["findings"], submitted["score"], submitted["frozenScore"]) == (findings, score, 95)


# ───────────── settings: e'lonning scoringSnapshot i ─────────────


def test_elondan_keyin_global_sozlama_ozgarsa_ham_snapshot_bilan_baholanadi(
    manager: APIClient, district_akm: APIClient, world: World
) -> None:
    """18-invariant: global `error` jarimasi 5 → 12 bo'ldi, lekin shu e'lon hisoboti e'lon paytidagi 5 bilan qotiriladi."""
    campaign = open_campaign(manager, [world.j1], audience=only(world.tree.kosonsoy))
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    severity = get_settings(manager)["severity"]
    change_settings(manager, severity={**severity, "error": {**severity["error"], "penalty": 12}})
    assert campaign["scoringSnapshot"]["severity"]["error"]["penalty"] == 5

    body = fill_and_submit(district_akm, own, error_values())
    findings, score = oracle(world.j1, error_values(), campaign["scoringSnapshot"])
    assert (body["findings"], body["score"], body["frozenScore"]) == (findings, score, 95)

    # keyin e'lon qilingan e'lon esa yangi sozlamalar bilan
    later = open_campaign(manager, [world.j1], period="2026-Q4", audience=only(world.tree.kosonsoy))
    assert later["scoringSnapshot"]["severity"]["error"]["penalty"] == 12
    newer = fill_and_submit(district_akm, sub_id(later, world.tree.kosonsoy, world.j1), error_values())
    assert newer["frozenScore"] == 88
    assert newer["score"] == oracle(world.j1, error_values(), later["scoringSnapshot"], "2026-Q4")[1]


def test_elon_oldidan_ozgartirilgan_sozlama_snapshotga_tushadi_va_ishlatiladi(
    manager: APIClient, district_akm: APIClient, world: World
) -> None:
    """Baholash seed standarti bilan emas, aynan e'lon paytidagi sozlamalar bilan."""
    severity = get_settings(manager)["severity"]
    change_settings(manager, base=80, severity={**severity, "warning": {**severity["warning"], "penalty": 7}})
    campaign = open_campaign(manager, [world.j1], audience=only(world.tree.kosonsoy))
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)

    live = validate(district_akm, own, values=warning_values())
    assert (live["score"]["base"], live["score"]["total"], live["findings"][0]["penalty"]) == (80, 73, 7)
    body = fill_and_submit(district_akm, own, warning_values())
    assert body["frozenScore"] == 73
    assert body["score"] == oracle(world.j1, warning_values(), campaign["scoringSnapshot"])[1]


def test_shakl_vazni_yoki_boshqa_sozlamalar_ozgarsa_ham_qotirilgan_ball_ozgarmaydi(
    manager: APIClient, district_akm: APIClient, own: int
) -> None:
    submitted = fill_and_submit(district_akm, own, error_values())
    change_settings(manager, base=50, perRuleCap=1, emptyRequiredCell={"penalty": 9, "cap": 90})
    after = fetch(district_akm, own)
    assert (after["frozenScore"], after["score"]) == (95, submitted["score"])
    assert [item["frozenScore"] for item in results(manager) if item["id"] == own] == [95]


# ───────────── asoslashlar (ball uchun) ─────────────


def test_qabul_qilingan_asoslash_ogohlantirish_jarimasini_qaytaradi(
    district_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    save(district_akm, own, warning_values())
    created = justify(district_akm, own, WARNING_KEY)
    assert validate(district_akm, own)["score"]["total"] == 98  # `pending` — hali qaytmaydi

    decide(created["id"], "accepted")
    live = validate(district_akm, own)
    accepted = [{"findingKey": WARNING_KEY, "status": "accepted", "valueStamp": created["valueStamp"]}]
    assert live["score"] == oracle(world.j1, warning_values(), campaign["scoringSnapshot"], justifications=accepted)[1]
    assert live["score"]["total"] == 100
    assert live["impacts"]["byKey"][WARNING_KEY]["restored"] is True

    (body,) = submit(district_akm, own)
    assert (body["frozenScore"], body["score"]["total"]) == (100, 100)
    assert [finding["key"] for finding in body["findings"]] == [WARNING_KEY]  # topilma qoladi, jarima qaytadi
    assert body["score"]["deductions"][0]["restored"] == 2


def test_rad_etilgan_va_kutilayotgan_asoslash_jarimani_qaytarmaydi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values())
    created = justify(district_akm, own, WARNING_KEY)
    decide(created["id"], "rejected")
    assert validate(district_akm, own)["score"]["total"] == 98
    (body,) = submit(district_akm, own)
    assert body["frozenScore"] == 98


def test_eskirgan_qabul_qilingan_asoslash_ballni_qaytarmaydi(
    district_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    """2.6: asoslash yozilgandan keyin qiymat o'zgargan — «qabul qilingan» bo'lsa ham jarima qaytmaydi."""
    save(district_akm, own, warning_values(7))
    created = justify(district_akm, own, WARNING_KEY)
    decide(created["id"], "accepted")
    assert validate(district_akm, own)["score"]["total"] == 100

    save(district_akm, own, warning_values(8))  # qiymat o'zgardi → asoslash eskirdi
    stale = [{"findingKey": WARNING_KEY, "status": "accepted", "valueStamp": created["valueStamp"]}]
    live = validate(district_akm, own)
    assert live["score"] == oracle(world.j1, warning_values(8), campaign["scoringSnapshot"], justifications=stale)[1]
    assert live["score"]["total"] == 98
    (body,) = submit(district_akm, own)
    assert body["frozenScore"] == 98


def test_almashtirilgan_asoslash_ball_hisobiga_kirmaydi(district_akm: APIClient, own: int) -> None:
    """Faqat AMALDAGI asoslashlar: qabul qilingani yangi (kutilayotgan) bilan almashtirilgan — jarima qaytmaydi."""
    save(district_akm, own, warning_values())
    old = justify(district_akm, own, WARNING_KEY)
    decide(old["id"], "accepted")
    assert validate(district_akm, own)["score"]["total"] == 100
    justify(district_akm, own, WARNING_KEY, "Yangi asos")
    assert validate(district_akm, own)["score"]["total"] == 98


def test_boshqa_hisobotdagi_qabul_qilingan_asoslash_tasir_qilmaydi(
    district_akm: APIClient, neighbour_akm: APIClient, own: int, chust_sub: int
) -> None:
    save(neighbour_akm, chust_sub, warning_values())
    theirs = justify(neighbour_akm, chust_sub, WARNING_KEY)
    decide(theirs["id"], "accepted")
    save(district_akm, own, warning_values())
    assert validate(district_akm, own)["score"]["total"] == 98
    assert validate(neighbour_akm, chust_sub)["score"]["total"] == 100


# ───────────── natija dvigatelniki bilan aynan bir xil; sonlar ko'rinishi ─────────────


@pytest.mark.parametrize(
    "cells",
    [
        {},
        {"1/a": 9},
        {"1.1/a": 7, "1/a": 9},
        {"1/a": 9, "1/g.x": 9, "1/g.y": 9},
        {"1.1/a": 7, "1/a": 9, "1.1/g.x": 8, "1/g.x": 10, "1/g.y": 0},
        {"2/g.x": -4},
        {"1.2/a": "NA", "1/a": 1},
    ],
    ids=["toza", "bitta-xato", "ogohlantirish", "uch-xato", "aralash", "manfiy", "na"],
)
def test_qotirilgan_natija_engine_natijasi_bilan_aynan_teng(
    district_akm: APIClient, world: World, campaign: dict[str, Any], own: int, cells: dict[str, Any]
) -> None:
    values = with_cells(None, **cells)
    findings, score = oracle(world.j1, values, campaign["scoringSnapshot"])
    live = validate(district_akm, own, values=values)
    assert (live["findings"], live["score"]) == (findings, score)

    body = fill_and_submit(district_akm, own, values)
    assert body["findings"] == findings
    assert body["score"] == score
    assert body["frozenScore"] == score["total"]
    assert body["versions"][0]["score"] == score["total"]
    assert body["history"][-1]["score"] == score["total"]


def test_butun_ball_json_da_butun_son_kasrli_bir_xona_aniqlikda(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """`95` (`95.0` emas); kasrli — `98.3`."""
    fractional = form("F1", ["district"], rules=[{**_warning_rule(), "penalty": 1.7}])
    campaign = campaign_for(manager, world, [world.j1, fractional])
    whole_pk = sub_id(campaign, world.tree.kosonsoy, world.j1)
    fraction_pk = sub_id(campaign, world.tree.kosonsoy, fractional)

    whole = fill_and_submit(district_akm, whole_pk, error_values())
    assert whole["frozenScore"] == 95 and type(whole["frozenScore"]) is int
    assert type(whole["score"]["total"]) is int
    assert type(whole["versions"][0]["score"]) is int and type(whole["history"][-1]["score"]) is int
    assert type(get_version(district_akm, whole_pk, 1).json()["score"]) is int
    assert [type(item["frozenScore"]) for item in results(district_akm) if item["id"] == whole_pk] == [int]

    part = fill_and_submit(district_akm, fraction_pk, {"1.1": {"a": 9}, "2": {"a": 1}})
    assert part["frozenScore"] == 98.3
    assert (part["score"]["total"], part["versions"][0]["score"], part["history"][-1]["score"]) == (98.3, 98.3, 98.3)
    assert get_version(district_akm, fraction_pk, 1).json()["score"] == 98.3


def _warning_rule() -> dict[str, Any]:
    return {
        "id": "F1-R01",
        "type": "row_compare",
        "left": "1.1",
        "op": "<=",
        "right": "2",
        "columns": "a",
        "severity": "warning",
        "message": "1.1-qator 2-qatordan oshmasligi kerak",
    }


def test_yuborilmagan_hisobotda_qotirilgan_natija_yoq(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, error_values())
    body = fetch(district_akm, own)
    assert (body["findings"], body["score"], body["frozenScore"]) == ([], None, None)
    assert validate(district_akm, own)["score"]["total"] == 95  # jonli natija — faqat `validate` da


def test_qayta_yuborishda_natija_yangidan_qotiriladi(district_akm: APIClient, own: int) -> None:
    first = fill_and_submit(district_akm, own, error_values())
    assert ([finding["key"] for finding in first["findings"]], first["frozenScore"]) == ([ERROR_KEY], 95)
    force(own, "returned", return_count=1)
    save(district_akm, own, clean_values())
    (second,) = submit(district_akm, own)
    # qaytarilganlik jarimasi shakl baliga qo'llanmaydi (9-invariant)
    assert (second["findings"], second["frozenScore"], second["returnCount"]) == ([], 100, 1)
    assert [ref["score"] for ref in second["versions"]] == [95, 100]
