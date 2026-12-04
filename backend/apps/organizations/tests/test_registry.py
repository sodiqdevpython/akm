"""Tashkilotlar reestri: yaratish, arxivlash / faollashtirish, boshqa hududga ko'chirish — faqat boshqaruvchi.

Spetsifikatsiya: DRF-BACKEND-REJA.md 2.3 («Tashkilot yaratish, arxivlash, ko'chirish, moderatsiya qarori» — faqat
boshqaruvchi), 4.2 (tashkilot o'chirilmaydi, faqat arxivlanadi; ko'chirilganda eski hisobotlar joyida qoladi),
6-bo'lim (3, 23-invariantlar), 4.0 (audit); prototip: `services/api.ts → orgsCore.create / setStatus / move`.
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.core.models import AuditLog, User
from apps.organizations.models import Organization, Region

from .utils import ORG_TYPE, T_REGION, Tree, card, client_as, make_org

pytestmark = pytest.mark.django_db

FORBIDDEN = {"detail": "Bu amal uchun ruxsat yo'q", "code": "permission_denied"}
NOT_MANAGERS = ["district_akm", "region_akm", "leader"]


def new_district(tree: Tree, **over: Any) -> dict[str, Any]:
    body = {
        "name": "Mingbuloq tuman axborot-kutubxona markazi",
        "shortName": "Mingbuloq TAKM",
        "type": "Tuman AKM",
        "level": "district",
        "regionId": tree.nm.pk,
    }
    body.update(over)
    return {k: v for k, v in body.items() if v is not ...}


def actions(org_id: int) -> list[str]:
    return list(AuditLog.objects.filter(object_type=ORG_TYPE, object_id=str(org_id)).order_by("id").values_list("action", flat=True))


def scope_ids(client: APIClient) -> list[int]:
    return client.get("/api/auth/me").json()["scope"]["orgIds"]


# ───────────── yaratish ─────────────


def test_manager_creates_district_organization(manager: APIClient, region_akm: APIClient, tree: Tree) -> None:
    r = manager.post("/api/organizations", new_district(tree), format="json")
    assert r.status_code == 201, r.content
    assert r["Cache-Control"] == "no-store"
    org = r.json()
    assert (org["name"], org["shortName"], org["type"], org["level"]) == (
        "Mingbuloq tuman axborot-kutubxona markazi",
        "Mingbuloq TAKM",
        "Tuman AKM",
        "district",
    )
    # ota tashkilot — shu hududning viloyat AKMi (o'zi aniqlanadi)
    assert (org["regionId"], org["parentId"], org["status"], org["version"], org["restricted"]) == (
        tree.nm.pk,
        tree.namangan.pk,
        "active",
        1,
        False,
    )
    assert org["profile"]["fullName"] == "Mingbuloq tuman axborot-kutubxona markazi"
    assert org["profile"]["address"]["region"] == "Namangan viloyati"

    assert card(manager, Organization.objects.get(pk=org["id"]))["name"] == org["name"]
    assert org["id"] in {o["id"] for o in manager.get("/api/organizations").json()["results"]}
    # yangi tuman darhol viloyat AKM qamroviga kiradi
    assert org["id"] in scope_ids(region_akm)

    entry = AuditLog.objects.get(action="organization.create")
    assert (entry.object_type, entry.object_id, entry.role) == (ORG_TYPE, str(org["id"]), "manager")
    assert entry.actor_id == User.objects.get(login="boshqaruvchi").pk
    assert entry.after["name"] == org["name"] and entry.after["regionId"] == tree.nm.pk and entry.after["parentId"] == tree.namangan.pk


def test_manager_creates_region_organization_under_national(manager: APIClient, tree: Tree) -> None:
    xo = Region.objects.create(code="xo", name="Xorazm viloyati", short_name="Xorazm")
    body = {
        "name": "Xorazm viloyati axborot-kutubxona markazi",
        "shortName": "Xorazm AKM",
        "type": "Viloyat AKM",
        "level": "region",
        "regionId": xo.pk,
    }
    r = manager.post("/api/organizations", body, format="json")
    assert r.status_code == 201, r.content
    assert (r.json()["parentId"], r.json()["regionId"], r.json()["level"]) == (tree.national.pk, xo.pk, "region")


def test_explicit_parent_must_be_the_region_organization(manager: APIClient, tree: Tree) -> None:
    ok = manager.post("/api/organizations", new_district(tree, parentId=tree.namangan.pk), format="json")
    assert ok.status_code == 201, ok.content
    for wrong in (tree.buxoro.pk, tree.national.pk, tree.kosonsoy.pk, 99999999):
        r = manager.post(
            "/api/organizations", new_district(tree, name="Norin tuman AKM", shortName="Norin TAKM", parentId=wrong), format="json"
        )
        assert r.status_code == 400, (wrong, r.content)
        assert "parentId" in r.json()["errors"]


@pytest.mark.parametrize(
    ("over", "field"),
    [
        ({"name": ""}, "name"),
        ({"name": ...}, "name"),
        ({"shortName": ...}, "shortName"),
        ({"name": "x" * 400}, "name"),
        ({"type": "Qishloq AKM"}, "type"),
        ({"type": "Viloyat AKM"}, "type"),  # tuman darajasiga viloyat turi
        ({"type": ...}, "type"),
        ({"level": "village"}, "level"),
        ({"level": "national", "type": "Milliy kutubxona"}, "level"),  # ikkinchi Milliy kutubxona bo'lmaydi
        ({"level": ...}, "level"),
        ({"regionId": 99999999}, "regionId"),
        ({"regionId": ...}, "regionId"),
        ({"regionId": "nm"}, "regionId"),
        ({"status": "archived"}, "status"),
        ({"profile": {"population": 5}}, "profile"),
    ],
)
def test_create_validation(manager: APIClient, tree: Tree, over: dict[str, Any], field: str) -> None:
    before = Organization.objects.count()
    r = manager.post("/api/organizations", new_district(tree, **over), format="json")
    assert r.status_code == 400, r.content
    assert r.json()["code"] == "validation_error"
    assert field in r.json()["errors"], r.json()
    assert Organization.objects.count() == before
    assert not AuditLog.objects.filter(action="organization.create").exists()


def test_region_can_have_only_one_active_region_organization(manager: APIClient, tree: Tree) -> None:
    body = {
        "name": "Namangan viloyati AKM (yangi)",
        "shortName": "Namangan AKM",
        "type": "Viloyat AKM",
        "level": "region",
        "regionId": tree.nm.pk,
    }
    r = manager.post("/api/organizations", body, format="json")
    assert r.status_code == 400
    assert "regionId" in r.json()["errors"]


def test_district_needs_an_active_region_organization(manager: APIClient, tree: Tree) -> None:
    # Toshkent shahrida (daraxtda) viloyat darajasidagi AKM yo'q
    r = manager.post("/api/organizations", new_district(tree, regionId=tree.ts.pk), format="json")
    assert r.status_code == 400
    assert "regionId" in r.json()["errors"]


@pytest.mark.parametrize("viewer", NOT_MANAGERS)
def test_only_manager_creates(request: pytest.FixtureRequest, tree: Tree, viewer: str) -> None:
    before = Organization.objects.count()
    r = request.getfixturevalue(viewer).post("/api/organizations", new_district(tree), format="json")
    assert r.status_code == 403 and r.json() == FORBIDDEN
    assert Organization.objects.count() == before


# ───────────── arxivlash va faollashtirish (o'chirish yo'q) ─────────────


def test_archive_keeps_the_organization(manager: APIClient, district_akm: APIClient, tree: Tree) -> None:
    r = manager.post(f"/api/organizations/{tree.kosonsoy.pk}/archive")
    assert r.status_code == 200, r.content
    assert r["Cache-Control"] == "no-store"
    assert (r.json()["status"], r.json()["version"]) == ("archived", 2)

    fresh = Organization.objects.get(pk=tree.kosonsoy.pk)
    assert fresh.status == "archived"
    # o'chirilmagan: karta ochiladi, ro'yxatda (holati bilan) turadi, o'z foydalanuvchisi ham ko'radi
    assert card(manager, tree.kosonsoy)["status"] == "archived"
    assert card(district_akm, tree.kosonsoy)["status"] == "archived"
    assert tree.kosonsoy.pk in {o["id"] for o in manager.get("/api/organizations").json()["results"]}
    assert Organization.objects.count() == len(tree.all())

    (entry,) = AuditLog.objects.filter(action="organization.archive")
    assert (entry.object_id, entry.before, entry.after, entry.role) == (
        str(tree.kosonsoy.pk),
        {"status": "active"},
        {"status": "archived"},
        "manager",
    )


def test_archive_and_activate_are_idempotent(manager: APIClient, tree: Tree) -> None:
    url = f"/api/organizations/{tree.kosonsoy.pk}"
    assert manager.post(f"{url}/activate").json()["version"] == 1  # allaqachon faol
    assert manager.post(f"{url}/archive").json()["version"] == 2
    again = manager.post(f"{url}/archive")
    assert again.status_code == 200 and (again.json()["status"], again.json()["version"]) == ("archived", 2)
    assert actions(tree.kosonsoy.pk) == ["organization.archive"]


def test_activate_restores_archived_organization(manager: APIClient, tree: Tree) -> None:
    manager.post(f"/api/organizations/{tree.kosonsoy.pk}/archive")
    r = manager.post(f"/api/organizations/{tree.kosonsoy.pk}/activate")
    assert r.status_code == 200, r.content
    assert (r.json()["status"], r.json()["version"]) == ("active", 3)
    assert actions(tree.kosonsoy.pk) == ["organization.archive", "organization.activate"]
    entry = AuditLog.objects.get(action="organization.activate")
    assert (entry.before, entry.after) == ({"status": "archived"}, {"status": "active"})


def test_region_organization_with_active_districts_cannot_be_archived(manager: APIClient, tree: Tree) -> None:
    r = manager.post(f"/api/organizations/{tree.namangan.pk}/archive")
    assert r.status_code == 409, r.content
    assert r.json()["code"] == "invalid_state" and r.json()["detail"]
    assert Organization.objects.get(pk=tree.namangan.pk).status == "active"

    for district in (tree.kosonsoy, tree.chust):
        assert manager.post(f"/api/organizations/{district.pk}/archive").status_code == 200
    assert manager.post(f"/api/organizations/{tree.namangan.pk}/archive").status_code == 200
    # ota arxivda turganda tumanni qayta faollashtirib bo'lmaydi
    r = manager.post(f"/api/organizations/{tree.kosonsoy.pk}/activate")
    assert r.status_code == 409 and r.json()["code"] == "invalid_state"
    assert manager.post(f"/api/organizations/{tree.namangan.pk}/activate").status_code == 200
    assert manager.post(f"/api/organizations/{tree.kosonsoy.pk}/activate").status_code == 200


def test_national_library_cannot_be_archived(manager: APIClient, tree: Tree) -> None:
    r = manager.post(f"/api/organizations/{tree.national.pk}/archive")
    assert r.status_code == 409 and r.json()["code"] == "invalid_state"
    assert Organization.objects.get(pk=tree.national.pk).status == "active"


def test_second_region_organization_cannot_be_activated(manager: APIClient, tree: Tree) -> None:
    old = make_org("Namangan viloyati AKM (eski)", "Namangan eski", T_REGION, "region", tree.nm, tree.national, status="archived")
    r = manager.post(f"/api/organizations/{old.pk}/activate")
    assert r.status_code == 409 and r.json()["code"] == "invalid_state"
    assert Organization.objects.get(pk=old.pk).status == "archived"


@pytest.mark.parametrize("viewer", NOT_MANAGERS)
@pytest.mark.parametrize("action", ["archive", "activate"])
def test_only_manager_archives_and_activates(request: pytest.FixtureRequest, tree: Tree, viewer: str, action: str) -> None:
    # o'z tashkiloti bo'lsa ham (tuman AKM — Kosonsoy)
    r = request.getfixturevalue(viewer).post(f"/api/organizations/{tree.kosonsoy.pk}/{action}")
    assert r.status_code == 403 and r.json() == FORBIDDEN
    assert Organization.objects.get(pk=tree.kosonsoy.pk).version == 1


@pytest.mark.parametrize("action", ["archive", "activate", "move"])
def test_registry_action_on_missing_organization_is_404(manager: APIClient, tree: Tree, action: str) -> None:
    r = manager.post(f"/api/organizations/99999999/{action}", {"regionId": tree.bu.pk}, format="json")
    assert r.status_code == 404


@pytest.mark.parametrize("action", ["archive", "activate", "move"])
@pytest.mark.parametrize("method", ["get", "put", "patch", "delete"])
def test_registry_actions_accept_only_post(manager: APIClient, tree: Tree, action: str, method: str) -> None:
    r = getattr(manager, method)(f"/api/organizations/{tree.kosonsoy.pk}/{action}")
    assert r.status_code == 405


def test_there_is_no_delete_api(manager: APIClient, tree: Tree) -> None:
    """23-invariant: tashkilotlar o'chirilmaydi, faqat arxivlanadi."""
    assert manager.delete(f"/api/organizations/{tree.olot.pk}").status_code == 405
    assert manager.delete("/api/organizations").status_code == 405
    assert Organization.objects.count() == len(tree.all())


# ───────────── boshqa hududga ko'chirish ─────────────


def test_move_district_to_another_region(manager: APIClient, district_akm: APIClient, region_akm: APIClient, tree: Tree) -> None:
    buxoro_akm = client_as("buxoro", ["akm"], tree.buxoro)
    assert tree.kosonsoy.pk in scope_ids(region_akm) and tree.kosonsoy.pk not in scope_ids(buxoro_akm)

    r = manager.post(f"/api/organizations/{tree.kosonsoy.pk}/move", {"regionId": tree.bu.pk}, format="json")
    assert r.status_code == 200, r.content
    assert r["Cache-Control"] == "no-store"
    org = r.json()
    assert (org["regionId"], org["parentId"], org["version"], org["status"]) == (tree.bu.pk, tree.buxoro.pk, 2, "active")
    # nomi, turi va profili o'zgarmaydi
    assert (org["name"], org["shortName"], org["type"], org["level"]) == (
        "Kosonsoy tuman axborot-kutubxona markazi",
        "Kosonsoy TAKM",
        "Tuman AKM",
        "district",
    )

    entry = AuditLog.objects.get(action="organization.move")
    assert (entry.object_id, entry.role) == (str(tree.kosonsoy.pk), "manager")
    assert entry.before == {"regionId": tree.nm.pk, "parentId": tree.namangan.pk}
    assert entry.after == {"regionId": tree.bu.pk, "parentId": tree.buxoro.pk}

    # qamrov yangi daraxtdan: eski viloyat endi ko'rmaydi, yangisi ko'radi; tumanning o'zi — o'zgarishsiz
    assert tree.kosonsoy.pk not in scope_ids(region_akm)
    assert tree.kosonsoy.pk in scope_ids(buxoro_akm)
    assert scope_ids(district_akm) == [tree.kosonsoy.pk]
    assert card(region_akm, tree.kosonsoy)["restricted"] is True
    assert card(buxoro_akm, tree.kosonsoy)["restricted"] is False
    # boshqa tashkilotlarga tegilmagan
    assert Organization.objects.get(pk=tree.chust.pk).parent_id == tree.namangan.pk
    assert Organization.objects.filter(version=1).count() == len(tree.all()) - 1


def test_move_is_visible_in_history(manager: APIClient, tree: Tree) -> None:
    manager.post(f"/api/organizations/{tree.kosonsoy.pk}/move", {"regionId": tree.bu.pk}, format="json")
    history = card(manager, tree.kosonsoy)["history"]
    region_change = next(h for h in history if h["field"] == "regionId")
    assert (region_change["from"], region_change["to"]) == (tree.nm.pk, tree.bu.pk)
    assert "ko'chirildi" in region_change["note"]


@pytest.mark.parametrize(
    ("target", "body", "status", "code"),
    [
        ("kosonsoy", {"regionId": "nm"}, 400, "validation_error"),  # allaqachon shu hududda
        ("kosonsoy", {"regionId": 99999999}, 400, "validation_error"),
        ("kosonsoy", {}, 400, "validation_error"),
        ("kosonsoy", {"regionId": "abc"}, 400, "validation_error"),
        ("kosonsoy", {"regionId": "ts"}, 400, "validation_error"),  # u hududda viloyat AKM yo'q
        ("namangan", {"regionId": "bu"}, 409, "invalid_state"),  # viloyat AKM ko'chirilmaydi
        ("national", {"regionId": "bu"}, 409, "invalid_state"),
    ],
)
def test_move_rules(manager: APIClient, tree: Tree, target: str, body: dict[str, Any], status: int, code: str) -> None:
    org = getattr(tree, target)
    payload = {k: getattr(tree, v).pk if v in ("nm", "bu", "ts") else v for k, v in body.items()}
    r = manager.post(f"/api/organizations/{org.pk}/move", payload, format="json")
    assert r.status_code == status, r.content
    assert r.json()["code"] == code
    fresh = Organization.objects.get(pk=org.pk)
    assert (fresh.region_id, fresh.parent_id, fresh.version) == (org.region_id, org.parent_id, 1)
    assert not AuditLog.objects.filter(action="organization.move").exists()


@pytest.mark.parametrize("viewer", NOT_MANAGERS)
def test_only_manager_moves(request: pytest.FixtureRequest, tree: Tree, viewer: str) -> None:
    r = request.getfixturevalue(viewer).post(f"/api/organizations/{tree.kosonsoy.pk}/move", {"regionId": tree.bu.pk}, format="json")
    assert r.status_code == 403 and r.json() == FORBIDDEN
    assert Organization.objects.get(pk=tree.kosonsoy.pk).region_id == tree.nm.pk
