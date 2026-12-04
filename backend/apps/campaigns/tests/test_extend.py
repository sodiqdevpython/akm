"""Muddatni uzaytirish: `POST /api/campaigns/<id>/extend`.

Spetsifikatsiya: docs/campaigns-spec.md — 5.6 (tana, tekshiruv tartibi: ruxsat → mavjudlik → holat → tana; yangi muddat
amaldagidan qat'iy keyin; `DeadlineExtension` yozuvi; `version` +1), 2.4 (`extensions` elementi), 1 («amaldagi muddat»),
6 (20-invariant: «Uzaytirilgan muddat amaldagidan keyin bo'ladi; yopilgan e'londa uzaytirish yo'q»).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.organizations.tests.utils import DISTRICT, T_DISTRICT, make_org

from .utils import (
    CAMPAIGN_KEYS,
    DAY,
    DEADLINE,
    EXTENSION_KEYS,
    MANAGER_LOGIN,
    MISSING_ID,
    OPENS_AT,
    REASON,
    World,
    archive_org,
    assert_error,
    close,
    create_draft,
    create_published,
    database_state,
    extend,
    extension_body,
    fetch,
    iso,
    parse_time,
    person,
    post_extend,
    text_of,
    url_of,
    without,
)

pytestmark = pytest.mark.django_db

ONLY_ACTIVE = "Faqat faol e'lon muddatini uzaytirish mumkin"
MUST_BE_LATER = "Yangi muddat amaldagi muddatdan keyin bo'lishi kerak"
MINUTE = timedelta(minutes=1)
#: `extend` da e'lonning shu kalitlaridan boshqasi o'zgarmaydi
CHANGED_BY_EXTEND = {"deadline", "extensions", "version", "updatedAt"}


@pytest.fixture
def campaign(manager: APIClient, world: World) -> dict[str, Any]:
    """Faol e'lon: barcha viloyat va tuman AKMlari, umumiy muddat — `DEADLINE`."""
    return create_published(manager, [world.j1, world.j2])


def deadlines(campaign: dict[str, Any]) -> list[tuple[int | None, Any, Any]]:
    return [(e["orgId"], parse_time(e["deadline"]), parse_time(e["previousDeadline"])) for e in campaign["extensions"]]


# ───────────── umumiy uzaytirish (`orgId = null`) ─────────────


def test_umumiy_uzaytirish_elon_muddatini_suradi(manager: APIClient, campaign: dict[str, Any]) -> None:
    later = DEADLINE + 7 * DAY
    r = post_extend(manager, campaign["id"], None, later, "Bayram kunlari tufayli")
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == CAMPAIGN_KEYS
    assert parse_time(body["deadline"]) == later
    assert (body["status"], body["version"]) == ("published", campaign["version"] + 1)

    (extension,) = body["extensions"]
    assert set(extension) == EXTENSION_KEYS
    assert extension["orgId"] is None
    assert (parse_time(extension["deadline"]), parse_time(extension["previousDeadline"])) == (later, DEADLINE)
    assert extension["reason"] == "Bayram kunlari tufayli"
    assert extension["by"] == person(MANAGER_LOGIN)
    parse_time(extension["at"])

    for key in set(body) - CHANGED_BY_EXTEND:
        assert body[key] == campaign[key], key
    assert fetch(manager, campaign["id"]) == body


@pytest.mark.parametrize("shift", [timedelta(0), -MINUTE, -3 * DAY], ids=["teng", "bir-daqiqa-oldin", "uch-kun-oldin"])
def test_umumiy_muddat_amaldagidan_qatiy_keyin_bolishi_shart(manager: APIClient, campaign: dict[str, Any], shift: timedelta) -> None:
    """20-invariant: yangi umumiy muddat `deadline` dan keyin bo'lmasa — `400`, `errors.deadline`."""
    before = database_state()
    body = assert_error(post_extend(manager, campaign["id"], None, DEADLINE + shift), 400, "validation_error")
    assert MUST_BE_LATER in text_of(body["errors"]["deadline"])
    assert fetch(manager, campaign["id"]) == campaign
    assert database_state() == before


def test_bir_daqiqa_keyingi_muddat_ham_uzaytirish(manager: APIClient, campaign: dict[str, Any]) -> None:
    body = extend(manager, campaign["id"], None, DEADLINE + MINUTE)
    assert parse_time(body["deadline"]) == DEADLINE + MINUTE


def test_ikkinchi_umumiy_uzaytirish_yangilangan_muddatdan_hisoblanadi(manager: APIClient, campaign: dict[str, Any]) -> None:
    extend(manager, campaign["id"], None, DEADLINE + 5 * DAY)
    for too_early in (DEADLINE + 3 * DAY, DEADLINE + 5 * DAY):
        body = assert_error(post_extend(manager, campaign["id"], None, too_early), 400, "validation_error")
        assert "deadline" in body["errors"]

    again = extend(manager, campaign["id"], None, DEADLINE + 9 * DAY)
    assert parse_time(again["deadline"]) == DEADLINE + 9 * DAY
    assert deadlines(again) == [(None, DEADLINE + 5 * DAY, DEADLINE), (None, DEADLINE + 9 * DAY, DEADLINE + 5 * DAY)]
    assert again["version"] == campaign["version"] + 2


# ───────────── alohida uzaytirish (bitta tashkilot) ─────────────


def test_alohida_uzaytirish_umumiy_muddatni_ozgartirmaydi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    org = world.tree.kosonsoy
    later = DEADLINE + 3 * DAY
    r = post_extend(manager, campaign["id"], org.pk, later, "Internet uzilishi")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["deadline"] == campaign["deadline"]  # umumiy muddat joyida
    assert (body["status"], body["version"]) == ("published", campaign["version"] + 1)

    (extension,) = body["extensions"]
    assert set(extension) == EXTENSION_KEYS
    assert extension["orgId"] == org.pk
    assert (parse_time(extension["deadline"]), parse_time(extension["previousDeadline"])) == (later, DEADLINE)
    assert (extension["reason"], extension["by"]) == ("Internet uzilishi", person(MANAGER_LOGIN))

    for key in set(body) - CHANGED_BY_EXTEND:
        assert body[key] == campaign[key], key
    assert fetch(manager, campaign["id"]) == body


def test_tashkilot_muddati_ozining_amaldagi_muddatidan_keyin_bolishi_shart(
    manager: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    """20-invariant: tashkilot uchun solishtiruv — uning amaldagi muddati (avvalgi alohida uzaytirishi) bilan."""
    org = world.tree.kosonsoy
    first = extend(manager, campaign["id"], org.pk, DEADLINE + 5 * DAY)
    before = database_state()

    for not_later in (DEADLINE, DEADLINE + 2 * DAY, DEADLINE + 5 * DAY):
        body = assert_error(post_extend(manager, campaign["id"], org.pk, not_later), 400, "validation_error")
        assert MUST_BE_LATER in text_of(body["errors"]["deadline"])
    assert fetch(manager, campaign["id"]) == first
    assert database_state() == before

    second = extend(manager, campaign["id"], org.pk, DEADLINE + 6 * DAY)
    assert deadlines(second) == [(org.pk, DEADLINE + 5 * DAY, DEADLINE), (org.pk, DEADLINE + 6 * DAY, DEADLINE + 5 * DAY)]
    assert second["deadline"] == campaign["deadline"]


def test_bir_tashkilotning_uzaytirishi_boshqasiga_tasir_qilmaydi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + 10 * DAY)
    # Chust uchun amaldagi muddat hali umumiy muddat — undan bir kun keyin ham yetarli
    body = extend(manager, campaign["id"], world.tree.chust.pk, DEADLINE + DAY)
    assert deadlines(body) == [
        (world.tree.kosonsoy.pk, DEADLINE + 10 * DAY, DEADLINE),
        (world.tree.chust.pk, DEADLINE + DAY, DEADLINE),
    ]


def test_umumiy_uzaytirishdan_keyin_tashkilot_muddati_yangi_umumiy_muddatdan_hisoblanadi(
    manager: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    org = world.tree.kosonsoy
    extend(manager, campaign["id"], None, DEADLINE + 5 * DAY)
    for not_later in (DEADLINE + 3 * DAY, DEADLINE + 5 * DAY):
        body = assert_error(post_extend(manager, campaign["id"], org.pk, not_later), 400, "validation_error")
        assert MUST_BE_LATER in text_of(body["errors"]["deadline"])

    body = extend(manager, campaign["id"], org.pk, DEADLINE + 6 * DAY)
    assert deadlines(body)[-1] == (org.pk, DEADLINE + 6 * DAY, DEADLINE + 5 * DAY)
    assert parse_time(body["deadline"]) == DEADLINE + 5 * DAY


def test_alohida_uzaytirilgan_tashkilot_muddati_umumiy_uzaytirishdan_qisqarmaydi(
    manager: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    """Amaldagi muddat — umumiy muddat va alohida uzaytirishlarning eng kechkisi (1-bo'lim)."""
    org = world.tree.kosonsoy
    extend(manager, campaign["id"], org.pk, DEADLINE + 10 * DAY)
    general = extend(manager, campaign["id"], None, DEADLINE + 5 * DAY)  # umumiy muddat alohidasidan oldinroq
    assert parse_time(general["deadline"]) == DEADLINE + 5 * DAY
    assert deadlines(general)[-1] == (None, DEADLINE + 5 * DAY, DEADLINE)

    # Kosonsoyning amaldagi muddati hanuz +10 kun
    body = assert_error(post_extend(manager, campaign["id"], org.pk, DEADLINE + 7 * DAY), 400, "validation_error")
    assert MUST_BE_LATER in text_of(body["errors"]["deadline"])
    again = extend(manager, campaign["id"], org.pk, DEADLINE + 11 * DAY)
    assert deadlines(again)[-1] == (org.pk, DEADLINE + 11 * DAY, DEADLINE + 10 * DAY)


def test_uzaytirishlar_yaratilish_tartibida_qaytadi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    steps = [
        (world.tree.olot.pk, DEADLINE + 2 * DAY),
        (None, DEADLINE + 1 * DAY),
        (world.tree.chust.pk, DEADLINE + 4 * DAY),
        (world.tree.namangan.pk, DEADLINE + 3 * DAY),
    ]
    for index, (org_id, deadline) in enumerate(steps, start=1):
        body = extend(manager, campaign["id"], org_id, deadline, f"{index}-uzaytirish sababi")
        assert body["version"] == campaign["version"] + index
    assert [(e["orgId"], parse_time(e["deadline"])) for e in body["extensions"]] == steps
    assert [e["reason"] for e in body["extensions"]] == [f"{index}-uzaytirish sababi" for index in range(1, 5)]
    assert len({e["id"] for e in body["extensions"]}) == 4
    assert fetch(manager, campaign["id"])["extensions"] == body["extensions"]


# ───────────── `orgId` — e'lon qamrovidagi tashkilot ─────────────


def test_mavjud_bolmagan_tashkilot_rad_etiladi(manager: APIClient, campaign: dict[str, Any]) -> None:
    before = database_state()
    body = assert_error(post_extend(manager, campaign["id"], MISSING_ID, DEADLINE + DAY), 400, "validation_error")
    assert "orgId" in body["errors"]
    assert database_state() == before


def test_milliy_kutubxona_qamrovda_emas(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    body = assert_error(post_extend(manager, campaign["id"], world.tree.national.pk, DEADLINE + DAY), 400, "validation_error")
    assert "orgId" in body["errors"]


def test_qamrovdan_tashqaridagi_tashkilot_rad_etiladi(manager: APIClient, world: World) -> None:
    namangan_only = create_published(manager, [world.j1], audience={"levels": ["region", "district"], "regionIds": [world.tree.nm.pk]})
    before = database_state()
    for outsider in (world.tree.buxoro, world.tree.kogon):
        body = assert_error(post_extend(manager, namangan_only["id"], outsider.pk, DEADLINE + DAY), 400, "validation_error")
        assert "orgId" in body["errors"]
    assert database_state() == before
    assert extend(manager, namangan_only["id"], world.tree.chust.pk, DEADLINE + DAY)["extensions"][0]["orgId"] == world.tree.chust.pk


def test_hech_bir_shakl_mos_kelmagan_tashkilot_qamrovda_emas(manager: APIClient, world: World) -> None:
    """J2 ni faqat viloyat AKMlari to'ldiradi: tuman AKM rejaga kirmaydi (3-bo'lim) — unga uzaytirish ham berilmaydi."""
    regions_only = create_published(manager, [world.j2])
    body = assert_error(post_extend(manager, regions_only["id"], world.tree.kosonsoy.pk, DEADLINE + DAY), 400, "validation_error")
    assert "orgId" in body["errors"]
    assert extend(manager, regions_only["id"], world.tree.namangan.pk, DEADLINE + DAY)["extensions"][0]["orgId"] == world.tree.namangan.pk


def test_arxivlangan_tashkilot_qotgan_qamrovda_qoladi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    """E'lon qilingandan keyin arxivlangan tashkilotning hisobotlari bor — unga uzaytirish mumkin (3-bo'lim)."""
    archive_org(world.tree.kosonsoy)
    body = extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + DAY)
    assert body["extensions"][0]["orgId"] == world.tree.kosonsoy.pk


def test_elon_qilingandan_keyin_yaratilgan_tashkilot_qamrovga_kirmaydi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    """Qamrov e'lon paytida qotadi: keyin yaratilgan tashkilotning hisoboti yo'q (3-bo'lim)."""
    tree = world.tree
    fresh = make_org("Pop tuman axborot-kutubxona markazi", "Pop TAKM", T_DISTRICT, DISTRICT, tree.nm, tree.namangan)
    body = assert_error(post_extend(manager, campaign["id"], fresh.pk, DEADLINE + DAY), 400, "validation_error")
    assert "orgId" in body["errors"]


# ───────────── tana ─────────────


@pytest.mark.parametrize("missing", ["orgId", "deadline", "reason"])
def test_uchala_kalit_majburiy(manager: APIClient, world: World, campaign: dict[str, Any], missing: str) -> None:
    full = extension_body(world.tree.kosonsoy.pk, DEADLINE + DAY)
    before = database_state()
    assert_error(manager.post(url_of(campaign["id"], "extend"), without(full, missing), format="json"), 400, "validation_error")
    assert database_state() == before


def test_bosh_tana_rad_etiladi(manager: APIClient, campaign: dict[str, Any]) -> None:
    assert_error(manager.post(url_of(campaign["id"], "extend"), {}, format="json"), 400, "validation_error")
    assert_error(manager.post(url_of(campaign["id"], "extend")), 400, "validation_error")


@pytest.mark.parametrize(
    "extra", [{"nomalum": 1}, {"version": 2}, {"includeExtended": True}], ids=["nomalum", "version", "boshqa-amal-kaliti"]
)
def test_nomalum_kalit_rad_etiladi(manager: APIClient, campaign: dict[str, Any], extra: dict[str, Any]) -> None:
    """Tana — aynan uch kalit; `version` ham bu amalda yo'q (5.6)."""
    before = database_state()
    body = {**extension_body(None, DEADLINE + DAY), **extra}
    assert_error(manager.post(url_of(campaign["id"], "extend"), body, format="json"), 400, "validation_error")
    assert fetch(manager, campaign["id"]) == campaign
    assert database_state() == before


@pytest.mark.parametrize(
    "reason", ["", "   ", "ab", "  ab  ", "x" * 501], ids=["bosh", "boshliqlar", "ikki-belgi", "chetida-boshliq", "501-belgi"]
)
def test_sabab_3_dan_500_gacha_belgi(manager: APIClient, campaign: dict[str, Any], reason: str) -> None:
    before = database_state()
    assert_error(post_extend(manager, campaign["id"], None, DEADLINE + DAY, reason), 400, "validation_error")
    assert database_state() == before


@pytest.mark.parametrize("reason", ["abc", "x" * 500], ids=["uch-belgi", "500-belgi"])
def test_sabab_chegaraviy_uzunliklari_qabul_qilinadi(manager: APIClient, campaign: dict[str, Any], reason: str) -> None:
    assert extend(manager, campaign["id"], None, DEADLINE + DAY, reason)["extensions"][0]["reason"] == reason


def test_sabab_chetidagi_boshliqlarsiz_saqlanadi(manager: APIClient, campaign: dict[str, Any]) -> None:
    body = extend(manager, campaign["id"], None, DEADLINE + DAY, "   Elektr ta'minoti uzilgan  ")
    assert body["extensions"][0]["reason"] == "Elektr ta'minoti uzilgan"


@pytest.mark.parametrize(
    "deadline", ["", "ertaga", None, 20261101, "2026-13-45T00:00:00+05:00"], ids=["bosh", "matn", "null", "son", "yoq-sana"]
)
def test_muddat_iso_vaqt_bolishi_shart(manager: APIClient, campaign: dict[str, Any], deadline: Any) -> None:
    before = database_state()
    body = {"orgId": None, "deadline": deadline, "reason": REASON}
    assert_error(manager.post(url_of(campaign["id"], "extend"), body, format="json"), 400, "validation_error")
    assert database_state() == before


@pytest.mark.parametrize("org_id", ["kosonsoy", 1.5, [1], {"id": 1}], ids=["matn", "kasr", "royxat", "obyekt"])
def test_org_id_son_yoki_null_bolishi_shart(manager: APIClient, campaign: dict[str, Any], org_id: Any) -> None:
    body = {"orgId": org_id, "deadline": iso(DEADLINE + DAY), "reason": REASON}
    assert_error(manager.post(url_of(campaign["id"], "extend"), body, format="json"), 400, "validation_error")
    assert fetch(manager, campaign["id"]) == campaign


# ───────────── holat va tekshiruvlar tartibi ─────────────


def test_qoralama_elon_muddati_uzaytirilmaydi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    before = database_state()
    body = assert_error(post_extend(manager, draft["id"], None, DEADLINE + DAY), 409, "invalid_state")
    assert ONLY_ACTIVE in body["detail"]
    assert fetch(manager, draft["id"]) == draft
    assert database_state() == before


def test_yopilgan_elon_muddati_uzaytirilmaydi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    """20-invariant: yopilgan e'londa uzaytirish yo'q — umumiy ham, alohida ham."""
    closed = close(manager, campaign["id"])
    before = database_state()
    for org_id in (None, world.tree.kosonsoy.pk):
        body = assert_error(post_extend(manager, closed["id"], org_id, DEADLINE + 30 * DAY), 409, "invalid_state")
        assert ONLY_ACTIVE in body["detail"]
    assert fetch(manager, closed["id"]) == closed
    assert database_state() == before


@pytest.mark.parametrize("status", ["draft", "closed"])
@pytest.mark.parametrize(
    "body",
    [{}, {"nomalum": 1}, {"orgId": MISSING_ID, "deadline": "ertaga", "reason": ""}, extension_body(None, OPENS_AT)],
    ids=["bosh", "nomalum-kalit", "hammasi-notogri", "muddat-oldinroq"],
)
def test_tartib_holat_tanadan_oldin_tekshiriladi(manager: APIClient, world: World, status: str, body: dict[str, Any]) -> None:
    campaign = create_draft(manager, [world.j1]) if status == "draft" else close(manager, create_published(manager, [world.j1])["id"])
    error = assert_error(manager.post(url_of(campaign["id"], "extend"), body, format="json"), 409, "invalid_state")
    assert ONLY_ACTIVE in error["detail"]


@pytest.mark.parametrize("body", [{}, {"nomalum": 1}, extension_body(None, DEADLINE + DAY)], ids=["bosh", "nomalum-kalit", "togri-tana"])
def test_tartib_mavjudlik_tanadan_oldin_tekshiriladi(manager: APIClient, world: World, body: dict[str, Any]) -> None:
    assert_error(manager.post(url_of(MISSING_ID, "extend"), body, format="json"), 404, "not_found")
