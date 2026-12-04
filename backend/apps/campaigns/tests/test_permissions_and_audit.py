"""Ruxsatlar matritsasi va audit: har bir e'lon endpointi × (boshqaruvchi, rahbar, AKM, tizimga kirmagan).

Spetsifikatsiya: docs/campaigns-spec.md — 5-bo'lim (jadval: kimga ochiq; `401 not_authenticated`, `403 role_required` /
`permission_denied`; mavjud bo'lmagan id — ruxsat tekshiruvidan keyin `404`), 8-bo'lim (audit: amal nomlari, `object_type =
"campaigns.campaign"`, `object_id`; rad etilgan amal iz qoldirmaydi), 5.2–5.9 (har bir amalning `before` / `after` i).
`/api/settings/scoring` ruxsatlari va `settings.scoring_update` — `apps/templates/tests/test_scoring_settings.py` da.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import AuditLog, User
from apps.organizations.tests.utils import client_as

from .utils import (
    CAMPAIGN_TYPE,
    DAY,
    DEADLINE,
    MANAGER_LOGIN,
    MISSING_ID,
    URL,
    World,
    assert_error,
    audit_actions,
    campaign_body,
    close,
    create_draft,
    create_published,
    database_state,
    extend,
    extension_body,
    iso,
    parse_time,
    patch,
    post_close,
    post_extend,
    post_remind,
    publish,
    refs,
    save,
    url_of,
    written_by,
)

pytestmark = pytest.mark.django_db


@dataclass(frozen=True)
class Scene:
    world: World
    draft: dict[str, Any]  # 2026-Q4 — e'lon qilsa bo'ladigan qoralama
    published: dict[str, Any]  # 2026-Q3 — faol e'lon (barcha viloyat va tuman AKMlari)


@pytest.fixture
def scene(manager: APIClient, world: World) -> Scene:
    return Scene(
        world=world,
        draft=create_draft(manager, [world.j1, world.j2], period="2026-Q4", title="4-chorak qoralamasi"),
        published=create_published(manager, [world.j1, world.j2], period="2026-Q3", title="3-chorak e'loni"),
    )


#: nom → (usul, yo'l, tana, boshqaruvchi uchun kutilgan holat kodi)
ENDPOINTS: dict[str, tuple[str, str, Callable[[Scene], dict[str, Any]] | None, int]] = {
    "list": ("get", "", None, 200),
    "create": ("post", "", lambda s: campaign_body([s.world.j1], period="2026-Q1"), 201),
    "detail": ("get", "/{published}", None, 200),
    "update": ("patch", "/{draft}", lambda s: {"version": s.draft["version"], "title": "Yangi nom"}, 200),
    "delete": ("delete", "/{draft}", None, 204),
    "publish": ("post", "/{draft}/publish", None, 200),
    "extend": ("post", "/{published}/extend", lambda s: extension_body(None, DEADLINE + DAY), 200),
    "close-preview": ("get", "/{published}/close-preview", None, 200),
    "close": ("post", "/{published}/close", None, 200),
    "remind": ("post", "/{published}/remind", lambda s: {"orgIds": [s.world.tree.kosonsoy.pk]}, 200),
    "monitoring": ("get", "/{published}/monitoring", None, 200),
}
#: barcha rollarga ochiq (qolganlari — faqat boshqaruvchiga)
READ_ONLY = ("list", "detail", "monitoring")
NAMES = list(ENDPOINTS)
NOT_MANAGERS = ["leader", "district_akm", "region_akm"]


def call(client: APIClient, name: str, scene: Scene) -> Any:
    method, path, body, _ = ENDPOINTS[name]
    url = URL + path.format(draft=scene.draft["id"], published=scene.published["id"])
    if body is None:
        return getattr(client, method)(url)
    return getattr(client, method)(url, body(scene), format="json")


# ───────────── ruxsatlar matritsasi ─────────────


@pytest.mark.parametrize("name", NAMES)
def test_boshqaruvchi_har_bir_endpointdan_foydalana_oladi(manager: APIClient, scene: Scene, name: str) -> None:
    r = call(manager, name, scene)
    assert r.status_code == ENDPOINTS[name][3], r.content


@pytest.mark.parametrize("role", NOT_MANAGERS)
@pytest.mark.parametrize("name", NAMES)
def test_rahbar_va_akm_faqat_oqiydi(request: pytest.FixtureRequest, scene: Scene, role: str, name: str) -> None:
    client: APIClient = request.getfixturevalue(role)
    before = database_state()
    r = call(client, name, scene)
    if name in READ_ONLY:
        assert r.status_code == 200, r.content
    else:
        assert_error(r, 403, "permission_denied")
    assert database_state() == before


@pytest.mark.parametrize("name", NAMES)
def test_tizimga_kirmagan_mijoz_401(anonymous: APIClient, scene: Scene, name: str) -> None:
    before = database_state()
    assert_error(call(anonymous, name, scene), 401, "not_authenticated")
    assert database_state() == before


@pytest.mark.parametrize("name", NAMES)
def test_rol_tanlamagan_foydalanuvchi_role_required(scene: Scene, name: str) -> None:
    client = client_as("kopqirrali", ["manager", "leader"])  # ikki rol, hali tanlanmagan
    before = database_state()
    assert_error(call(client, name, scene), 403, "role_required")
    assert database_state() == before


def test_kop_rolli_foydalanuvchi_uchun_tanlangan_rol_hal_qiladi(scene: Scene) -> None:
    client = client_as("kopqirrali", ["manager", "leader"], role="leader")
    assert call(client, "list", scene).status_code == 200
    assert_error(call(client, "update", scene), 403, "permission_denied")
    assert_error(call(client, "create", scene), 403, "permission_denied")
    assert_error(call(client, "close-preview", scene), 403, "permission_denied")
    assert_error(client.get(url_of(scene.draft["id"])), 404, "not_found")  # rahbar sifatida qoralama ko'rinmaydi

    assert client.post("/api/auth/role", {"role": "manager"}, format="json").status_code == 200
    assert client.get(url_of(scene.draft["id"])).status_code == 200
    assert call(client, "update", scene).status_code == 200
    assert call(client, "create", scene).status_code == 201
    assert call(client, "close-preview", scene).status_code == 200


@pytest.mark.parametrize("role", NOT_MANAGERS)
@pytest.mark.parametrize(
    ("method", "action"),
    [
        ("patch", None),
        ("delete", None),
        ("post", "publish"),
        ("post", "extend"),
        ("get", "close-preview"),
        ("post", "close"),
        ("post", "remind"),
    ],
)
def test_ruxsat_mavjudlikdan_va_tanadan_oldin_tekshiriladi(
    request: pytest.FixtureRequest, scene: Scene, role: str, method: str, action: str | None
) -> None:
    """Rahbar va AKM uchun mavjud bo'lmagan id ham, ko'rinmaydigan qoralama ham, noto'g'ri tana ham — bir xil 403 (404 / 400 emas)."""
    client: APIClient = request.getfixturevalue(role)
    before = database_state()
    for pk in (MISSING_ID, scene.draft["id"], scene.published["id"]):
        assert_error(getattr(client, method)(url_of(pk, action)), 403, "permission_denied")
        if method != "get":
            assert_error(getattr(client, method)(url_of(pk, action), {"nomalum": 1}, format="json"), 403, "permission_denied")
    assert database_state() == before


@pytest.mark.parametrize("role", NOT_MANAGERS)
def test_yaratishda_ruxsat_tanadan_oldin(request: pytest.FixtureRequest, scene: Scene, role: str) -> None:
    client: APIClient = request.getfixturevalue(role)
    for body in ({}, {"nomalum": 1}, campaign_body([scene.world.j1], period="2026-Q1")):
        assert_error(client.post(URL, body, format="json"), 403, "permission_denied")


def test_mavjud_bolmagan_id_ruxsati_bor_rol_uchun_404(manager: APIClient, leader: APIClient, district_akm: APIClient, scene: Scene) -> None:
    """Ruxsat tekshiruvidan o'tgan rol uchun mavjud bo'lmagan id — `404 not_found`."""
    for client in (manager, leader, district_akm):
        assert_error(client.get(url_of(MISSING_ID)), 404, "not_found")
        assert_error(client.get(url_of(MISSING_ID, "monitoring")), 404, "not_found")
    for method, action in (("patch", None), ("delete", None), ("post", "publish"), ("post", "extend"), ("post", "close")):
        assert_error(getattr(manager, method)(url_of(MISSING_ID, action)), 404, "not_found")
    assert_error(post_remind(manager, MISSING_ID, [scene.world.tree.kosonsoy.pk]), 404, "not_found")
    assert_error(manager.get(url_of(MISSING_ID, "close-preview")), 404, "not_found")


# ───────────── audit: muvaffaqiyatli amal ─────────────


def assert_entry(entry: AuditLog, action: str, campaign_id: int) -> None:
    assert entry.action == action
    assert (entry.object_type, entry.object_id) == (CAMPAIGN_TYPE, str(campaign_id))
    assert entry.actor_id == User.objects.get(login=MANAGER_LOGIN).pk
    assert entry.role == "manager"


def test_yaratish_auditga_yoziladi(manager: APIClient, world: World) -> None:
    r, entries = written_by(lambda: manager.post(URL, campaign_body([world.j1]), format="json"))
    assert r.status_code == 201, r.content
    (entry,) = entries
    assert_entry(entry, "campaign.create", r.json()["id"])


def test_tahrirlash_auditida_faqat_ozgargan_kalitlar(manager: APIClient, world: World) -> None:
    """`before` / `after` — faqat o'zgargan kalitlar, JSON nomlarida."""
    draft = create_draft(manager, [world.j1, world.j2])
    _, entries = written_by(lambda: save(manager, draft, title="Yangi nom", reminders=[5], period=draft["period"]))
    (entry,) = entries
    assert_entry(entry, "campaign.update", draft["id"])
    assert entry.before == {"title": draft["title"], "reminders": [3, 1]}  # `period` yuborilgan, lekin o'zgarmagan
    assert entry.after == {"title": "Yangi nom", "reminders": [5]}


def test_tahrirlash_auditida_json_nomlari(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1, world.j2])
    fields = {
        "templateIds": refs([world.j1]),
        "audience": {"levels": ["district"]},
        "opensAt": iso(DEADLINE - 3 * DAY),
        "deadline": iso(DEADLINE + DAY),
        "latePolicy": {"perDay": 1, "cap": 5, "graceDays": 0},
    }
    _, entries = written_by(lambda: save(manager, draft, **fields))
    (entry,) = entries
    assert_entry(entry, "campaign.update", draft["id"])
    assert set(entry.before) == set(entry.after) == set(fields)
    assert entry.after["latePolicy"] == fields["latePolicy"]
    assert entry.before["latePolicy"] == draft["latePolicy"]


def test_ozgarishsiz_tahrirlash_auditga_yozilmaydi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    r, entries = written_by(lambda: patch(manager, draft["id"], {"version": draft["version"], "title": draft["title"]}))
    assert r.status_code == 200 and entries == []


def test_ochirish_auditga_yoziladi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1], title="O'chiriladigan qoralama")
    r, entries = written_by(lambda: manager.delete(url_of(draft["id"])))
    assert r.status_code == 204, r.content
    (entry,) = entries
    assert_entry(entry, "campaign.delete", draft["id"])
    assert entry.before == {"title": "O'chiriladigan qoralama", "period": draft["period"], "status": "draft"}


def test_elon_qilish_auditga_yoziladi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1, world.j2], title="E'lon qilinadigan qoralama")
    _, entries = written_by(lambda: publish(manager, draft["id"]))
    (entry,) = entries
    assert_entry(entry, "campaign.publish", draft["id"])
    assert entry.after["period"] == draft["period"]
    assert entry.after["title"] == "E'lon qilinadigan qoralama"
    assert (entry.after["organizations"], entry.after["reports"]) == (6, 8)  # `len(plan.org_ids)`, `plan.reports`


def test_elon_qilish_auditidagi_sonlar_qamrovga_bogliq(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j2], audience={"levels": ["region", "district"], "regionIds": [world.tree.nm.pk]})
    _, entries = written_by(lambda: publish(manager, draft["id"]))
    (entry,) = entries
    assert (entry.after["organizations"], entry.after["reports"]) == (1, 1)


def test_umumiy_uzaytirish_auditga_yoziladi(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1])
    _, entries = written_by(lambda: extend(manager, campaign["id"], None, DEADLINE + 5 * DAY, "Bayram kunlari tufayli"))
    (entry,) = entries
    assert_entry(entry, "campaign.extend", campaign["id"])
    assert set(entry.before) == {"deadline"}
    assert parse_time(entry.before["deadline"]) == DEADLINE
    assert set(entry.after) == {"orgId", "deadline", "reason"}
    assert (entry.after["orgId"], entry.after["reason"]) == (None, "Bayram kunlari tufayli")
    assert parse_time(entry.after["deadline"]) == DEADLINE + 5 * DAY


def test_alohida_uzaytirish_auditida_oldingi_amaldagi_muddat(manager: APIClient, world: World) -> None:
    org = world.tree.kosonsoy
    campaign = create_published(manager, [world.j1])
    extend(manager, campaign["id"], org.pk, DEADLINE + 3 * DAY)
    _, entries = written_by(lambda: extend(manager, campaign["id"], org.pk, DEADLINE + 6 * DAY, "Internet uzilishi"))
    (entry,) = entries
    assert_entry(entry, "campaign.extend", campaign["id"])
    assert parse_time(entry.before["deadline"]) == DEADLINE + 3 * DAY  # tashkilotning oldingi amaldagi muddati
    assert (entry.after["orgId"], entry.after["reason"]) == (org.pk, "Internet uzilishi")
    assert parse_time(entry.after["deadline"]) == DEADLINE + 6 * DAY


def test_yopish_auditga_yoziladi(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1])
    _, entries = written_by(lambda: close(manager, campaign["id"]))
    (entry,) = entries
    assert_entry(entry, "campaign.close", campaign["id"])
    assert not entry.after["includeExtended"]  # so'rovda tasdiq berilmagan
    assert entry.after["extendedOrgIds"] == []


def test_tasdiq_bilan_yopish_auditida_uzaytirilgan_tashkilotlar(manager: APIClient, world: World) -> None:
    """Umumiy muddat haqiqiy «hozir» dan 30 kun keyin: alohida uzaytirilganlarning muddati hali tugamagan."""
    tree = world.tree
    deadline = timezone.now().replace(microsecond=0) + 30 * DAY
    campaign = create_published(manager, [world.j1], opensAt=iso(deadline - 40 * DAY), deadline=iso(deadline))
    extend(manager, campaign["id"], tree.kosonsoy.pk, deadline + 3 * DAY)
    extend(manager, campaign["id"], tree.chust.pk, deadline + 4 * DAY)

    r, entries = written_by(lambda: post_close(manager, campaign["id"]))
    assert_error(r, 409, "confirmation_required")
    assert entries == []

    _, entries = written_by(lambda: close(manager, campaign["id"], includeExtended=True))
    (entry,) = entries
    assert_entry(entry, "campaign.close", campaign["id"])
    assert entry.after["includeExtended"] is True
    assert sorted(entry.after["extendedOrgIds"]) == sorted([tree.kosonsoy.pk, tree.chust.pk])


def test_eslatma_auditga_yoziladi(manager: APIClient, world: World) -> None:
    tree = world.tree
    campaign = create_published(manager, [world.j1])
    r, entries = written_by(lambda: post_remind(manager, campaign["id"], [tree.olot.pk, tree.kosonsoy.pk, tree.national.pk]))
    assert r.status_code == 200, r.content
    (entry,) = entries
    assert_entry(entry, "campaign.remind", campaign["id"])
    assert entry.after == {"orgIds": sorted([tree.kosonsoy.pk, tree.olot.pk]), "delivered": False}


def test_nishonsiz_eslatma_auditga_yozilmaydi(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1])
    r, entries = written_by(lambda: post_remind(manager, campaign["id"], [world.tree.national.pk, MISSING_ID]))
    assert r.status_code == 200 and r.json()["count"] == 0
    assert entries == []


def test_elonning_butun_hayoti_audit_jurnalida(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    saved = save(manager, draft, title="Yakuniy nom")
    publish(manager, draft["id"], version=saved["version"])
    extend(manager, draft["id"], None, DEADLINE + DAY)
    assert post_remind(manager, draft["id"], [world.tree.kosonsoy.pk]).status_code == 200
    close(manager, draft["id"])
    assert audit_actions(draft["id"]) == [
        "campaign.create",
        "campaign.update",
        "campaign.publish",
        "campaign.extend",
        "campaign.remind",
        "campaign.close",
    ]
    assert audit_actions() == audit_actions(draft["id"])  # boshqa obyektga yozuv yo'q


def test_oqish_auditga_yozilmaydi(manager: APIClient, leader: APIClient, district_akm: APIClient, scene: Scene) -> None:
    before = database_state()
    for name in ("list", "detail", "monitoring"):
        for client in (manager, leader, district_akm):
            assert call(client, name, scene).status_code == 200
    assert call(manager, "close-preview", scene).status_code == 200
    assert database_state() == before


# ───────────── audit: rad etilgan amal iz qoldirmaydi ─────────────

Rejected = Callable[[APIClient, Scene], Any]

REJECTED: list[tuple[str, Rejected, int]] = [
    ("create-empty", lambda c, s: c.post(URL, {}, format="json"), 400),
    (
        "create-unknown-key",
        lambda c, s: c.post(URL, {**campaign_body([s.world.j1], period="2026-Q1"), "status": "published"}, format="json"),
        400,
    ),
    ("create-taken-period", lambda c, s: c.post(URL, campaign_body([s.world.j1], period="2026-Q3"), format="json"), 400),
    ("create-missing-template", lambda c, s: c.post(URL, campaign_body([MISSING_ID], period="2026-Q1"), format="json"), 400),
    (
        "create-national-level",
        lambda c, s: c.post(URL, campaign_body([s.world.j1], period="2026-Q1", audience={"levels": ["national"]}), format="json"),
        400,
    ),
    ("list-bad-filter", lambda c, s: c.get(f"{URL}?status=yoq"), 400),
    ("detail-missing", lambda c, s: c.get(url_of(MISSING_ID)), 404),
    ("update-without-version", lambda c, s: patch(c, s.draft["id"], {"title": "Yangi nom"}), 400),
    ("update-unknown-key", lambda c, s: patch(c, s.draft["id"], {"version": 1, "nomalum": 1}), 400),
    ("update-stale-version", lambda c, s: patch(c, s.draft["id"], {"version": 99, "title": "Yangi nom"}), 409),
    ("update-taken-period", lambda c, s: patch(c, s.draft["id"], {"version": 1, "period": "2026-Q3"}), 400),
    ("update-published", lambda c, s: patch(c, s.published["id"], {"version": s.published["version"], "title": "Yangi nom"}), 409),
    ("update-missing", lambda c, s: patch(c, MISSING_ID, {"version": 1, "title": "Yangi nom"}), 404),
    ("delete-published", lambda c, s: c.delete(url_of(s.published["id"])), 409),
    ("delete-missing", lambda c, s: c.delete(url_of(MISSING_ID)), 404),
    ("publish-published", lambda c, s: c.post(url_of(s.published["id"], "publish")), 409),
    ("publish-stale-version", lambda c, s: c.post(url_of(s.draft["id"], "publish"), {"version": 99}, format="json"), 409),
    ("publish-unknown-key", lambda c, s: c.post(url_of(s.draft["id"], "publish"), {"nomalum": 1}, format="json"), 400),
    ("publish-missing", lambda c, s: c.post(url_of(MISSING_ID, "publish")), 404),
    ("extend-draft", lambda c, s: post_extend(c, s.draft["id"], None, DEADLINE + DAY), 409),
    ("extend-not-later", lambda c, s: post_extend(c, s.published["id"], None, DEADLINE), 400),
    ("extend-unknown-org", lambda c, s: post_extend(c, s.published["id"], MISSING_ID, DEADLINE + DAY), 400),
    ("extend-short-reason", lambda c, s: post_extend(c, s.published["id"], None, DEADLINE + DAY, "ab"), 400),
    ("extend-missing", lambda c, s: post_extend(c, MISSING_ID, None, DEADLINE + DAY), 404),
    ("close-draft", lambda c, s: post_close(c, s.draft["id"]), 409),
    ("close-stale-version", lambda c, s: post_close(c, s.published["id"], {"version": 99}), 409),
    ("close-unknown-key", lambda c, s: post_close(c, s.published["id"], {"nomalum": 1}), 400),
    ("close-missing", lambda c, s: post_close(c, MISSING_ID), 404),
    ("close-preview-missing", lambda c, s: c.get(url_of(MISSING_ID, "close-preview")), 404),
    ("remind-draft", lambda c, s: post_remind(c, s.draft["id"], [s.world.tree.kosonsoy.pk]), 409),
    ("remind-empty", lambda c, s: post_remind(c, s.published["id"], []), 400),
    ("remind-missing", lambda c, s: post_remind(c, MISSING_ID, [s.world.tree.kosonsoy.pk]), 404),
    ("monitoring-missing", lambda c, s: c.get(url_of(MISSING_ID, "monitoring")), 404),
]


@pytest.mark.parametrize(("rejected", "status"), [pytest.param(fn, status, id=name) for name, fn, status in REJECTED])
def test_rad_etilgan_sorov_hech_narsani_ozgartirmaydi_va_auditga_yozilmaydi(
    manager: APIClient, scene: Scene, rejected: Rejected, status: int
) -> None:
    before = database_state()
    r = rejected(manager, scene)
    assert r.status_code == status, r.content
    assert database_state() == before
