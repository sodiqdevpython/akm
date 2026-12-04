"""OpenAPI shartnomasi: `templates` endpointlari hujjatlashtirilgan (frontend TS turlari shundan yaratiladi).

Spetsifikatsiya: docs/templates-spec.md — 4-bo'lim (endpointlar jadvali: usul, yo'l, natija), 2-bo'lim (shakl obyektining
JSON maydonlari), 4.3 va 4.8 (`{"template", "precheck"}`, `{"issues", "errors", "warnings", "ok"}`).
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from .utils import TEMPLATE_KEYS

#: yo'l → usullar (4-bo'lim jadvali)
PATHS: dict[str, set[str]] = {
    "/api/templates": {"get", "post"},
    "/api/templates/{id}": {"get", "patch", "delete"},
    "/api/templates/{id}/publish": {"post"},
    "/api/templates/{id}/new-version": {"post"},
    "/api/templates/{id}/duplicate": {"post"},
    "/api/templates/{id}/archive": {"post"},
    "/api/templates/{id}/precheck": {"get"},
}
PRECHECK_KEYS = {"issues", "errors", "warnings", "ok"}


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


def test_template_paths_and_methods(schema: dict[str, Any]) -> None:
    paths = schema["paths"]
    for path, methods in PATHS.items():
        assert path in paths, path
        assert set(paths[path]) == methods, path
    # hujjatda shu bo'limdan tashqari `templates` yo'li yo'q
    assert {path for path in paths if path.startswith("/api/templates")} == set(PATHS)


def test_every_operation_requires_a_session_and_documents_401(schema: dict[str, Any]) -> None:
    for path in PATHS:
        for method, operation in schema["paths"][path].items():
            assert operation["security"], (path, method)
            assert "401" in operation["responses"], (path, method)


@pytest.mark.parametrize(
    ("path", "method", "status"),
    [
        ("/api/templates/{id}", "get", "200"),
        ("/api/templates", "post", "201"),
        ("/api/templates/{id}/publish", "post", "200"),
        ("/api/templates/{id}/new-version", "post", "201"),
        ("/api/templates/{id}/new-version", "post", "200"),
        ("/api/templates/{id}/duplicate", "post", "201"),
        ("/api/templates/{id}/archive", "post", "200"),
    ],
)
def test_template_response_schema_has_the_spec_fields(schema: dict[str, Any], path: str, method: str, status: str) -> None:
    template = response_schema(schema, path, method, status)
    assert set(template["properties"]) >= TEMPLATE_KEYS, sorted(TEMPLATE_KEYS - set(template["properties"]))


def test_save_response_is_template_with_precheck(schema: dict[str, Any]) -> None:
    saved = response_schema(schema, "/api/templates/{id}", "patch")
    assert {"template", "precheck"} <= set(saved["properties"])
    assert set(resolve(schema, saved["properties"]["template"])["properties"]) >= TEMPLATE_KEYS
    assert set(resolve(schema, saved["properties"]["precheck"])["properties"]) >= PRECHECK_KEYS


def test_list_precheck_and_delete_responses(schema: dict[str, Any]) -> None:
    listing = response_schema(schema, "/api/templates", "get")
    assert "results" in listing["properties"]
    check = response_schema(schema, "/api/templates/{id}/precheck", "get")
    assert set(check["properties"]) >= PRECHECK_KEYS
    assert "204" in schema["paths"]["/api/templates/{id}"]["delete"]["responses"]
