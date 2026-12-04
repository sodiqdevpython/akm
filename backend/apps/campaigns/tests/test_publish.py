"""E'lon qilish: `POST /api/campaigns/<id>/publish` va `scoringSnapshot`.

Spetsifikatsiya: docs/campaigns-spec.md — 5.5 (tana, `409 invalid_state` holatlari va ularning tartibi, muvaffaqiyat),
2.1 (`scoringSnapshot`, `publishedAt`, `publishedBy`, `version`), 4 («Ta'siri»: sozlamalar o'zgarishi faqat keyingi e'lon
qilishlarga ta'sir qiladi), 6 (17–18-invariantlar). Vaqt belgilari (`publishedAt` aynan qachon) — `test_timestamps.py`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.templates.tests.utils import archive as archive_template
from apps.templates.tests.utils import new_version as new_template_version
from apps.templates.tests.utils import publish as publish_template

from .utils import (
    CAMPAIGN_KEYS,
    MANAGER_LOGIN,
    MISSING_ID,
    SETTINGS_KEYS,
    World,
    archive_org,
    assert_error,
    audit_actions,
    change_settings,
    close,
    create_closed,
    create_draft,
    create_published,
    database_state,
    fetch,
    get_settings,
    parse_time,
    person,
    publish,
    published_template,
    refs,
    row,
    save,
    url_of,
)

pytestmark = pytest.mark.django_db

ALREADY_PUBLISHED = "E'lon allaqachon e'lon qilingan"
PERIOD_TAKEN = "uchun e'lon allaqachon mavjud"
EMPTY_COVERAGE = "Qamrovda hisobot yaratiladigan tashkilot yo'q"
#: e'lon qilishda o'zgarmaydigan kalitlar
UNTOUCHED_BY_PUBLISH = (
    "id",
    "title",
    "period",
    "opensAt",
    "deadline",
    "reminders",
    "latePolicy",
    "createdBy",
    "createdAt",
    "closedAt",
    "closedBy",
    "templateIds",
    "audience",
    "extensions",
)


def post_publish(client: APIClient, pk: int, body: dict[str, Any] | None = None) -> Any:
    return client.post(url_of(pk, "publish"), body or {}, format="json")


# ───────────── muvaffaqiyat ─────────────


def test_elon_qilish_qoralamani_faol_elonga_aylantiradi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1, world.j2])
    r = manager.post(url_of(draft["id"], "publish"))
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == CAMPAIGN_KEYS
    assert (body["status"], body["version"]) == ("published", draft["version"] + 1)
    assert body["publishedBy"] == person(MANAGER_LOGIN)
    assert body["publishedAt"] is not None
    parse_time(body["publishedAt"])
    assert body["scoringSnapshot"] is not None
    for key in UNTOUCHED_BY_PUBLISH:
        assert body[key] == draft[key], key
    assert fetch(manager, draft["id"]) == body
    assert row(draft["id"])["status"] == "published"


@pytest.mark.parametrize("body", [None, {}], ids=["tanasiz", "bosh-tana"])
def test_tana_ixtiyoriy(manager: APIClient, world: World, body: dict[str, Any] | None) -> None:
    draft = create_draft(manager, [world.j1])
    url = url_of(draft["id"], "publish")
    r = manager.post(url) if body is None else manager.post(url, body, format="json")
    assert r.status_code == 200, r.content
    assert r.json()["status"] == "published"


def test_joriy_version_bilan_elon_qilinadi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    saved = save(manager, draft, title="Tayyor e'lon")
    published = publish(manager, draft["id"], version=saved["version"])
    assert (published["status"], published["title"], published["version"]) == ("published", "Tayyor e'lon", saved["version"] + 1)


def test_version_aynan_bittaga_oshadi(manager: APIClient, world: World) -> None:
    first = create_draft(manager, [world.j1], period="2026-Q1")
    assert first["version"] == 1
    assert publish(manager, first["id"])["version"] == 2

    edited = save(manager, create_draft(manager, [world.j1], period="2026-Q2"), title="Tahrirlangan", reminders=[5])
    assert edited["version"] == 2
    assert publish(manager, edited["id"])["version"] == 3
    assert row(edited["id"])["version"] == 3


def test_eskirgan_version_bilan_elon_qilinmaydi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    saved = save(manager, draft, title="Boshqa oynada o'zgartirilgan")
    before = database_state()

    assert_error(post_publish(manager, draft["id"], {"version": draft["version"]}), 409, "conflict")
    assert fetch(manager, draft["id"]) == saved  # qoralamaligicha qoldi
    assert database_state() == before


@pytest.mark.parametrize(
    "body",
    [{"nomalum": 1}, {"version": 1, "nomalum": 1}, {"version": 1, "title": "Yangi nom"}, {"includeExtended": True}, {"force": True}],
    ids=["nomalum", "version+nomalum", "version+elon-maydoni", "boshqa-amal-kaliti", "force"],
)
def test_tanadagi_nomalum_kalit_rad_etiladi(manager: APIClient, world: World, body: dict[str, Any]) -> None:
    draft = create_draft(manager, [world.j1])
    before = database_state()
    assert_error(post_publish(manager, draft["id"], body), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft
    assert database_state() == before


def test_mavjud_bolmagan_elon_404(manager: APIClient, world: World) -> None:
    assert_error(manager.post(url_of(MISSING_ID, "publish")), 404, "not_found")
    assert_error(post_publish(manager, MISSING_ID, {"version": 1}), 404, "not_found")


# ───────────── 409 invalid_state: 1 — e'lon qoralama emas ─────────────


@pytest.mark.parametrize("status", ["published", "closed"])
def test_elon_qilish_bir_marta_boladi(manager: APIClient, world: World, status: str) -> None:
    """17-invariant: e'lon qilingan (yoki yopilgan) e'lonni ikkinchi marta e'lon qilib bo'lmaydi."""
    campaign = create_published(manager, [world.j1])
    if status == "closed":
        campaign = close(manager, campaign["id"])
    before = database_state()

    body = assert_error(manager.post(url_of(campaign["id"], "publish")), 409, "invalid_state")
    assert ALREADY_PUBLISHED in body["detail"]
    assert fetch(manager, campaign["id"]) == campaign
    assert database_state() == before
    assert audit_actions(campaign["id"]).count("campaign.publish") == 1


# ───────────── bir davrda bir nechta e'lon (loyiha egasi qarori, 2026-12-04 — «bitta davrga bitta e'lon» bekor qilindi) ─────────────


@pytest.mark.parametrize("holder_status", ["published", "closed"])
def test_bir_davrdagi_ikkinchi_qoralama_ham_elon_qilinadi(manager: APIClient, world: World, holder_status: str) -> None:
    """Bir davrga ikkita qoralama: biri e'lon qilingach (yoki yopilgach) ikkinchisi ham e'lon qilinadi; birinchisiga tegilmaydi."""
    first = create_draft(manager, [world.j1], title="Birinchi so'rov")
    second = create_draft(manager, [world.j1], title="Ikkinchi so'rov")
    holder = publish(manager, first["id"])
    if holder_status == "closed":
        holder = close(manager, holder["id"])

    body = publish(manager, second["id"])
    assert (body["status"], body["period"]) == ("published", holder["period"])
    assert fetch(manager, holder["id"]) == holder
    assert audit_actions(second["id"]).count("campaign.publish") == 1


def test_boshqa_davrdagi_elonlar_bir_biriga_xalaqit_bermaydi(manager: APIClient, world: World) -> None:
    create_published(manager, [world.j1], period="2026-Q3")
    create_closed(manager, [world.j1], period="2026-Q2")
    for period in ("2026-Q1", "2026-H1", "2026-Y", "2025-Q3"):
        assert create_published(manager, [world.j1], period=period)["status"] == "published"


# ───────────── 409 invalid_state: 3 — shakl versiyasi endi e'lon qilingan emas ─────────────


def test_arxivlangan_shakl_bilan_elon_qilinmaydi(manager: APIClient, world: World) -> None:
    """E'lon saqlangandan keyin shakl arxivlangan: e'lon qoralamaligicha qoladi."""
    draft = create_draft(manager, [world.j1, world.j2])
    archive_template(manager, world.j2.pk)  # qoralama e'londagi shaklni arxivlash mumkin (19-invariant)
    current = fetch(manager, draft["id"])
    assert [(ref["code"], ref["status"]) for ref in current["templateIds"]] == [("J1", "published"), ("J2", "archived")]
    before = database_state()

    body = assert_error(manager.post(url_of(draft["id"], "publish")), 409, "invalid_state")
    assert EMPTY_COVERAGE not in body["detail"] and PERIOD_TAKEN not in body["detail"]
    assert fetch(manager, draft["id"]) == current
    assert database_state() == before


def test_shaklning_yangi_versiyasi_chiqqach_eski_versiya_bilan_elon_qilinmaydi(manager: APIClient, world: World) -> None:
    """Qoralama e'lon v1 ga bog'langan; v2 e'lon qilingach v1 arxivga o'tadi — e'lonni tahrirlab, v2 ni tanlash kerak."""
    draft = create_draft(manager, [world.j1])
    v2 = publish_template(manager, new_template_version(manager, world.j1.pk)["id"])
    assert_error(manager.post(url_of(draft["id"], "publish")), 409, "invalid_state")
    stale = fetch(manager, draft["id"])
    assert (stale["status"], stale["templateIds"][0]["templateId"], stale["templateIds"][0]["status"]) == ("draft", world.j1.pk, "archived")

    fixed = save(manager, stale, templateIds=refs([v2["id"]]))
    published = publish(manager, draft["id"], version=fixed["version"])
    assert published["status"] == "published"
    assert published["templateIds"] == [{"templateId": v2["id"], "version": 2, "code": "J1", "title": v2["title"], "status": "published"}]


# ───────────── 409 invalid_state: 4 — qamrov bo'sh ─────────────

EmptyCoverage = Callable[[World], dict[str, Any]]

EMPTY_COVERAGES: list[tuple[str, EmptyCoverage]] = [
    # Toshkent shahrida faqat Milliy kutubxona bor — u hisobot topshirmaydi
    ("hududda-tashkilot-yoq", lambda w: {"templates": [w.j1], "audience": {"levels": ["region", "district"], "regionIds": [w.tree.ts.pk]}}),
    # J2 ni faqat viloyat AKMlari to'ldiradi, qamrovda esa faqat tumanlar
    ("shakl-darajaga-mos-emas", lambda w: {"templates": [w.j2], "audience": {"levels": ["district"]}}),
    (
        "faqat-milliy-kutubxona-shakli",
        lambda w: {"templates": [published_template("MK", ["national"])], "audience": {"levels": ["region"]}},
    ),
]


@pytest.mark.parametrize("case", [pytest.param(fn, id=name) for name, fn in EMPTY_COVERAGES])
def test_qamrovda_hisobot_yaratiladigan_tashkilot_bolmasa_elon_qilinmaydi(manager: APIClient, world: World, case: EmptyCoverage) -> None:
    given = case(world)
    draft = create_draft(manager, given["templates"], audience=given["audience"])  # saqlashda qamrov tekshirilmaydi
    before = database_state()

    body = assert_error(manager.post(url_of(draft["id"], "publish")), 409, "invalid_state")
    assert EMPTY_COVERAGE in body["detail"]
    assert fetch(manager, draft["id"]) == draft
    assert database_state() == before


def test_qamrovdagi_tashkilotlar_arxivlangach_elon_qilinmaydi(manager: APIClient, world: World) -> None:
    """Qamrov har safar joriy reestrdan hisoblanadi: saqlangandan keyin arxivlangan tashkilot unga kirmaydi."""
    draft = create_draft(manager, [world.j1], audience={"levels": [], "orgIds": [world.tree.kosonsoy.pk, world.tree.chust.pk]})
    archive_org(world.tree.kosonsoy)
    archive_org(world.tree.chust)

    body = assert_error(manager.post(url_of(draft["id"], "publish")), 409, "invalid_state")
    assert EMPTY_COVERAGE in body["detail"]
    assert fetch(manager, draft["id"])["status"] == "draft"


def test_bitta_juftlik_ham_yetarli(manager: APIClient, world: World) -> None:
    archive_org(world.tree.chust)
    draft = create_draft(manager, [world.j1], audience={"levels": [], "orgIds": [world.tree.kosonsoy.pk]})
    assert publish(manager, draft["id"])["status"] == "published"


# ───────────── tekshiruvlar tartibi: qoralamami → version → davr → shakllar → qamrov ─────────────


@pytest.mark.parametrize("status", ["published", "closed"])
def test_tartib_holat_versiondan_oldin(manager: APIClient, world: World, status: str) -> None:
    campaign = create_published(manager, [world.j1])
    if status == "closed":
        campaign = close(manager, campaign["id"])
    body = assert_error(post_publish(manager, campaign["id"], {"version": campaign["version"] + 5}), 409, "invalid_state")
    assert ALREADY_PUBLISHED in body["detail"]


def test_bir_davrdagi_qoralama_version_tekshiruvidan_keyin_elon_qilinadi(manager: APIClient, world: World) -> None:
    second = create_draft(manager, [world.j1])
    create_published(manager, [world.j1])
    assert_error(post_publish(manager, second["id"], {"version": second["version"] + 5}), 409, "conflict")
    # to'g'ri version bilan — davr to'sqinlik qilmaydi
    r = post_publish(manager, second["id"], {"version": second["version"]})
    assert r.status_code == 200 and r.json()["status"] == "published", r.content


def test_tartib_version_shakl_va_qamrov_tekshiruvidan_oldin(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j2], audience={"levels": ["district"]})  # qamrov bo'sh
    assert_error(post_publish(manager, draft["id"], {"version": draft["version"] + 5}), 409, "conflict")
    body = assert_error(post_publish(manager, draft["id"], {"version": draft["version"]}), 409, "invalid_state")
    assert EMPTY_COVERAGE in body["detail"]


def test_bir_davrdagi_elon_shakl_holati_xatosini_yashirmaydi(manager: APIClient, world: World) -> None:
    second = create_draft(manager, [world.j2])
    create_published(manager, [world.j1])
    archive_template(manager, world.j2.pk)  # J2 faqat qoralama e'londa ishlatilgan
    body = assert_error(manager.post(url_of(second["id"], "publish")), 409, "invalid_state")
    assert PERIOD_TAKEN not in body["detail"] and EMPTY_COVERAGE not in body["detail"]  # sabab — arxivlangan shakl


def test_bir_davrdagi_elon_qamrov_xatosini_yashirmaydi(manager: APIClient, world: World) -> None:
    second = create_draft(manager, [world.j2], audience={"levels": ["district"]})  # qamrov bo'sh
    create_published(manager, [world.j1])
    body = assert_error(manager.post(url_of(second["id"], "publish")), 409, "invalid_state")
    assert EMPTY_COVERAGE in body["detail"]
    assert PERIOD_TAKEN not in body["detail"]


def test_tartib_shakl_holati_qamrovdan_oldin(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j2], audience={"levels": ["district"]})  # qamrov bo'sh
    archive_template(manager, world.j2.pk)
    body = assert_error(manager.post(url_of(draft["id"], "publish")), 409, "invalid_state")
    assert EMPTY_COVERAGE not in body["detail"]  # sabab — arxivlangan shakl versiyasi


# ───────────── scoringSnapshot (18-invariant) ─────────────


def without_version(settings: dict[str, Any]) -> dict[str, Any]:
    """`current()` natijasi ko'rinishi: to'qqiz kalit + `updatedAt` (`version` siz)."""
    return {key: value for key, value in settings.items() if key != "version"}


def assert_snapshot_is(snapshot: dict[str, Any], settings: dict[str, Any]) -> None:
    assert set(snapshot) == SETTINGS_KEYS | {"updatedAt"}
    for key in SETTINGS_KEYS:
        assert snapshot[key] == settings[key], key
    assert parse_time(snapshot["updatedAt"]) == parse_time(settings["updatedAt"])


def test_qoralamada_snapshot_yoq(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    assert draft["scoringSnapshot"] is None
    saved = save(manager, draft, title="Tahrirlangan qoralama")
    assert saved["scoringSnapshot"] is None
    assert row(draft["id"])["scoring_snapshot"] is None


def test_snapshot_elon_paytidagi_global_sozlamalarga_teng(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    current = get_settings(manager)
    published = publish(manager, draft["id"])
    assert_snapshot_is(published["scoringSnapshot"], current)
    assert "version" not in published["scoringSnapshot"]
    assert published["scoringSnapshot"] == without_version(current)


def test_snapshot_yaratish_emas_elon_qilish_paytidagi_sozlamalar(manager: APIClient, world: World) -> None:
    """Qoralama yaratilgandan keyin sozlamalar o'zgargan: nusxa e'lon QILINGAN paytdagi qiymatlardan olinadi."""
    draft = create_draft(manager, [world.j1])
    at_creation = get_settings(manager)
    changed = change_settings(manager, perRuleCap=at_creation["perRuleCap"] + 7, returnedForRevision={"penalty": 9})

    published = publish(manager, draft["id"])
    assert_snapshot_is(published["scoringSnapshot"], changed)
    assert published["scoringSnapshot"]["perRuleCap"] == at_creation["perRuleCap"] + 7
    assert published["scoringSnapshot"]["returnedForRevision"] == {"penalty": 9}


@pytest.mark.parametrize("status", ["published", "closed"])
def test_sozlamalar_ozgarsa_elon_qilingan_elon_snapshoti_ozgarmaydi(manager: APIClient, world: World, status: str) -> None:
    """18-invariant: `PUT /api/settings/scoring` allaqachon e'lon qilingan (yoki yopilgan) e'longa ta'sir qilmaydi."""
    campaign = create_published(manager, [world.j1, world.j2])
    if status == "closed":
        campaign = close(manager, campaign["id"])
    frozen = campaign["scoringSnapshot"]

    changed = change_settings(
        manager,
        base=frozen["base"] + 50,
        perRuleCap=frozen["perRuleCap"] + 7,
        late={"perDay": 9, "cap": 90, "graceDays": 3},
        qualityIndex={"completeness": 0.5, "consistency": 0.25, "timeliness": 0.25},
    )
    assert changed["perRuleCap"] != frozen["perRuleCap"]

    after = fetch(manager, campaign["id"])
    assert after["scoringSnapshot"] == frozen
    assert after == campaign  # e'lonning boshqa hech narsasi ham o'zgarmagan (`version`, `latePolicy` …)
    assert row(campaign["id"])["scoring_snapshot"] == frozen


def test_keyingi_elon_yangi_sozlamalarni_oladi(manager: APIClient, world: World) -> None:
    first = create_published(manager, [world.j1], period="2026-Q2")
    changed = change_settings(manager, perRuleCap=first["scoringSnapshot"]["perRuleCap"] + 7)

    second = create_published(manager, [world.j1], period="2026-Q3")
    assert_snapshot_is(second["scoringSnapshot"], changed)
    assert second["scoringSnapshot"]["perRuleCap"] == first["scoringSnapshot"]["perRuleCap"] + 7
    assert fetch(manager, first["id"])["scoringSnapshot"] == first["scoringSnapshot"]


def test_muvaffaqiyatsiz_elon_qilishda_snapshot_yozilmaydi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j2], audience={"levels": ["district"]})
    assert_error(manager.post(url_of(draft["id"], "publish")), 409, "invalid_state")
    stored = row(draft["id"])
    assert (stored["status"], stored["scoring_snapshot"], stored["published_at"], stored["published_by_id"]) == ("draft", None, None, None)
