"""Ruxsatlar matritsasi va audit: har bir endpoint × (boshqaruvchi, rahbar, AKM, tizimga kirmagan).

Spetsifikatsiya: docs/templates-spec.md — 4-bo'lim (jadval: kimga ochiq; 401 `not_authenticated`, 403 `role_required` /
`permission_denied`; mavjud bo'lmagan id — ruxsat tekshiruvidan keyin 404), 6-bo'lim (audit: har bir o'zgartiruvchi amal
yoziladi, rad etilgan amal yozuv qoldirmaydi).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.core.models import AuditLog, User
from apps.organizations.tests.utils import client_as
from apps.templates.models import Template

from .utils import (
    MANAGER_LOGIN,
    MISSING_ID,
    TEMPLATE_TYPE,
    URL,
    archive,
    assert_error,
    create_draft,
    create_published,
    new_version,
    patch,
    publish,
    save,
    template_audit,
    template_body,
    url_of,
)

pytestmark = pytest.mark.django_db


@dataclass(frozen=True)
class World:
    draft: dict[str, Any]  # T1 — e'lon qilsa bo'ladigan qoralama
    published: dict[str, Any]  # T2 — e'lon qilingan
    broken: dict[str, Any]  # T3 — bo'sh qoralama (precheck xatolari bor)


@pytest.fixture
def world(manager: APIClient) -> World:
    broken = manager.post(URL, {"code": "T3", "title": "Bo'sh shakl"}, format="json")
    assert broken.status_code == 201, broken.content
    return World(draft=create_draft(manager, "T1"), published=create_published(manager, "T2"), broken=broken.json())


#: nom → (usul, yo'l, tana, boshqaruvchi uchun kutilgan holat kodi)
ENDPOINTS: dict[str, tuple[str, str, dict[str, Any] | None, int]] = {
    "list": ("get", "", None, 200),
    "create": ("post", "", template_body("T5"), 201),
    "detail": ("get", "/{published}", None, 200),
    "save": ("patch", "/{draft}", {"revision": 1, "title": "Yangi nom"}, 200),
    "delete": ("delete", "/{draft}", None, 204),
    "publish": ("post", "/{draft}/publish", None, 200),
    "new-version": ("post", "/{published}/new-version", None, 201),
    "duplicate": ("post", "/{published}/duplicate", {"code": "T4", "title": "Nusxa"}, 201),
    "archive": ("post", "/{published}/archive", None, 200),
    "precheck": ("get", "/{draft}/precheck", None, 200),
}
#: barcha rollarga ochiq (qolganlari — faqat boshqaruvchiga)
READ_ONLY = ("list", "detail")
NAMES = list(ENDPOINTS)


def call(client: APIClient, name: str, world: World) -> Any:
    method, path, body, _ = ENDPOINTS[name]
    url = URL + path.format(draft=world.draft["id"], published=world.published["id"])
    if body is None:
        return getattr(client, method)(url)
    return getattr(client, method)(url, body, format="json")


def state() -> tuple[list[tuple[Any, ...]], int]:
    """Bazadagi shakllar va audit jurnali hajmi — rad etilgan so'rov ikkalasini ham o'zgartirmasligi kerak."""
    rows = sorted(Template.objects.values_list("pk", "code", "title", "status", "number", "version"))
    return rows, AuditLog.objects.count()


# ───────────── ruxsatlar matritsasi ─────────────


@pytest.mark.parametrize("name", NAMES)
def test_manager_may_use_every_endpoint(manager: APIClient, world: World, name: str) -> None:
    r = call(manager, name, world)
    assert r.status_code == ENDPOINTS[name][3], r.content


@pytest.mark.parametrize("role", ["leader", "akm"])
@pytest.mark.parametrize("name", NAMES)
def test_leader_and_akm_only_read(request: pytest.FixtureRequest, world: World, role: str, name: str) -> None:
    client: APIClient = request.getfixturevalue(role)
    before = state()
    r = call(client, name, world)
    if name in READ_ONLY:
        assert r.status_code == 200, r.content
    else:
        assert_error(r, 403, "permission_denied")
    assert state() == before


@pytest.mark.parametrize("name", NAMES)
def test_anonymous_client_gets_401(anonymous: APIClient, world: World, name: str) -> None:
    before = state()
    assert_error(call(anonymous, name, world), 401, "not_authenticated")
    assert state() == before


@pytest.mark.parametrize("name", NAMES)
def test_user_who_has_not_selected_a_role_gets_role_required(world: World, name: str) -> None:
    client = client_as("kopqirrali", ["manager", "leader"])  # ikki rol, hali tanlanmagan
    before = state()
    assert_error(call(client, name, world), 403, "role_required")
    assert state() == before


def test_selected_role_decides_for_a_multi_role_user(world: World) -> None:
    client = client_as("kopqirrali", ["manager", "leader"], role="leader")
    assert call(client, "list", world).status_code == 200
    assert_error(call(client, "save", world), 403, "permission_denied")
    assert_error(call(client, "create", world), 403, "permission_denied")

    assert client.post("/api/auth/role", {"role": "manager"}, format="json").status_code == 200
    assert call(client, "save", world).status_code == 200
    assert call(client, "create", world).status_code == 201


@pytest.mark.parametrize("role", ["leader", "akm"])
@pytest.mark.parametrize(
    ("method", "action"),
    [
        ("patch", None),
        ("delete", None),
        ("post", "publish"),
        ("post", "new-version"),
        ("post", "duplicate"),
        ("post", "archive"),
        ("get", "precheck"),
    ],
)
def test_permission_is_checked_before_existence(
    request: pytest.FixtureRequest, world: World, role: str, method: str, action: str | None
) -> None:
    """Rahbar va AKM uchun mavjud bo'lmagan id ham, ko'rinmaydigan qoralama ham — bir xil 403 (404 emas)."""
    client: APIClient = request.getfixturevalue(role)
    for pk in (MISSING_ID, world.draft["id"]):
        assert_error(getattr(client, method)(url_of(pk, action)), 403, "permission_denied")


# ───────────── audit: muvaffaqiyatli amal ─────────────


def written_by(action: Callable[[], Any]) -> tuple[Any, list[AuditLog]]:
    """Amalni bajaradi va shu davrda yozilgan shakl audit yozuvlarini qaytaradi."""
    seen = {entry.pk for entry in template_audit()}
    result = action()
    return result, [entry for entry in template_audit() if entry.pk not in seen]


def assert_entry(entry: AuditLog, action: str, *object_ids: int) -> None:
    assert entry.action == action
    assert entry.object_type == TEMPLATE_TYPE
    assert entry.object_id in {str(pk) for pk in object_ids}
    assert entry.actor_id == User.objects.get(login=MANAGER_LOGIN).pk
    assert entry.role == "manager"


def test_create_is_audited(manager: APIClient) -> None:
    r, entries = written_by(lambda: manager.post(URL, template_body("T1"), format="json"))
    assert r.status_code == 201, r.content
    (entry,) = entries
    assert_entry(entry, "template.create", r.json()["id"])


def test_update_is_audited(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    _, entries = written_by(lambda: save(manager, draft, title="Yangi nom"))
    (entry,) = entries
    assert_entry(entry, "template.update", draft["id"])


def test_publish_is_audited(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    _, entries = written_by(lambda: publish(manager, draft["id"]))
    (entry,) = entries
    assert_entry(entry, "template.publish", draft["id"])


def test_publish_of_the_next_version_also_audits_the_archived_one(manager: APIClient) -> None:
    v1 = create_published(manager, "T1")
    draft = new_version(manager, v1["id"])
    _, entries = written_by(lambda: publish(manager, draft["id"]))
    assert sorted((entry.action, entry.object_id) for entry in entries) == [
        ("template.archive", str(v1["id"])),
        ("template.publish", str(draft["id"])),
    ]
    for entry in entries:
        assert_entry(entry, entry.action, v1["id"], draft["id"])


def test_archive_is_audited(manager: APIClient) -> None:
    published = create_published(manager, "T1")
    _, entries = written_by(lambda: archive(manager, published["id"]))
    (entry,) = entries
    assert_entry(entry, "template.archive", published["id"])


def test_new_version_is_audited_once(manager: APIClient) -> None:
    published = create_published(manager, "T1")
    draft, entries = written_by(lambda: new_version(manager, published["id"]))
    (entry,) = entries
    # spetsifikatsiya `object_id` yangi qoralamami yoki manba versiyami ekanini aytmaydi — ikkalasi ham qabul qilinadi
    assert_entry(entry, "template.new_version", draft["id"], published["id"])

    # mavjud qoralama qaytganda (200) — yangi yozuv yo'q
    r, entries = written_by(lambda: manager.post(url_of(published["id"], "new-version")))
    assert r.status_code == 200 and entries == []


def test_duplicate_is_audited(manager: APIClient) -> None:
    source = create_published(manager, "T1")
    r, entries = written_by(lambda: manager.post(url_of(source["id"], "duplicate"), {"code": "T2", "title": "Nusxa"}, format="json"))
    assert r.status_code == 201, r.content
    (entry,) = entries
    # `object_id`: yangi nusxa yoki manba — spetsifikatsiya aniqlashtirmagan
    assert_entry(entry, "template.duplicate", r.json()["id"], source["id"])


def test_delete_is_audited(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    r, entries = written_by(lambda: manager.delete(url_of(draft["id"])))
    assert r.status_code == 204, r.content
    (entry,) = entries
    assert_entry(entry, "template.delete", draft["id"])


def test_reads_are_not_audited(manager: APIClient, world: World) -> None:
    before = state()
    for name in ("list", "detail", "precheck"):
        assert call(manager, name, world).status_code == 200
    assert state() == before


# ───────────── audit: rad etilgan amal yozuv qoldirmaydi ─────────────

Rejected = Callable[[APIClient, World], Any]

REJECTED: list[tuple[str, Rejected, int]] = [
    ("create-bad-code", lambda c, w: c.post(URL, template_body("yomon kod"), format="json"), 400),
    ("create-taken-code", lambda c, w: c.post(URL, template_body("T1"), format="json"), 400),
    ("create-read-only-key", lambda c, w: c.post(URL, {**template_body("T5"), "status": "published"}, format="json"), 400),
    ("create-broken-structure", lambda c, w: c.post(URL, template_body("T5", columns=[{"label": "A"}]), format="json"), 400),
    ("save-without-revision", lambda c, w: patch(c, w.draft["id"], {"title": "Yangi nom"}), 400),
    ("save-unknown-key", lambda c, w: patch(c, w.draft["id"], {"revision": 1, "nomalum": 1}), 400),
    ("save-taken-code", lambda c, w: patch(c, w.draft["id"], {"revision": 1, "code": "T2"}), 400),
    ("save-stale-revision", lambda c, w: patch(c, w.draft["id"], {"revision": 99, "title": "Yangi nom"}), 409),
    ("save-published", lambda c, w: patch(c, w.published["id"], {"revision": w.published["revision"], "title": "Yangi nom"}), 409),
    ("publish-published", lambda c, w: c.post(url_of(w.published["id"], "publish")), 409),
    ("publish-stale-revision", lambda c, w: c.post(url_of(w.draft["id"], "publish"), {"revision": 99}, format="json"), 409),
    ("publish-with-precheck-errors", lambda c, w: c.post(url_of(w.broken["id"], "publish")), 409),
    ("archive-draft", lambda c, w: c.post(url_of(w.draft["id"], "archive")), 409),
    ("delete-published", lambda c, w: c.delete(url_of(w.published["id"])), 409),
    (
        "duplicate-taken-code",
        lambda c, w: c.post(url_of(w.published["id"], "duplicate"), {"code": "T1", "title": "Nusxa"}, format="json"),
        400,
    ),
    ("duplicate-without-title", lambda c, w: c.post(url_of(w.published["id"], "duplicate"), {"code": "T4"}, format="json"), 400),
    ("list-bad-filter", lambda c, w: c.get(f"{URL}?status=yoq"), 400),
    ("detail-missing", lambda c, w: c.get(url_of(MISSING_ID)), 404),
    ("delete-missing", lambda c, w: c.delete(url_of(MISSING_ID)), 404),
    ("publish-missing", lambda c, w: c.post(url_of(MISSING_ID, "publish")), 404),
]


@pytest.mark.parametrize(("rejected", "status"), [pytest.param(fn, status, id=name) for name, fn, status in REJECTED])
def test_rejected_request_changes_nothing_and_is_not_audited(manager: APIClient, world: World, rejected: Rejected, status: int) -> None:
    before = state()
    r = rejected(manager, world)
    assert r.status_code == status, r.content
    assert state() == before
