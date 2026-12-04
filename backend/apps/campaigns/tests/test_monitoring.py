"""Monitoring: `GET /api/campaigns/<id>/monitoring`.

Spetsifikatsiya: docs/campaigns-spec.md — 5.10 (javob tuzilmasi; hammasi qamrovdan hisoblanadi; `deadline` — amaldagi
muddat, `extended`; 6-bosqichgacha `statusCounts: null`; qamrov bo'yicha filtr: boshqaruvchi va rahbar — hammasi, viloyat
AKM — o'zi va tumanlari, tuman AKM — faqat o'zi; qoralama uchun — «e'lon qilinsa nima bo'ladi» rejasi), 3 (qamrov tartibi),
0-bo'lim jadvali (hisobot holatlari soni hali yo'q).

Namunaviy e'lon: J1 (viloyat + tuman) va J2 (faqat viloyat), barcha darajalar — 6 ta tashkilot, 8 ta hisobot.
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.organizations.tests.utils import DISTRICT, T_DISTRICT, make_org

from .utils import (
    DAY,
    DEADLINE,
    MISSING_ID,
    MONITORING_KEYS,
    MONITORING_ORG_KEYS,
    MONITORING_REGION_KEYS,
    MONITORING_SUMMARY_KEYS,
    MONITORING_TEMPLATE_KEYS,
    World,
    archive_org,
    assert_error,
    close,
    counts,
    create_draft,
    create_published,
    database_state,
    extend,
    monitoring,
    parse_time,
    published_template,
    url_of,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def campaign(manager: APIClient, world: World) -> dict[str, Any]:
    return create_published(manager, [world.j1, world.j2])


def org_rows(data: dict[str, Any]) -> list[tuple[int, list[str], int]]:
    return [(org["orgId"], org["templateCodes"], org["expectedReports"]) for org in data["organizations"]]


def template_counts(data: dict[str, Any]) -> list[tuple[str, int]]:
    return [(item["code"], item["expectedReports"]) for item in data["templates"]]


def region_counts(data: dict[str, Any]) -> dict[int, tuple[int, int]]:
    return {item["regionId"]: (item["organizations"], item["expectedReports"]) for item in data["regions"]}


# ───────────── tuzilma ─────────────


def test_monitoring_tuzilmasi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    r = manager.get(url_of(campaign["id"], "monitoring"))
    assert r.status_code == 200, r.content
    data = r.json()
    assert set(data) == MONITORING_KEYS
    assert (data["campaignId"], data["status"]) == (campaign["id"], "published")
    assert set(data["summary"]) == MONITORING_SUMMARY_KEYS
    assert data["templates"] and all(set(item) == MONITORING_TEMPLATE_KEYS for item in data["templates"])
    assert data["regions"] and all(set(item) == MONITORING_REGION_KEYS for item in data["regions"])
    assert data["organizations"] and all(set(item) == MONITORING_ORG_KEYS for item in data["organizations"])


def test_boshqaruvchi_butun_qamrovni_koradi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    tree = world.tree
    data = monitoring(manager, campaign["id"])
    assert data["summary"] == {"organizations": 6, "expectedReports": 8, "statusCounts": counts(not_started=8)}
    assert data["templates"] == [
        {"templateId": world.j1.pk, "code": "J1", "title": world.j1.title, "version": 1, "expectedReports": 6},
        {"templateId": world.j2.pk, "code": "J2", "title": world.j2.title, "version": 1, "expectedReports": 2},
    ]
    assert region_counts(data) == {tree.nm.pk: (3, 4), tree.bu.pk: (3, 4)}
    # qamrov tartibi: hudud, hudud ichida avval viloyat AKM, keyin tumanlar nomi bo'yicha
    assert org_rows(data) == [
        (tree.namangan.pk, ["J1", "J2"], 2),
        (tree.chust.pk, ["J1"], 1),
        (tree.kosonsoy.pk, ["J1"], 1),
        (tree.buxoro.pk, ["J1", "J2"], 2),
        (tree.kogon.pk, ["J1"], 1),
        (tree.olot.pk, ["J1"], 1),
    ]


def test_tashkilot_qatori(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    tree = world.tree
    by_id = {org["orgId"]: org for org in monitoring(manager, campaign["id"])["organizations"]}
    kosonsoy = by_id[tree.kosonsoy.pk]
    assert {key: value for key, value in kosonsoy.items() if key != "deadline"} == {
        "orgId": tree.kosonsoy.pk,
        "name": "Kosonsoy tuman axborot-kutubxona markazi",
        "shortName": "Kosonsoy TAKM",
        "level": "district",
        "regionId": tree.nm.pk,
        "parentId": tree.namangan.pk,
        "extended": False,
        "templateCodes": ["J1"],
        "expectedReports": 1,
        "statusCounts": counts(not_started=1),
    }
    assert parse_time(kosonsoy["deadline"]) == DEADLINE
    namangan = by_id[tree.namangan.pk]
    assert (namangan["level"], namangan["regionId"], namangan["parentId"]) == ("region", tree.nm.pk, tree.national.pk)


def test_hisobot_holatlari_soni_haqiqiy_hisobotlardan(manager: APIClient, campaign: dict[str, Any]) -> None:
    """E'lon qilingach hisobotlar yaratilgan: yetti holatning hammasi kalit, yangi e'londa hammasi `not_started`."""
    data = monitoring(manager, campaign["id"])
    assert data["summary"]["statusCounts"] == counts(not_started=8)
    assert [org["statusCounts"] for org in data["organizations"]] == [
        counts(not_started=org["expectedReports"]) for org in data["organizations"]
    ]


def test_milliy_kutubxona_monitoringda_yoq(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    data = monitoring(manager, campaign["id"])
    assert world.tree.national.pk not in {org["orgId"] for org in data["organizations"]}
    assert world.tree.ts.pk not in region_counts(data)  # tashkiloti yo'q hudud ro'yxatga kirmaydi


def test_shakllar_kod_tartibida_va_mos_tashkilot_bolmasa_nol(manager: APIClient, world: World) -> None:
    """`templates` — e'londagi BARCHA shakllar; hech kimga mos kelmagani `expectedReports: 0` bilan."""
    national_only = published_template("MK", ["national"])
    j10 = published_template("J10", ["district"])
    campaign = create_published(manager, [national_only, j10, world.j2, world.j1])
    data = monitoring(manager, campaign["id"])
    assert template_counts(data) == [("J1", 6), ("J2", 2), ("J10", 4), ("MK", 0)]
    assert data["summary"] == {"organizations": 6, "expectedReports": 12, "statusCounts": counts(not_started=12)}
    by_id = {org["orgId"]: org for org in data["organizations"]}
    assert by_id[world.tree.kosonsoy.pk]["templateCodes"] == ["J1", "J10"]  # kod bo'yicha tabiiy tartib
    assert by_id[world.tree.namangan.pk]["templateCodes"] == ["J1", "J2"]


def test_hech_bir_shakl_mos_kelmagan_tashkilot_royxatga_kirmaydi(manager: APIClient, world: World) -> None:
    tree = world.tree
    regions_only = create_published(manager, [world.j2])  # qamrovda tumanlar ham bor, lekin J2 ularga tegishli emas
    data = monitoring(manager, regions_only["id"])
    assert org_rows(data) == [(tree.namangan.pk, ["J2"], 1), (tree.buxoro.pk, ["J2"], 1)]
    assert data["summary"] == {"organizations": 2, "expectedReports": 2, "statusCounts": counts(not_started=2)}
    assert region_counts(data) == {tree.nm.pk: (1, 1), tree.bu.pk: (1, 1)}


def test_qamrov_toraytirilgan_elon(manager: APIClient, world: World) -> None:
    tree = world.tree
    by_region = create_published(
        manager, [world.j1, world.j2], period="2026-Q1", audience={"levels": ["region", "district"], "regionIds": [tree.bu.pk]}
    )
    data = monitoring(manager, by_region["id"])
    assert [row[0] for row in org_rows(data)] == [tree.buxoro.pk, tree.kogon.pk, tree.olot.pk]
    assert region_counts(data) == {tree.bu.pk: (3, 4)}

    by_orgs = create_published(
        manager, [world.j1, world.j2], period="2026-Q2", audience={"levels": [], "orgIds": [tree.olot.pk, tree.namangan.pk]}
    )
    data = monitoring(manager, by_orgs["id"])
    assert org_rows(data) == [(tree.namangan.pk, ["J1", "J2"], 2), (tree.olot.pk, ["J1"], 1)]
    assert data["summary"] == {"organizations": 2, "expectedReports": 3, "statusCounts": counts(not_started=3)}
    assert template_counts(data) == [("J1", 2), ("J2", 1)]


def test_qamrov_elon_paytida_qotadi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    """Qotgan qamrov: e'lon qilingandan keyin arxivlangan tashkilot qoladi (hisobotlari bor), yangi yaratilgani kirmaydi."""
    tree = world.tree
    archive_org(tree.kosonsoy)
    fresh = make_org("Pop tuman axborot-kutubxona markazi", "Pop TAKM", T_DISTRICT, DISTRICT, tree.nm, tree.namangan)
    data = monitoring(manager, campaign["id"])
    ids = [row[0] for row in org_rows(data)]
    assert fresh.pk not in ids
    assert ids == [tree.namangan.pk, tree.chust.pk, tree.kosonsoy.pk, tree.buxoro.pk, tree.kogon.pk, tree.olot.pk]
    assert data["summary"] == {"organizations": 6, "expectedReports": 8, "statusCounts": counts(not_started=8)}


# ───────────── muddat va uzaytirish ─────────────


def test_amaldagi_muddat_va_extended(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    tree = world.tree
    extend(manager, campaign["id"], tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    by_id = {org["orgId"]: org for org in monitoring(manager, campaign["id"])["organizations"]}
    assert (parse_time(by_id[tree.kosonsoy.pk]["deadline"]), by_id[tree.kosonsoy.pk]["extended"]) == (DEADLINE + 3 * DAY, True)
    for other in (tree.namangan, tree.chust, tree.buxoro, tree.kogon, tree.olot):
        assert (parse_time(by_id[other.pk]["deadline"]), by_id[other.pk]["extended"]) == (DEADLINE, False), other.short_name


def test_umumiy_uzaytirish_hammaning_muddatini_suradi_lekin_extended_emas(
    manager: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    extend(manager, campaign["id"], None, DEADLINE + 5 * DAY)
    for org in monitoring(manager, campaign["id"])["organizations"]:
        assert (parse_time(org["deadline"]), org["extended"]) == (DEADLINE + 5 * DAY, False)


def test_extended_faqat_umumiy_muddatdan_kech_bolsa(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    """Alohida uzaytirish umumiy muddat ortidan qolib ketsa (umumiy muddat undan keyinga surilgan) — `extended: false`."""
    tree = world.tree
    extend(manager, campaign["id"], tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    extend(manager, campaign["id"], tree.chust.pk, DEADLINE + 9 * DAY)
    extend(manager, campaign["id"], None, DEADLINE + 5 * DAY)
    by_id = {org["orgId"]: org for org in monitoring(manager, campaign["id"])["organizations"]}
    assert (parse_time(by_id[tree.kosonsoy.pk]["deadline"]), by_id[tree.kosonsoy.pk]["extended"]) == (DEADLINE + 5 * DAY, False)
    assert (parse_time(by_id[tree.chust.pk]["deadline"]), by_id[tree.chust.pk]["extended"]) == (DEADLINE + 9 * DAY, True)
    assert (parse_time(by_id[tree.olot.pk]["deadline"]), by_id[tree.olot.pk]["extended"]) == (DEADLINE + 5 * DAY, False)


# ───────────── qamrov bo'yicha filtr ─────────────


def test_rahbar_hammasini_koradi(manager: APIClient, leader: APIClient, campaign: dict[str, Any]) -> None:
    assert monitoring(leader, campaign["id"]) == monitoring(manager, campaign["id"])


def test_viloyat_akm_ozi_va_tumanlarini_koradi(region_akm: APIClient, manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    tree = world.tree
    data = monitoring(region_akm, campaign["id"])
    assert org_rows(data) == [(tree.namangan.pk, ["J1", "J2"], 2), (tree.chust.pk, ["J1"], 1), (tree.kosonsoy.pk, ["J1"], 1)]
    # sonlar ham faqat ko'rinadigan tashkilotlar bo'yicha
    assert data["summary"] == {"organizations": 3, "expectedReports": 4, "statusCounts": counts(not_started=4)}
    assert template_counts(data) == [("J1", 3), ("J2", 1)]
    assert region_counts(data) == {tree.nm.pk: (3, 4)}
    assert (data["campaignId"], data["status"]) == (campaign["id"], "published")


def test_tuman_akm_faqat_ozini_koradi(district_akm: APIClient, manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    tree = world.tree
    data = monitoring(district_akm, campaign["id"])
    assert org_rows(data) == [(tree.kosonsoy.pk, ["J1"], 1)]
    assert data["summary"] == {"organizations": 1, "expectedReports": 1, "statusCounts": counts(not_started=1)}
    assert template_counts(data) == [("J1", 1), ("J2", 0)]  # shakllar ro'yxati to'liq, soni — o'ziniki
    assert region_counts(data) == {tree.nm.pk: (1, 1)}


def test_boshqa_viloyat_akm_oz_viloyatini_koradi(
    other_region_akm: APIClient, manager: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    tree = world.tree
    data = monitoring(other_region_akm, campaign["id"])
    assert [row[0] for row in org_rows(data)] == [tree.buxoro.pk, tree.kogon.pk, tree.olot.pk]
    assert region_counts(data) == {tree.bu.pk: (3, 4)}


def test_akm_boshqa_tashkilotning_uzaytirilgan_muddatini_kormaydi(
    district_akm: APIClient, manager: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    tree = world.tree
    extend(manager, campaign["id"], tree.chust.pk, DEADLINE + 9 * DAY)
    extend(manager, campaign["id"], tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    data = monitoring(district_akm, campaign["id"])
    (own,) = data["organizations"]
    assert (own["orgId"], parse_time(own["deadline"]), own["extended"]) == (tree.kosonsoy.pk, DEADLINE + 3 * DAY, True)


def test_qamrovda_bolmagan_akm_bosh_monitoring_oladi(district_akm: APIClient, manager: APIClient, world: World) -> None:
    """E'lon Buxoro viloyati uchun: Kosonsoy AKM e'lonni ko'radi, lekin monitoringda unga tegishli tashkilot yo'q."""
    tree = world.tree
    bukhara = create_published(manager, [world.j1, world.j2], audience={"levels": ["region", "district"], "regionIds": [tree.bu.pk]})
    r = district_akm.get(url_of(bukhara["id"], "monitoring"))
    assert r.status_code == 200, r.content
    data = r.json()
    assert data["organizations"] == []
    assert data["regions"] == []
    assert data["summary"] == {"organizations": 0, "expectedReports": 0, "statusCounts": counts()}
    assert template_counts(data) == [("J1", 0), ("J2", 0)]


# ───────────── holatlar ─────────────


def test_qoralama_uchun_reja(manager: APIClient, world: World) -> None:
    """Qoralama (faqat boshqaruvchi): «e'lon qilinsa nima bo'ladi» — e'lon qilish tasdig'i oynasi uchun."""
    tree = world.tree
    draft = create_draft(manager, [world.j1, world.j2], audience={"levels": ["region", "district"], "regionIds": [tree.nm.pk]})
    data = monitoring(manager, draft["id"])
    assert (data["campaignId"], data["status"]) == (draft["id"], "draft")
    assert data["summary"] == {"organizations": 3, "expectedReports": 4, "statusCounts": None}
    assert org_rows(data) == [(tree.namangan.pk, ["J1", "J2"], 2), (tree.chust.pk, ["J1"], 1), (tree.kosonsoy.pk, ["J1"], 1)]
    assert all(parse_time(org["deadline"]) == DEADLINE and org["extended"] is False for org in data["organizations"])


def test_bosh_qamrovli_qoralama_rejasi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j2], audience={"levels": ["district"]})
    data = monitoring(manager, draft["id"])
    assert data["summary"] == {"organizations": 0, "expectedReports": 0, "statusCounts": None}
    assert (data["organizations"], data["regions"], template_counts(data)) == ([], [], [("J2", 0)])


def test_yopilgan_elon_monitoringi(manager: APIClient, campaign: dict[str, Any]) -> None:
    before = monitoring(manager, campaign["id"])
    close(manager, campaign["id"])
    after = monitoring(manager, campaign["id"])
    # yopilganda yuborilmagan hisobotlar `missed` bo'ladi; qamrov va qolgan maydonlar o'zgarmaydi
    assert after["summary"]["statusCounts"] == counts(missed=8)
    assert [org["statusCounts"] for org in after["organizations"]] == [
        counts(missed=org["expectedReports"]) for org in after["organizations"]
    ]

    def bare(data: dict[str, Any]) -> dict[str, Any]:
        orgs = [{k: v for k, v in org.items() if k != "statusCounts"} for org in data["organizations"]]
        return {**data, "status": None, "summary": {**data["summary"], "statusCounts": None}, "organizations": orgs}

    assert bare(after) == bare(before)
    assert after["status"] == "closed"


def test_monitoring_hech_narsani_ozgartirmaydi(
    manager: APIClient, leader: APIClient, district_akm: APIClient, campaign: dict[str, Any]
) -> None:
    before = database_state()
    for client in (manager, leader, district_akm):
        monitoring(client, campaign["id"])
    assert database_state() == before


def test_mavjud_bolmagan_elon_404(manager: APIClient, leader: APIClient, district_akm: APIClient) -> None:
    for client in (manager, leader, district_akm):
        assert_error(client.get(url_of(MISSING_ID, "monitoring")), 404, "not_found")
