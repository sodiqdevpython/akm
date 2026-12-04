"""Shakl yaratish va o'qish: `POST /api/templates`, `GET /api/templates`, `GET /api/templates/<id>`.

Spetsifikatsiya: docs/templates-spec.md — 2-bo'lim (maydonlar va standart qiymatlar), 3 (kod bandligi),
4 (ko'rinish: qoralama faqat boshqaruvchiga), 4.1 (ro'yxat), 4.2 (yaratish), 5 (avtomatik qoidalar).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.templates.models import Template

from .utils import (
    COLUMN_COUNT,
    MISSING_ID,
    ROW_COUNT,
    RULE_COUNT,
    SUMMARY_KEYS,
    TEMPLATE_KEYS,
    URL,
    archive,
    assert_error,
    audit_actions,
    create_draft,
    create_published,
    fetch,
    listing,
    manual_rule,
    new_version,
    publish,
    template_audit,
    template_body,
    text_of,
    url_of,
)

pytestmark = pytest.mark.django_db

#: dvigatelga beriladigan dict kalitlari (2-bo'lim, `to_engine_dict()`)
ENGINE_KEYS = (
    "id",
    "familyId",
    "code",
    "title",
    "kind",
    "periodicity",
    "version",
    "status",
    "columns",
    "rows",
    "rules",
    "disabledCells",
    "scoring",
    "appliesTo",
    "autoRuleOverrides",
)


# ───────────── POST /api/templates ─────────────


def test_create_minimal_template_is_a_draft_with_defaults(manager: APIClient) -> None:
    r = manager.post(URL, {"code": "T1", "title": "Yangi shakl"}, format="json")
    assert r.status_code == 201, r.content
    body = r.json()
    assert set(body) >= TEMPLATE_KEYS
    assert isinstance(body["id"], int)
    assert (body["code"], body["title"]) == ("T1", "Yangi shakl")
    assert (body["status"], body["version"], body["revision"]) == ("draft", 1, 1)
    assert body["publishedAt"] is None and body["archivedAt"] is None
    assert uuid.UUID(body["familyId"])
    # standart qiymatlar (2-bo'lim jadvali)
    assert (body["description"], body["kind"], body["periodicity"], body["note"]) == ("", "matrix", "quarter", "")
    assert body["appliesTo"] == ["region", "district"]
    assert (body["columns"], body["rows"], body["rules"], body["disabledCells"]) == ([], [], [], [])
    assert body["scoring"] == {"maxScore": 100, "weight": 10}
    assert body["autoRuleOverrides"] == {}
    for key in ("createdAt", "updatedAt"):
        assert body[key].endswith("+05:00"), body[key]  # Toshkent vaqti
        datetime.fromisoformat(body[key])

    row = Template.objects.get(pk=body["id"])
    assert (row.status, row.number, row.version, str(row.family)) == ("draft", 1, 1, body["familyId"])
    assert audit_actions(body["id"]) == ["template.create"]


def test_create_stores_the_given_structure(manager: APIClient) -> None:
    sent = template_body("T1")
    r = manager.post(URL, sent, format="json")
    assert r.status_code == 201, r.content
    body = r.json()
    for key in ("code", "title", "columns", "rows", "rules", "appliesTo"):
        assert body[key] == sent[key], key
    # avtomatik qoidalar (T1-AUTO-…, T1-G-…) `rules` ichida saqlanmaydi (5-bo'lim)
    assert [rule["id"] for rule in body["rules"]] == ["T1-R01"]


def test_create_stores_optional_fields(manager: APIClient) -> None:
    extra: dict[str, Any] = {
        "description": "Kutubxona fondi haqida ma'lumot",
        "kind": "single_row",
        "periodicity": "half_year",
        "unit": "nusxa",
        "disabledCells": ["2/a"],
        "scoring": {"maxScore": 100, "weight": 15, "severityPenalty": {"error": 4}},
        "autoRuleOverrides": {"T1-G-REQ": {"penalty": 2, "severity": "warning"}},
        "sections": ["I. Birinchi bo'lim", "II. Ikkinchi bo'lim"],
        "note": "Yarim yilda bir marta to'ldiriladi",
    }
    created = create_draft(manager, "T1", **extra)
    for key, value in extra.items():
        assert created[key] == value, key
    assert fetch(manager, created["id"]) == created


@pytest.mark.parametrize("field", ["unit", "sections"])
def test_unit_and_sections_may_be_null(manager: APIClient, field: str) -> None:
    created = create_draft(manager, "T1", **{field: None})
    assert created[field] is None


def test_each_new_template_starts_its_own_family(manager: APIClient) -> None:
    first = create_draft(manager, "T1")
    second = create_draft(manager, "T2")
    assert first["familyId"] != second["familyId"]
    assert first["id"] != second["id"]


def test_longest_allowed_code_and_title(manager: APIClient) -> None:
    created = create_draft(manager, "A23456789012", title="n" * 300)  # kod 12 belgi, nom 300 belgi
    assert (created["code"], len(created["title"])) == ("A23456789012", 300)
    assert create_draft(manager, "Z")["code"] == "Z"  # bitta harf ham yaroqli kod


@pytest.mark.parametrize("code", ["j1", "1A", "J-1", "J 1", "J_1", "J1.2", "Ж1", "", "A234567890123"])
def test_create_rejects_badly_formatted_code(manager: APIClient, code: str) -> None:
    r = manager.post(URL, template_body(code), format="json")
    body = assert_error(r, 400, "validation_error")
    assert "code" in body["errors"], body
    assert not Template.objects.exists()
    assert template_audit() == []


@pytest.mark.parametrize(
    ("over", "field"),
    [
        ({"code": ...}, "code"),
        ({"title": ...}, "title"),
        ({"title": ""}, "title"),
        ({"title": "n" * 301}, "title"),
    ],
)
def test_create_requires_code_and_a_sane_title(manager: APIClient, over: dict[str, Any], field: str) -> None:
    # `...` — kalit so'rovdan olib tashlanadi (majburiy maydon yo'q holati)
    payload = {k: v for k, v in {**template_body("T1"), **over}.items() if v is not ...}
    r = manager.post(URL, payload, format="json")
    body = assert_error(r, 400, "validation_error")
    assert field in body["errors"], body
    assert not Template.objects.exists()


@pytest.mark.parametrize("holder", ["draft", "published"])
def test_create_rejects_a_taken_code(manager: APIClient, holder: str) -> None:
    """Kod band: boshqa oilada shu kodli qoralama yoki e'lon qilingan versiya bor (3-bo'lim)."""
    existing = create_draft(manager, "T1") if holder == "draft" else create_published(manager, "T1")
    before = len(template_audit())
    r = manager.post(URL, template_body("T1", title="Ikkinchi shakl"), format="json")
    body = assert_error(r, 400, "validation_error")
    assert "band" in text_of(body["errors"]["code"]), body
    assert list(Template.objects.values_list("pk", flat=True)) == [existing["id"]]
    assert len(template_audit()) == before


@pytest.mark.parametrize(
    "extra",
    [
        {"id": 77},
        {"status": "published"},
        {"version": 5},
        {"familyId": "0b0f4f0e-3c56-4a43-9f0c-6a1f4c1f7c11"},
        {"revision": 1},
        {"publishedAt": "2026-01-10T09:00:00+05:00"},
        {"archivedAt": None},
        {"createdAt": "2026-01-10T09:00:00+05:00"},
        {"number": 3},
        {"nomalum": "kalit"},
    ],
    ids=lambda extra: next(iter(extra)),
)
def test_create_rejects_unknown_and_read_only_keys(manager: APIClient, extra: dict[str, Any]) -> None:
    r = manager.post(URL, {**template_body("T1"), **extra}, format="json")
    assert_error(r, 400, "validation_error")
    assert not Template.objects.exists()
    assert template_audit() == []


@pytest.mark.parametrize(
    "over",
    [
        pytest.param({"columns": [{"label": "A"}]}, id="column-without-key"),
        pytest.param({"columns": [{"key": "g", "label": "G", "children": [{"label": "X"}]}]}, id="nested-column-without-key"),
        pytest.param({"rows": [{"label": "Jami"}]}, id="row-without-code"),
        pytest.param({"rows": [{"code": "1", "label": "Jami", "children": [{"label": "Ichki"}]}]}, id="nested-row-without-code"),
        pytest.param({"rules": [manual_rule("T1", severity="fatal")]}, id="rule-with-unknown-severity"),
        pytest.param({"kind": "pivot"}, id="unknown-kind"),
        pytest.param({"periodicity": "month"}, id="unknown-periodicity"),
        pytest.param({"appliesTo": ["village"]}, id="unknown-applies-to"),
        pytest.param({"columns": {"key": "a", "label": "A"}}, id="columns-not-a-list"),
        pytest.param({"rows": "1"}, id="rows-not-a-list"),
        pytest.param({"rules": {"id": "T1-R01"}}, id="rules-not-a-list"),
    ],
)
def test_create_rejects_broken_structure(manager: APIClient, over: dict[str, Any]) -> None:
    r = manager.post(URL, template_body("T1", **over), format="json")
    assert_error(r, 400, "validation_error")
    assert not Template.objects.exists()
    assert template_audit() == []


def test_auto_rule_override_with_enabled_key_is_accepted(manager: APIClient) -> None:
    """5-bo'lim: `enabled` yuborilsa ham so'rov rad etilmaydi (dvigatel uni o'qimaydi); ball va jiddiylik saqlanadi."""
    overrides = {"T1-AUTO-SUM-1": {"penalty": 3, "severity": "warning", "enabled": False}}
    created = create_draft(manager, "T1", autoRuleOverrides=overrides)
    stored = created["autoRuleOverrides"]["T1-AUTO-SUM-1"]
    assert (stored["penalty"], stored["severity"]) == (3, "warning")


# ───────────── GET /api/templates/<id> ─────────────


def test_detail_returns_the_full_template(manager: APIClient) -> None:
    created = create_draft(manager, "T1", description="Tavsif", unit="nusxa")
    r = manager.get(url_of(created["id"]))
    assert r.status_code == 200, r.content
    assert r.json() == created
    assert set(r.json()) >= TEMPLATE_KEYS


def test_api_object_is_the_engine_dict_plus_revision(manager: APIClient) -> None:
    created = create_draft(manager, "T1", description="Tavsif", unit="nusxa", autoRuleOverrides={"T1-G-REQ": {"penalty": 2}})
    row = Template.objects.get(pk=created["id"])
    engine_dict = row.to_engine_dict()
    assert set(ENGINE_KEYS) <= set(engine_dict)
    for key in ENGINE_KEYS:
        if key == "familyId":
            assert str(engine_dict[key]) == created[key]
        else:
            assert engine_dict[key] == created[key], key
    assert created["revision"] == row.version  # qulf hisoblagichi JSON'da `revision`
    assert created["version"] == row.number  # JSON'dagi `version` — shakl versiyasi


def test_missing_template_is_404(manager: APIClient) -> None:
    assert_error(manager.get(url_of(MISSING_ID)), 404, "not_found")


# ───────────── GET /api/templates ─────────────


def test_list_returns_short_items_with_counts(manager: APIClient) -> None:
    full = create_draft(manager, "T1", description="Tavsif", unit="nusxa")
    empty = manager.post(URL, {"code": "T2", "title": "Bo'sh shakl"}, format="json").json()

    r = manager.get(URL)
    assert r.status_code == 200, r.content
    items = {item["id"]: item for item in r.json()["results"]}
    assert set(items) == {full["id"], empty["id"]}
    for item in items.values():
        assert set(item) == SUMMARY_KEYS  # og'ir maydonlar (columns, rows, rules …) yo'q

    short = items[full["id"]]
    for key in SUMMARY_KEYS - {"rowCount", "columnCount", "ruleCount"}:
        assert short[key] == full[key], key
    # barcha qator tugunlari / barg ustunlar / qo'lda yozilgan qoidalar
    assert (short["rowCount"], short["columnCount"], short["ruleCount"]) == (ROW_COUNT, COLUMN_COUNT, RULE_COUNT)
    blank = items[empty["id"]]
    assert (blank["rowCount"], blank["columnCount"], blank["ruleCount"]) == (0, 0, 0)

    assert listing(manager, "?full=false") == r.json()["results"]


def test_list_full_true_returns_full_templates(manager: APIClient) -> None:
    first = create_draft(manager, "T1")
    second = create_published(manager, "T2")
    items = listing(manager, "?full=true")
    # har bir element — `GET /api/templates/<id>` dagi to'liq obyekt
    assert items == [fetch(manager, first["id"]), fetch(manager, second["id"])]
    assert items[0]["rows"] == first["rows"] and items[0]["rules"] == first["rules"]


def test_list_filters(manager: APIClient) -> None:
    t1 = create_published(manager, "T1")
    t1_draft = new_version(manager, t1["id"])
    t2 = create_draft(manager, "T2")
    t3 = archive(manager, create_published(manager, "T3")["id"])

    def ids(query: str) -> set[int]:
        return {item["id"] for item in listing(manager, query)}

    assert ids("") == {t1["id"], t1_draft["id"], t2["id"], t3["id"]}
    assert ids("?status=draft") == {t1_draft["id"], t2["id"]}
    assert ids("?status=published") == {t1["id"]}
    assert ids("?status=archived") == {t3["id"]}
    assert ids("?code=T1") == {t1["id"], t1_draft["id"]}
    assert ids("?code=T1&status=draft") == {t1_draft["id"]}
    assert ids(f"?familyId={t1['familyId']}") == {t1["id"], t1_draft["id"]}
    assert ids(f"?familyId={t2['familyId']}") == {t2["id"]}
    assert ids(f"?familyId={uuid.uuid4()}") == set()
    assert ids("?code=ZZ9") == set()


@pytest.mark.parametrize("query", ["status=yoq", "full=maybe"])
def test_list_rejects_bad_filter_values(manager: APIClient, query: str) -> None:
    create_draft(manager, "T1")
    assert_error(manager.get(f"{URL}?{query}"), 400, "validation_error")


def test_list_is_in_natural_code_order(manager: APIClient) -> None:
    """Harfli qism alifbo bo'yicha, sonli qism son sifatida: J2 < J10 (matn tartibida aksincha bo'lardi)."""
    for code in ("J10", "J2", "IR", "J1", "A10", "A2"):
        create_draft(manager, code)
    assert [item["code"] for item in listing(manager)] == ["A2", "A10", "IR", "J1", "J2", "J10"]
    assert [item["code"] for item in listing(manager, "?full=true")] == ["A2", "A10", "IR", "J1", "J2", "J10"]


def test_list_shows_newest_version_first_within_a_code(manager: APIClient) -> None:
    v1 = create_published(manager, "J1")
    v2 = publish(manager, new_version(manager, v1["id"])["id"])
    new_version(manager, v2["id"])
    create_draft(manager, "J2")
    create_draft(manager, "IR")
    assert [(item["code"], item["version"]) for item in listing(manager)] == [("IR", 1), ("J1", 3), ("J1", 2), ("J1", 1), ("J2", 1)]


# ───────────── ko'rinish: qoralama — boshqaruvchining ish nusxasi ─────────────


def test_manager_sees_every_version(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    published = create_published(manager, "T2")
    archived = archive(manager, create_published(manager, "T3")["id"])
    assert {item["id"]: item["status"] for item in listing(manager)} == {
        draft["id"]: "draft",
        published["id"]: "published",
        archived["id"]: "archived",
    }
    for template in (draft, published, archived):
        assert fetch(manager, template["id"])["status"] == template["status"]


@pytest.mark.parametrize("viewer", ["akm", "leader"])
def test_drafts_are_hidden_from_akm_and_leader(request: pytest.FixtureRequest, manager: APIClient, viewer: str) -> None:
    client: APIClient = request.getfixturevalue(viewer)
    draft = create_draft(manager, "T1")
    published = create_published(manager, "T2")
    next_draft = new_version(manager, published["id"])  # e'lon qilingan oilaning qoralamasi ham yashirin

    assert [item["id"] for item in listing(client)] == [published["id"]]
    assert [item["id"] for item in listing(client, "?full=true")] == [published["id"]]
    assert listing(client, "?status=draft") == []
    assert [item["id"] for item in listing(client, "?code=T2")] == [published["id"]]
    for hidden in (draft, next_draft):
        assert_error(client.get(url_of(hidden["id"])), 404, "not_found")
    # boshqaruvchi uchun hammasi joyida
    assert {item["id"] for item in listing(manager)} == {draft["id"], published["id"], next_draft["id"]}


@pytest.mark.parametrize("viewer", ["manager", "akm", "leader"])
def test_published_and_archived_versions_are_visible_to_every_role(request: pytest.FixtureRequest, manager: APIClient, viewer: str) -> None:
    client: APIClient = request.getfixturevalue(viewer)
    v1 = create_published(manager, "T1")
    v2 = publish(manager, new_version(manager, v1["id"])["id"])  # v1 arxivga o'tadi

    assert [(item["id"], item["status"]) for item in listing(client)] == [(v2["id"], "published"), (v1["id"], "archived")]
    assert [item["id"] for item in listing(client, "?status=archived")] == [v1["id"]]
    for template in (v1, v2):
        r = client.get(url_of(template["id"]))
        assert r.status_code == 200, r.content
        assert r.json() == fetch(manager, template["id"])


def test_draft_becomes_visible_once_published(manager: APIClient, akm: APIClient) -> None:
    draft = create_draft(manager, "T1")
    assert listing(akm) == []
    publish(manager, draft["id"])
    assert [item["id"] for item in listing(akm)] == [draft["id"]]
    assert fetch(akm, draft["id"])["status"] == "published"
