"""Tashkilotning e'lon bo'yicha bali: `GET /api/submissions/org-result`.

Spetsifikatsiya: docs/submissions-spec.md — 4.10 (so'rov parametrlari, `404` holatlari, javob tuzilmasi, hisob qoidalari:
`parts`, shakl bali holat bo'yicha, topilmalar soni, `lateDays`, `returnCount`, `score` — `engine.campaign_score`,
`submitted` / `onTime` / `total`, `completeness`), 12-bo'lim (9-invariant: qaytarilganlik jarimasi faqat e'lon balida),
14-bo'lim (13-qaror), 3-bo'lim (o'qish qamrovi).

Standart sozlamalar (seed): J1 va J2 vazni 15, IR — 15, J10 — 5, ro'yxatda yo'q kod — 10; kechikish kuniga 2 (ko'pi bilan
20); qaytarilganlik — 5.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

import engine

from .utils import (
    CAMPAIGN_SCORE_KEYS,
    DAY,
    MISSING_ID,
    ORG_RESULT_KEYS,
    ORG_RESULT_PART_KEYS,
    ORG_RESULT_URL,
    World,
    assert_error,
    change_settings,
    clean_values,
    close_campaign,
    create_draft,
    database_state,
    error_values,
    extend,
    fetch,
    fill_and_submit,
    force,
    form,
    get_org_result,
    get_settings,
    iso,
    only,
    open_campaign,
    open_dates,
    org_result,
    save,
    sub_id,
    submit,
    warning_values,
    with_cells,
)

pytestmark = pytest.mark.django_db


def parts_by_code(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {part["code"]: part for part in body["parts"]}


@pytest.fixture
def region(region_akm: APIClient, campaign: dict[str, Any], world: World) -> dict[str, int]:
    """Namangan viloyat AKMning shu e'londagi ikki hisoboti: J1 va J2 (id'lar)."""
    return {"J1": sub_id(campaign, world.tree.namangan, world.j1), "J2": sub_id(campaign, world.tree.namangan, world.j2)}


# ───────────── tuzilma ─────────────


def test_javob_tuzilmasi(district_akm: APIClient, world: World, campaign: dict[str, Any], own: int) -> None:
    fill_and_submit(district_akm, own, error_values())
    r = get_org_result(district_akm, campaign)
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == ORG_RESULT_KEYS
    assert all(set(part) == ORG_RESULT_PART_KEYS for part in body["parts"])
    assert set(body["score"]) == CAMPAIGN_SCORE_KEYS
    assert body == {
        "campaignId": campaign["id"],
        "orgId": world.tree.kosonsoy.pk,
        "parts": [
            {
                "code": "J1",
                "weight": 15,
                "submissionId": own,
                "status": "submitted",
                "score": 95,
                "findings": 1,
                "errors": 1,
                "warnings": 0,
                "blockers": 0,
            }
        ],
        "score": {"weighted": 95, "latePenalty": 0, "returnPenalty": 0, "total": 95, "parts": [{"code": "J1", "score": 95, "weight": 15}]},
        "lateDays": 0,
        "returnCount": 0,
        "submitted": 1,
        "total": 1,
        "onTime": 1,
        "completeness": 1,
    }


def test_oqish_hech_narsani_ozgartirmaydi(
    manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    save(district_akm, own, warning_values())
    before = database_state()
    org_result(district_akm, campaign)
    org_result(manager, campaign, world.tree.kosonsoy)
    assert database_state() == before
    assert fetch(district_akm, own)["frozenScore"] is None  # jonli ball hech narsani qotirmaydi


# ───────────── so'rov parametrlari va qamrov ─────────────


def test_akm_uchun_org_id_standart_oz_tashkiloti(
    district_akm: APIClient, region_akm: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    assert org_result(district_akm, campaign)["orgId"] == world.tree.kosonsoy.pk
    assert org_result(district_akm, campaign, world.tree.kosonsoy) == org_result(district_akm, campaign)
    assert org_result(region_akm, campaign)["orgId"] == world.tree.namangan.pk


def test_viloyat_akm_tumanining_balini_kormaydi(region_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    """Loyiha egasi (2026-12-27): boshqa tashkilotning bali faqat boshqaruvchi va rahbarga (3-bo'lim)."""
    for org in (world.tree.kosonsoy, world.tree.chust):
        assert_error(get_org_result(region_akm, campaign, org), 404, "not_found")


def test_boshqaruvchi_va_rahbar_istalgan_tashkilot_balini_koradi(
    manager: APIClient, leader: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    expected = org_result(district_akm, campaign)
    for client in (manager, leader):
        assert org_result(client, campaign, world.tree.kosonsoy) == expected
        assert org_result(client, campaign, world.tree.olot)["orgId"] == world.tree.olot.pk


@pytest.mark.parametrize("who", ["manager", "leader"])
def test_boshqaruvchi_va_rahbar_uchun_org_id_majburiy(request: pytest.FixtureRequest, campaign: dict[str, Any], who: str) -> None:
    client: APIClient = request.getfixturevalue(who)
    assert_error(get_org_result(client, campaign), 400, "validation_error")


def test_campaign_id_majburiy(manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    assert_error(district_akm.get(ORG_RESULT_URL), 400, "validation_error")
    assert_error(manager.get(f"{ORG_RESULT_URL}?orgId={world.tree.kosonsoy.pk}"), 400, "validation_error")


@pytest.mark.parametrize(
    "query", ["?campaignId=abc", "?campaignId=1.5", "?campaignId=", "?campaignId={c}&orgId=abc", "?campaignId={c}&orgId=1.5"]
)
def test_notogri_parametr_400(district_akm: APIClient, campaign: dict[str, Any], query: str) -> None:
    assert_error(district_akm.get(ORG_RESULT_URL + query.format(c=campaign["id"])), 400, "validation_error")


def test_elon_topilmasa_404(manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    assert_error(district_akm.get(f"{ORG_RESULT_URL}?campaignId={MISSING_ID}"), 404, "not_found")
    assert_error(manager.get(f"{ORG_RESULT_URL}?campaignId={MISSING_ID}&orgId={world.tree.kosonsoy.pk}"), 404, "not_found")


def test_qoralama_elon_404(manager: APIClient, district_akm: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1], **open_dates())
    assert_error(get_org_result(district_akm, draft), 404, "not_found")
    assert_error(get_org_result(manager, draft, world.tree.kosonsoy), 404, "not_found")


def test_tashkilot_qamrovda_bolmasa_404(
    district_akm: APIClient, region_akm: APIClient, orgless_akm: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    t = world.tree
    for other in (t.chust, t.namangan, t.olot):
        assert_error(get_org_result(district_akm, campaign, other), 404, "not_found")
    assert_error(get_org_result(region_akm, campaign, t.olot), 404, "not_found")
    # tashkilotsiz AKMda «o'z tashkiloti» yo'q: spetsifikatsiya aniq aytmaydi — `orgId` talab qilinishi (400) ham, 404 ham mumkin
    assert get_org_result(orgless_akm, campaign).status_code in (400, 404)
    assert_error(get_org_result(orgless_akm, campaign, t.kosonsoy), 404, "not_found")


def test_shu_elonda_hisoboti_bolmagan_tashkilot_404(manager: APIClient, district_akm: APIClient, world: World) -> None:
    t = world.tree
    bukhara = open_campaign(manager, [world.j1], audience={"levels": ["region", "district"], "regionIds": [t.bu.pk]})
    assert_error(get_org_result(district_akm, bukhara), 404, "not_found")  # Kosonsoy bu e'londa qatnashmaydi
    assert_error(get_org_result(manager, bukhara, t.kosonsoy), 404, "not_found")
    assert_error(get_org_result(manager, bukhara, t.national), 404, "not_found")
    assert_error(get_org_result(manager, bukhara, MISSING_ID), 404, "not_found")
    assert org_result(manager, bukhara, t.olot)["total"] == 1


def test_yopilgan_elon_uchun_ham_ishlaydi(manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    fill_and_submit(district_akm, own, error_values())
    close_campaign(manager, campaign["id"])
    body = org_result(district_akm, campaign)
    assert (body["parts"][0]["status"], body["score"]["total"]) == ("submitted", 95)


# ───────────── parts: tartib va vazn ─────────────


def test_qismlar_shakl_kodi_boyicha_tabiiy_tartibda(manager: APIClient, region_akm: APIClient, world: World) -> None:
    j10, ir = form("J10", ["region"]), form("IR", ["region"])
    campaign = open_campaign(manager, [j10, world.j2, ir, world.j1], audience=only(world.tree.namangan))
    body = org_result(region_akm, campaign)
    assert [part["code"] for part in body["parts"]] == ["IR", "J1", "J2", "J10"]
    assert body["total"] == 4


def test_vazn_elon_sozlamalaridan_yoq_bolsa_10(manager: APIClient, region_akm: APIClient, world: World) -> None:
    j10, unknown = form("J10", ["region"]), form("K7", ["region"])
    campaign = open_campaign(manager, [world.j1, j10, unknown], audience=only(world.tree.namangan))
    weights = campaign["scoringSnapshot"]["templateWeights"]
    assert (weights["J1"], weights["J10"], weights.get("K7")) == (15, 5, None)
    body = org_result(region_akm, campaign)
    assert {part["code"]: part["weight"] for part in body["parts"]} == {"J1": 15, "J10": 5, "K7": 10}


def test_vazn_elondan_keyingi_sozlama_ozgarishidan_tasirlanmaydi(
    manager: APIClient, district_akm: APIClient, campaign: dict[str, Any]
) -> None:
    change_settings(manager, templateWeights={**get_settings(manager)["templateWeights"], "J1": 99})
    assert org_result(district_akm, campaign)["parts"][0]["weight"] == 15


# ───────────── shakl bali holat bo'yicha ─────────────


def test_boshlanmagan_hisobot_muddat_otmagan_bolsa_hali_baholanmaydi(district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    body = org_result(district_akm, campaign)
    (part,) = body["parts"]
    assert (part["status"], part["score"]) == ("not_started", None)
    assert (part["findings"], part["errors"], part["warnings"], part["blockers"]) == (0, 0, 0, 0)
    assert body["score"] is None  # balli qism yo'q
    assert (body["submitted"], body["total"], body["onTime"], body["lateDays"], body["returnCount"]) == (0, 1, 0, 0, 0)
    assert body["completeness"] == 0


def test_boshlanmagan_hisobot_muddat_otgach_nol_ball(manager: APIClient, district_akm: APIClient, world: World) -> None:
    now = timezone.now().replace(microsecond=0)
    overdue = open_campaign(manager, [world.j1], opensAt=iso(now - 20 * DAY), deadline=iso(now - 2 * DAY))
    body = org_result(district_akm, overdue)
    assert body["parts"][0]["score"] == 0
    assert body["score"]["total"] == 0


def test_boshlanmagan_hisobot_alohida_uzaytirilgan_muddati_otmagan_bolsa_null(
    manager: APIClient, district_akm: APIClient, world: World
) -> None:
    """«Tashkilot muddati» — amaldagi muddat: umumiy muddat o'tgan, lekin shu tashkilotga uzaytirilgan."""
    now = timezone.now().replace(microsecond=0)
    overdue = open_campaign(manager, [world.j1], opensAt=iso(now - 20 * DAY), deadline=iso(now - 2 * DAY))
    extend(manager, overdue["id"], world.tree.kosonsoy.pk, now + 3 * DAY)
    assert org_result(district_akm, overdue)["parts"][0]["score"] is None
    assert org_result(manager, overdue, world.tree.chust)["parts"][0]["score"] == 0


def test_boshlanmagan_hisobot_elon_faol_bolmasa_nol(
    manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int
) -> None:
    close_campaign(manager, campaign["id"])
    force(own, "not_started")  # yopilgan e'londa (holat to'g'ridan-to'g'ri o'rnatilgan)
    assert org_result(district_akm, campaign)["parts"][0]["score"] == 0


def test_muddati_otgan_hisobot_nol_ball(manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    """`missed` ning bali — har doim 0; topilmalari sanalmaydi, to'ldirilganligi — 0."""
    save(district_akm, own, error_values())
    close_campaign(manager, campaign["id"])
    body = org_result(district_akm, campaign)
    (part,) = body["parts"]
    assert (part["status"], part["score"]) == ("missed", 0)
    assert (part["findings"], part["errors"], part["warnings"], part["blockers"]) == (0, 0, 0, 0)
    assert body["score"]["total"] == 0
    assert (body["completeness"], body["submitted"], body["onTime"]) == (0, 0, 0)


@pytest.mark.parametrize("status", ["submitted", "in_review", "accepted"])
def test_qulflangan_holatda_qotirilgan_ball_va_topilmalar(district_akm: APIClient, campaign: dict[str, Any], own: int, status: str) -> None:
    fill_and_submit(district_akm, own, with_cells(warning_values(), **{"1/g.x": 9}))  # 93: 1 xato + 1 ogohlantirish
    force(own, status, values=clean_values())  # qiymatlar keyin o'zgargan bo'lsa ham — qotirilgan natija
    body = org_result(district_akm, campaign)
    (part,) = body["parts"]
    assert (part["status"], part["score"]) == (status, 93)
    assert (part["findings"], part["errors"], part["warnings"], part["blockers"]) == (2, 1, 1, 0)
    assert (body["submitted"], body["onTime"], body["total"]) == (1, 1, 1)


@pytest.mark.parametrize("status", ["draft", "returned"])
def test_qoralama_va_qaytarilgan_hisobotda_jonli_ball_va_topilmalar(
    district_akm: APIClient, campaign: dict[str, Any], own: int, status: str
) -> None:
    fill_and_submit(district_akm, own, error_values())  # qotirilgan: 95
    force(own, status, values=with_cells(warning_values(), **{"1.2/a": 9, "1/a": 16}))  # jonli: ogohlantirish + bloklovchi
    body = org_result(district_akm, campaign)
    (part,) = body["parts"]
    assert (part["status"], part["score"]) == (status, 98)  # 95 emas — joriy qiymatlar bo'yicha
    assert (part["findings"], part["errors"], part["warnings"], part["blockers"]) == (2, 0, 1, 1)
    assert body["submitted"] == 0


def test_bosh_qoralama_jonli_bali_nol(district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    force(own, "draft")
    (part,) = org_result(district_akm, campaign)["parts"]
    assert (part["score"], part["findings"], part["blockers"]) == (0, 1, 1)  # bo'sh shakl — 0 ball


# ───────────── e'lon bali: vaznli o'rtacha − kechikish − qaytarilganlik ─────────────


def test_vaznli_ortacha(manager: APIClient, region_akm: APIClient, world: World) -> None:
    j10 = form("J10", ["region"])
    campaign = open_campaign(manager, [world.j1, j10], audience=only(world.tree.namangan))
    fill_and_submit(region_akm, sub_id(campaign, world.tree.namangan, world.j1), error_values())  # 95, vazn 15
    fill_and_submit(region_akm, sub_id(campaign, world.tree.namangan, j10), clean_values())  # 100, vazn 5

    body = org_result(region_akm, campaign)
    parts = [{"code": "J1", "score": 95, "weight": 15}, {"code": "J10", "score": 100, "weight": 5}]
    assert body["score"] == engine.campaign_score(
        parts, campaign["scoringSnapshot"], late_days=0, return_count=0, late_policy=campaign["latePolicy"]
    )
    assert body["score"] == {"weighted": 96.3, "latePenalty": 0, "returnPenalty": 0, "total": 96.3, "parts": parts}


def test_balli_bolmagan_qism_ortachaga_kirmaydi(region_akm: APIClient, campaign: dict[str, Any], region: dict[str, int]) -> None:
    """`null` (hali baholanmaydigan) qism vaznli o'rtachaga kirmaydi — 0 deb olinmaydi."""
    fill_and_submit(region_akm, region["J1"], error_values())
    body = org_result(region_akm, campaign)
    assert [(part["code"], part["score"]) for part in body["parts"]] == [("J1", 95), ("J2", None)]
    assert body["score"]["parts"] == [{"code": "J1", "score": 95, "weight": 15}]
    assert (body["score"]["weighted"], body["score"]["total"]) == (95, 95)
    assert (body["submitted"], body["total"]) == (1, 2)


def test_qaytarilganlik_jarimasi_faqat_elon_balida(district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    """9-invariant: `frozenScore` va `parts[].score` jarimasiz; jarima — `score.returnPenalty` da."""
    fill_and_submit(district_akm, own, error_values())
    force(own, "returned", return_count=1)
    save(district_akm, own, error_values() | {"2": {"a": 6, "g.x": 5, "g.y": 5}})
    (resubmitted,) = submit(district_akm, own)
    assert (resubmitted["frozenScore"], resubmitted["returnCount"]) == (95, 1)  # shakl bali — jarimasiz

    body = org_result(district_akm, campaign)
    assert body["parts"][0]["score"] == 95
    assert body["returnCount"] == 1
    assert body["score"] == {
        "weighted": 95,
        "latePenalty": 0,
        "returnPenalty": 5,
        "total": 90,
        "parts": [{"code": "J1", "score": 95, "weight": 15}],
    }
    assert fetch(district_akm, own)["frozenScore"] == 95


def test_return_count_hisobotlar_boyicha_yigindi(region_akm: APIClient, campaign: dict[str, Any], region: dict[str, int]) -> None:
    """14-bo'lim 13-qaror: `returnCount` lar yig'indisi × jarima."""
    fill_and_submit(region_akm, region["J1"], clean_values())
    fill_and_submit(region_akm, region["J2"], clean_values())
    force(region["J1"], return_count=2)
    force(region["J2"], return_count=1)
    body = org_result(region_akm, campaign)
    assert body["returnCount"] == 3
    assert (body["score"]["weighted"], body["score"]["returnPenalty"], body["score"]["total"]) == (100, 15, 85)
    assert [part["score"] for part in body["parts"]] == [100, 100]


def test_qaytarilganlik_jarimasi_elon_sozlamalaridan(manager: APIClient, district_akm: APIClient, world: World) -> None:
    change_settings(manager, returnedForRevision={"penalty": 8})
    campaign = open_campaign(manager, [world.j1], audience=only(world.tree.kosonsoy))
    change_settings(manager, returnedForRevision={"penalty": 50})  # e'londan keyin — ta'sir qilmaydi
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    fill_and_submit(district_akm, own)
    force(own, return_count=2)
    assert org_result(district_akm, campaign)["score"]["returnPenalty"] == 16


def test_kechikish_jarimasi_elonning_late_policy_si_boyicha(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """Kechikish — global `late` emas, e'lonning `latePolicy` si: kuniga 3, 1 kun imtiyoz."""
    now = timezone.now().replace(microsecond=0)
    policy = {"perDay": 3, "cap": 20, "graceDays": 1}
    overdue = open_campaign(manager, [world.j1], opensAt=iso(now - 20 * DAY), deadline=iso(now - 4 * DAY), latePolicy=policy)
    own = sub_id(overdue, world.tree.kosonsoy, world.j1)
    submitted = fill_and_submit(district_akm, own, error_values())
    assert (submitted["lateDays"], submitted["frozenScore"]) == (4, 95)

    body = org_result(district_akm, overdue)
    parts = [{"code": "J1", "score": 95, "weight": 15}]
    assert body["lateDays"] == 4
    assert body["score"] == engine.campaign_score(parts, overdue["scoringSnapshot"], late_days=4, return_count=0, late_policy=policy)
    assert (body["score"]["latePenalty"], body["score"]["total"]) == (9, 86)  # (4 − 1) × 3
    assert (body["submitted"], body["onTime"]) == (1, 0)


def test_kechikish_jarimasi_cap_dan_oshmaydi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    now = timezone.now().replace(microsecond=0)
    overdue = open_campaign(
        manager, [world.j1], opensAt=iso(now - 40 * DAY), deadline=iso(now - 30 * DAY), latePolicy={"perDay": 2, "cap": 20, "graceDays": 0}
    )
    fill_and_submit(district_akm, sub_id(overdue, world.tree.kosonsoy, world.j1))
    body = org_result(district_akm, overdue)
    assert (body["lateDays"], body["score"]["latePenalty"], body["score"]["total"]) == (30, 20, 80)


def test_late_days_hisobotlardagi_eng_kattasi(region_akm: APIClient, campaign: dict[str, Any], region: dict[str, int]) -> None:
    fill_and_submit(region_akm, region["J1"], clean_values())
    fill_and_submit(region_akm, region["J2"], clean_values())
    force(region["J1"], late_days=2)
    force(region["J2"], late_days=6)
    body = org_result(region_akm, campaign)
    assert body["lateDays"] == 6
    assert (body["submitted"], body["onTime"]) == (2, 0)
    assert (body["score"]["latePenalty"], body["score"]["total"]) == (12, 88)  # 6 × 2

    force(region["J2"], late_days=0)
    body = org_result(region_akm, campaign)
    assert (body["lateDays"], body["onTime"]) == (2, 1)


def test_kechikish_va_qaytarilganlik_birga(region_akm: APIClient, campaign: dict[str, Any], region: dict[str, int]) -> None:
    fill_and_submit(region_akm, region["J1"], error_values())  # 95
    fill_and_submit(region_akm, region["J2"], warning_values())  # 98
    force(region["J1"], late_days=3, return_count=1)
    body = org_result(region_akm, campaign)
    parts = [{"code": "J1", "score": 95, "weight": 15}, {"code": "J2", "score": 98, "weight": 15}]
    expected = engine.campaign_score(parts, campaign["scoringSnapshot"], late_days=3, return_count=1, late_policy=campaign["latePolicy"])
    assert body["score"] == expected
    assert expected == {"weighted": 96.5, "latePenalty": 6, "returnPenalty": 5, "total": 85.5, "parts": parts}


def test_elon_bali_noldan_past_tushmaydi(district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    fill_and_submit(district_akm, own, clean_values())
    force(own, return_count=30)
    body = org_result(district_akm, campaign)
    assert (body["score"]["returnPenalty"], body["score"]["total"]) == (150, 0)
    assert body["parts"][0]["score"] == 100


# ───────────── submitted / onTime / total ─────────────


def test_submitted_on_time_total(region_akm: APIClient, campaign: dict[str, Any], region: dict[str, int]) -> None:
    body = org_result(region_akm, campaign)
    assert (body["submitted"], body["onTime"], body["total"]) == (0, 0, 2)

    fill_and_submit(region_akm, region["J1"])
    save(region_akm, region["J2"], clean_values())  # qoralama — «yuborilgan» emas
    body = org_result(region_akm, campaign)
    assert (body["submitted"], body["onTime"], body["total"]) == (1, 1, 2)

    force(region["J2"], "accepted", late_days=1, frozen_score=100)
    force(region["J1"], "in_review")
    body = org_result(region_akm, campaign)
    assert (body["submitted"], body["onTime"], body["total"]) == (2, 1, 2)

    force(region["J1"], "returned", return_count=1)
    assert org_result(region_akm, campaign)["submitted"] == 1


# ───────────── completeness ─────────────


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({}, 0),
        ({"2": {"a": 5}}, 0.4167),  # 1 / (4 × 0.6)
        ({"2": {"a": 5}, "1.1": {"g.x": 1}}, 0.8333),  # 2 / 2.4
        ({"2": {"a": 5}, "1.1": {"g.x": 1}, "1.2": {"a": 0}}, 1),  # 3 / 2.4 → ko'pi bilan 1
        (clean_values(), 1),
    ],
    ids=["bosh", "1-qator", "2-qator", "3-qator", "toliq"],
)
def test_completeness_bitta_hisobot(
    district_akm: APIClient, campaign: dict[str, Any], own: int, values: dict[str, Any], expected: float
) -> None:
    """Har bir hisobot uchun `min(1, filledRows / max(1, rows × 0.6))`, 4 xonagacha yaxlitlangan."""
    if values:
        save(district_akm, own, values)
    assert org_result(district_akm, campaign)["completeness"] == expected


def test_completeness_hisobotlar_boyicha_ortacha(region_akm: APIClient, campaign: dict[str, Any], region: dict[str, int]) -> None:
    save(region_akm, region["J1"], clean_values())  # 1
    save(region_akm, region["J2"], {"2": {"a": 5}})  # 0.41666…
    assert org_result(region_akm, campaign)["completeness"] == 0.7083  # (1 + 1/2.4) / 2


def test_completeness_muddati_otgan_hisobot_nol(
    manager: APIClient, region_akm: APIClient, campaign: dict[str, Any], region: dict[str, int]
) -> None:
    fill_and_submit(region_akm, region["J1"], clean_values())
    save(region_akm, region["J2"], clean_values())
    close_campaign(manager, campaign["id"])  # J2 → `missed` (qiymatlari to'liq bo'lsa ham 0)
    body = org_result(region_akm, campaign)
    assert [part["status"] for part in body["parts"]] == ["submitted", "missed"]
    assert body["completeness"] == 0.5


def test_completeness_kiritiladigan_qatori_yoq_shakl_bir(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """`rows = 0` → 1."""
    listing_form = form("L1", ["district"], kind="dynamic_list", rows=[])
    campaign = open_campaign(manager, [listing_form], audience=only(world.tree.kosonsoy))
    assert org_result(district_akm, campaign)["completeness"] == 1


def test_completeness_kichik_shaklda_maxraj_kamida_bir(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """`max(1, rows × 0.6)`: bitta qatorli shaklda maxraj 0.6 emas, 1."""
    single = form("S1", ["district"], rows=[{"code": "1", "label": "Yagona"}])
    campaign = open_campaign(manager, [single], audience=only(world.tree.kosonsoy))
    own = sub_id(campaign, world.tree.kosonsoy, single)
    assert org_result(district_akm, campaign)["completeness"] == 0
    save(district_akm, own, {"1": {"a": 1}})
    assert org_result(district_akm, campaign)["completeness"] == 1


# ───────────── faqat shu tashkilot ─────────────


def test_boshqa_tashkilot_hisobotlari_aralashmaydi(
    manager: APIClient, district_akm: APIClient, neighbour_akm: APIClient, world: World, campaign: dict[str, Any], own: int, chust_sub: int
) -> None:
    fill_and_submit(neighbour_akm, chust_sub, block_free_low_score())
    force(chust_sub, late_days=9, return_count=4)
    fill_and_submit(district_akm, own, clean_values())
    body = org_result(district_akm, campaign)
    assert (body["total"], body["lateDays"], body["returnCount"], body["score"]["total"]) == (1, 0, 0, 100)
    assert [part["submissionId"] for part in body["parts"]] == [own]
    theirs = org_result(manager, campaign, world.tree.chust)
    assert (theirs["lateDays"], theirs["returnCount"]) == (9, 4)


def block_free_low_score() -> dict[str, Any]:
    """Bloklovchisiz, lekin past balli jadval: uchta ustunda yig'indi xatosi."""
    return with_cells(None, **{"1/a": 9, "1/g.x": 9, "1/g.y": 9})


def test_boshqa_elondagi_hisobotlar_aralashmaydi(
    manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    other = open_campaign(manager, [world.j1], period="2026-Q1", audience=only(world.tree.kosonsoy))
    fill_and_submit(district_akm, sub_id(other, world.tree.kosonsoy, world.j1), error_values())
    assert org_result(district_akm, other)["score"]["total"] == 95
    body = org_result(district_akm, campaign)
    assert (body["score"], body["submitted"], [part["submissionId"] for part in body["parts"]]) == (None, 0, [own])
