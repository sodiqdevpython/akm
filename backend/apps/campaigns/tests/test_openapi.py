"""OpenAPI shartnomasi: `campaigns` va `settings/scoring` endpointlari hujjatlashtirilgan (frontend TS turlari shundan yaratiladi).

Spetsifikatsiya: docs/campaigns-spec.md — 5-bo'lim (endpointlar jadvali: usul, yo'l, natija; «E'lon obyekti»), 2.1–2.4
(e'lon obyektining JSON kalitlari), 4.1 / 4.2 (sozlamalar obyekti), 5.7 (yopish oldi xulosasi), 5.9 (eslatma javobi), 5.10
(monitoring). Javoblar qo'lda yig'ilsa, sxema bilan ajralib ketmasligi uchun haqiqiy javobdagi har bir obyektning kalitlari
sxemadagi `properties` bilan AYNAN solishtiriladi (`apps/organizations/tests/test_openapi.py` dagi usul).
"""

from __future__ import annotations

from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from .utils import (
    CAMPAIGN_KEYS,
    CLOSE_PREVIEW_KEYS,
    DAY,
    MONITORING_KEYS,
    SETTINGS_KEYS,
    SETTINGS_URL,
    URL,
    World,
    campaign_body,
    change_settings,
    close,
    close_preview,
    create_draft,
    extend,
    fetch,
    get_settings,
    iso,
    monitoring,
    post_remind,
    publish,
    save,
)

#: yo'l → usullar (5-bo'lim jadvali)
PATHS: dict[str, set[str]] = {
    "/api/campaigns": {"get", "post"},
    "/api/campaigns/{id}": {"get", "patch", "delete"},
    "/api/campaigns/{id}/publish": {"post"},
    "/api/campaigns/{id}/extend": {"post"},
    "/api/campaigns/{id}/close-preview": {"get"},
    "/api/campaigns/{id}/close": {"post"},
    "/api/campaigns/{id}/remind": {"post"},
    "/api/campaigns/{id}/monitoring": {"get"},
    "/api/settings/scoring": {"get", "put"},
}
#: e'lon obyektini qaytaradigan amallar: (yo'l, usul, holat kodi)
CAMPAIGN_RESPONSES = [
    ("/api/campaigns", "post", "201"),
    ("/api/campaigns/{id}", "get", "200"),
    ("/api/campaigns/{id}", "patch", "200"),
    ("/api/campaigns/{id}/publish", "post", "200"),
    ("/api/campaigns/{id}/extend", "post", "200"),
    ("/api/campaigns/{id}/close", "post", "200"),
]
#: spetsifikatsiyada `?` bilan belgilangan (javobda bo'lmasligi mumkin bo'lgan) kalitlar — sozlamalar obyektida (4-bo'lim)
OPTIONAL_KEYS = frozenset({"label", "blocksSubmit", "justifiable", "acceptedBy"})


@pytest.fixture(scope="module")
def schema() -> dict[str, Any]:
    r = APIClient().get("/api/schema", HTTP_ACCEPT="application/json")
    assert r.status_code == 200
    return r.json()


def resolve(schema: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    """`$ref` / `allOf` / (null bo'lishi mumkin bo'lgan) `oneOf` / `anyOf` orqali haqiqiy sxemagacha boradi."""
    while True:
        if "$ref" in node:
            node = schema["components"]["schemas"][node["$ref"].split("/")[-1]]
        elif "allOf" in node:
            node = node["allOf"][0]
        elif "oneOf" in node or "anyOf" in node:
            options = [option for option in node.get("oneOf") or node["anyOf"] if option.get("type") != "null"]
            if len(options) != 1:
                return node
            node = options[0]
        else:
            return node


def response_schema(schema: dict[str, Any], path: str, method: str, status: str = "200") -> dict[str, Any]:
    return resolve(schema, schema["paths"][path][method]["responses"][status]["content"]["application/json"]["schema"])


def assert_matches(schema: dict[str, Any], node: dict[str, Any], value: Any, where: str) -> None:
    """Javobdagi har bir obyektning kalitlari sxemadagi `properties` bilan aynan mos (ixtiyoriy kalitlar bo'lmasligi mumkin)."""
    node = resolve(schema, node)
    if isinstance(value, dict) and "properties" in node:
        documented = set(node["properties"])
        assert set(value) <= documented, (where, sorted(set(value) - documented))
        missing = documented - set(value) - OPTIONAL_KEYS
        assert not missing, (where, sorted(missing))
        for key, item in value.items():
            assert_matches(schema, node["properties"][key], item, f"{where}.{key}")
    elif isinstance(value, list) and "items" in node:
        for index, item in enumerate(value):
            assert_matches(schema, node["items"], item, f"{where}[{index}]")


# ───────────── yo'llar va usullar ─────────────


def test_elon_va_sozlama_yollari_va_usullari(schema: dict[str, Any]) -> None:
    paths = schema["paths"]
    for path, methods in PATHS.items():
        assert path in paths, path
        assert set(paths[path]) == methods, path
    # hujjatda shu jadvaldan tashqari `campaigns` / `settings` yo'li yo'q
    # (`/api/settings/system` — tizim sozlamalari, `core` moduli: submissions-spec 17-bo'lim)
    assert {path for path in paths if path.startswith(("/api/campaigns", "/api/settings")) and path != "/api/settings/system"} == set(PATHS)


def test_har_bir_amal_sessiya_talab_qiladi_va_401_ni_hujjatlaydi(schema: dict[str, Any]) -> None:
    for path in PATHS:
        for method, operation in schema["paths"][path].items():
            assert operation["security"], (path, method)
            assert "401" in operation["responses"], (path, method)


@pytest.mark.parametrize(("path", "method", "status"), CAMPAIGN_RESPONSES)
def test_elon_javobi_sxemasida_spetsifikatsiyadagi_kalitlar(schema: dict[str, Any], path: str, method: str, status: str) -> None:
    campaign = response_schema(schema, path, method, status)
    assert set(campaign["properties"]) == CAMPAIGN_KEYS, sorted(CAMPAIGN_KEYS ^ set(campaign["properties"]))


def test_royxat_ochirish_va_boshqa_javoblar_sxemasi(schema: dict[str, Any]) -> None:
    listing = response_schema(schema, "/api/campaigns", "get")
    assert set(listing["properties"]) == {"results"}
    assert set(resolve(schema, resolve(schema, listing["properties"]["results"])["items"])["properties"]) == CAMPAIGN_KEYS
    assert "204" in schema["paths"]["/api/campaigns/{id}"]["delete"]["responses"]

    assert set(response_schema(schema, "/api/campaigns/{id}/close-preview", "get")["properties"]) == CLOSE_PREVIEW_KEYS
    assert set(response_schema(schema, "/api/campaigns/{id}/remind", "post")["properties"]) == {"count", "orgIds", "delivered"}
    assert set(response_schema(schema, "/api/campaigns/{id}/monitoring", "get")["properties"]) == MONITORING_KEYS
    for method in ("get", "put"):
        settings = response_schema(schema, "/api/settings/scoring", method)
        assert set(settings["properties"]) == SETTINGS_KEYS | {"updatedAt", "version"}, method


def test_holat_qiymatlari_royxati(schema: dict[str, Any]) -> None:
    campaign = response_schema(schema, "/api/campaigns/{id}", "get")
    assert set(resolve(schema, campaign["properties"]["status"])["enum"]) == {"draft", "published", "closed"}


# ───────────── javob va sxema mosligi ─────────────


@pytest.mark.django_db
def test_javoblar_aynan_hujjatlashtirilgan_kalitlarga_ega(
    schema: dict[str, Any], manager: APIClient, district_akm: APIClient, world: World
) -> None:
    tree = world.tree
    # muddatlar haqiqiy «hozir» dan keyin — yopish oldi xulosasida `extendedOrgs` bo'sh bo'lmasin
    deadline = timezone.now().replace(microsecond=0) + 30 * DAY
    dates = {"opensAt": iso(deadline - 40 * DAY), "deadline": iso(deadline)}

    r = manager.post(
        URL,
        campaign_body([world.j1, world.j2], audience={"levels": ["region", "district"], "regionIds": [tree.nm.pk, tree.bu.pk]}, **dates),
        format="json",
    )
    assert r.status_code == 201, r.content
    created = r.json()
    assert_matches(schema, response_schema(schema, "/api/campaigns", "post", "201"), created, "create")

    saved = save(
        manager, created, title="Yangi nom", audience={"levels": ["region", "district"], "orgIds": [org.pk for org in tree.all()[1:]]}
    )
    assert_matches(schema, response_schema(schema, "/api/campaigns/{id}", "patch"), saved, "update")
    assert_matches(schema, response_schema(schema, "/api/campaigns/{id}", "get"), fetch(manager, created["id"]), "draft")
    assert_matches(schema, response_schema(schema, "/api/campaigns/{id}/monitoring", "get"), monitoring(manager, created["id"]), "plan")

    published = publish(manager, created["id"])
    assert published["scoringSnapshot"] and published["publishedBy"]
    assert_matches(schema, response_schema(schema, "/api/campaigns/{id}/publish", "post"), published, "publish")

    extend(manager, created["id"], None, deadline + DAY)
    extended = extend(manager, created["id"], tree.kosonsoy.pk, deadline + 3 * DAY)
    assert len(extended["extensions"]) == 2
    assert_matches(schema, response_schema(schema, "/api/campaigns/{id}/extend", "post"), extended, "extend")
    assert_matches(schema, response_schema(schema, "/api/campaigns/{id}", "get"), fetch(manager, created["id"]), "published")
    assert_matches(schema, response_schema(schema, "/api/campaigns/{id}", "get"), fetch(district_akm, created["id"]), "published (AKM)")

    preview = close_preview(manager, created["id"])
    assert preview["extendedOrgs"]
    assert_matches(schema, response_schema(schema, "/api/campaigns/{id}/close-preview", "get"), preview, "close-preview")

    board = monitoring(manager, created["id"])
    assert board["organizations"] and board["templates"] and board["regions"]
    assert_matches(schema, response_schema(schema, "/api/campaigns/{id}/monitoring", "get"), board, "monitoring")
    assert_matches(
        schema,
        response_schema(schema, "/api/campaigns/{id}/monitoring", "get"),
        monitoring(district_akm, created["id"]),
        "monitoring (AKM)",
    )

    reminded = post_remind(manager, created["id"], [tree.kosonsoy.pk, tree.buxoro.pk])
    assert reminded.status_code == 200, reminded.content
    assert_matches(schema, response_schema(schema, "/api/campaigns/{id}/remind", "post"), reminded.json(), "remind")

    closed = close(manager, created["id"], includeExtended=True)
    assert closed["closedBy"] and closed["closedAt"]
    assert_matches(schema, response_schema(schema, "/api/campaigns/{id}/close", "post"), closed, "close")

    create_draft(manager, [world.j1], period="2026-Q4")
    everything = manager.get(URL).json()
    assert len(everything["results"]) == 2
    assert_matches(schema, response_schema(schema, "/api/campaigns", "get"), everything, "list")


@pytest.mark.django_db
def test_sozlamalar_javobi_aynan_hujjatlashtirilgan_kalitlarga_ega(schema: dict[str, Any], manager: APIClient) -> None:
    current = get_settings(manager)
    assert_matches(schema, response_schema(schema, "/api/settings/scoring", "get"), current, "settings")

    severity = {
        "block": {"penalty": 0, "label": "Bloklovchi xato", "blocksSubmit": True, "justifiable": False},
        "error": {"penalty": 5, "label": "Xato", "blocksSubmit": False, "justifiable": False},
        "warning": {"penalty": 2, "label": "Ogohlantirish", "blocksSubmit": False, "justifiable": True},
        "info": {"penalty": 0, "label": "Ma'lumot", "blocksSubmit": False, "justifiable": False},
    }
    changed = change_settings(manager, severity=severity, justification={"restoresPenaltyWhenAccepted": True, "acceptedBy": "boshqaruvchi"})
    assert_matches(schema, response_schema(schema, "/api/settings/scoring", "put"), changed, "settings (put)")
    assert manager.get(SETTINGS_URL).json() == changed
