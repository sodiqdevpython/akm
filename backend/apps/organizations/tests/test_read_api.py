"""Tashkilotlar ma'lumotnomasi: ro'yxat, karta va hududlar — kim nimani ko'radi.

Spetsifikatsiya: DRF-BACKEND-REJA.md 2.2 («Boshqa tashkilotlar ma'lumotnomasi»: tuman AKM — faqat nomi, darajasi,
hududi; viloyat AKM — xuddi shunday, o'z tumanlari to'liq; boshqaruvchi va rahbar — to'liq), 6-bo'lim 22-invariant
(AKM boshqa tashkilotning kontaktlarini hech qanday endpoint orqali ko'ra olmaydi), 4.2 («ro'yxat va karta — qamrov
bo'yicha, boshqalarniki qisqartirilgan»); prototip: `services/visibility.ts → redactOrg`, `docs/backend.md`.
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from .utils import SECRET, SOCIAL_KEYS, Tree, card, client_as, leaks, patch_org, redacted_profile

pytestmark = pytest.mark.django_db

ORG_KEYS = {
    "id",
    "code",
    "level",
    "parentId",
    "name",
    "shortName",
    "type",
    "regionId",
    "status",
    "version",
    "updatedAt",
    "restricted",
    "profile",
}
PROFILE_KEYS = {
    "fullName",
    "stir",
    "foundedYear",
    "director",
    "directorHistory",
    "address",
    "location",
    "contacts",
    "workingHours",
    "photos",
    "building",
    "social",
    "mobilePoints",
    "population",
}

#: (kim, qaysi tashkilot, qisqartirilganmi)
VISIBILITY = [
    # tuman AKM: faqat o'ziniki to'liq
    ("district_akm", "kosonsoy", False),
    ("district_akm", "chust", True),  # o'z viloyatidagi boshqa tuman
    ("district_akm", "namangan", True),  # o'z viloyat AKMi
    ("district_akm", "kogon", True),  # boshqa viloyat
    ("district_akm", "national", True),
    # viloyat AKM: o'zi va tumanlari to'liq
    ("region_akm", "namangan", False),
    ("region_akm", "kosonsoy", False),
    ("region_akm", "chust", False),
    ("region_akm", "buxoro", True),
    ("region_akm", "kogon", True),
    ("region_akm", "national", True),
    # boshqaruvchi va rahbar: hammasi to'liq
    ("manager", "kosonsoy", False),
    ("manager", "namangan", False),
    ("manager", "kogon", False),
    ("manager", "national", False),
    ("leader", "kosonsoy", False),
    ("leader", "namangan", False),
    ("leader", "kogon", False),
    ("leader", "national", False),
]


def assert_full(org: dict[str, Any]) -> None:
    assert org["restricted"] is False
    profile = org["profile"]
    assert profile["director"]["fullName"] == "Maxfiy Direktorov"
    assert profile["director"]["phone"] == "+998 (69) 555-01-01"
    assert profile["address"]["street"] == "Maxfiy ko'chasi, 7-uy"
    assert profile["contacts"]["phones"] == ["+998 (69) 555-02-02"]
    assert profile["population"] == 215432


def assert_restricted(org: dict[str, Any]) -> None:
    assert org["restricted"] is True
    # ma'lumotnoma maydonlari joyida: nomi, darajasi, hududi
    assert org["name"] and org["shortName"] and org["level"] and org["type"] and org["regionId"]
    assert org["profile"] == redacted_profile("To'liq rasmiy nomi", "Ko'rinadigan viloyat", "Ko'rinadigan tuman")
    assert leaks(org) == []


# ───────────── karta ─────────────


@pytest.mark.parametrize(("viewer", "target", "restricted"), VISIBILITY)
def test_card_visibility(request: pytest.FixtureRequest, secret_tree: Tree, viewer: str, target: str, restricted: bool) -> None:
    client: APIClient = request.getfixturevalue(viewer)
    org = getattr(secret_tree, target)
    r = client.get(f"/api/organizations/{org.pk}")
    assert r.status_code == 200, r.content
    assert r["Cache-Control"] == "no-store"
    body = r.json()
    assert (body["id"], body["name"], body["level"]) == (org.pk, org.name, org.level)
    if restricted:
        assert_restricted(body)
        assert body["history"] == []
    else:
        assert_full(body)


def test_card_contract(manager: APIClient, secret_tree: Tree) -> None:
    org = card(manager, secret_tree.kosonsoy)
    assert set(org) == ORG_KEYS | {"history"}
    assert org["id"] == secret_tree.kosonsoy.pk
    assert org["code"] is None
    assert (org["level"], org["type"], org["status"]) == ("district", "Tuman AKM", "active")
    assert (org["parentId"], org["regionId"]) == (secret_tree.namangan.pk, secret_tree.nm.pk)
    assert (org["name"], org["shortName"]) == ("Kosonsoy tuman axborot-kutubxona markazi", "Kosonsoy TAKM")
    assert org["version"] == 2 and org["restricted"] is False and org["updatedAt"]

    profile = org["profile"]
    assert set(profile) == PROFILE_KEYS
    assert (profile["fullName"], profile["stir"], profile["foundedYear"], profile["population"]) == (
        "To'liq rasmiy nomi",
        "301234567",
        1968,
        215432,
    )
    assert profile["director"] == {
        "fullName": "Maxfiy Direktorov",
        "position": "Direktor",
        "photoUrl": None,
        "phone": "+998 (69) 555-01-01",
        "email": "direktor@maxfiy.uz",
        "appointedAt": "2021-03-15",
    }
    assert profile["directorHistory"] == [{"fullName": "Maxfiy Sobiqov", "from": "2015-01-10", "to": "2021-03-14"}]
    assert profile["address"] == {
        "region": "Ko'rinadigan viloyat",
        "district": "Ko'rinadigan tuman",
        "street": "Maxfiy ko'chasi, 7-uy",
        "landmark": "Maxfiy bozor",
    }
    assert profile["location"] == {"lat": 41.07, "lng": 71.55}
    assert profile["contacts"] == {"phones": ["+998 (69) 555-02-02"], "email": "aloqa@maxfiy.uz", "website": "https://maxfiy.akm.uz"}
    assert profile["workingHours"] == SECRET["workingHours"]
    assert profile["building"] == {"areaM2": 640, "readingRooms": 3, "seats": 60, "computers": 12, "wifi": True}
    assert profile["social"] == {**dict.fromkeys(SOCIAL_KEYS), "telegramChannel": "https://t.me/maxfiy_akm"}
    (photo,) = profile["photos"]
    assert isinstance(photo.pop("id"), int)
    assert photo == {"url": "/media/maxfiy-bino.jpg", "caption": "Maxfiy bino", "kind": "exterior", "isMain": True}
    (point,) = profile["mobilePoints"]
    assert isinstance(point.pop("id"), int)
    assert point == {"name": "Maxfiy ko'chma punkt", "address": "Maxfiy mahalla", "kind": "ko'chma punkt"}


def test_empty_profile_has_the_same_shape(manager: APIClient, tree: Tree) -> None:
    profile = card(manager, tree.olot)["profile"]
    assert profile == redacted_profile("", "", "")


@pytest.mark.parametrize("viewer", ["district_akm", "region_akm", "manager", "leader"])
def test_missing_organization_is_404(request: pytest.FixtureRequest, tree: Tree, viewer: str) -> None:
    r = request.getfixturevalue(viewer).get("/api/organizations/99999999")
    assert r.status_code == 404
    assert r.json() == {"detail": "Topilmadi", "code": "not_found"}


def test_card_requires_login(tree: Tree) -> None:
    r = APIClient().get(f"/api/organizations/{tree.kosonsoy.pk}")
    assert r.status_code == 401 and r.json()["code"] == "not_authenticated"


def test_akm_without_organization_sees_only_the_directory(secret_tree: Tree) -> None:
    client = client_as("yetim", ["akm"])
    for org in secret_tree.all():
        assert_restricted(card(client, org))
    assert all(o["restricted"] for o in client.get("/api/organizations").json()["results"])


def test_multi_role_user_sees_by_selected_role(secret_tree: Tree) -> None:
    client = client_as("ikki", ["akm", "leader"], secret_tree.kosonsoy, role="akm")
    assert_restricted(card(client, secret_tree.kogon))
    client.post("/api/auth/role", {"role": "leader"}, format="json")
    assert_full(card(client, secret_tree.kogon))


# ───────────── ro'yxat ─────────────


@pytest.mark.parametrize(
    ("viewer", "full"),
    [
        ("district_akm", {"kosonsoy"}),
        ("region_akm", {"namangan", "kosonsoy", "chust"}),
        ("manager", {"national", "namangan", "kosonsoy", "chust", "buxoro", "kogon", "olot"}),
        ("leader", {"national", "namangan", "kosonsoy", "chust", "buxoro", "kogon", "olot"}),
    ],
)
def test_list_shows_whole_directory_but_details_only_in_scope(
    request: pytest.FixtureRequest, secret_tree: Tree, viewer: str, full: set[str]
) -> None:
    r = request.getfixturevalue(viewer).get("/api/organizations")
    assert r.status_code == 200, r.content
    assert r["Cache-Control"] == "no-store"
    body = r.json()
    assert set(body) == {"results"}
    by_id = {o["id"]: o for o in body["results"]}
    # ma'lumotnoma hammaga to'liq ro'yxat bilan ko'rinadi (nomi, darajasi, hududi)
    assert set(by_id) == {o.pk for o in secret_tree.all()}
    full_ids = {getattr(secret_tree, name).pk for name in full}
    for org_id, org in by_id.items():
        assert set(org) == ORG_KEYS
        if org_id in full_ids:
            assert_full(org)
        else:
            assert_restricted(org)


def test_list_order_is_national_then_regions_with_their_districts(manager: APIClient, tree: Tree) -> None:
    levels = [o["level"] for o in manager.get("/api/organizations").json()["results"]]
    assert levels[0] == "national"
    names = [o["shortName"] for o in manager.get("/api/organizations").json()["results"]]
    # viloyat AKM o'z tumanlaridan oldin; tumanlar nomi bo'yicha
    assert names.index("Nodirabegim AKM") < names.index("Chust TAKM") < names.index("Kosonsoy TAKM")
    assert names.index("Buxoro AKM") < names.index("Kogon SHAKM") < names.index("Olot TAKM")


def test_list_filters(manager: APIClient, tree: Tree) -> None:
    def ids(query: str) -> set[int]:
        r = manager.get(f"/api/organizations?{query}")
        assert r.status_code == 200, (query, r.content)
        return {o["id"] for o in r.json()["results"]}

    assert ids("level=region") == {tree.namangan.pk, tree.buxoro.pk}
    assert ids("level=district") == {tree.kosonsoy.pk, tree.chust.pk, tree.kogon.pk, tree.olot.pk}
    assert ids(f"regionId={tree.nm.pk}") == {tree.namangan.pk, tree.kosonsoy.pk, tree.chust.pk}
    assert ids(f"parentId={tree.buxoro.pk}") == {tree.kogon.pk, tree.olot.pk}
    assert ids(f"regionId={tree.nm.pk}&level=district") == {tree.kosonsoy.pk, tree.chust.pk}
    assert ids("q=KOSON") == {tree.kosonsoy.pk}
    assert ids("q=nodirabegim") == {tree.namangan.pk}
    assert ids("q=yoq-bunday") == set()
    assert ids("status=archived") == set()
    assert manager.post(f"/api/organizations/{tree.olot.pk}/archive").status_code == 200
    assert ids("status=archived") == {tree.olot.pk}
    assert tree.olot.pk not in ids("status=active")
    assert tree.olot.pk in ids("")  # standart holatda arxivlanganlar ham ro'yxatda (holati bilan)


@pytest.mark.parametrize("query", ["level=village", "status=deleted", "regionId=abc", "parentId=-1", "q=" + "x" * 300])
def test_list_rejects_bad_filters(manager: APIClient, tree: Tree, query: str) -> None:
    r = manager.get(f"/api/organizations?{query}")
    assert r.status_code == 400, query
    assert r.json()["code"] == "validation_error"


def test_search_does_not_reveal_hidden_fields(district_akm: APIClient, secret_tree: Tree) -> None:
    """Qidiruv faqat nom bo'yicha: direktor yoki telefon bo'yicha qidirib, boshqa tashkilotni «topib» bo'lmaydi."""
    for query in ("Direktorov", "555-01-01", "Maxfiy"):
        assert district_akm.get(f"/api/organizations?q={query}").json()["results"] == [], query


# ───────────── o'zgarishlar tarixi (karta) ─────────────


def test_card_history_lists_changes_newest_first(manager: APIClient, district_akm: APIClient, tree: Tree) -> None:
    assert card(manager, tree.kosonsoy)["history"] == []
    assert patch_org(manager, tree.kosonsoy, {"profile": {"director": {"phone": "+998 (69) 555-01-01"}}}).status_code == 200
    assert patch_org(manager, tree.kosonsoy, {"shortName": "Kosonsoy AKM"}).status_code == 200

    history = card(manager, tree.kosonsoy)["history"]
    assert [h["field"] for h in history] == ["shortName", "profile.director.phone"]
    newest, oldest = history
    assert set(newest) == {"id", "at", "by", "field", "from", "to", "note"}
    assert (newest["from"], newest["to"], newest["by"]) == ("Kosonsoy TAKM", "Kosonsoy AKM", "Boshqaruvchi Foydalanuvchi")
    assert (oldest["from"], oldest["to"]) == (None, "+998 (69) 555-01-01")
    assert newest["id"] != oldest["id"] and newest["at"] >= oldest["at"]
    # tashkilotning o'zi ham o'z tarixini ko'radi
    assert [h["field"] for h in card(district_akm, tree.kosonsoy)["history"]] == ["shortName", "profile.director.phone"]


# ───────────── hududlar ─────────────


@pytest.mark.parametrize("viewer", ["district_akm", "region_akm", "manager", "leader"])
def test_regions_are_open_to_every_role(request: pytest.FixtureRequest, tree: Tree, viewer: str) -> None:
    r = request.getfixturevalue(viewer).get("/api/regions")
    assert r.status_code == 200, r.content
    results = r.json()["results"]
    assert {x["code"] for x in results} == {"ts", "nm", "bu"}
    nm = next(x for x in results if x["code"] == "nm")
    assert set(nm) == {"id", "code", "name", "shortName", "population", "tile"}
    assert (nm["id"], nm["name"], nm["shortName"], nm["population"], nm["tile"]) == (
        tree.nm.pk,
        "Namangan viloyati",
        "Namangan",
        3_000_000,
        None,
    )


def test_regions_require_login(tree: Tree) -> None:
    assert APIClient().get("/api/regions").status_code == 401
