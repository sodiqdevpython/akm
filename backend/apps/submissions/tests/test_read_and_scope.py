"""O'qish va qamrov: `GET /api/submissions`, `GET /api/submissions/<id>`, `GET …/versions/<raqam>`.

Spetsifikatsiya: docs/submissions-spec.md — 3-bo'lim («O'qish» jadvali; qamrovdan tashqaridagi hisobot — `404`; ko'rinish
joriy daraxtdan), 4.1 (parametrlar, tartib, `nextAfter`, qisqa hisobot kalitlari, `findingCounts`, `openComments`,
`attachmentCount`), 4.2 (to'liq hisobot; `editable`), 4.9 (yuborish nusxasi), 2.1 (`deadline`, `editable`, `version` va
`updatedAt` qoidasi), 2.2–2.6 (ichki obyektlar kalitlari), 12-bo'lim (22-, 23-invariantlar).

Namunaviy e'lon: J1 (viloyat + tuman) va J2 (faqat viloyat) — 6 ta tashkilot, 8 ta hisobot.
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Iterator
from typing import Any
from urllib.parse import quote

import pytest
import time_machine
from django.utils import timezone
from rest_framework.test import APIClient

from .utils import (
    ATTACHMENT_KEYS,
    COMMENT_KEYS,
    DAY,
    EDITABLE,
    EVENT_KEYS,
    FILL_KEYS,
    JUSTIFICATION_KEYS,
    MINUTE,
    MISSING_ID,
    NOT_EDITABLE,
    NOW,
    ORG_RESULT_URL,
    PDF,
    PERIOD,
    PERSON_KEYS,
    STATUSES,
    SUBMISSION_KEYS,
    SUMMARY_KEYS,
    URL,
    VERSION_KEYS,
    VERSION_REF_KEYS,
    WARNING_KEY,
    ZERO_COUNTS,
    World,
    assert_error,
    attach,
    clean_values,
    close_campaign,
    comment,
    database_state,
    delete_attachment,
    download,
    extend,
    fetch,
    fill_and_submit,
    force,
    get_org_result,
    get_version,
    iso,
    justify,
    listing,
    manager_comment,
    move_org,
    only,
    open_campaign,
    parse_time,
    person,
    post_attachment,
    post_comment,
    post_justify,
    post_resolve,
    post_submit,
    post_validate,
    results,
    save,
    stored,
    sub_id,
    url_of,
    warning_values,
    with_cells,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def clock() -> Iterator[Any]:
    """Soat `NOW` da to'xtatilgan. Test parametrlarida BIRINCHI turishi kerak — mijozlar shu vaqtda tizimga kirsin."""
    with time_machine.travel(NOW, tick=False) as traveller:
        yield traveller


def ids(items: list[dict[str, Any]]) -> list[int]:
    return [item["id"] for item in items]


def org_ids(items: list[dict[str, Any]]) -> set[int]:
    return {item["orgId"] for item in items}


def after_query(moment: Any) -> str:
    return "?updatedAfter=" + quote(iso(moment))


# ───────────── ro'yxat: tuzilma va tartib ─────────────


def test_royxat_tuzilmasi_va_qisqa_hisobot_kalitlari(manager: APIClient, campaign: dict[str, Any]) -> None:
    r = manager.get(URL)
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == {"results", "nextAfter"}
    assert len(body["results"]) == 8
    assert body["nextAfter"] is None
    for item in body["results"]:
        assert set(item) == SUMMARY_KEYS
        assert set(item["fill"]) == FILL_KEYS
        assert item["findingCounts"] == ZERO_COUNTS  # yuborilmagan hisobotda hammasi 0


def test_qisqa_hisobotda_qiymat_topilma_izoh_fayl_tarix_yoq(manager: APIClient, district_akm: APIClient, own: int) -> None:
    save(district_akm, own, clean_values())
    comment(district_akm, own, text="Qisqa ro'yxatda chiqmaydigan izoh")
    attach(district_akm, own)
    (item,) = results(manager, f"?orgId={stored(own)['organization_id']}")
    for key in ("values", "dynamicRows", "findings", "score", "comments", "attachments", "justifications", "history", "versions"):
        assert key not in item, key
    assert "Qisqa ro'yxatda chiqmaydigan izoh" not in json.dumps(item, ensure_ascii=False)


def test_qisqa_hisobot_mazmuni(manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int) -> None:
    saved = save(district_akm, own, {"2": {"a": 5}})
    (item,) = results(manager, f"?orgId={world.tree.kosonsoy.pk}")
    assert item == {key: saved[key] for key in SUMMARY_KEYS}
    assert (item["id"], item["campaignId"], item["period"], item["orgId"], item["regionId"]) == (
        own,
        campaign["id"],
        PERIOD,
        world.tree.kosonsoy.pk,
        world.tree.nm.pk,
    )
    assert (item["templateId"], item["templateCode"], item["templateVersion"]) == (world.j1.pk, "J1", 1)
    assert (item["status"], item["version"]) == ("draft", 2)
    assert item["fill"] == {"rows": 4, "filledRows": 1, "cells": 12, "filledCells": 1}
    assert parse_time(item["deadline"]) == parse_time(campaign["deadline"])


def test_royxat_id_osish_tartibida(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    open_campaign(manager, [world.j1], period="2026-Q1")
    found = ids(results(manager))
    assert len(found) == 14
    assert found == sorted(found)


def test_vaqtlar_toshkent_vaqti_bilan(manager: APIClient, district_akm: APIClient, own: int) -> None:
    body = fill_and_submit(district_akm, own)
    for key in ("createdAt", "updatedAt", "deadline", "firstSubmittedAt", "submittedAt"):
        assert body[key].endswith("+05:00"), key
    assert body["history"][-1]["at"].endswith("+05:00")
    assert body["versions"][0]["at"].endswith("+05:00")


# ───────────── ro'yxat: filtrlar ─────────────


def test_filtr_campaign_id_va_period(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    other = open_campaign(manager, [world.j1], period="2026-Q1", audience=only(world.tree.kosonsoy, world.tree.olot))
    assert len(results(manager, f"?campaignId={campaign['id']}")) == 8
    assert {item["campaignId"] for item in results(manager, f"?campaignId={other['id']}")} == {other["id"]}
    assert len(results(manager, f"?campaignId={other['id']}")) == 2
    assert results(manager, f"?campaignId={MISSING_ID}") == []

    assert {item["period"] for item in results(manager, "?period=2026-Q1")} == {"2026-Q1"}
    assert len(results(manager, f"?period={PERIOD}")) == 8
    assert results(manager, "?period=2025-Q4") == []


def test_filtr_org_id_region_id(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    t = world.tree
    assert [(item["orgId"], item["templateCode"]) for item in results(manager, f"?orgId={t.namangan.pk}")] == [
        (t.namangan.pk, "J1"),
        (t.namangan.pk, "J2"),
    ]
    assert org_ids(results(manager, f"?regionId={t.bu.pk}")) == {t.buxoro.pk, t.kogon.pk, t.olot.pk}
    assert len(results(manager, f"?regionId={t.bu.pk}")) == 4
    assert results(manager, f"?regionId={t.ts.pk}") == []
    assert results(manager, f"?orgId={t.national.pk}") == []


def test_filtr_template_id_va_template_code(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    assert len(results(manager, f"?templateId={world.j1.pk}")) == 6
    assert org_ids(results(manager, f"?templateId={world.j2.pk}")) == {world.tree.namangan.pk, world.tree.buxoro.pk}
    assert len(results(manager, "?templateCode=J1")) == 6
    assert {item["templateCode"] for item in results(manager, "?templateCode=J2")} == {"J2"}
    assert results(manager, "?templateCode=J9") == []


def test_filtr_status_bitta_va_bir_nechta(
    manager: APIClient, world: World, campaign: dict[str, Any], own: int, chust_sub: int, foreign_sub: int
) -> None:
    force(own, "draft")
    force(chust_sub, "returned", return_count=1)
    force(foreign_sub, "submitted")
    assert ids(results(manager, "?status=draft")) == [own]
    assert ids(results(manager, "?status=returned")) == [chust_sub]
    assert sorted(ids(results(manager, "?status=draft,returned"))) == sorted([own, chust_sub])
    assert sorted(ids(results(manager, "?status=draft,returned,submitted"))) == sorted([own, chust_sub, foreign_sub])
    assert len(results(manager, "?status=not_started")) == 5
    assert results(manager, "?status=accepted") == []


def test_filtrlar_birga_qollanadi(manager: APIClient, world: World, campaign: dict[str, Any], own: int) -> None:
    t = world.tree
    force(own, "draft")
    query = f"?campaignId={campaign['id']}&regionId={t.nm.pk}&templateCode=J1&status=draft,not_started"
    assert org_ids(results(manager, query)) == {t.namangan.pk, t.chust.pk, t.kosonsoy.pk}
    assert ids(results(manager, query + f"&orgId={t.kosonsoy.pk}&status=draft")) == [own]
    assert results(manager, f"?orgId={t.kosonsoy.pk}&templateCode=J2") == []


def test_nomalum_parametr_etiborga_olinmaydi(manager: APIClient, campaign: dict[str, Any]) -> None:
    assert len(results(manager, "?nomalum=1&yana=abc")) == 8


@pytest.mark.parametrize(
    "query",
    [
        "?campaignId=abc",
        "?orgId=1.5",
        "?regionId=x",
        "?templateId=J1",
        "?status=bogus",
        "?status=draft,bogus",
        "?period=2026-Q5",
        "?period=uchinchi",
        "?updatedAfter=kecha",
        "?limit=0",
        "?limit=2001",
        "?limit=-5",
        "?limit=kop",
        "?after=abc",
    ],
)
def test_notogri_parametr_qiymati_400(manager: APIClient, campaign: dict[str, Any], query: str) -> None:
    assert_error(manager.get(URL + query), 400, "validation_error")


@pytest.mark.parametrize("limit", [1, 2000])
def test_limit_chegaralari_qabul_qilinadi(manager: APIClient, campaign: dict[str, Any], limit: int) -> None:
    assert len(results(manager, f"?limit={limit}")) == min(limit, 8)


# ───────────── ro'yxat: sahifalash ─────────────


def test_sahifalash_next_after_bilan(manager: APIClient, campaign: dict[str, Any]) -> None:
    everything = ids(results(manager))
    first = listing(manager, "?limit=3")
    assert ids(first["results"]) == everything[:3]
    assert first["nextAfter"] == everything[2]  # oxirgi qaytarilgan id

    second = listing(manager, f"?limit=3&after={first['nextAfter']}")
    assert ids(second["results"]) == everything[3:6]
    assert second["nextAfter"] == everything[5]

    third = listing(manager, f"?limit=3&after={second['nextAfter']}")
    assert ids(third["results"]) == everything[6:]
    assert third["nextAfter"] is None  # natija limitdan ko'p emas


def test_natija_aynan_limitga_teng_bolsa_next_after_null(manager: APIClient, campaign: dict[str, Any]) -> None:
    exact = listing(manager, "?limit=8")
    assert (len(exact["results"]), exact["nextAfter"]) == (8, None)
    one_less = listing(manager, "?limit=7")
    assert (len(one_less["results"]), one_less["nextAfter"]) == (7, ids(one_less["results"])[-1])


def test_after_shundan_katta_idlilar(manager: APIClient, campaign: dict[str, Any]) -> None:
    everything = ids(results(manager))
    assert ids(results(manager, f"?after={everything[4]}")) == everything[5:]
    assert results(manager, f"?after={everything[-1]}") == []
    assert ids(results(manager, "?after=0")) == everything


def test_sahifalash_filtr_bilan_birga(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    j1_ids = ids(results(manager, "?templateCode=J1"))
    page = listing(manager, "?templateCode=J1&limit=4")
    assert ids(page["results"]) == j1_ids[:4]
    assert ids(results(manager, f"?templateCode=J1&limit=4&after={page['nextAfter']}")) == j1_ids[4:]


# ───────────── ro'yxat: updatedAfter ─────────────


def test_updated_after_shundan_keyin_ozgarganlar(clock: Any, manager: APIClient, district_akm: APIClient, world: World) -> None:
    campaign = open_campaign(manager, [world.j1])
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    clock.shift(5 * MINUTE)
    saved = save(district_akm, own, clean_values())
    assert parse_time(saved["updatedAt"]) == NOW + 5 * MINUTE

    assert ids(results(manager, after_query(NOW))) == [own]
    assert results(manager, after_query(NOW + 5 * MINUTE)) == []  # aynan shu vaqt — «keyin» emas
    assert len(results(manager, after_query(NOW - MINUTE))) == 6
    # boshqa vaqt zonasida berilgan o'sha lahza ham to'g'ri tushuniladi
    utc = (NOW + 4 * MINUTE).astimezone(dt.timezone.utc).isoformat()
    assert ids(results(manager, "?updatedAfter=" + quote(utc))) == [own]


def test_izoh_fayl_va_asoslash_updated_at_ni_yangilaydi_version_ni_emas(
    clock: Any, manager: APIClient, district_akm: APIClient, world: World
) -> None:
    """2.1: izoh, fayl va asoslash — alohida yozuvlar: `version` oshmaydi, lekin `updatedAfter` so'rovi ularni ko'radi."""
    campaign = open_campaign(manager, [world.j1])
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    saved = save(district_akm, own, warning_values())
    version = saved["version"]

    steps = (
        lambda: comment(district_akm, own),
        lambda: attach(district_akm, own),
        lambda: justify(district_akm, own, WARNING_KEY),
    )
    for index, step in enumerate(steps, start=1):
        clock.shift(5 * MINUTE)
        step()
        moment = NOW + index * 5 * MINUTE
        body = fetch(district_akm, own)
        assert body["version"] == version, index
        assert parse_time(body["updatedAt"]) == moment, index
        assert ids(results(manager, after_query(moment - MINUTE))) == [own], index

    # faylni o'chirish va izohni hal qilish ham xuddi shunday
    body = fetch(district_akm, own)
    clock.shift(5 * MINUTE)
    assert delete_attachment(district_akm, own, body["attachments"][0]["id"]).status_code == 204
    clock.shift(5 * MINUTE)
    assert post_resolve(district_akm, own, body["comments"][0]["id"]).status_code == 200
    after = fetch(district_akm, own)
    assert after["version"] == version
    assert parse_time(after["updatedAt"]) == NOW + 25 * MINUTE


# ───────────── ro'yxat: qamrov ─────────────


def test_tuman_akm_royxatda_faqat_oz_hisobotini_koradi(district_akm: APIClient, world: World, campaign: dict[str, Any], own: int) -> None:
    assert ids(results(district_akm)) == [own]


def test_viloyat_akm_ozi_va_tumanlarinikini_koradi(region_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    t = world.tree
    found = results(region_akm)
    assert org_ids(found) == {t.namangan.pk, t.chust.pk, t.kosonsoy.pk}
    assert len(found) == 4  # o'ziniki J1 + J2, ikki tumanniki J1


def test_boshqa_viloyat_akm_oz_viloyatini_koradi(other_region_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    t = world.tree
    assert org_ids(results(other_region_akm)) == {t.buxoro.pk, t.kogon.pk, t.olot.pk}


def test_boshqaruvchi_va_rahbar_hammasini_koradi_qoralamalari_bilan(
    manager: APIClient, leader: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int
) -> None:
    save(district_akm, own, clean_values())  # qoralama
    for client in (manager, leader):
        found = results(client)
        assert len(found) == 8
        assert [item["status"] for item in found if item["id"] == own] == ["draft"]


def test_tashkilotsiz_akm_hech_narsa_kormaydi(orgless_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    assert listing(orgless_akm) == {"results": [], "nextAfter": None}
    assert_error(orgless_akm.get(url_of(own)), 404, "not_found")


def test_qamrovdan_tashqaridagi_org_id_soralsa_bosh_royxat(
    district_akm: APIClient, region_akm: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    t = world.tree
    assert results(district_akm, f"?orgId={t.chust.pk}") == []
    assert results(district_akm, f"?orgId={t.namangan.pk}") == []
    assert results(region_akm, f"?orgId={t.olot.pk}") == []
    assert results(region_akm, f"?regionId={t.bu.pk}") == []
    assert len(results(region_akm, f"?orgId={t.chust.pk}")) == 1


# ───────────── bitta hisobot ─────────────


def test_toliq_hisobot_kalitlari_har_doim_bor(manager: APIClient, district_akm: APIClient, own: int) -> None:
    assert set(fetch(district_akm, own)) == SUBMISSION_KEYS  # yangi, bo'sh hisobot
    save(district_akm, own, warning_values())
    comment(district_akm, own)
    attach(district_akm, own, row_code="2")
    justify(district_akm, own, WARNING_KEY)
    (submitted,) = post_submit(district_akm, [own]).json()["results"]
    for body in (submitted, fetch(district_akm, own), fetch(manager, own)):
        assert set(body) == SUBMISSION_KEYS
        assert all(set(item) == COMMENT_KEYS for item in body["comments"]) and body["comments"]
        assert all(set(item) == ATTACHMENT_KEYS for item in body["attachments"]) and body["attachments"]
        assert all(set(item) == JUSTIFICATION_KEYS for item in body["justifications"]) and body["justifications"]
        assert all(set(item) == EVENT_KEYS for item in body["history"]) and body["history"]
        assert all(set(item) == VERSION_REF_KEYS for item in body["versions"]) and body["versions"]
        assert set(body["comments"][0]["author"]) == set(body["attachments"][0]["uploadedBy"]) == PERSON_KEYS
        assert set(body["justifications"][0]["author"]) == set(body["versions"][0]["by"]) == PERSON_KEYS


def test_hisobotni_oqish_hech_narsani_ozgartirmaydi(
    manager: APIClient, leader: APIClient, district_akm: APIClient, region_akm: APIClient, own: int
) -> None:
    save(district_akm, own, clean_values())
    before = database_state()
    bodies = [fetch(client, own) for client in (district_akm, region_akm, manager, leader)]
    for client in (district_akm, region_akm, manager, leader):
        listing(client)
    assert database_state() == before
    assert all(body["values"] == clean_values() for body in bodies)


def test_mavjud_bolmagan_hisobot_404(manager: APIClient, leader: APIClient, district_akm: APIClient, campaign: dict[str, Any]) -> None:
    for client in (manager, leader, district_akm):
        assert_error(client.get(url_of(MISSING_ID)), 404, "not_found")


def test_tuman_akm_boshqa_tashkilot_hisobotini_ocholmaydi_404(
    district_akm: APIClient, campaign: dict[str, Any], chust_sub: int, region_sub: int, foreign_sub: int
) -> None:
    """Qamrovdan tashqaridagi hisobot — `403` emas, `404`: mavjudligi ham oshkor qilinmaydi."""
    for pk in (chust_sub, region_sub, foreign_sub):
        body = assert_error(district_akm.get(url_of(pk)), 404, "not_found")
        assert body == assert_error(district_akm.get(url_of(MISSING_ID)), 404, "not_found")  # mavjud emas bilan bir xil javob


def test_viloyat_akm_tumannikini_oqiydi_boshqa_viloyatnikini_yoq(
    region_akm: APIClient, district_akm: APIClient, own: int, chust_sub: int, region_sub: int, foreign_sub: int
) -> None:
    save(district_akm, own, clean_values())
    assert fetch(region_akm, own)["values"] == clean_values()
    assert fetch(region_akm, chust_sub)["status"] == "not_started"
    assert fetch(region_akm, region_sub)["id"] == region_sub
    assert_error(region_akm.get(url_of(foreign_sub)), 404, "not_found")


def test_boshqaruvchi_va_rahbar_istalgan_hisobotni_oqiydi(
    manager: APIClient, leader: APIClient, own: int, chust_sub: int, region_sub: int, foreign_sub: int
) -> None:
    for client in (manager, leader):
        for pk in (own, chust_sub, region_sub, foreign_sub):
            assert fetch(client, pk)["id"] == pk


# ───────────── editable ─────────────


def test_editable_faqat_egasi_uchun(
    manager: APIClient, leader: APIClient, district_akm: APIClient, region_akm: APIClient, own: int, region_sub: int
) -> None:
    assert fetch(district_akm, own)["editable"] is True
    assert fetch(region_akm, region_sub)["editable"] is True  # viloyat AKMning o'z hisoboti
    assert fetch(region_akm, own)["editable"] is False  # tumanniki — faqat o'qish
    assert fetch(manager, own)["editable"] is False
    assert fetch(leader, own)["editable"] is False


@pytest.mark.parametrize("status", STATUSES)
def test_editable_faqat_tahrir_holatida(district_akm: APIClient, own: int, status: str) -> None:
    force(own, status)
    assert fetch(district_akm, own)["editable"] is (status in EDITABLE)
    assert (status in EDITABLE) != (status in NOT_EDITABLE)


def test_editable_elon_yopilgan_bolsa_false(manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    close_campaign(manager, campaign["id"])
    assert fetch(district_akm, own)["editable"] is False  # `missed`
    force(own, "draft")  # holat tahrir holatida bo'lsa ham e'lon `published` emas
    assert fetch(district_akm, own)["editable"] is False


def test_editable_elon_hali_ochilmagan_bolsa_ham_true(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """4.3: `opensAt` kelajakda bo'lsa ham saqlash mumkin — faqat yuborish to'xtatiladi."""
    now = timezone.now().replace(microsecond=0)
    later = open_campaign(manager, [world.j1], opensAt=iso(now + 5 * DAY), deadline=iso(now + 20 * DAY))
    assert fetch(district_akm, sub_id(later, world.tree.kosonsoy, world.j1))["editable"] is True


# ───────────── deadline — tashkilotning amaldagi muddati ─────────────


def test_deadline_alohida_uzaytirishni_hisobga_oladi(
    manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int, chust_sub: int
) -> None:
    general = parse_time(campaign["deadline"])
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, general + 3 * DAY)
    assert parse_time(fetch(district_akm, own)["deadline"]) == general + 3 * DAY
    assert parse_time(fetch(manager, chust_sub)["deadline"]) == general
    by_id = {item["id"]: parse_time(item["deadline"]) for item in results(manager)}
    assert by_id[own] == general + 3 * DAY
    assert {value for pk, value in by_id.items() if pk != own} == {general}


def test_deadline_umumiy_uzaytirishni_hisobga_oladi(manager: APIClient, campaign: dict[str, Any], own: int) -> None:
    general = parse_time(campaign["deadline"])
    extend(manager, campaign["id"], None, general + 5 * DAY)
    assert {parse_time(item["deadline"]) for item in results(manager)} == {general + 5 * DAY}
    assert parse_time(fetch(manager, own)["deadline"]) == general + 5 * DAY


# ───────────── hisoblanadigan sonlar ─────────────


def test_open_comments_hal_qilinmagan_boshqaruvchi_izohlari_soni(manager: APIClient, district_akm: APIClient, own: int) -> None:
    comment(district_akm, own)  # AKM izohi hisobga kirmaydi
    comment(district_akm, own, kind="na_reason", text="Bu ko'rsatkich bizga tatbiq etilmaydi")
    assert fetch(district_akm, own)["openComments"] == 0

    first = manager_comment(own, "2/a")
    manager_comment(own, "1/a")
    manager_comment(own, "1.1/a", resolved=True)
    assert fetch(district_akm, own)["openComments"] == 2
    assert [item["openComments"] for item in results(district_akm)] == [2]

    assert post_resolve(manager, own, first.pk).status_code == 200
    assert fetch(district_akm, own)["openComments"] == 1


def test_attachment_count_olib_tashlanmagan_fayllar_soni(manager: APIClient, district_akm: APIClient, own: int) -> None:
    first = attach(district_akm, own, "bir.pdf")
    attach(district_akm, own, "ikki.pdf")
    assert fetch(district_akm, own)["attachmentCount"] == 2
    assert delete_attachment(district_akm, own, first["id"]).status_code == 204
    body = fetch(district_akm, own)
    assert body["attachmentCount"] == 1
    assert [item["name"] for item in body["attachments"]] == ["ikki.pdf"]
    assert [item["attachmentCount"] for item in results(manager) if item["id"] == own] == [1]


def test_finding_counts_qotirilgan_topilmalar_boyicha(district_akm: APIClient, manager: APIClient, own: int) -> None:
    """`findingCounts` — oxirgi yuborishda qotirilgan `findings`; qoralamada (jonli topilma bo'lsa ham) hammasi 0."""
    values = with_cells(warning_values(), **{"1/g.x": 9})  # 1 ta ogohlantirish + 1 ta xato
    save(district_akm, own, values)
    assert fetch(district_akm, own)["findingCounts"] == ZERO_COUNTS

    (body,) = post_submit(district_akm, [own]).json()["results"]
    assert body["findingCounts"] == {"block": 0, "error": 1, "warning": 1, "info": 0}
    assert sorted(f["severity"] for f in body["findings"]) == ["error", "warning"]
    assert [item["findingCounts"] for item in results(manager) if item["id"] == own] == [body["findingCounts"]]


# ───────────── ko'rinish joriy daraxt bo'yicha ─────────────


def test_tuman_kochirilsa_eski_hisobotini_yangi_viloyat_akmi_koradi(
    region_akm: APIClient, other_region_akm: APIClient, neighbour_akm: APIClient, world: World, chust_sub: int
) -> None:
    """3-bo'lim: ko'rinish joriy tashkilotlar daraxtidan; `regionId` esa yaratilgan paytdagi hudud bo'lib qoladi."""
    t = world.tree
    assert fetch(region_akm, chust_sub)["regionId"] == t.nm.pk
    assert_error(other_region_akm.get(url_of(chust_sub)), 404, "not_found")

    move_org(t.chust, t.buxoro)

    moved = fetch(other_region_akm, chust_sub)
    assert (moved["orgId"], moved["regionId"]) == (t.chust.pk, t.nm.pk)
    assert chust_sub in ids(results(other_region_akm))
    assert_error(region_akm.get(url_of(chust_sub)), 404, "not_found")
    assert chust_sub not in ids(results(region_akm))
    assert fetch(neighbour_akm, chust_sub)["editable"] is True  # egasi o'zinikini avvalgidek ko'radi
    # `regionId` filtri saqlangan (yaratilgan paytdagi) hudud bo'yicha
    assert chust_sub in ids(results(other_region_akm, f"?regionId={t.nm.pk}"))
    assert chust_sub not in ids(results(other_region_akm, f"?regionId={t.bu.pk}"))


# ───────────── yuborish nusxasi (4.9) ─────────────


def test_yuborish_nusxasi_qiymatlari_bilan(manager: APIClient, district_akm: APIClient, region_akm: APIClient, own: int) -> None:
    body = fill_and_submit(district_akm, own)
    (ref,) = body["versions"]
    assert "values" not in ref and "dynamicRows" not in ref  # hisobot ichida — qiymatlarsiz

    for client, score in ((district_akm, 100), (region_akm, None), (manager, 100)):  # tuman balini viloyat AKM ko'rmaydi
        r = get_version(client, own, 1)
        assert r.status_code == 200, r.content
        version = r.json()
        assert set(version) == VERSION_KEYS
        assert {key: version[key] for key in VERSION_REF_KEYS} == {**ref, "score": score}
        assert (version["version"], version["score"], version["by"]) == (1, score, person("kosonsoy"))
        assert (version["values"], version["dynamicRows"]) == (clean_values(), {})


def test_bunday_raqamli_nusxa_yoq_404(manager: APIClient, district_akm: APIClient, own: int) -> None:
    assert_error(get_version(district_akm, own, 1), 404, "not_found")  # hali yuborilmagan
    fill_and_submit(district_akm, own)
    for number in (0, 2, 99):
        assert_error(get_version(manager, own, number), 404, "not_found")
    assert_error(get_version(manager, MISSING_ID, 1), 404, "not_found")


def test_nusxa_qamrovdan_tashqarida_404(
    neighbour_akm: APIClient, other_region_akm: APIClient, orgless_akm: APIClient, district_akm: APIClient, own: int
) -> None:
    fill_and_submit(district_akm, own)
    for client in (neighbour_akm, other_region_akm, orgless_akm):
        assert_error(get_version(client, own, 1), 404, "not_found")


# ───────────── 22-invariant: begona ma'lumot hech bir endpoint orqali chiqmaydi ─────────────

SECRET_NUMBER = 987654321
LEAK_MARKERS = (str(SECRET_NUMBER), "MAXFIY", "maxfiy")


def leaks(payload: Any) -> list[str]:
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return [marker for marker in LEAK_MARKERS if marker in text]


@pytest.fixture
def secret(neighbour_akm: APIClient, chust_sub: int) -> dict[str, int]:
    """Chust AKM hisoboti: «maxfiy» qiymat, izoh, fayl va yuborish nusxasi bilan."""
    save(neighbour_akm, chust_sub, with_cells(None, **{"2/a": SECRET_NUMBER, "1.1/a": SECRET_NUMBER + 1, "1/a": SECRET_NUMBER + 3}))
    note = comment(neighbour_akm, chust_sub, text="MAXFIY-IZOH: ichki ma'lumot")
    file = attach(neighbour_akm, chust_sub, "maxfiy-dalil.pdf", PDF + b"MAXFIY-MAZMUN")
    justification = justify(neighbour_akm, chust_sub, WARNING_KEY, "MAXFIY-ASOS: sababi ichki")
    (submitted,) = post_submit(neighbour_akm, [chust_sub]).json()["results"]
    assert submitted["status"] == "submitted"
    return {"comment": note["id"], "attachment": file["id"], "justification": justification["id"]}


@pytest.mark.parametrize("who", ["district_akm", "other_region_akm", "orgless_akm"])
def test_begona_tashkilot_malumoti_hech_bir_endpoint_orqali_chiqmaydi(
    request: pytest.FixtureRequest, world: World, campaign: dict[str, Any], chust_sub: int, secret: dict[str, int], who: str
) -> None:
    """Qo'shni tuman AKM, boshqa viloyat AKM va tashkilotsiz AKM: Chust hisobotining qiymati, izohi, fayli — hech qayerda."""
    client: APIClient = request.getfixturevalue(who)
    chust = world.tree.chust.pk
    before = database_state()

    # ro'yxat — hech bir filtr bilan
    for query in ("", f"?orgId={chust}", f"?campaignId={campaign['id']}", "?status=submitted", f"?regionId={world.tree.nm.pk}"):
        body = listing(client, query)
        assert chust_sub not in ids(body["results"]), query
        assert chust not in org_ids(body["results"]), query
        assert leaks(body) == [], query

    # o'qish endpointlari — 404
    reads = (
        client.get(url_of(chust_sub)),
        client.get(url_of(chust_sub, "versions", 1)),
        client.post(url_of(chust_sub, "validate"), {}, format="json"),
        download(client, chust_sub, secret["attachment"]),
        client.get(f"{ORG_RESULT_URL}?campaignId={campaign['id']}&orgId={chust}"),
    )
    for response in reads:
        assert_error(response, 404, "not_found")
        assert leaks(response.content.decode()) == []

    # yozish endpointlari ham mavjudlikni oshkor qilmaydi — 404
    writes = (
        client.patch(url_of(chust_sub, "values"), {"version": 1, "values": {}}, format="json"),
        post_comment(client, chust_sub),
        post_resolve(client, chust_sub, secret["comment"]),
        post_attachment(client, chust_sub),
        delete_attachment(client, chust_sub, secret["attachment"]),
        post_justify(client, chust_sub),
        post_submit(client, [chust_sub]),
    )
    for response in writes:
        assert_error(response, 404, "not_found")
        assert leaks(response.content.decode()) == []

    assert database_state() == before


def test_begona_fayl_oz_hisoboti_yoli_orqali_ham_chiqmaydi(
    district_akm: APIClient, own: int, chust_sub: int, secret: dict[str, int]
) -> None:
    """Fayl / izoh id'si begona hisobotga tegishli bo'lsa, o'z hisoboti yo'li bilan so'ralganda ham — `404`."""
    assert_error(download(district_akm, own, secret["attachment"]), 404, "not_found")
    assert_error(delete_attachment(district_akm, own, secret["attachment"]), 404, "not_found")
    assert_error(post_resolve(district_akm, own, secret["comment"]), 404, "not_found")
    assert leaks(fetch(district_akm, own)) == []
    assert leaks(post_validate(district_akm, own).json()) == []


def test_begona_tashkilot_bali_org_result_orqali_chiqmaydi(
    district_akm: APIClient, world: World, campaign: dict[str, Any], secret: dict[str, int]
) -> None:
    assert_error(get_org_result(district_akm, campaign, world.tree.chust), 404, "not_found")
    own_result = get_org_result(district_akm, campaign)
    assert own_result.status_code == 200, own_result.content
    assert own_result.json()["orgId"] == world.tree.kosonsoy.pk


def test_viloyat_akm_tumanining_qiymat_izoh_va_faylini_oqiy_oladi(region_akm: APIClient, chust_sub: int, secret: dict[str, int]) -> None:
    """Qarama-qarshi holat: qamrovdagi (o'z tumani) hisobot — to'liq ko'rinadi (faqat o'qish)."""
    body = fetch(region_akm, chust_sub)
    assert body["values"]["2"]["a"] == SECRET_NUMBER
    assert [item["text"] for item in body["comments"]] == ["MAXFIY-IZOH: ichki ma'lumot"]
    assert [item["name"] for item in body["attachments"]] == ["maxfiy-dalil.pdf"]
    assert body["editable"] is False
    r = download(region_akm, chust_sub, secret["attachment"])
    assert r.status_code == 200
    assert get_version(region_akm, chust_sub, 1).json()["values"]["2"]["a"] == SECRET_NUMBER


def test_viloyat_akm_tumanining_balini_kormaydi(
    manager: APIClient, region_akm: APIClient, neighbour_akm: APIClient, chust_sub: int, secret: dict[str, int]
) -> None:
    """Viloyat AKM tumanining ma'lumotini ko'radi, balini esa yo'q (3-bo'lim, «Ball va reyting»)."""

    def scores(body: dict[str, Any]) -> list[Any]:
        return [body["frozenScore"], body["score"], *(e["score"] for e in body["history"]), *(v["score"] for v in body["versions"])]

    def listed(client: APIClient, query: str) -> dict[str, Any]:
        return next(row for row in client.get(f"/api/submissions{query}").json()["results"] if row["id"] == chust_sub)

    seen = fetch(manager, chust_sub)
    assert seen["frozenScore"] is not None and seen["score"] is not None and seen["versions"][0]["score"] is not None
    assert scores(fetch(neighbour_akm, chust_sub)) == scores(seen)  # o'ziniki
    assert set(scores(fetch(region_akm, chust_sub))) == {None}
    assert listed(region_akm, "")["frozenScore"] is None
    assert listed(manager, "")["frozenScore"] == seen["frozenScore"]
    assert set(scores(listed(region_akm, "/dump"))) == {None}
    assert get_version(region_akm, chust_sub, 1).json()["score"] is None


# ───────────── 23-invariant: hisobotlar o'chirilmaydi ─────────────


@pytest.mark.parametrize("who", ["district_akm", "manager", "leader"])
def test_hisobotni_ochirish_usuli_yoq_405(request: pytest.FixtureRequest, campaign: dict[str, Any], own: int, who: str) -> None:
    client: APIClient = request.getfixturevalue(who)
    r = client.delete(url_of(own))
    assert r.status_code == 405, r.content
    assert stored(own)["status"] == "not_started"


@pytest.mark.parametrize("method", ["post", "put", "patch"])
def test_hisobot_yoliga_boshqa_usullar_ham_yoq_405(district_akm: APIClient, own: int, method: str) -> None:
    """Hisobot faqat maxsus amallar (`values`, `submit` …) orqali o'zgaradi."""
    r = getattr(district_akm, method)(url_of(own), {"status": "accepted"}, format="json")
    assert r.status_code == 405, r.content
    assert stored(own)["status"] == "not_started"
