"""Qoralamani tahrirlash va o'chirish: `PATCH /api/campaigns/<id>`, `DELETE /api/campaigns/<id>`.

Spetsifikatsiya: docs/campaigns-spec.md — 5.3 (tana: `version` + 5.2 dagi kalitlarning istalgan qismi; `templateIds` va
`audience` to'liq almashtiriladi; tekshiruv tartibi: ruxsat → mavjudlik → holat → tana → `version`; natijaviy holat
tekshiruvi; o'zgarishsiz saqlash), 5.4 (o'chirish), 6 (17-invariant).
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.campaigns.models import Campaign, CampaignAudience, CampaignTemplate
from apps.templates.models import Template
from apps.templates.tests.utils import make_template

from .utils import (
    CAMPAIGN_KEYS,
    DAY,
    DEADLINE,
    MISSING_ID,
    OPENS_AT,
    World,
    archive_org,
    assert_error,
    audit_actions,
    close,
    create_draft,
    create_published,
    database_state,
    fetch,
    iso,
    listing,
    parse_time,
    patch,
    published_template,
    refs,
    save,
    text_of,
    url_of,
)

pytestmark = pytest.mark.django_db

ONLY_DRAFT_EDIT = "Faqat qoralama e'lonni tahrirlash mumkin"
ONLY_DRAFT_DELETE = "Faqat qoralama e'lonni o'chirish mumkin"


@pytest.fixture
def draft(manager: APIClient, world: World) -> dict[str, Any]:
    return create_draft(manager, [world.j1, world.j2])


def refused(client: APIClient, campaign: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """`PATCH` → `400 validation_error`; e'lon o'zgarmagan va audit yozilmagan."""
    before = database_state()
    error = assert_error(patch(client, campaign["id"], body), 400, "validation_error")
    assert fetch(client, campaign["id"]) == campaign
    assert database_state() == before
    return error


# ───────────── PATCH: muvaffaqiyat ─────────────


def test_faqat_yuborilgan_maydonlar_ozgaradi(manager: APIClient, draft: dict[str, Any]) -> None:
    r = patch(manager, draft["id"], {"version": draft["version"], "title": "Yangi nom"})
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == CAMPAIGN_KEYS
    assert (body["title"], body["version"], body["status"]) == ("Yangi nom", draft["version"] + 1, "draft")
    for key in CAMPAIGN_KEYS - {"title", "version", "updatedAt"}:
        assert body[key] == draft[key], key
    assert fetch(manager, draft["id"]) == body


def test_barcha_maydonlarni_birga_ozgartirish(manager: APIClient, world: World, draft: dict[str, Any]) -> None:
    tree = world.tree
    j3 = published_template("J3")
    policy = {"perDay": 1, "cap": 5, "graceDays": 2}
    body = save(
        manager,
        draft,
        title="  Yarim yillik hisobot  ",
        period="2026-H1",
        templateIds=refs([j3, world.j1]),
        audience={"levels": ["district"], "regionIds": [tree.bu.pk]},
        opensAt=iso(OPENS_AT + DAY),
        deadline=iso(DEADLINE + DAY),
        reminders=[1, 5, 5],
        latePolicy=policy,
    )
    assert (body["title"], body["period"], body["version"]) == ("Yarim yillik hisobot", "2026-H1", draft["version"] + 1)
    assert [ref["templateId"] for ref in body["templateIds"]] == [world.j1.pk, j3.pk]
    assert body["audience"] == {"levels": ["district"], "regionIds": [tree.bu.pk], "orgIds": []}
    assert (parse_time(body["opensAt"]), parse_time(body["deadline"])) == (OPENS_AT + DAY, DEADLINE + DAY)
    assert (body["reminders"], body["latePolicy"]) == ([5, 1], policy)
    assert (body["status"], body["scoringSnapshot"], body["createdBy"], body["createdAt"]) == (
        "draft",
        None,
        draft["createdBy"],
        draft["createdAt"],
    )
    assert fetch(manager, draft["id"]) == body


def test_version_har_saqlashda_aynan_bittaga_oshadi(manager: APIClient, world: World, draft: dict[str, Any]) -> None:
    """Faqat shakllar yoki faqat qamrov o'zgarganda ham +1 (e'lonning o'zi o'zgarmagan bo'lsa ham)."""
    only_templates = save(manager, draft, templateIds=refs([world.j1]))
    assert only_templates["version"] == draft["version"] + 1
    only_audience = save(manager, only_templates, audience={"levels": ["region"]})
    assert only_audience["version"] == draft["version"] + 2
    several = save(
        manager, only_audience, title="Yangi nom", reminders=[2], templateIds=refs([world.j2]), audience={"levels": ["district"]}
    )
    assert several["version"] == draft["version"] + 3
    assert Campaign.objects.get(pk=draft["id"]).version == draft["version"] + 3


def test_shakllar_royxati_toliq_almashtiriladi(manager: APIClient, world: World, draft: dict[str, Any]) -> None:
    j3 = published_template("J3")
    body = save(manager, draft, templateIds=refs([j3]))
    assert [(ref["templateId"], ref["code"]) for ref in body["templateIds"]] == [(j3.pk, "J3")]  # J1 va J2 qolmadi
    assert list(CampaignTemplate.objects.filter(campaign_id=draft["id"]).values_list("template_id", flat=True)) == [j3.pk]
    # shakllarning o'zi joyida
    assert Template.objects.filter(pk__in=[world.j1.pk, world.j2.pk]).count() == 2


def test_qamrov_toliq_almashtiriladi_berilmagan_idlar_bosh(manager: APIClient, world: World) -> None:
    tree = world.tree
    draft = create_draft(
        manager, [world.j1], audience={"levels": ["region", "district"], "regionIds": [tree.nm.pk], "orgIds": [tree.kosonsoy.pk]}
    )
    body = save(manager, draft, audience={"levels": ["district"]})
    assert body["audience"] == {"levels": ["district"], "regionIds": [], "orgIds": []}
    again = save(manager, body, audience={"levels": [], "orgIds": [tree.olot.pk, tree.kogon.pk]})
    assert again["audience"] == {"levels": [], "regionIds": [], "orgIds": sorted([tree.olot.pk, tree.kogon.pk])}
    assert CampaignAudience.objects.filter(campaign_id=draft["id"]).count() == 1


def test_ozgarishsiz_saqlash_versionni_oshirmaydi_va_auditga_yozilmaydi(manager: APIClient, world: World, draft: dict[str, Any]) -> None:
    before = database_state()
    same_values = {
        "title": draft["title"],
        "period": draft["period"],
        "templateIds": refs([world.j1, world.j2]),
        "audience": {"levels": ["region", "district"]},
        "opensAt": draft["opensAt"],
        "deadline": draft["deadline"],
        "reminders": draft["reminders"],
        "latePolicy": draft["latePolicy"],
    }
    for body in ({}, {"title": draft["title"]}, same_values):
        r = patch(manager, draft["id"], {"version": draft["version"], **body})
        assert r.status_code == 200, r.content
        assert r.json() == draft
    assert database_state() == before
    assert audit_actions(draft["id"]) == ["campaign.create"]


def test_ketma_ket_saqlashlar_eng_songgi_version_bilan(manager: APIClient, draft: dict[str, Any]) -> None:
    first = save(manager, draft, title="Birinchi tahrir")
    second = save(manager, first, title="Ikkinchi tahrir")
    assert (second["title"], second["version"]) == ("Ikkinchi tahrir", draft["version"] + 2)
    assert audit_actions(draft["id"]) == ["campaign.create", "campaign.update", "campaign.update"]


# ───────────── PATCH: version ─────────────


@pytest.mark.parametrize("body", [{}, {"title": "Yangi nom"}], ids=["bosh", "faqat-maydon"])
def test_version_yuborilmasa_errors_version(manager: APIClient, draft: dict[str, Any], body: dict[str, Any]) -> None:
    error = refused(manager, draft, body)
    assert "version" in error["errors"], error


def test_eskirgan_version_toqnashuv(manager: APIClient, draft: dict[str, Any]) -> None:
    current = save(manager, draft, title="Boshqa oynada o'zgartirilgan")
    before = database_state()
    for version in (draft["version"], current["version"] + 1):
        assert_error(patch(manager, draft["id"], {"version": version, "title": "Mening tahririm"}), 409, "conflict")
    assert fetch(manager, draft["id"]) == current
    assert database_state() == before


def test_eskirgan_version_qiymatlar_bir_xil_bolsa_ham_toqnashuv(manager: APIClient, draft: dict[str, Any]) -> None:
    """Versiya tekshiruvi o'zgarishni aniqlashdan oldin: «o'zgarmagan → 200» eskirgan nusxaga tegishli emas."""
    current = save(manager, draft, title="Yangi nom")
    for body in ({}, {"title": "Yangi nom"}, {"title": "Yangi nom", "reminders": current["reminders"]}):
        assert_error(patch(manager, draft["id"], {"version": draft["version"], **body}), 409, "conflict")
    assert fetch(manager, draft["id"]) == current
    # joriy version bilan o'sha tana — o'zgarishsiz 200
    r = patch(manager, draft["id"], {"version": current["version"], "title": "Yangi nom"})
    assert r.status_code == 200 and r.json() == current


# ───────────── PATCH: tana ─────────────


@pytest.mark.parametrize(
    "extra",
    [
        {"id": 5},
        {"status": "published"},
        {"scoringSnapshot": {"base": 100}},
        {"extensions": []},
        {"createdAt": "2026-01-01T00:00:00+05:00"},
        {"updatedAt": "2026-01-01T00:00:00+05:00"},
        {"createdBy": {"id": 1}},
        {"publishedAt": "2026-01-01T00:00:00+05:00"},
        {"closedAt": "2026-01-01T00:00:00+05:00"},
        {"nomalum": 1},
    ],
    ids=lambda extra: next(iter(extra)),
)
def test_nomalum_yoki_faqat_oqiladigan_kalit_rad_etiladi(manager: APIClient, draft: dict[str, Any], extra: dict[str, Any]) -> None:
    refused(manager, draft, {"version": draft["version"], "title": "Yangi nom", **extra})


@pytest.mark.parametrize(
    "fields",
    [
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 301},
        {"period": "2026-Q5"},
        {"period": "yoq"},
        {"opensAt": "ertaga"},
        {"deadline": "ertaga"},
        {"reminders": [0]},
        {"reminders": [61]},
        {"reminders": list(range(1, 12))},
        {"latePolicy": {"perDay": 1, "cap": 5}},
        {"latePolicy": {"perDay": -1, "cap": 5, "graceDays": 0}},
        {"templateIds": []},
        {"templateIds": [{"templateId": MISSING_ID}]},
        {"audience": {"levels": ["national"]}},
        {"audience": {"levels": []}},
        {"audience": {"levels": ["region"], "regionIds": [MISSING_ID]}},
        {"audience": {"levels": ["region"], "nomalum": 1}},
    ],
    ids=lambda fields: f"{next(iter(fields))}={next(iter(fields.values()))!r}"[:40],
)
def test_maydonlar_yaratishdagi_qoidalar_bilan_tekshiriladi(manager: APIClient, draft: dict[str, Any], fields: dict[str, Any]) -> None:
    refused(manager, draft, {"version": draft["version"], **fields})


def test_qamrovda_levels_majburiy(manager: APIClient, world: World, draft: dict[str, Any]) -> None:
    """`audience` yuborilsa to'liq almashtiriladi — `levels` siz (faqat `regionIds` yoki `orgIds` bilan) qabul qilinmaydi."""
    for audience in ({}, {"regionIds": [world.tree.nm.pk]}, {"orgIds": [world.tree.kosonsoy.pk]}):
        error = refused(manager, draft, {"version": draft["version"], "audience": audience})
        assert "audience" in error["errors"], error


def test_shakllar_qoidalari_tahrirlashda_ham(manager: APIClient, world: World, draft: dict[str, Any]) -> None:
    unpublished = make_template("J3", status="draft")
    error = refused(manager, draft, {"version": draft["version"], "templateIds": refs([world.j1, unpublished])})
    assert "faqat e'lon qilingan shakl versiyasi tanlanadi" in text_of(error["errors"]["templateIds"])

    error = refused(manager, draft, {"version": draft["version"], "templateIds": refs([world.j1, world.j1])})
    assert "shaklining bir nechta versiyasi tanlangan" in text_of(error["errors"]["templateIds"])

    error = refused(manager, draft, {"version": draft["version"], "templateIds": [{"templateId": world.j1.pk, "version": 2}]})
    assert "templateIds" in error["errors"]


def test_qamrov_qoidalari_tahrirlashda_ham(manager: APIClient, world: World, draft: dict[str, Any]) -> None:
    archive_org(world.tree.chust)
    for audience in (
        {"levels": ["region"], "orgIds": [world.tree.national.pk]},
        {"levels": [], "orgIds": [world.tree.chust.pk]},
        {"levels": ["region", "national"]},
    ):
        error = refused(manager, draft, {"version": draft["version"], "audience": audience})
        assert "audience" in error["errors"], error


# ───────────── PATCH: natijaviy holat ─────────────


def test_natijaviy_muddat_ochilishdan_keyin_bolishi_shart(manager: APIClient, draft: dict[str, Any]) -> None:
    """Faqat bitta sana yuborilsa ham natija tekshiriladi: `errors.deadline`."""
    cases = [
        {"deadline": iso(OPENS_AT - DAY)},  # muddat mavjud ochilish vaqtidan oldin
        {"deadline": iso(OPENS_AT)},  # teng
        {"opensAt": iso(DEADLINE + DAY)},  # ochilish mavjud muddatdan keyin
        {"opensAt": iso(DEADLINE)},  # teng
        {"opensAt": iso(DEADLINE + 2 * DAY), "deadline": iso(DEADLINE + DAY)},
    ]
    for fields in cases:
        error = refused(manager, draft, {"version": draft["version"], **fields})
        assert "deadline" in error["errors"], (fields, error)


def test_ikkala_sana_birga_surilsa_saqlanadi(manager: APIClient, draft: dict[str, Any]) -> None:
    # yangi ochilish vaqti eski muddatdan keyin, lekin yangi muddat undan ham keyin
    body = save(manager, draft, opensAt=iso(DEADLINE + DAY), deadline=iso(DEADLINE + 10 * DAY))
    assert (parse_time(body["opensAt"]), parse_time(body["deadline"])) == (DEADLINE + DAY, DEADLINE + 10 * DAY)


def test_band_davrga_otkazib_bolmaydi(manager: APIClient, world: World, draft: dict[str, Any]) -> None:
    create_published(manager, [world.j1], period="2026-Q2", title="2-chorak egasi")
    error = refused(manager, draft, {"version": draft["version"], "period": "2026-Q2"})
    assert "allaqachon mavjud" in text_of(error["errors"]["period"])


def test_band_davrdagi_qoralama_davri_ozgarmaguncha_saqlanmaydi(manager: APIClient, world: World, draft: dict[str, Any]) -> None:
    """Natijaviy davr band bo'lmasligi kerak — tanada `period` bo'lmasa ham (`errors.period`)."""
    create_published(manager, [world.j1], title="Davr egasi")  # qoralama bilan bir davrda
    for fields in ({"title": "Yangi nom"}, {"reminders": [2]}, {"period": draft["period"], "title": "Yangi nom"}):
        error = refused(manager, draft, {"version": draft["version"], **fields})
        assert "allaqachon mavjud" in text_of(error["errors"]["period"])

    moved = save(manager, draft, period="2026-Q4", title="Yangi nom")
    assert (moved["period"], moved["title"]) == ("2026-Q4", "Yangi nom")


# ───────────── PATCH: holat va tekshiruvlar tartibi ─────────────


@pytest.mark.parametrize("status", ["published", "closed"])
def test_faqat_qoralama_tahrirlanadi(manager: APIClient, world: World, status: str) -> None:
    """17-invariant."""
    campaign = create_published(manager, [world.j1])
    if status == "closed":
        campaign = close(manager, campaign["id"])
    before = database_state()
    error = assert_error(patch(manager, campaign["id"], {"version": campaign["version"], "title": "Yashirin tahrir"}), 409, "invalid_state")
    assert ONLY_DRAFT_EDIT in error["detail"]
    assert fetch(manager, campaign["id"]) == campaign
    assert database_state() == before


@pytest.mark.parametrize(
    "body",
    [{}, {"title": "Yangi nom"}, {"version": 999, "title": "Yangi nom"}, {"version": 1, "nomalum": 1}, {"version": 1, "title": ""}],
    ids=["bosh", "versionsiz", "eskirgan-version", "nomalum-kalit", "notogri-qiymat"],
)
def test_tartib_holat_tana_va_versiondan_oldin(manager: APIClient, world: World, body: dict[str, Any]) -> None:
    campaign = create_published(manager, [world.j1])
    error = assert_error(patch(manager, campaign["id"], body), 409, "invalid_state")
    assert ONLY_DRAFT_EDIT in error["detail"]


@pytest.mark.parametrize(
    "fields",
    [{"nomalum": 1}, {"title": ""}, {"period": "yoq"}, {"templateIds": []}, {"audience": {"levels": ["national"]}}],
    ids=["nomalum-kalit", "bosh-sarlavha", "notogri-davr", "bosh-shakllar", "notogri-qamrov"],
)
def test_tartib_tana_versiondan_oldin(manager: APIClient, draft: dict[str, Any], fields: dict[str, Any]) -> None:
    """Noto'g'ri tana + eskirgan version → `400` (`409 conflict` emas)."""
    refused(manager, draft, {"version": draft["version"] + 5, **fields})


@pytest.mark.parametrize(
    "body",
    [{}, {"title": "Yangi nom"}, {"version": 1, "nomalum": 1}, {"version": 1, "title": "Yangi nom"}],
    ids=["bosh", "versionsiz", "nomalum-kalit", "togri-tana"],
)
def test_tartib_mavjudlik_tanadan_oldin(manager: APIClient, world: World, body: dict[str, Any]) -> None:
    assert_error(patch(manager, MISSING_ID, body), 404, "not_found")


# ───────────── DELETE ─────────────


def test_qoralama_bazadan_ochadi(manager: APIClient, world: World, draft: dict[str, Any]) -> None:
    other = create_draft(manager, [world.j1], period="2026-Q4")
    r = manager.delete(url_of(draft["id"]))
    assert r.status_code == 204, r.content
    assert r.content == b""

    assert not Campaign.objects.filter(pk=draft["id"]).exists()
    # shakl bog'lanishlari va qamrovi bilan birga
    assert not CampaignTemplate.objects.filter(campaign_id=draft["id"]).exists()
    assert not CampaignAudience.objects.filter(campaign_id=draft["id"]).exists()
    assert_error(manager.get(url_of(draft["id"])), 404, "not_found")
    assert [c["id"] for c in listing(manager)] == [other["id"]]
    # shakllar va boshqa e'lon joyida
    assert Template.objects.filter(pk__in=[world.j1.pk, world.j2.pk], status="published").count() == 2
    assert fetch(manager, other["id"]) == other


def test_ochirilgan_qoralamani_ikkinchi_marta_ochirib_bolmaydi(manager: APIClient, draft: dict[str, Any]) -> None:
    assert manager.delete(url_of(draft["id"])).status_code == 204
    assert_error(manager.delete(url_of(draft["id"])), 404, "not_found")
    assert audit_actions(draft["id"]).count("campaign.delete") == 1


@pytest.mark.parametrize("status", ["published", "closed"])
def test_faqat_qoralama_ochiriladi(manager: APIClient, world: World, status: str) -> None:
    """17-invariant: e'lon qilingan / yopilgan e'lon joyida qoladi."""
    campaign = create_published(manager, [world.j1])
    if status == "closed":
        campaign = close(manager, campaign["id"])
    before = database_state()
    error = assert_error(manager.delete(url_of(campaign["id"])), 409, "invalid_state")
    assert ONLY_DRAFT_DELETE in error["detail"]
    assert fetch(manager, campaign["id"]) == campaign
    assert database_state() == before


def test_mavjud_bolmagan_elonni_ochirish_404(manager: APIClient, world: World) -> None:
    assert_error(manager.delete(url_of(MISSING_ID)), 404, "not_found")


def test_ochirilgan_qoralama_davrni_boshatmaydi_ham_band_qilmaydi_ham(manager: APIClient, world: World, draft: dict[str, Any]) -> None:
    """Qoralama davrni band qilmaydi — o'chirilgach ham shu davr uchun yangi e'lon yaratiladi va e'lon qilinadi."""
    assert manager.delete(url_of(draft["id"])).status_code == 204
    assert create_published(manager, [world.j1], period=draft["period"])["status"] == "published"
