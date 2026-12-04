"""OpenAPI shartnomasi: `organizations` endpointlari hujjatlashtirilgan (frontend TS turlari shundan yaratiladi).

Spetsifikatsiya: DRF-BACKEND-REJA.md 1-bo'lim («API hujjati: drf-spectacular → OpenAPI → frontend uchun TS turlari»),
12-bo'lim. Ogohlantirishsiz hosil bo'lishi — `apps/core/tests/test_project.py` da tekshiriladi.
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from .utils import Tree, patch_org


@pytest.fixture(scope="module")
def schema() -> dict[str, Any]:
    r = APIClient().get("/api/schema", HTTP_ACCEPT="application/json")
    assert r.status_code == 200
    return r.json()


def resolve(schema: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    while "$ref" in node or "allOf" in node:
        node = schema["components"]["schemas"][node["$ref"].split("/")[-1]] if "$ref" in node else node["allOf"][0]
    return node


def response_schema(schema: dict[str, Any], path: str, method: str, status: str = "200") -> dict[str, Any]:
    return resolve(schema, schema["paths"][path][method]["responses"][status]["content"]["application/json"]["schema"])


def test_organization_paths_and_methods(schema: dict[str, Any]) -> None:
    paths = schema["paths"]
    assert set(paths["/api/regions"]) == {"get"}
    assert set(paths["/api/organizations"]) == {"get", "post"}
    assert set(paths["/api/organizations/{id}"]) == {"get", "patch"}
    for action in ("archive", "activate", "move"):
        assert set(paths[f"/api/organizations/{{id}}/{action}"]) == {"post"}
    assert set(paths["/api/organizations/profile-requests"]) == {"get"}
    assert set(paths["/api/organizations/profile-requests/{id}/decision"]) == {"post"}
    for path, methods in paths.items():
        if path.startswith(("/api/organizations", "/api/regions")):
            for operation in methods.values():
                assert operation["security"], path
                assert "401" in operation["responses"], path


def test_organization_schema_matches_the_frontend_type(schema: dict[str, Any]) -> None:
    org = response_schema(schema, "/api/organizations/{id}", "get")
    assert {
        "id",
        "level",
        "parentId",
        "name",
        "shortName",
        "type",
        "regionId",
        "status",
        "version",
        "restricted",
        "profile",
        "history",
    } <= set(org["properties"])
    profile = resolve(schema, org["properties"]["profile"])
    assert {
        "fullName",
        "stir",
        "director",
        "address",
        "contacts",
        "workingHours",
        "photos",
        "building",
        "social",
        "mobilePoints",
        "population",
    } <= set(profile["properties"])
    assert set(resolve(schema, org["properties"]["level"])["enum"]) == {"national", "region", "district"}
    assert set(resolve(schema, org["properties"]["status"])["enum"]) == {"active", "archived"}
    assert set(resolve(schema, org["properties"]["type"])["enum"]) == {"Milliy kutubxona", "Viloyat AKM", "Tuman AKM", "Shahar AKM"}

    listing = response_schema(schema, "/api/organizations", "get")
    assert "results" in listing["properties"]


def test_write_operations_document_their_errors(schema: dict[str, Any]) -> None:
    paths = schema["paths"]
    assert {"200", "400", "403", "404", "409"} <= set(paths["/api/organizations/{id}"]["patch"]["responses"])
    assert {"201", "400", "403"} <= set(paths["/api/organizations"]["post"]["responses"])
    assert {"200", "403", "404", "409"} <= set(paths["/api/organizations/{id}/archive"]["post"]["responses"])
    assert {"200", "400", "403", "404", "409"} <= set(paths["/api/organizations/{id}/move"]["post"]["responses"])
    assert {"200", "400", "403", "404", "409"} <= set(paths["/api/organizations/profile-requests/{id}/decision"]["post"]["responses"])

    patch = paths["/api/organizations/{id}"]["patch"]
    body = resolve(schema, patch["requestBody"]["content"]["application/json"]["schema"])
    assert {"version", "name", "shortName", "type", "profile"} <= set(body["properties"])
    assert {p["name"] for p in paths["/api/organizations"]["get"]["parameters"]} >= {"level", "regionId", "parentId", "status", "q"}
    assert {p["name"] for p in paths["/api/organizations/profile-requests"]["get"]["parameters"]} >= {"status", "orgId"}


# ───────────── javob va sxema mosligi ─────────────
# Javoblar `payloads.py` da qo'lda yig'iladi, sxema — serializer sinflarida. Ikkalasi ajralib ketmasligi uchun
# haqiqiy javobdagi har bir obyektning kalitlari sxemadagi `properties` bilan aynan solishtiriladi.


def assert_matches(schema: dict[str, Any], node: dict[str, Any], value: Any, where: str) -> None:
    node = resolve(schema, node)
    if isinstance(value, dict) and "properties" in node:
        assert set(value) == set(node["properties"]), where
        for key, item in value.items():
            assert_matches(schema, node["properties"][key], item, f"{where}.{key}")
    elif isinstance(value, list) and "items" in node:
        for i, item in enumerate(value):
            assert_matches(schema, node["items"], item, f"{where}[{i}]")


@pytest.mark.django_db
def test_responses_have_exactly_the_documented_fields(
    schema: dict[str, Any], manager: APIClient, district_akm: APIClient, secret_tree: Tree
) -> None:
    org = secret_tree.kosonsoy
    # tarix va moderatsiya so'rovi ham bo'lsin
    pending = patch_org(district_akm, org, {"profile": {"population": 216_000}}).json()
    decided = manager.post(
        f"/api/organizations/profile-requests/{pending['request']['id']}/decision", {"decision": "approved"}, format="json"
    )
    assert decided.status_code == 200

    card = manager.get(f"/api/organizations/{org.pk}").json()
    assert card["history"] and card["profile"]["photos"] and card["profile"]["mobilePoints"] and card["profile"]["location"]
    assert_matches(schema, response_schema(schema, "/api/organizations/{id}", "get"), card, "card")
    assert_matches(
        schema,
        response_schema(schema, "/api/organizations/{id}", "get"),
        district_akm.get(f"/api/organizations/{secret_tree.kogon.pk}").json(),
        "restricted",
    )
    assert_matches(schema, response_schema(schema, "/api/organizations", "get"), manager.get("/api/organizations").json(), "list")
    assert_matches(schema, response_schema(schema, "/api/regions", "get"), manager.get("/api/regions").json(), "regions")
    assert_matches(schema, response_schema(schema, "/api/organizations/{id}", "patch"), pending, "patch")
    assert_matches(schema, response_schema(schema, "/api/organizations/profile-requests/{id}/decision", "post"), decided.json(), "decision")
    requests = manager.get("/api/organizations/profile-requests").json()
    assert requests["results"]
    assert_matches(schema, response_schema(schema, "/api/organizations/profile-requests", "get"), requests, "requests")
    created = manager.post(
        "/api/organizations",
        {"name": "Norin tuman AKM", "shortName": "Norin TAKM", "type": "Tuman AKM", "level": "district", "regionId": secret_tree.nm.pk},
        format="json",
    )
    assert_matches(schema, response_schema(schema, "/api/organizations", "post", "201"), created.json(), "create")
    moved = manager.post(f"/api/organizations/{org.pk}/move", {"regionId": secret_tree.bu.pk}, format="json")
    assert_matches(schema, response_schema(schema, "/api/organizations/{id}/move", "post"), moved.json(), "move")
    archived = manager.post(f"/api/organizations/{org.pk}/archive")
    assert_matches(schema, response_schema(schema, "/api/organizations/{id}/archive", "post"), archived.json(), "archive")
