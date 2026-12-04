"""Qoralamani saqlash: `PATCH /api/templates/<id>`.

Spetsifikatsiya: docs/templates-spec.md — 4.3 (saqlash, tekshiruv tartibi, optimistik qulf `revision`), 3 (kod
o'zgarishi), 4.8 (javobdagi precheck), 6 (audit). Prototip: `templatesApi.test.ts` («kodni o'zgartirib bo'lmaydi …»).
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.core.models import User

from .utils import (
    MANAGER_LOGIN,
    MISSING_ID,
    TEMPLATE_TYPE,
    archive,
    assert_error,
    audit_actions,
    broken_rule,
    create_draft,
    create_published,
    fetch,
    manual_rule,
    new_version,
    patch,
    precheck,
    save,
    template_audit,
)

pytestmark = pytest.mark.django_db


def update_entries() -> list[Any]:
    return [entry for entry in template_audit() if entry.action == "template.update"]


# ───────────── saqlash ─────────────


def test_patch_saves_the_draft_and_returns_template_with_precheck(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    columns = [*draft["columns"], {"key": "b", "label": "B"}]
    r = patch(manager, draft["id"], {"revision": 1, "title": "Yangi nom", "description": "Yangi tavsif", "columns": columns})
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == {"template", "precheck"}

    saved = body["template"]
    assert (saved["title"], saved["description"], saved["columns"]) == ("Yangi nom", "Yangi tavsif", columns)
    assert saved["revision"] == 2
    # yuborilmagan maydonlar joyida
    for key in ("id", "familyId", "code", "version", "status", "rows", "rules", "appliesTo", "scoring", "publishedAt", "createdAt"):
        assert saved[key] == draft[key], key
    assert fetch(manager, draft["id"]) == saved

    assert set(body["precheck"]) == {"issues", "errors", "warnings", "ok"}
    assert body["precheck"] == {"issues": [], "errors": 0, "warnings": 0, "ok": True}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", "Butunlay boshqa nom"),
        ("description", "Tavsif matni"),
        ("kind", "single_row"),
        ("periodicity", "year"),
        ("unit", "nusxa"),
        ("appliesTo", ["national", "district"]),
        ("columns", [{"key": "z", "label": "Z"}]),
        ("rows", [{"code": "9", "label": "To'qqizinchi"}]),
        ("rules", []),
        ("disabledCells", ["2/a"]),
        ("scoring", {"maxScore": 100, "weight": 25}),
        ("autoRuleOverrides", {"T1-G-REQ": {"penalty": 2, "severity": "warning"}}),
        ("sections", ["I. Birinchi bo'lim", "II. Ikkinchi bo'lim"]),
        ("note", "Eslatma"),
    ],
)
def test_every_editable_field_is_saved(manager: APIClient, field: str, value: Any) -> None:
    draft = create_draft(manager, "T1")
    assert draft[field] != value
    saved = save(manager, draft, **{field: value})["template"]
    assert saved[field] == value
    assert saved["revision"] == 2
    assert {key: saved[key] for key in draft if key not in (field, "revision", "updatedAt")} == {
        key: draft[key] for key in draft if key not in (field, "revision", "updatedAt")
    }
    assert fetch(manager, draft["id"]) == saved
    assert len(update_entries()) == 1


@pytest.mark.parametrize("field", ["unit", "sections"])
def test_unit_and_sections_can_be_cleared(manager: APIClient, field: str) -> None:
    value: Any = "nusxa" if field == "unit" else ["I. Bo'lim"]
    draft = create_draft(manager, "T1", **{field: value})
    saved = save(manager, draft, **{field: None})["template"]
    assert saved[field] is None and saved["revision"] == 2


def test_revision_grows_by_one_with_every_save(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    second = save(manager, draft, title="Ikkinchi")["template"]
    third = save(manager, second, title="Uchinchi")["template"]
    assert [draft["revision"], second["revision"], third["revision"]] == [1, 2, 3]
    assert fetch(manager, draft["id"])["title"] == "Uchinchi"


# ───────────── optimistik qulf ─────────────


@pytest.mark.parametrize("body", [{"title": "Yangi nom"}, {"revision": "abc", "title": "Yangi nom"}], ids=["missing", "not-a-number"])
def test_patch_requires_a_revision(manager: APIClient, body: dict[str, Any]) -> None:
    draft = create_draft(manager, "T1")
    assert_error(patch(manager, draft["id"], body), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft
    assert update_entries() == []


def test_stale_revision_is_a_conflict_and_nothing_is_saved(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    first = save(manager, draft, title="Birinchi tahrir")["template"]

    # ikkinchi oyna eski nusxadan saqlamoqchi
    r = patch(manager, draft["id"], {"revision": draft["revision"], "title": "Ikkinchi tahrir", "note": "eskirgan nusxadan"})
    assert_error(r, 409, "conflict")
    assert fetch(manager, draft["id"]) == first
    assert len(update_entries()) == 1

    # bazadagidan katta qiymat ham mos emas
    assert_error(patch(manager, draft["id"], {"revision": 99, "title": "Ikkinchi tahrir"}), 409, "conflict")
    assert fetch(manager, draft["id"]) == first

    # yangilangan nusxadan — o'tadi
    assert save(manager, first, title="Ikkinchi tahrir")["template"]["revision"] == 3


@pytest.mark.parametrize("status", ["published", "archived"])
def test_only_a_draft_can_be_saved(manager: APIClient, status: str) -> None:
    template = create_published(manager, "T1")
    if status == "archived":
        template = archive(manager, template["id"])
    r = patch(manager, template["id"], {"revision": template["revision"], "title": "O'zgartirilgan nom"})
    assert_error(r, 409, "invalid_state")
    assert fetch(manager, template["id"]) == template
    assert update_entries() == []


# ───────────── tekshiruv tartibi: ruxsat → mavjudlik → holat → tana → revision ─────────────


def test_missing_template_is_reported_after_the_permission_check(manager: APIClient, leader: APIClient) -> None:
    body = {"revision": 1, "title": "Yangi nom"}
    assert_error(patch(manager, MISSING_ID, body), 404, "not_found")
    assert_error(patch(leader, MISSING_ID, body), 403, "permission_denied")


@pytest.mark.parametrize(
    "body",
    [{}, {"title": "Yangi nom"}, {"revision": 1, "nomalum": 1}, {"revision": 1, "kind": "pivot"}, {"revision": 99, "title": "Yangi nom"}],
    ids=["empty", "no-revision", "unknown-key", "bad-value", "stale-revision"],
)
def test_state_is_checked_before_the_body_and_the_revision(manager: APIClient, body: dict[str, Any]) -> None:
    published = create_published(manager, "T1")
    assert_error(patch(manager, published["id"], body), 409, "invalid_state")
    assert fetch(manager, published["id"]) == published


@pytest.mark.parametrize(
    "body",
    [{"revision": 99, "nomalum": 1}, {"revision": 99, "kind": "pivot"}, {"revision": 99, "title": ""}],
    ids=["unknown-key", "bad-value", "blank-title"],
)
def test_body_is_checked_before_the_revision(manager: APIClient, body: dict[str, Any]) -> None:
    draft = create_draft(manager, "T1")
    assert_error(patch(manager, draft["id"], body), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft


# ───────────── hech narsa o'zgarmagan ─────────────


@pytest.mark.parametrize(
    "fields", [[], ["title"], ["title", "columns", "rows", "rules", "appliesTo", "scoring"]], ids=["none", "one", "many"]
)
def test_noop_patch_keeps_the_revision_and_writes_no_audit(manager: APIClient, fields: list[str]) -> None:
    draft = create_draft(manager, "T1")
    r = patch(manager, draft["id"], {"revision": 1, **{key: draft[key] for key in fields}})
    assert r.status_code == 200, r.content
    assert set(r.json()) == {"template", "precheck"}
    assert r.json()["template"]["revision"] == 1
    after = fetch(manager, draft["id"])
    assert {k: v for k, v in after.items() if k != "updatedAt"} == {k: v for k, v in draft.items() if k != "updatedAt"}
    assert update_entries() == []
    assert audit_actions(draft["id"]) == ["template.create"]


# ───────────── noto'g'ri tana ─────────────


@pytest.mark.parametrize(
    "extra",
    [
        {"id": 77},
        {"status": "published"},
        {"version": 2},
        {"familyId": "0b0f4f0e-3c56-4a43-9f0c-6a1f4c1f7c11"},
        {"publishedAt": "2026-01-10T09:00:00+05:00"},
        {"archivedAt": None},
        {"createdAt": "2026-01-10T09:00:00+05:00"},
        {"updatedAt": "2026-01-10T09:00:00+05:00"},
        {"rowCount": 1},
        {"nomalum": "kalit"},
    ],
    ids=lambda extra: next(iter(extra)),
)
def test_patch_rejects_unknown_and_read_only_keys(manager: APIClient, extra: dict[str, Any]) -> None:
    draft = create_draft(manager, "T1")
    r = patch(manager, draft["id"], {"revision": 1, "title": "Yangi nom", **extra})
    assert_error(r, 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft
    assert update_entries() == []


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({"title": ""}, id="blank-title"),
        pytest.param({"title": "n" * 301}, id="long-title"),
        pytest.param({"kind": "pivot"}, id="unknown-kind"),
        pytest.param({"periodicity": "month"}, id="unknown-periodicity"),
        pytest.param({"appliesTo": ["village"]}, id="unknown-applies-to"),
        pytest.param({"columns": [{"label": "A"}]}, id="column-without-key"),
        pytest.param({"rows": [{"label": "Jami"}]}, id="row-without-code"),
        pytest.param({"rules": [manual_rule("T1", severity="fatal")]}, id="rule-with-unknown-severity"),
    ],
)
def test_patch_rejects_broken_structure(manager: APIClient, fields: dict[str, Any]) -> None:
    draft = create_draft(manager, "T1")
    assert_error(patch(manager, draft["id"], {"revision": 1, **fields}), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft
    assert update_entries() == []


# ───────────── precheck xatolari saqlashni to'xtatmaydi ─────────────


def test_draft_with_precheck_errors_is_still_saved(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    bad = broken_rule("T1")
    body = save(manager, draft, appliesTo=[], rules=[*draft["rules"], bad])

    saved, check = body["template"], body["precheck"]
    assert saved["appliesTo"] == [] and saved["rules"] == [*draft["rules"], bad]
    assert (saved["status"], saved["revision"]) == ("draft", 2)
    assert fetch(manager, draft["id"]) == saved

    errors = [issue for issue in check["issues"] if issue["level"] == "error"]
    assert check["ok"] is False and check["errors"] == len(errors) >= 2
    assert any("Kimlar to'ldiradi" in issue["message"] for issue in errors)
    assert any(issue.get("ruleId") == bad["id"] for issue in errors)

    # tuzatilgach — toza
    fixed = save(manager, saved, appliesTo=["region"], rules=draft["rules"])
    assert fixed["precheck"]["ok"] is True and fixed["precheck"]["errors"] == 0


def test_patch_response_carries_the_precheck_of_the_saved_template(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    body = save(manager, draft, rules=[*draft["rules"], broken_rule("T1")])
    assert body["precheck"]["ok"] is False
    assert body["precheck"] == precheck(manager, draft["id"])


# ───────────── kod o'zgarishi (3-bo'lim) ─────────────


def test_code_of_a_never_published_family_can_change_to_a_free_code(manager: APIClient) -> None:
    draft = create_draft(manager, "Q1")
    saved = save(manager, draft, code="Q2")["template"]
    assert (saved["code"], saved["familyId"], saved["version"], saved["revision"]) == ("Q2", draft["familyId"], 1, 2)
    assert fetch(manager, draft["id"])["code"] == "Q2"
    # eski kod bo'shadi
    assert create_draft(manager, "Q1")["familyId"] != draft["familyId"]


@pytest.mark.parametrize("holder", ["draft", "published"])
def test_code_cannot_change_to_a_taken_code(manager: APIClient, holder: str) -> None:
    if holder == "draft":
        create_draft(manager, "J2")
    else:
        create_published(manager, "J2")
    draft = create_draft(manager, "Q1")
    assert_error(patch(manager, draft["id"], {"revision": 1, "code": "J2"}), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft
    assert update_entries() == []


@pytest.mark.parametrize("code", ["q2", "2Q", "Q-2", "", "A234567890123"])
def test_code_cannot_change_to_a_badly_formatted_code(manager: APIClient, code: str) -> None:
    draft = create_draft(manager, "Q1")
    assert_error(patch(manager, draft["id"], {"revision": 1, "code": code}), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft


@pytest.mark.parametrize("first_version", ["published", "archived"])
def test_code_of_an_ever_published_family_is_frozen(manager: APIClient, first_version: str) -> None:
    v1 = create_published(manager, "T1")
    draft = new_version(manager, v1["id"])
    if first_version == "archived":
        archive(manager, v1["id"])

    r = patch(manager, draft["id"], {"revision": 1, "code": "T9"})
    assert_error(r, 409, "invalid_state")
    assert fetch(manager, draft["id"]) == draft
    assert update_entries() == []

    # o'sha kodning o'zi — o'zgarish emas; boshqa maydonlar saqlanadi
    saved = save(manager, draft, code="T1", title="Ikkinchi versiya")["template"]
    assert (saved["code"], saved["title"], saved["revision"]) == ("T1", "Ikkinchi versiya", 2)


def test_server_does_not_rewrite_references_when_the_code_changes(manager: APIClient) -> None:
    """Havolalarni yangi kodga ko'chirish — mijoz (konstruktor) ishi; server yuborilganini saqlaydi."""
    rules = [
        manual_rule("Q1"),
        {
            "id": "Q1-R02",
            "type": "cross_table",
            "left": "Q1:1/a",
            "op": "==",
            "right": "Q1:2/a",
            "severity": "error",
            "message": "Mos emas",
        },
    ]
    overrides = {"Q1-AUTO-SUM-1": {"penalty": 2}}
    draft = create_draft(manager, "Q1", rules=rules, autoRuleOverrides=overrides)
    saved = save(manager, draft, code="Q2")["template"]
    assert saved["code"] == "Q2"
    assert saved["rules"] == rules
    assert saved["autoRuleOverrides"] == overrides


# ───────────── audit ─────────────


def test_update_is_audited_with_changed_fields_only(manager: APIClient) -> None:
    draft = create_draft(manager, "T1", description="Eski tavsif")
    rows = [*draft["rows"], {"code": "3", "label": "Uchinchi"}]
    save(manager, draft, title="Yangi nom", description="Eski tavsif", rows=rows)

    (entry,) = update_entries()
    assert (entry.object_type, entry.object_id, entry.role) == (TEMPLATE_TYPE, str(draft["id"]), "manager")
    assert entry.actor_id == User.objects.get(login=MANAGER_LOGIN).pk
    assert (entry.before["title"], entry.after["title"]) == (draft["title"], "Yangi nom")
    assert "rows" in entry.before and "rows" in entry.after
    # o'zgarmagan maydonlar yozuvga kirmaydi
    for untouched in ("description", "columns", "rules", "code"):
        assert untouched not in entry.before and untouched not in entry.after, untouched
