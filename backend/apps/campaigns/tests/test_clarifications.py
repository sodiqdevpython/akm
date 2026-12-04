"""Aniqlashtirishlar: spetsifikatsiyaning 10-bo'limidagi qarorlar (testlar yozilayotganda topilgan noaniq joylar).

Spetsifikatsiya: docs/campaigns-spec.md 10-bo'lim — har bir xatboshi alohida qaror; bu fayldagi bo'limlar shu tartibda:
tekshiruv tartibi, `PATCH`, yopish-preview, sanalar, davr, yaratish va tahrirlash, yopish, monitoring, ilgaklar, model
himoyasi, OpenAPI; shuningdek 3-bo'limdagi `effective_deadline` jumlasi (uzaytirish olgan, keyin arxivlangan tashkilot).
Boshqa fayllarda allaqachon tekshirilgan qarorlar (qamrov = `plan.org_ids`, `extend`/`remind` da `version` yo'q, `reason`
kesilishi, arxivlash cheklovi …) bu yerda takrorlanmaydi. Ball sozlamalari — `apps/templates/tests/test_scoring_clarifications.py`.

Soat `NOW` (2026-10-10 12:00, Toshkent) da to'xtatilgan: standart e'lonning umumiy muddati (2026-10-18) hali tugamagan.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
import time_machine
from django.db import transaction
from rest_framework.test import APIClient

from apps.campaigns import coverage, hooks
from apps.campaigns.models import Campaign, PublishedCampaignImmutable
from apps.core.tests.utils import create_user
from apps.organizations.models import Region

from .utils import (
    DAY,
    DEADLINE,
    MISSING_ID,
    NOW,
    OPENS_AT,
    URL,
    World,
    archive_org,
    assert_error,
    audit_actions,
    campaign_body,
    campaign_obj,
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
    post_close,
    post_remind,
    publish,
    row,
    save,
    text_of,
    url_of,
    written_by,
)

pytestmark = pytest.mark.django_db

PERIOD_TAKEN = "allaqachon mavjud"


@pytest.fixture(autouse=True)
def frozen_now() -> Iterator[None]:
    """Soat `NOW` da to'xtatilgan; mijozlar ham shu vaqtda tizimga kiradi (fixture'lar bundan keyin yaratiladi)."""
    with time_machine.travel(NOW, tick=False):
        yield


def campaign_in(status: str, manager: APIClient, world: World, **over: Any) -> dict[str, Any]:
    campaign = create_draft(manager, [world.j1, world.j2], **over)
    if status != "draft":
        campaign = publish(manager, campaign["id"])
    if status == "closed":
        campaign = close(manager, campaign["id"])
    return campaign


def send(client: APIClient, action: str, pk: int, body: dict[str, Any]) -> Any:
    if action == "patch":
        return client.patch(url_of(pk), body, format="json")
    return client.post(url_of(pk, action), body, format="json")


# ───────────── tekshiruv tartibi: mavjudlik → holat → tana → version → amalning o'z qoidalari ─────────────

#: amal → tuzilmasi noto'g'ri tanalar
BAD_BODIES: dict[str, list[dict[str, Any]]] = {
    "patch": [{}, {"title": "Yangi nom"}, {"version": 1, "nomalum": 1}, {"version": 1, "title": ""}],
    "publish": [{"nomalum": 1}, {"version": "bir"}, {"version": 1, "title": "Yangi nom"}],
    "extend": [{}, {"nomalum": 1}, {"orgId": None, "deadline": "ertaga", "reason": ""}],
    "close": [{"nomalum": 1}, {"includeExtended": "balki"}, {"version": "bir"}],
    "remind": [{}, {"orgIds": []}, {"orgIds": "hammasi"}, {"orgIds": [1], "nomalum": 1}],
}
#: amal → shu amalni rad etadigan holatlar
WRONG_STATES = [
    ("patch", "published"),
    ("patch", "closed"),
    ("publish", "published"),
    ("publish", "closed"),
    ("extend", "draft"),
    ("extend", "closed"),
    ("close", "draft"),
    ("close", "closed"),
    ("remind", "draft"),
    ("remind", "closed"),
]


@pytest.mark.parametrize(("action", "status"), WRONG_STATES)
def test_tartib_holat_tana_tuzilmasidan_oldin(manager: APIClient, world: World, action: str, status: str) -> None:
    """Amal holatga to'g'ri kelmasa, noto'g'ri tana ham `409 invalid_state` oladi (`400` emas)."""
    campaign = campaign_in(status, manager, world)
    before = database_state()
    for body in BAD_BODIES[action]:
        assert_error(send(manager, action, campaign["id"], body), 409, "invalid_state")
    assert fetch(manager, campaign["id"]) == campaign
    assert database_state() == before


@pytest.mark.parametrize("action", list(BAD_BODIES))
def test_tartib_mavjudlik_tana_tuzilmasidan_oldin(manager: APIClient, world: World, action: str) -> None:
    """Mavjud bo'lmagan e'lon + noto'g'ri tana → `404` (`400` emas)."""
    for body in BAD_BODIES[action]:
        assert_error(send(manager, action, MISSING_ID, body), 404, "not_found")


def test_tartib_publish_tana_versiondan_oldin(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    stale = draft["version"] + 5
    before = database_state()
    assert_error(send(manager, "publish", draft["id"], {"version": stale, "nomalum": 1}), 400, "validation_error")
    assert_error(send(manager, "publish", draft["id"], {"version": stale}), 409, "conflict")
    assert fetch(manager, draft["id"]) == draft
    assert database_state() == before


def test_tartib_publish_tana_amalning_oz_qoidalaridan_oldin(manager: APIClient, world: World) -> None:
    """Davr band yoki qamrov bo'sh (o'z qoidalari, `409`) bo'lsa ham, noto'g'ri tana avval ushlanadi (`400`)."""
    taken = create_draft(manager, [world.j1], period="2026-Q3")
    create_published(manager, [world.j1], period="2026-Q3")
    empty = create_draft(manager, [world.j2], period="2026-Q4", audience={"levels": ["district"]})
    for draft in (taken, empty):
        assert_error(send(manager, "publish", draft["id"], {"nomalum": 1}), 400, "validation_error")
        assert_error(send(manager, "publish", draft["id"], {}), 409, "invalid_state")
        assert fetch(manager, draft["id"]) == draft


def test_tartib_close_tana_versiondan_va_tasdiqdan_oldin(manager: APIClient, world: World) -> None:
    """`close`: holat → tana → `version` → `confirmation_required`."""
    campaign = create_published(manager, [world.j1])
    current = extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + 3 * DAY)  # tasdiq talab qiladigan holat
    stale = campaign["version"]
    before = database_state()

    assert_error(post_close(manager, campaign["id"], {"version": stale, "nomalum": 1}), 400, "validation_error")
    assert_error(post_close(manager, campaign["id"], {"nomalum": 1}), 400, "validation_error")
    assert_error(post_close(manager, campaign["id"], {"includeExtended": True, "nomalum": 1}), 400, "validation_error")
    assert_error(post_close(manager, campaign["id"], {"version": stale}), 409, "conflict")
    assert_error(post_close(manager, campaign["id"], {"version": current["version"]}), 409, "confirmation_required")
    assert fetch(manager, campaign["id"]) == current
    assert database_state() == before


def test_tartib_remind_tana_nishonlarni_hisoblashdan_oldin(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1])
    before = database_state()
    for body in BAD_BODIES["remind"]:
        assert_error(send(manager, "remind", campaign["id"], body), 400, "validation_error")
    assert database_state() == before


# ───────────── PATCH: natijaviy holat tekshiruvlari `version` dan keyin ─────────────


@pytest.fixture
def stuck(manager: APIClient, world: World) -> dict[str, Any]:
    """Band davrda qolib ketgan qoralama: shu davr uchun boshqa e'lon e'lon qilingan."""
    draft = create_draft(manager, [world.j1], title="Ortib qolgan qoralama")
    create_published(manager, [world.j1], title="Davr egasi")
    return draft


def test_patch_eskirgan_version_va_band_davr_conflict(manager: APIClient, stuck: dict[str, Any]) -> None:
    """Avval `version`: eskirgan nusxa bilan kelgan so'rov davr bandligi haqida emas, to'qnashuv haqida xabar oladi."""
    before = database_state()
    stale = stuck["version"] + 5
    for fields in ({"title": "Yangi nom"}, {}, {"period": stuck["period"]}, {"period": "2026-Q4"}):
        assert_error(patch(manager, stuck["id"], {"version": stale, **fields}), 409, "conflict")
    assert fetch(manager, stuck["id"]) == stuck
    assert database_state() == before

    # joriy version bilan — endi davr bandligi ko'rinadi
    error = assert_error(patch(manager, stuck["id"], {"version": stuck["version"], "title": "Yangi nom"}), 400, "validation_error")
    assert PERIOD_TAKEN in text_of(error["errors"]["period"])


def test_patch_ozgarishsiz_tana_va_band_davr_400(manager: APIClient, stuck: dict[str, Any]) -> None:
    """Davr bandligi o'zgarishni aniqlashdan oldin tekshiriladi: «hech narsa o'zgarmagan → 200» band davrga tegishli emas."""
    before = database_state()
    same = {"title": stuck["title"], "period": stuck["period"], "reminders": stuck["reminders"]}
    for fields in ({}, {"title": stuck["title"]}, same):
        error = assert_error(patch(manager, stuck["id"], {"version": stuck["version"], **fields}), 400, "validation_error")
        assert PERIOD_TAKEN in text_of(error["errors"]["period"])
    assert fetch(manager, stuck["id"]) == stuck
    assert database_state() == before

    # davri bo'shatilgach, o'sha o'zgarishsiz tana — 200
    moved = save(manager, stuck, period="2026-Q4")
    r = patch(manager, stuck["id"], {"version": moved["version"], "title": moved["title"]})
    assert r.status_code == 200 and r.json() == moved


def test_patch_bitta_sana_bilan_natijaviy_muddat_tekshiruvi_versiondan_keyin(manager: APIClient, world: World) -> None:
    """Faqat bitta sana yuborilsa, solishtiruv bazadagi ikkinchi sanaga tayanadi — shuning uchun avval `version`."""
    draft = create_draft(manager, [world.j1])
    stale = draft["version"] + 5
    for fields in ({"deadline": iso(OPENS_AT - DAY)}, {"opensAt": iso(DEADLINE + DAY)}):
        assert_error(patch(manager, draft["id"], {"version": stale, **fields}), 409, "conflict")
        error = assert_error(patch(manager, draft["id"], {"version": draft["version"], **fields}), 400, "validation_error")
        assert "deadline" in error["errors"], error
    assert fetch(manager, draft["id"]) == draft


def test_patch_tanadagi_ikkala_sana_tartibi_versiondan_oldin(manager: APIClient, world: World) -> None:
    """Tanada `opensAt` va `deadline` ikkalasi bo'lsa, ularning o'zaro tartibi tana tekshiruvida ushlanadi (`400`)."""
    draft = create_draft(manager, [world.j1])
    stale = draft["version"] + 5
    for opens_at, deadline in ((DEADLINE, OPENS_AT), (DEADLINE, DEADLINE)):
        body = {"version": stale, "opensAt": iso(opens_at), "deadline": iso(deadline)}
        error = assert_error(patch(manager, draft["id"], body), 400, "validation_error")
        assert "deadline" in error["errors"], error
    assert fetch(manager, draft["id"]) == draft


# ───────────── yopish-preview: ortda qolgan, lekin hali tugamagan alohida uzaytirish ─────────────


def test_umumiy_muddatdan_ortda_qolgan_alohida_uzaytirish_tugamagan_bolsa_extended_orgs_da(manager: APIClient, world: World) -> None:
    """Alohida muddat `> hozir` — umumiy muddat undan kech bo'lsa ham; ko'rsatiladigan `deadline` — amaldagi (kechkisi)."""
    tree = world.tree
    campaign = create_published(manager, [world.j1, world.j2])
    extend(manager, campaign["id"], tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    extend(manager, campaign["id"], tree.chust.pk, DEADLINE + 9 * DAY)
    extend(manager, campaign["id"], None, DEADLINE + 5 * DAY)  # Kosonsoyning alohida muddati endi ortda

    preview = close_preview(manager, campaign["id"])
    assert [(item["orgId"], item["shortName"], parse_time(item["deadline"])) for item in preview["extendedOrgs"]] == [
        (tree.chust.pk, "Chust TAKM", DEADLINE + 9 * DAY),
        (tree.kosonsoy.pk, "Kosonsoy TAKM", DEADLINE + 5 * DAY),  # amaldagi muddat — umumiy
    ]
    assert preview["deadlinePending"] is True

    # monitoringda esa Kosonsoy «alohida uzaytirilgan» emas
    by_id = {org["orgId"]: org for org in monitoring(manager, campaign["id"])["organizations"]}
    assert (parse_time(by_id[tree.kosonsoy.pk]["deadline"]), by_id[tree.kosonsoy.pk]["extended"]) == (DEADLINE + 5 * DAY, False)
    assert (parse_time(by_id[tree.chust.pk]["deadline"]), by_id[tree.chust.pk]["extended"]) == (DEADLINE + 9 * DAY, True)


def test_ortda_qolgan_alohida_uzaytirish_ham_yopishda_tasdiq_talab_qiladi(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1])
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    current = extend(manager, campaign["id"], None, DEADLINE + 5 * DAY)
    before = database_state()

    error = assert_error(post_close(manager, campaign["id"]), 409, "confirmation_required")
    assert "1 ta tashkilotning uzaytirilgan muddati hali tugamagan" in error["detail"]
    assert fetch(manager, campaign["id"]) == current
    assert database_state() == before

    assert close(manager, campaign["id"], includeExtended=True)["status"] == "closed"


def test_ortda_qolgan_alohida_uzaytirish_muddati_otgan_bolsa_korsatilmaydi(manager: APIClient, world: World) -> None:
    """Alohida muddat kecha tugagan, umumiy muddat esa ertadan keyin: tashkilot `extendedOrgs` da yo'q, tasdiq so'ralmaydi."""
    campaign = create_published(manager, [world.j1], opensAt=iso(NOW - 20 * DAY), deadline=iso(NOW - 5 * DAY))
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, NOW - DAY)
    extend(manager, campaign["id"], None, NOW + 2 * DAY)

    preview = close_preview(manager, campaign["id"])
    assert (preview["extendedOrgs"], preview["deadlinePending"]) == ([], True)
    assert close(manager, campaign["id"])["status"] == "closed"


# ───────────── effective_deadline: uzaytirish olgan, keyin arxivlangan tashkilot (3-bo'lim) ─────────────


def test_arxivlangan_tashkilotning_uzaytirish_yozuvi_amaldagi_muddatda_hisobga_olinadi(manager: APIClient, world: World) -> None:
    """Funksiya faqat uzaytirish yozuvlariga qaraydi; tashkilot joriy rejadan (`plan`) chiqadi, lekin qotgan qamrovda qoladi."""
    tree = world.tree
    campaign = create_published(manager, [world.j1, world.j2])
    extend(manager, campaign["id"], tree.kosonsoy.pk, DEADLINE + 3 * DAY)
    extend(manager, campaign["id"], tree.chust.pk, DEADLINE + 4 * DAY)
    archive_org(tree.kosonsoy)

    obj = campaign_obj(campaign["id"])
    assert coverage.effective_deadline(obj, tree.kosonsoy.pk) == DEADLINE + 3 * DAY
    assert coverage.effective_deadline(obj, tree.chust.pk) == DEADLINE + 4 * DAY
    assert coverage.effective_deadline(obj, tree.olot.pk) == DEADLINE
    assert tree.kosonsoy.pk not in coverage.plan(obj).org_ids

    preview = close_preview(manager, campaign["id"])
    assert [item["orgId"] for item in preview["extendedOrgs"]] == [tree.chust.pk, tree.kosonsoy.pk]
    assert (preview["organizations"], preview["expectedReports"]) == (6, 8)
    assert tree.kosonsoy.pk in {org["orgId"] for org in monitoring(manager, campaign["id"])["organizations"]}
    # uzaytirish yozuvi e'londa joyida
    assert [e["orgId"] for e in fetch(manager, campaign["id"])["extensions"]] == [tree.kosonsoy.pk, tree.chust.pk]


def test_uzaytirishi_yoq_tashkilot_qamrovda_bolmasa_ham_umumiy_muddat(manager: APIClient, world: World) -> None:
    tree = world.tree
    campaign = create_published(manager, [world.j1])
    archive_org(tree.olot)
    obj = campaign_obj(campaign["id"])
    for org_id in (tree.olot.pk, tree.national.pk, MISSING_ID):
        assert coverage.effective_deadline(obj, org_id) == DEADLINE


# ───────────── sanalar va davr (5.2, 1) ─────────────


@pytest.mark.parametrize(
    ("opens_at", "deadline"),
    [(OPENS_AT, OPENS_AT), (DEADLINE, OPENS_AT), (DEADLINE + DAY, DEADLINE)],
    ids=["teng", "almashgan", "ochilish-muddatdan-keyin"],
)
def test_post_muddat_ochilishdan_keyin_bolmasa_errors_deadline(manager: APIClient, world: World, opens_at: Any, deadline: Any) -> None:
    before = database_state()
    body = campaign_body([world.j1], opensAt=iso(opens_at), deadline=iso(deadline))
    error = assert_error(manager.post(URL, body, format="json"), 400, "validation_error")
    assert "deadline" in error["errors"], error
    assert database_state() == before


def test_otmishdagi_sanalar_bilan_yaratish_elon_qilish_va_uzaytirish_mumkin(manager: APIClient, world: World) -> None:
    """Faqat nisbiy qoidalar tekshiriladi: `deadline > opensAt`; yangi muddat amaldagidan keyin."""
    long_ago = NOW - 400 * DAY
    campaign = create_published(manager, [world.j1], period="2025-Q2", opensAt=iso(long_ago), deadline=iso(long_ago + 10 * DAY))
    assert campaign["status"] == "published"
    extended = extend(manager, campaign["id"], None, long_ago + 20 * DAY)  # yangi muddat ham o'tmishda
    assert parse_time(extended["deadline"]) == long_ago + 20 * DAY
    for key in ("opensAt", "deadline", "publishedAt", "createdAt", "updatedAt"):
        assert extended[key].endswith("+05:00"), key
    assert close_preview(manager, campaign["id"])["deadlinePending"] is False


@pytest.mark.parametrize("period", ["2026-Q5", "2026-H3", "2026-Q", "2026-M9", "26-Q1"])
def test_yaroqsiz_davr_kalitlari(manager: APIClient, world: World, period: str) -> None:
    """Yaratishda ham, tahrirlashda ham, ro'yxat filtrida ham — `400`."""
    draft = create_draft(manager, [world.j1])
    before = database_state()
    assert_error(manager.post(URL, campaign_body([world.j1], period=period), format="json"), 400, "validation_error")
    assert_error(patch(manager, draft["id"], {"version": draft["version"], "period": period}), 400, "validation_error")
    assert_error(manager.get(f"{URL}?period={period}"), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft
    assert database_state() == before


# ───────────── yaratish va tahrirlash: `reminders`, `latePolicy` (5.2, 5.3) ─────────────

ELEVEN_WITH_DUPLICATES = [3, 3, 3, 3, 3, 3, 1, 1, 1, 1, 1]  # takrorsiz — atigi ikkita qiymat
TEN_WITH_DUPLICATES = [3, 3, 3, 3, 3, 1, 1, 1, 1, 7]


def test_reminders_chegarasi_takrorlar_olib_tashlanishidan_oldin(manager: APIClient, world: World) -> None:
    """«≤ 10 ta» — yuborilgan ro'yxat uzunligi bo'yicha: 11 ta element (takrorlar bilan) → `400`."""
    assert len(ELEVEN_WITH_DUPLICATES) == 11 and len(TEN_WITH_DUPLICATES) == 10
    draft = create_draft(manager, [world.j1])
    before = database_state()

    assert_error(manager.post(URL, campaign_body([world.j1], reminders=ELEVEN_WITH_DUPLICATES), format="json"), 400, "validation_error")
    assert_error(patch(manager, draft["id"], {"version": draft["version"], "reminders": ELEVEN_WITH_DUPLICATES}), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft
    assert database_state() == before

    # 10 ta element — qabul qilinadi va takrorlar olib tashlanadi
    assert create_draft(manager, [world.j1], reminders=TEN_WITH_DUPLICATES)["reminders"] == [7, 3, 1]
    assert save(manager, draft, reminders=TEN_WITH_DUPLICATES)["reminders"] == [7, 3, 1]


def test_late_policy_null_rad_etiladi(manager: APIClient, world: World) -> None:
    """Kalit yuborilmasa — standart qiymat; `null` yuborilsa — `400`."""
    draft = create_draft(manager, [world.j1])
    assert draft["latePolicy"] is not None
    before = database_state()

    assert_error(manager.post(URL, campaign_body([world.j1], latePolicy=None), format="json"), 400, "validation_error")
    assert_error(patch(manager, draft["id"], {"version": draft["version"], "latePolicy": None}), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft
    assert database_state() == before


def test_late_policy_ichida_nomalum_kalit_tahrirlashda_ham_rad_etiladi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    policy = {"perDay": 1, "cap": 5, "graceDays": 0, "nomalum": 1}
    assert_error(patch(manager, draft["id"], {"version": draft["version"], "latePolicy": policy}), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft


# ───────────── yopish: audit (5.8) ─────────────


def test_include_extended_yuborilmasa_auditda_false(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1])
    _, entries = written_by(lambda: close(manager, campaign["id"]))
    (entry,) = entries
    assert entry.action == "campaign.close"
    assert entry.after["includeExtended"] is False
    assert entry.after["extendedOrgIds"] == []


# ───────────── monitoring: `regions` tartibi (5.10) ─────────────


def test_monitoring_hududlari_qamrov_tartibida(manager: APIClient, leader: APIClient, world: World) -> None:
    """`regions` — tashkilotlar tartibidagi birinchi uchrashi bo'yicha, ya'ni hudud tartibida (`Region.position`, `id`)."""
    tree = world.tree
    campaign = create_published(manager, [world.j1, world.j2])

    data = monitoring(manager, campaign["id"])
    assert [item["regionId"] for item in data["regions"]] == [tree.nm.pk, tree.bu.pk]
    assert [org["regionId"] for org in data["organizations"]] == [tree.nm.pk] * 3 + [tree.bu.pk] * 3

    Region.objects.filter(pk=tree.bu.pk).update(position=1)
    Region.objects.filter(pk=tree.nm.pk).update(position=2)
    for client in (manager, leader):
        data = monitoring(client, campaign["id"])
        assert [item["regionId"] for item in data["regions"]] == [tree.bu.pk, tree.nm.pk]
        assert [org["orgId"] for org in data["organizations"]][:1] == [tree.buxoro.pk]


def test_monitoring_hududlari_tartibi_akm_uchun_ham(region_akm: APIClient, manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1])
    assert [item["regionId"] for item in monitoring(region_akm, campaign["id"])["regions"]] == [world.tree.nm.pk]


# ───────────── ilgaklar: har qanday ilgak xato bersa amal to'liq bekor bo'ladi (7) ─────────────


class HookFailed(Exception):
    """8-bosqich kodi (bildirishnomalar) xato berganini taqlid qiladi."""


def test_on_reminded_xato_bersa_audit_yozilmaydi(manager: APIClient, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    campaign = create_published(manager, [world.j1])
    before = database_state()
    seen: list[list[int]] = []

    def failing(campaign: Any, org_ids: Any) -> bool:
        seen.append(sorted(org_ids))
        raise HookFailed("bildirishnomalarni yozib bo'lmadi")

    monkeypatch.setattr(hooks, "on_reminded", failing)
    manager.raise_request_exception = False  # kutilmagan xato — 500 javob sifatida
    r = post_remind(manager, campaign["id"], [world.tree.kosonsoy.pk])
    assert r.status_code >= 400, r.content
    assert seen == [[world.tree.kosonsoy.pk]]

    assert database_state() == before
    assert "campaign.remind" not in audit_actions()
    assert fetch(manager, campaign["id"]) == campaign

    # ilgak tuzalgach — eslatma yuboriladi va auditga yoziladi
    monkeypatch.setattr(hooks, "on_reminded", lambda campaign, org_ids: False)
    assert post_remind(manager, campaign["id"], [world.tree.kosonsoy.pk]).status_code == 200
    assert audit_actions(campaign["id"]).count("campaign.remind") == 1


# ───────────── model himoyasi: ustun nomi bilan (2.5) ─────────────


@pytest.mark.parametrize("status", ["published", "closed"])
@pytest.mark.parametrize("column", ["published_by_id", "created_by_id"])
def test_qotgan_maydon_ustun_nomi_bilan_berilsa_ham_ushlanadi(manager: APIClient, world: World, status: str, column: str) -> None:
    """`update(published_by_id=…)` — `published_by` bilan bir xil himoyalangan."""
    pk = campaign_in(status, manager, world)["id"]
    other = create_user("begona", ["manager"])
    before = row(pk)
    assert before[column] != other.pk

    for value in (other.pk, None):
        with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
            Campaign.objects.filter(pk=pk).update(**{column: value})
        stored = Campaign.objects.get(pk=pk)
        setattr(stored, column, value)
        with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
            stored.save()
    assert row(pk) == before


def test_yopilgan_elonda_closed_by_ustun_nomi_bilan_ham_ozgarmaydi(manager: APIClient, world: World) -> None:
    pk = campaign_in("closed", manager, world)["id"]
    other = create_user("begona", ["manager"])
    before = row(pk)
    for value in (other.pk, None):
        with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
            Campaign.objects.filter(pk=pk).update(closed_by_id=value)
    assert row(pk) == before


def test_qoralamada_ustun_nomi_bilan_ozgartirish_mumkin(manager: APIClient, world: World) -> None:
    pk = campaign_in("draft", manager, world)["id"]
    other = create_user("begona", ["manager"])
    assert Campaign.objects.filter(pk=pk).update(created_by_id=other.pk) == 1
    assert row(pk)["created_by_id"] == other.pk


# ───────────── OpenAPI ─────────────


def test_openapi_holat_enumi_nomi_va_qiymatlari() -> None:
    r = APIClient().get("/api/schema", HTTP_ACCEPT="application/json")
    assert r.status_code == 200
    components = r.json()["components"]["schemas"]
    assert set(components["CampaignStatusEnum"]["enum"]) == {"draft", "published", "closed"}
