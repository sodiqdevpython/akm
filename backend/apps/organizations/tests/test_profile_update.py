"""`PATCH /api/organizations/<id>` — profilni o'zgartirish: kim, nimani, qanday.

Spetsifikatsiya: DRF-BACKEND-REJA.md 2.3 («Tashkilot profili»: AKM — o'ziniki, moderatsiya bilan; boshqaruvchi —
to'g'ridan-to'g'ri; rahbar — yo'q), 4.2 («AKM faqat `profile.*` maydonlarini o'zgartira oladi»), 6-bo'lim
(2, 3, 26-invariantlar), 1-bo'lim (`version` — optimistik qulf → 409), 4.0 (har bir o'zgartiruvchi amal auditga).
Moderatsiya so'rovining keyingi taqdiri — `test_moderation.py`.
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.core.models import AuditLog, User
from apps.organizations.models import MobilePoint, Organization, OrganizationPhoto, ProfileChangeRequest

from .utils import ORG_TYPE, REQUEST_TYPE, Tree, card, client_as, patch_org, version_of

pytestmark = pytest.mark.django_db

FORBIDDEN = {"detail": "Bu amal uchun ruxsat yo'q", "code": "permission_denied"}
PHONE = {"profile": {"director": {"phone": "+998 (69) 555-01-01"}}}


def updates(org: Organization) -> list[AuditLog]:
    return list(AuditLog.objects.filter(object_type=ORG_TYPE, object_id=str(org.pk)).order_by("id"))


# ───────────── boshqaruvchi: to'g'ridan-to'g'ri saqlaydi ─────────────


def test_manager_saves_directly_without_moderation(manager: APIClient, tree: Tree) -> None:
    r = patch_org(
        manager,
        tree.kosonsoy,
        {"profile": {"director": {"fullName": "Aziz Karimov", "phone": "+998 (69) 555-01-01"}, "population": 215_000}},
    )
    assert r.status_code == 200, r.content
    assert r["Cache-Control"] == "no-store"
    body = r.json()
    assert set(body) == {"organization", "request"}
    assert body["request"] is None
    org = body["organization"]
    assert org["profile"]["director"]["fullName"] == "Aziz Karimov"
    assert org["profile"]["director"]["phone"] == "+998 (69) 555-01-01"
    assert org["profile"]["population"] == 215_000
    assert org["version"] == 2
    assert card(manager, tree.kosonsoy)["profile"]["population"] == 215_000
    assert not ProfileChangeRequest.objects.exists()


def test_manager_can_change_name_short_name_and_type(manager: APIClient, tree: Tree) -> None:
    r = patch_org(manager, tree.kosonsoy, {"name": "Kosonsoy shahar AKM", "shortName": "Kosonsoy SHAKM", "type": "Shahar AKM"})
    assert r.status_code == 200, r.content
    org = r.json()["organization"]
    assert (org["name"], org["shortName"], org["type"]) == ("Kosonsoy shahar AKM", "Kosonsoy SHAKM", "Shahar AKM")


@pytest.mark.parametrize(("org", "type_"), [("kosonsoy", "Viloyat AKM"), ("namangan", "Tuman AKM"), ("kosonsoy", "Milliy kutubxona")])
def test_type_must_match_level(manager: APIClient, tree: Tree, org: str, type_: str) -> None:
    r = patch_org(manager, getattr(tree, org), {"type": type_})
    assert r.status_code == 400
    assert "type" in r.json()["errors"]


def test_patch_is_partial(manager: APIClient, tree: Tree) -> None:
    patch_org(manager, tree.kosonsoy, {"profile": {"director": {"fullName": "Aziz Karimov", "position": "Direktor"}, "stir": "301234567"}})
    r = patch_org(manager, tree.kosonsoy, PHONE)
    profile = r.json()["organization"]["profile"]
    assert profile["director"] == {
        "fullName": "Aziz Karimov",
        "position": "Direktor",
        "photoUrl": None,
        "phone": "+998 (69) 555-01-01",
        "email": None,
        "appointedAt": None,
    }
    assert profile["stir"] == "301234567"


def test_optional_fields_can_be_cleared(manager: APIClient, tree: Tree) -> None:
    patch_org(
        manager,
        tree.kosonsoy,
        {"profile": {"stir": "301234567", "contacts": {"email": "a@akm.uz"}, "location": {"lat": 41.0, "lng": 71.5}, "population": 5}},
    )
    r = patch_org(manager, tree.kosonsoy, {"profile": {"stir": None, "contacts": {"email": ""}, "location": None, "population": None}})
    assert r.status_code == 200, r.content
    profile = r.json()["organization"]["profile"]
    assert (profile["stir"], profile["contacts"]["email"], profile["location"], profile["population"]) == (None, None, None, None)


def test_lists_are_replaced_as_a_whole(manager: APIClient, tree: Tree) -> None:
    week = [{"day": d, "open": "09:00", "close": "18:00"} for d in ("Du", "Se", "Ch", "Pa", "Ju")]
    patch_org(
        manager, tree.kosonsoy, {"profile": {"workingHours": week, "contacts": {"phones": ["+998 (69) 555-01-01", "+998 (69) 555-02-02"]}}}
    )
    r = patch_org(
        manager,
        tree.kosonsoy,
        {"profile": {"workingHours": [{"day": "Sh", "open": "09:00", "close": "15:00"}], "contacts": {"phones": ["+998 (69) 555-03-03"]}}},
    )
    profile = r.json()["organization"]["profile"]
    assert profile["workingHours"] == [{"day": "Sh", "open": "09:00", "close": "15:00"}]
    assert profile["contacts"]["phones"] == ["+998 (69) 555-03-03"]


def test_photos_and_mobile_points_are_added_updated_and_removed(manager: APIClient, tree: Tree) -> None:
    r = patch_org(
        manager,
        tree.kosonsoy,
        {
            "profile": {
                "photos": [
                    {"url": "/media/bino.jpg", "caption": "Bino", "kind": "exterior", "isMain": True},
                    {"url": "https://cdn.akm.uz/zal.jpg", "caption": "O'quv zali", "kind": "hall"},
                ],
                "mobilePoints": [
                    {"name": "Mahalla punkti", "address": "Bog'ishamol MFY", "kind": "ko'chma punkt"},
                    {"name": "Maktab filiali", "kind": "filial"},
                ],
            }
        },
    )
    assert r.status_code == 200, r.content
    profile = r.json()["organization"]["profile"]
    first, second = profile["photos"]
    assert (first["caption"], first["isMain"], second["kind"], second["isMain"]) == ("Bino", True, "hall", False)
    point, branch = profile["mobilePoints"]
    assert (branch["name"], branch["address"], branch["kind"]) == ("Maktab filiali", "", "filial")

    # birinchisi tahrirlanadi (id bo'yicha), ikkinchisi olib tashlanadi, uchinchisi qo'shiladi
    r = patch_org(
        manager,
        tree.kosonsoy,
        {
            "profile": {
                "photos": [
                    {"id": first["id"], "url": "/media/bino.jpg", "caption": "Bino (yangi)", "kind": "exterior", "isMain": False},
                    {"url": "/media/abonement.jpg", "caption": "Abonement", "kind": "interior", "isMain": True},
                ],
                "mobilePoints": [{"id": point["id"], "name": "Mahalla punkti", "address": "Yangi manzil", "kind": "ko'chma punkt"}],
            }
        },
    )
    assert r.status_code == 200, r.content
    profile = r.json()["organization"]["profile"]
    kept, added = profile["photos"]
    assert (kept["id"], kept["caption"], kept["isMain"]) == (first["id"], "Bino (yangi)", False)
    assert added["id"] not in (first["id"], second["id"]) and added["isMain"] is True
    assert profile["mobilePoints"] == [{"id": point["id"], "name": "Mahalla punkti", "address": "Yangi manzil", "kind": "ko'chma punkt"}]

    # hech narsa jismonan o'chirilmaydi: olib tashlangan yozuvlar bazada belgilangan holda qoladi
    assert OrganizationPhoto.objects.filter(organization=tree.kosonsoy).count() == 3
    assert OrganizationPhoto.objects.get(pk=second["id"]).removed_at is not None
    assert MobilePoint.objects.filter(organization=tree.kosonsoy).count() == 2
    assert MobilePoint.objects.get(pk=branch["id"]).removed_at is not None


def test_photo_of_another_organization_cannot_be_referenced(manager: APIClient, tree: Tree) -> None:
    r = patch_org(manager, tree.chust, {"profile": {"photos": [{"url": "/media/chust.jpg", "kind": "exterior"}]}})
    foreign = r.json()["organization"]["profile"]["photos"][0]["id"]
    r = patch_org(manager, tree.kosonsoy, {"profile": {"photos": [{"id": foreign, "url": "/media/x.jpg", "kind": "exterior"}]}})
    assert r.status_code == 400
    assert OrganizationPhoto.objects.get(pk=foreign).organization_id == tree.chust.pk
    assert card(manager, tree.chust)["profile"]["photos"][0]["url"] == "/media/chust.jpg"


def test_patch_with_same_values_changes_nothing(manager: APIClient, tree: Tree) -> None:
    assert patch_org(manager, tree.kosonsoy, PHONE).status_code == 200
    audit_before = AuditLog.objects.count()
    r = patch_org(manager, tree.kosonsoy, PHONE)
    assert r.status_code == 200
    assert r.json()["organization"]["version"] == 2
    assert version_of(tree.kosonsoy) == 2
    assert AuditLog.objects.count() == audit_before


def test_manager_update_is_audited(manager: APIClient, tree: Tree) -> None:
    patch_org(manager, tree.kosonsoy, {"shortName": "Kosonsoy AKM", "profile": {"director": {"phone": "+998 (69) 555-01-01"}}})
    (entry,) = updates(tree.kosonsoy)
    assert entry.action == "organization.update"
    assert (entry.actor_id, entry.role) == (User.objects.get(login="boshqaruvchi").pk, "manager")
    assert entry.before == {"shortName": "Kosonsoy TAKM", "profile.director.phone": None}
    assert entry.after == {"shortName": "Kosonsoy AKM", "profile.director.phone": "+998 (69) 555-01-01"}
    assert entry.ip


# ───────────── tekshiruv (400) ─────────────

BAD_BODIES: list[tuple[dict[str, Any], str]] = [
    ({"profile": {"stir": "12345"}}, "stir"),
    ({"profile": {"stir": "30123456A"}}, "stir"),
    ({"profile": {"foundedYear": 1500}}, "foundedYear"),
    ({"profile": {"foundedYear": 2999}}, "foundedYear"),
    ({"profile": {"population": -1}}, "population"),
    ({"profile": {"population": "ko'p"}}, "population"),
    ({"profile": {"director": {"email": "xato-pochta"}}}, "director"),
    ({"profile": {"director": {"phone": "12345"}}}, "director"),
    ({"profile": {"director": {"appointedAt": "kecha"}}}, "director"),
    ({"profile": {"director": {"fullName": "x" * 500}}}, "director"),
    ({"profile": {"contacts": {"phones": ["12345"]}}}, "contacts"),
    ({"profile": {"contacts": {"phones": "+998 (69) 555-01-01"}}}, "contacts"),
    ({"profile": {"contacts": {"phones": ["+998 (69) 555-01-01"] * 11}}}, "contacts"),
    ({"profile": {"contacts": {"email": "xato"}}}, "contacts"),
    ({"profile": {"contacts": {"website": "akm.uz"}}}, "contacts"),
    ({"profile": {"social": {"telegramChannel": "t.me/kanal"}}}, "social"),
    ({"profile": {"social": {"tiktok": "https://tiktok.com/@akm"}}}, "social"),
    ({"profile": {"social": {"website": "javascript:alert(1)"}}}, "social"),
    ({"profile": {"location": {"lat": 100, "lng": 60}}}, "location"),
    ({"profile": {"location": {"lat": 41.0}}}, "location"),
    ({"profile": {"workingHours": [{"day": "Xx", "open": "09:00", "close": "18:00"}]}}, "workingHours"),
    ({"profile": {"workingHours": [{"day": "Du", "open": "25:00", "close": "18:00"}]}}, "workingHours"),
    ({"profile": {"workingHours": [{"day": "Du", "open": "18:00", "close": "09:00"}]}}, "workingHours"),
    ({"profile": {"workingHours": [{"day": "Du", "open": "09:00", "close": None}]}}, "workingHours"),
    ({"profile": {"workingHours": [{"day": "Du", "open": "09:00", "close": "18:00"}] * 2}}, "workingHours"),
    ({"profile": {"photos": [{"url": "/media/a.jpg", "kind": "selfie"}]}}, "photos"),
    ({"profile": {"photos": [{"url": "javascript:alert(1)", "kind": "exterior"}]}}, "photos"),
    ({"profile": {"photos": [{"kind": "exterior"}]}}, "photos"),
    ({"profile": {"photos": [{"url": f"/media/{i}.jpg", "kind": "hall"} for i in range(11)]}}, "photos"),
    (
        {
            "profile": {
                "photos": [{"url": "/media/a.jpg", "kind": "hall", "isMain": True}, {"url": "/media/b.jpg", "kind": "hall", "isMain": True}]
            }
        },
        "photos",
    ),
    ({"profile": {"photos": [{"id": 99999999, "url": "/media/a.jpg", "kind": "hall"}]}}, "photos"),
    ({"profile": {"mobilePoints": [{"name": "Punkt", "kind": "avtobus"}]}}, "mobilePoints"),
    ({"profile": {"mobilePoints": [{"name": "", "kind": "filial"}]}}, "mobilePoints"),
    ({"profile": {"building": {"seats": -5}}}, "building"),
    ({"profile": {"building": {"wifi": "bor"}}}, "building"),
    ({"profile": {"directorHistory": [{"fullName": "Kimdir", "from": "2020-13-45", "to": None}]}}, "directorHistory"),
    ({"profile": {"salary": 1000}}, "salary"),
    ({"profile": "direktor"}, "profile"),
    ({"profile": {"director": {"fullName": None}}}, "director"),
]


@pytest.mark.parametrize(("body", "field"), BAD_BODIES)
def test_invalid_profile_is_rejected_and_nothing_is_saved(manager: APIClient, tree: Tree, body: dict[str, Any], field: str) -> None:
    before = card(manager, tree.kosonsoy)
    r = patch_org(manager, tree.kosonsoy, body)
    assert r.status_code == 400, (body, r.content)
    error = r.json()
    assert error["code"] == "validation_error" and error["detail"]
    errors = error["errors"]
    assert field in errors or field in errors.get("profile", {}), errors
    assert card(manager, tree.kosonsoy) == before
    assert updates(tree.kosonsoy) == []


@pytest.mark.parametrize("field", ["status", "level", "parentId", "regionId", "id", "code", "history", "restricted", "nimadir"])
def test_registry_fields_cannot_be_patched_by_anyone(manager: APIClient, tree: Tree, field: str) -> None:
    """Holat, daraja va hudud — alohida amallar orqali (arxivlash, ko'chirish); PATCH ularni jim o'tkazib yubormaydi."""
    r = patch_org(manager, tree.kosonsoy, {field: "archived", "profile": {"population": 10}})
    assert r.status_code == 400, r.content
    assert field in r.json()["errors"]
    fresh = Organization.objects.get(pk=tree.kosonsoy.pk)
    assert (fresh.status, fresh.level, fresh.parent_id, fresh.region_id, fresh.population, fresh.version) == (
        "active",
        "district",
        tree.namangan.pk,
        tree.nm.pk,
        None,
        1,
    )


def test_validation_messages_are_in_uzbek(manager: APIClient, tree: Tree) -> None:
    r = patch_org(manager, tree.kosonsoy, {"profile": {"stir": "12345", "contacts": {"phones": ["12345"]}}})
    errors = r.json()["errors"]["profile"]
    assert errors["stir"] == ["STIR 9 ta raqamdan iborat bo'lishi kerak"]
    assert "+998" in str(errors["contacts"])


# ───────────── optimistik qulf (26-invariant) ─────────────


@pytest.mark.parametrize(
    "body", [{"profile": {"population": 10}}, {"version": "abc", "profile": {"population": 10}}, {"version": 0}, {"version": None}]
)
def test_version_is_required(manager: APIClient, tree: Tree, body: dict[str, Any]) -> None:
    r = manager.patch(f"/api/organizations/{tree.kosonsoy.pk}", body, format="json")
    assert r.status_code == 400, r.content
    assert "version" in r.json()["errors"]
    assert version_of(tree.kosonsoy) == 1


def test_second_writer_gets_409_and_first_writers_data_survives(manager: APIClient, tree: Tree) -> None:
    other = client_as("ikkinchi", ["manager"])
    seen = card(manager, tree.kosonsoy)["version"]
    assert card(other, tree.kosonsoy)["version"] == seen

    assert patch_org(manager, tree.kosonsoy, {"profile": {"director": {"fullName": "Birinchi yozgan"}}}, version=seen).status_code == 200
    r = patch_org(other, tree.kosonsoy, {"profile": {"director": {"fullName": "Ikkinchi yozgan"}, "population": 7}}, version=seen)
    assert r.status_code == 409
    assert r.json()["code"] == "conflict" and "o'zgartirilgan" in r.json()["detail"]

    fresh = card(manager, tree.kosonsoy)
    assert (fresh["profile"]["director"]["fullName"], fresh["profile"]["population"], fresh["version"]) == (
        "Birinchi yozgan",
        None,
        seen + 1,
    )
    assert len(updates(tree.kosonsoy)) == 1
    # yangi versiya bilan qayta urinish o'tadi
    assert patch_org(other, tree.kosonsoy, {"profile": {"director": {"fullName": "Ikkinchi yozgan"}}}, version=seen + 1).status_code == 200


def test_stale_version_conflict_also_protects_child_lists(manager: APIClient, tree: Tree) -> None:
    patch_org(manager, tree.kosonsoy, PHONE)
    r = patch_org(manager, tree.kosonsoy, {"profile": {"photos": [{"url": "/media/a.jpg", "kind": "hall"}]}}, version=1)
    assert r.status_code == 409
    assert not OrganizationPhoto.objects.exists()


# ───────────── AKM: o'ziniki, faqat profile.*, moderatsiya orqali ─────────────


def test_akm_change_becomes_a_moderation_request_and_profile_stays(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    r = patch_org(district_akm, tree.kosonsoy, {"profile": {"director": {"phone": "+998 (69) 555-01-01"}, "population": 215_000}})
    assert r.status_code == 200, r.content
    body = r.json()
    request = body["request"]
    assert set(request) == {"id", "orgId", "status", "changes", "requestedBy", "requestedAt", "decidedBy", "decidedAt", "note", "version"}
    assert (request["orgId"], request["status"], request["decidedBy"], request["decidedAt"], request["note"]) == (
        tree.kosonsoy.pk,
        "pending",
        None,
        None,
        "",
    )
    author = User.objects.get(login="kosonsoy")
    assert request["requestedBy"] == {"id": author.pk, "fullName": author.full_name}
    assert request["requestedAt"]
    assert {c["field"]: (c["from"], c["to"]) for c in request["changes"]} == {
        "profile.director.phone": (None, "+998 (69) 555-01-01"),
        "profile.population": (None, 215_000),
    }
    # profil o'zgarmagan — boshqaruvchi tasdiqlamaguncha
    for viewer in (district_akm, manager):
        org = card(viewer, tree.kosonsoy)
        assert (org["profile"]["director"]["phone"], org["profile"]["population"], org["version"]) == (None, None, 1)
    assert body["organization"]["profile"]["population"] is None
    assert ProfileChangeRequest.objects.filter(organization=tree.kosonsoy, status="pending").count() == 1


def test_region_akm_changes_own_profile_through_moderation_too(region_akm: APIClient, tree: Tree) -> None:
    r = patch_org(region_akm, tree.namangan, PHONE)
    assert r.status_code == 200, r.content
    assert r.json()["request"]["status"] == "pending"
    assert card(region_akm, tree.namangan)["profile"]["director"]["phone"] is None


@pytest.mark.parametrize(
    "body", [{"name": "Yangi nom"}, {"shortName": "Yangi"}, {"type": "Shahar AKM"}, {"name": "Yangi nom", "profile": {"population": 10}}]
)
def test_akm_can_change_only_profile_fields(district_akm: APIClient, tree: Tree, body: dict[str, Any]) -> None:
    r = patch_org(district_akm, tree.kosonsoy, body)
    assert r.status_code == 403, r.content
    assert r.json()["code"] == "permission_denied"
    fresh = Organization.objects.get(pk=tree.kosonsoy.pk)
    assert (fresh.name, fresh.short_name, fresh.type, fresh.version) == (
        "Kosonsoy tuman axborot-kutubxona markazi",
        "Kosonsoy TAKM",
        "Tuman AKM",
        1,
    )
    assert not ProfileChangeRequest.objects.exists()


@pytest.mark.parametrize(
    ("viewer", "target"),
    [
        ("district_akm", "chust"),  # o'z viloyatidagi boshqa tuman
        ("district_akm", "namangan"),  # o'z viloyat AKMi
        ("district_akm", "kogon"),  # boshqa viloyat
        ("district_akm", "national"),
        ("region_akm", "kosonsoy"),  # o'z tumani — faqat o'qiydi (2-invariant)
        ("region_akm", "chust"),
        ("region_akm", "buxoro"),
        ("region_akm", "kogon"),
        ("leader", "kosonsoy"),  # rahbar hech narsani o'zgartirmaydi (3-invariant)
        ("leader", "namangan"),
        ("leader", "national"),
    ],
)
def test_profile_of_someone_else_cannot_be_changed(request: pytest.FixtureRequest, tree: Tree, viewer: str, target: str) -> None:
    org = getattr(tree, target)
    r = patch_org(request.getfixturevalue(viewer), org, {"profile": {"director": {"fullName": "Begona"}}})
    assert r.status_code == 403, r.content
    assert r.json() == FORBIDDEN
    assert version_of(org) == 1
    assert not ProfileChangeRequest.objects.exists()
    assert not AuditLog.objects.filter(action__startswith="organization.").exists()
    assert not AuditLog.objects.filter(action__startswith="profile_request.").exists()


def test_akm_without_organization_cannot_change_anything(tree: Tree) -> None:
    r = patch_org(client_as("yetim", ["akm"]), tree.kosonsoy, PHONE)
    assert r.status_code == 403


def test_multi_role_user_edits_by_selected_role(tree: Tree) -> None:
    client = client_as("ikki", ["akm", "manager", "leader"], tree.kosonsoy, role="leader")
    assert patch_org(client, tree.kosonsoy, PHONE).status_code == 403
    client.post("/api/auth/role", {"role": "akm"}, format="json")
    assert patch_org(client, tree.kosonsoy, PHONE).json()["request"]["status"] == "pending"
    assert patch_org(client, tree.chust, PHONE).status_code == 403
    client.post("/api/auth/role", {"role": "manager"}, format="json")
    r = patch_org(client, tree.chust, PHONE)
    assert r.status_code == 200 and r.json()["request"] is None
    assert r.json()["organization"]["profile"]["director"]["phone"] == "+998 (69) 555-01-01"


def test_patch_missing_organization_is_404(manager: APIClient, district_akm: APIClient, tree: Tree) -> None:
    for client in (manager, district_akm):
        r = client.patch("/api/organizations/99999999", {"version": 1, "profile": {"population": 1}}, format="json")
        assert r.status_code == 404


def test_patch_requires_login(tree: Tree) -> None:
    r = APIClient().patch(f"/api/organizations/{tree.kosonsoy.pk}", {"version": 1, "profile": {"population": 1}}, format="json")
    assert r.status_code == 401
    assert version_of(tree.kosonsoy) == 1


def test_akm_request_is_validated_like_a_direct_save(district_akm: APIClient, tree: Tree) -> None:
    r = patch_org(district_akm, tree.kosonsoy, {"profile": {"stir": "12345"}})
    assert r.status_code == 400
    assert not ProfileChangeRequest.objects.exists()


def test_akm_request_with_stale_version_is_a_conflict(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    patch_org(manager, tree.kosonsoy, {"profile": {"director": {"fullName": "Aziz Karimov"}}})
    r = patch_org(district_akm, tree.kosonsoy, PHONE, version=1)
    assert r.status_code == 409 and r.json()["code"] == "conflict"
    assert not ProfileChangeRequest.objects.exists()


def test_akm_patch_without_real_changes_creates_no_request(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    patch_org(manager, tree.kosonsoy, PHONE)
    r = patch_org(district_akm, tree.kosonsoy, PHONE)
    assert r.status_code == 200
    assert r.json()["request"] is None
    assert not ProfileChangeRequest.objects.exists()


def test_akm_request_is_audited(district_akm: APIClient, tree: Tree) -> None:
    request_id = patch_org(district_akm, tree.kosonsoy, PHONE).json()["request"]["id"]
    (entry,) = AuditLog.objects.filter(action__startswith="profile_request.")
    assert entry.action == "profile_request.create"
    assert (entry.object_type, entry.object_id, entry.role) == (REQUEST_TYPE, str(request_id), "akm")
    assert entry.actor_id == User.objects.get(login="kosonsoy").pk
    assert entry.after["orgId"] == tree.kosonsoy.pk
    assert entry.after["changes"] == {"profile.director.phone": "+998 (69) 555-01-01"}
    # tashkilotning o'zi o'zgarmagan — unga audit yozuvi yo'q
    assert updates(tree.kosonsoy) == []


@pytest.mark.parametrize("method", ["put", "delete", "post"])
def test_organization_has_no_put_post_or_delete(manager: APIClient, tree: Tree, method: str) -> None:
    r = getattr(manager, method)(f"/api/organizations/{tree.kosonsoy.pk}", {"version": 1}, format="json")
    assert r.status_code == 405
    assert Organization.objects.filter(pk=tree.kosonsoy.pk).exists()
