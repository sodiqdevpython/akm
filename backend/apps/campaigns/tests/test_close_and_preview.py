"""Yopishdan oldin ko'rish va yopish: `GET /api/campaigns/<id>/close-preview`, `POST /api/campaigns/<id>/close`.

Spetsifikatsiya: docs/campaigns-spec.md — 5.7 (`deadlinePending`, `extendedOrgs`, 6-bosqichgacha `null` bo'ladigan sonlar),
5.8 (holat → `version` → `confirmation_required`; «Yopilgan e'lon — yakuniy holat»), 9 (`confirmation_required`).

Bu modulda soat `NOW` (2026-10-10 12:00, Toshkent) da to'xtatilgan (`time_machine`): standart e'lonning umumiy muddati
(2026-10-18) hali tugamagan; «muddati o'tgan» holatlar e'lon sanalarini o'tmishga qo'yish bilan tayyorlanadi.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
import time_machine
from rest_framework.test import APIClient

from .utils import (
    CAMPAIGN_KEYS,
    CLOSE_PREVIEW_KEYS,
    DAY,
    DEADLINE,
    MANAGER_LOGIN,
    MISSING_ID,
    NOW,
    World,
    archive_org,
    assert_error,
    audit_actions,
    close,
    close_preview,
    create_draft,
    create_published,
    database_state,
    extend,
    fetch,
    iso,
    monitoring,
    parse_time,
    patch,
    person,
    post_close,
    post_extend,
    post_remind,
    row,
    url_of,
)

pytestmark = pytest.mark.django_db

ONLY_ACTIVE = "Faqat faol e'lonni yopish mumkin"
MINUTE = timedelta(minutes=1)
#: muddati `NOW` dan oldin tugagan e'lon sanalari
PAST = {"opensAt": iso(NOW - 20 * DAY), "deadline": iso(NOW - 5 * DAY)}
PAST_DEADLINE = NOW - 5 * DAY


@pytest.fixture(autouse=True)
def frozen_now() -> Iterator[None]:
    """Soat `NOW` da to'xtatilgan; mijozlar ham shu vaqtda tizimga kiradi (fixture'lar bundan keyin yaratiladi)."""
    with time_machine.travel(NOW, tick=False):
        yield


@pytest.fixture
def campaign(manager: APIClient, world: World) -> dict[str, Any]:
    """Faol e'lon: 6 ta tashkilot, J1 (hammasi) + J2 (viloyat AKMlari) — 8 ta hisobot; umumiy muddat hali tugamagan."""
    return create_published(manager, [world.j1, world.j2])


@pytest.fixture
def overdue(manager: APIClient, world: World) -> dict[str, Any]:
    """Faol e'lon, umumiy muddati 5 kun oldin tugagan."""
    return create_published(manager, [world.j1, world.j2], **PAST)


def extended_orgs(preview: dict[str, Any]) -> list[tuple[int, str, Any]]:
    return [(item["orgId"], item["shortName"], parse_time(item["deadline"])) for item in preview["extendedOrgs"]]


# ───────────── GET …/close-preview ─────────────


def test_xulosa_qamrov_va_hisobot_sonlarini_korsatadi(manager: APIClient, campaign: dict[str, Any]) -> None:
    r = manager.get(url_of(campaign["id"], "close-preview"))
    assert r.status_code == 200, r.content
    preview = r.json()
    assert set(preview) == CLOSE_PREVIEW_KEYS
    assert (preview["organizations"], preview["expectedReports"]) == (6, 8)
    assert preview["deadlinePending"] is True
    assert preview["extendedOrgs"] == []
    # yangi e'londa barcha hisobotlar `not_started` — yuborilmagan
    assert (preview["unsent"], preview["returned"], preview["awaitingReview"]) == (8, 0, 0)


def test_xulosa_sonlari_qamrovga_bogliq(manager: APIClient, world: World) -> None:
    namangan_only = create_published(
        manager, [world.j1, world.j2], audience={"levels": ["region", "district"], "regionIds": [world.tree.nm.pk]}
    )
    preview = close_preview(manager, namangan_only["id"])
    assert (preview["organizations"], preview["expectedReports"]) == (3, 4)

    archive_org(world.tree.chust)  # qamrov e'lon paytida qotgan — arxivlangan tashkilot hisobotlari bilan qoladi
    preview = close_preview(manager, namangan_only["id"])
    assert (preview["organizations"], preview["expectedReports"]) == (3, 4)


def test_umumiy_muddat_otgach_deadline_pending_false(manager: APIClient, overdue: dict[str, Any]) -> None:
    assert close_preview(manager, overdue["id"])["deadlinePending"] is False


def test_umumiy_muddat_aynan_hozir_bolsa_tugagan_hisoblanadi(manager: APIClient, world: World) -> None:
    """`deadlinePending` — `deadline > hozir`: teng bo'lsa muddat tugagan."""
    at_now = create_published(manager, [world.j1], opensAt=iso(NOW - 5 * DAY), deadline=iso(NOW))
    assert close_preview(manager, at_now["id"])["deadlinePending"] is False
    in_a_minute = create_published(manager, [world.j1], period="2026-Q2", opensAt=iso(NOW - 5 * DAY), deadline=iso(NOW + MINUTE))
    assert close_preview(manager, in_a_minute["id"])["deadlinePending"] is True


def test_umumiy_uzaytirish_muddatni_yana_ochadi(manager: APIClient, overdue: dict[str, Any]) -> None:
    assert close_preview(manager, overdue["id"])["deadlinePending"] is False
    extend(manager, overdue["id"], None, NOW + 2 * DAY)
    preview = close_preview(manager, overdue["id"])
    assert preview["deadlinePending"] is True
    assert preview["extendedOrgs"] == []  # umumiy uzaytirish — alohida emas


def test_alohida_uzaytirilgan_muddati_tugamagan_tashkilotlar_korsatiladi(
    manager: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    tree = world.tree
    extend(manager, campaign["id"], tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    preview = close_preview(manager, campaign["id"])
    (item,) = preview["extendedOrgs"]
    assert set(item) == {"orgId", "shortName", "deadline"}
    assert extended_orgs(preview) == [(tree.kosonsoy.pk, "Kosonsoy TAKM", DEADLINE + 3 * DAY)]
    assert (preview["organizations"], preview["expectedReports"]) == (6, 8)


def test_uzaytirilgan_tashkilotlar_qamrov_tartibida(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    """Tartib — qamrov tartibi (hudud, viloyat AKM, tumanlar nomi bo'yicha), uzaytirish berilgan tartib emas."""
    tree = world.tree
    for org, days in ((tree.olot, 2), (tree.kosonsoy, 5), (tree.buxoro, 1), (tree.chust, 3), (tree.namangan, 4)):
        extend(manager, campaign["id"], org.pk, DEADLINE + days * DAY)
    assert extended_orgs(close_preview(manager, campaign["id"])) == [
        (tree.namangan.pk, "Nodirabegim AKM", DEADLINE + 4 * DAY),
        (tree.chust.pk, "Chust TAKM", DEADLINE + 3 * DAY),
        (tree.kosonsoy.pk, "Kosonsoy TAKM", DEADLINE + 5 * DAY),
        (tree.buxoro.pk, "Buxoro AKM", DEADLINE + 1 * DAY),
        (tree.olot.pk, "Olot TAKM", DEADLINE + 2 * DAY),
    ]


def test_bir_necha_marta_uzaytirilgan_tashkilot_bir_marta_va_amaldagi_muddati_bilan(
    manager: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    org = world.tree.kosonsoy
    extend(manager, campaign["id"], org.pk, DEADLINE + 2 * DAY)
    extend(manager, campaign["id"], org.pk, DEADLINE + 6 * DAY)
    assert extended_orgs(close_preview(manager, campaign["id"])) == [(org.pk, "Kosonsoy TAKM", DEADLINE + 6 * DAY)]


def test_alohida_muddati_otgan_tashkilot_korsatilmaydi(manager: APIClient, world: World, overdue: dict[str, Any]) -> None:
    """Umumiy muddat 5 kun oldin tugagan; Kosonsoyga berilgan muddat kecha tugagan, Chustniki — ertaga."""
    tree = world.tree
    extend(manager, overdue["id"], tree.kosonsoy.pk, NOW - DAY)
    assert close_preview(manager, overdue["id"])["extendedOrgs"] == []

    extend(manager, overdue["id"], tree.chust.pk, NOW + DAY)
    preview = close_preview(manager, overdue["id"])
    assert extended_orgs(preview) == [(tree.chust.pk, "Chust TAKM", NOW + DAY)]
    assert preview["deadlinePending"] is False


def test_alohida_muddat_aynan_hozir_bolsa_tugagan_hisoblanadi(manager: APIClient, world: World, overdue: dict[str, Any]) -> None:
    extend(manager, overdue["id"], world.tree.kosonsoy.pk, NOW)
    assert close_preview(manager, overdue["id"])["extendedOrgs"] == []
    extend(manager, overdue["id"], world.tree.kosonsoy.pk, NOW + MINUTE)
    assert [item["orgId"] for item in close_preview(manager, overdue["id"])["extendedOrgs"]] == [world.tree.kosonsoy.pk]


def test_arxivlangan_tashkilot_qotgan_qamrovda_qoladi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    tree = world.tree
    extend(manager, campaign["id"], tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    extend(manager, campaign["id"], tree.chust.pk, DEADLINE + 3 * DAY)
    archive_org(tree.kosonsoy)
    preview = close_preview(manager, campaign["id"])
    assert [item["orgId"] for item in preview["extendedOrgs"]] == [tree.chust.pk, tree.kosonsoy.pk]
    assert (preview["organizations"], preview["expectedReports"]) == (6, 8)


def test_xulosa_qoralama_uchun_ham_ishlaydi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1, world.j2])
    preview = close_preview(manager, draft["id"])
    assert set(preview) == CLOSE_PREVIEW_KEYS
    assert (preview["organizations"], preview["expectedReports"], preview["extendedOrgs"]) == (6, 8, [])
    assert preview["deadlinePending"] is True
    assert (preview["unsent"], preview["returned"], preview["awaitingReview"]) == (None, None, None)


def test_xulosa_yopilgan_elon_uchun_ham_ishlaydi(manager: APIClient, campaign: dict[str, Any]) -> None:
    close(manager, campaign["id"])
    preview = close_preview(manager, campaign["id"])
    assert set(preview) == CLOSE_PREVIEW_KEYS
    assert (preview["organizations"], preview["expectedReports"]) == (6, 8)
    # yopilganda yuborilmaganlar `missed` bo'lgan — yuborilmagan / qaytarilgan / kutayotgan qolmagan
    assert (preview["unsent"], preview["returned"], preview["awaitingReview"]) == (0, 0, 0)


def test_xulosa_hech_narsani_ozgartirmaydi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    current = fetch(manager, campaign["id"])
    before = database_state()
    for _ in range(2):
        close_preview(manager, campaign["id"])
    assert fetch(manager, campaign["id"]) == current
    assert database_state() == before


def test_mavjud_bolmagan_elon_xulosasi_404(manager: APIClient, world: World) -> None:
    assert_error(manager.get(url_of(MISSING_ID, "close-preview")), 404, "not_found")


# ───────────── POST …/close ─────────────


def test_yopish_elonni_yakuniy_holatga_otkazadi(manager: APIClient, campaign: dict[str, Any]) -> None:
    r = manager.post(url_of(campaign["id"], "close"))
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == CAMPAIGN_KEYS
    assert (body["status"], body["version"]) == ("closed", campaign["version"] + 1)
    assert parse_time(body["closedAt"]) == NOW
    assert body["closedBy"] == person(MANAGER_LOGIN)
    for key in CAMPAIGN_KEYS - {"status", "version", "closedAt", "closedBy", "updatedAt"}:
        assert body[key] == campaign[key], key
    assert fetch(manager, campaign["id"]) == body
    assert row(campaign["id"])["status"] == "closed"


def test_umumiy_muddat_tugamagan_bolsa_ham_yopish_mumkin(manager: APIClient, campaign: dict[str, Any]) -> None:
    """Prototipdagi kabi: muddat tugamagani haqida faqat preview ogohlantiradi (`deadlinePending`)."""
    assert close_preview(manager, campaign["id"])["deadlinePending"] is True
    assert close(manager, campaign["id"])["status"] == "closed"


def test_muddati_otgan_elon_yopiladi(manager: APIClient, overdue: dict[str, Any]) -> None:
    closed = close(manager, overdue["id"])
    assert (closed["status"], parse_time(closed["deadline"])) == ("closed", PAST_DEADLINE)


@pytest.mark.parametrize("body", [{}, {"includeExtended": False}], ids=["tasdiqsiz", "include-extended-false"])
def test_uzaytirilgan_muddati_tugamagan_tashkilot_bolsa_tasdiq_soraladi(
    manager: APIClient, world: World, campaign: dict[str, Any], body: dict[str, Any]
) -> None:
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    extend(manager, campaign["id"], world.tree.chust.pk, DEADLINE + 4 * DAY)
    current = fetch(manager, campaign["id"])
    before = database_state()

    error = assert_error(post_close(manager, campaign["id"], body), 409, "confirmation_required")
    assert "2 ta tashkilotning uzaytirilgan muddati hali tugamagan" in error["detail"]
    assert "yopishni alohida tasdiqlang" in error["detail"]
    assert fetch(manager, campaign["id"]) == current  # e'lon faolligicha qoldi
    assert current["status"] == "published"
    assert database_state() == before
    assert "campaign.close" not in audit_actions()


def test_tasdiq_bilan_uzaytirilganlar_ham_yopiladi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    current = fetch(manager, campaign["id"])
    assert_error(post_close(manager, campaign["id"]), 409, "confirmation_required")

    closed = close(manager, campaign["id"], includeExtended=True)
    assert (closed["status"], closed["version"]) == ("closed", current["version"] + 1)
    assert closed["extensions"] == current["extensions"]  # uzaytirish yozuvlari joyida
    assert closed["deadline"] == current["deadline"]


def test_tasdiq_xabarida_tashkilotlar_soni(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    extend(manager, campaign["id"], world.tree.olot.pk, DEADLINE + DAY)
    error = assert_error(post_close(manager, campaign["id"]), 409, "confirmation_required")
    assert "1 ta tashkilotning uzaytirilgan muddati hali tugamagan" in error["detail"]


def test_alohida_muddatlari_otgan_bolsa_tasdiq_soralmaydi(manager: APIClient, world: World, overdue: dict[str, Any]) -> None:
    extend(manager, overdue["id"], world.tree.kosonsoy.pk, NOW - DAY)
    assert close_preview(manager, overdue["id"])["extendedOrgs"] == []
    assert close(manager, overdue["id"])["status"] == "closed"


def test_umumiy_uzaytirish_tasdiq_talab_qilmaydi(manager: APIClient, campaign: dict[str, Any]) -> None:
    extend(manager, campaign["id"], None, DEADLINE + 10 * DAY)
    assert close(manager, campaign["id"])["status"] == "closed"


def test_uzaytirilganlar_bolmasa_ham_include_extended_yuborish_mumkin(manager: APIClient, campaign: dict[str, Any]) -> None:
    assert close(manager, campaign["id"], includeExtended=True)["status"] == "closed"


def test_joriy_version_bilan_yopiladi(manager: APIClient, campaign: dict[str, Any]) -> None:
    closed = close(manager, campaign["id"], version=campaign["version"])
    assert (closed["status"], closed["version"]) == ("closed", campaign["version"] + 1)


def test_eskirgan_version_bilan_yopilmaydi(manager: APIClient, campaign: dict[str, Any]) -> None:
    current = extend(manager, campaign["id"], None, DEADLINE + DAY)  # boshqa oynada uzaytirilgan — version oshdi
    before = database_state()
    assert_error(post_close(manager, campaign["id"], {"version": campaign["version"]}), 409, "conflict")
    assert fetch(manager, campaign["id"]) == current
    assert database_state() == before


@pytest.mark.parametrize(
    "body",
    [{"nomalum": 1}, {"includeExtended": True, "nomalum": 1}, {"orgIds": [1]}, {"reason": "Yopamiz"}, {"force": True}],
    ids=["nomalum", "tasdiq+nomalum", "boshqa-amal-kaliti", "sabab", "force"],
)
def test_yopishda_nomalum_kalit_rad_etiladi(manager: APIClient, campaign: dict[str, Any], body: dict[str, Any]) -> None:
    before = database_state()
    assert_error(post_close(manager, campaign["id"], body), 400, "validation_error")
    assert fetch(manager, campaign["id"]) == campaign
    assert database_state() == before


def test_qoralama_yopilmaydi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    before = database_state()
    error = assert_error(post_close(manager, draft["id"]), 409, "invalid_state")
    assert ONLY_ACTIVE in error["detail"]
    assert fetch(manager, draft["id"]) == draft
    assert database_state() == before


def test_yopilgan_elon_ikkinchi_marta_yopilmaydi(manager: APIClient, campaign: dict[str, Any]) -> None:
    closed = close(manager, campaign["id"])
    before = database_state()
    for body in ({}, {"includeExtended": True}):
        error = assert_error(post_close(manager, campaign["id"], body), 409, "invalid_state")
        assert ONLY_ACTIVE in error["detail"]
    assert fetch(manager, campaign["id"]) == closed
    assert database_state() == before
    assert audit_actions(campaign["id"]).count("campaign.close") == 1


def test_mavjud_bolmagan_elonni_yopish_404(manager: APIClient, world: World) -> None:
    assert_error(post_close(manager, MISSING_ID), 404, "not_found")
    assert_error(post_close(manager, MISSING_ID, {"includeExtended": True}), 404, "not_found")


# tekshiruvlar tartibi: holat → version → tasdiq


@pytest.mark.parametrize("status", ["draft", "closed"])
def test_tartib_holat_versiondan_oldin(manager: APIClient, world: World, status: str) -> None:
    campaign = create_draft(manager, [world.j1]) if status == "draft" else close(manager, create_published(manager, [world.j1])["id"])
    error = assert_error(post_close(manager, campaign["id"], {"version": campaign["version"] + 5}), 409, "invalid_state")
    assert ONLY_ACTIVE in error["detail"]


def test_tartib_version_tasdiqdan_oldin(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    current = extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    assert_error(post_close(manager, campaign["id"], {"version": campaign["version"]}), 409, "conflict")
    assert_error(post_close(manager, campaign["id"], {"version": campaign["version"], "includeExtended": True}), 409, "conflict")
    # to'g'ri version bilan — endi tasdiq so'raladi
    assert_error(post_close(manager, campaign["id"], {"version": current["version"]}), 409, "confirmation_required")
    assert close(manager, campaign["id"], version=current["version"], includeExtended=True)["status"] == "closed"


# ───────────── yopilgan e'lon — yakuniy holat ─────────────


def test_yopilgan_elon_ustida_hech_qanday_amal_bajarilmaydi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    """Tahrirlash, o'chirish, e'lon qilish, uzaytirish, yopish, eslatma — hammasi `409 invalid_state` (5.8)."""
    closed = close(manager, campaign["id"])
    pk = closed["id"]
    before = database_state()

    attempts = {
        "tahrirlash": patch(manager, pk, {"version": closed["version"], "title": "Yashirin tahrir"}),
        "o'chirish": manager.delete(url_of(pk)),
        "e'lon qilish": manager.post(url_of(pk, "publish")),
        "umumiy uzaytirish": post_extend(manager, pk, None, DEADLINE + 30 * DAY),
        "alohida uzaytirish": post_extend(manager, pk, world.tree.kosonsoy.pk, DEADLINE + 30 * DAY),
        "yopish": post_close(manager, pk, {"includeExtended": True}),
        "eslatma": post_remind(manager, pk, [world.tree.kosonsoy.pk]),
    }
    for name, response in attempts.items():
        assert response.status_code == 409, (name, response.content)
        assert response.json()["code"] == "invalid_state", name
    assert fetch(manager, pk) == closed
    assert database_state() == before


def test_yopilgan_elon_oqish_uchun_ochiq_qoladi(
    manager: APIClient, leader: APIClient, district_akm: APIClient, campaign: dict[str, Any]
) -> None:
    closed = close(manager, campaign["id"])
    for client in (manager, leader, district_akm):
        assert fetch(client, closed["id"])["status"] == "closed"
        assert monitoring(client, closed["id"])["status"] == "closed"
