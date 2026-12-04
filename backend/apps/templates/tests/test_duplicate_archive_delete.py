"""Nusxa olish, arxivlash va o'chirish: `POST …/duplicate`, `POST …/archive`, `DELETE /api/templates/<id>`.

Spetsifikatsiya: docs/templates-spec.md — 4.6 (nusxa: yangi oila, o'z kodiga havolalar yangi kodga ko'chadi — frontend
`renameTemplateCode` bilan bir xil), 4.7 (arxivlash va o'chirish), 3 (butunlay arxivlangan oilaning kodi bo'shaydi).
Prototip: `templatesApi.test.ts` («nusxa yangi kod oladi …», «arxivlangan oilaning kodi qayta ishlatilishi mumkin»).
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.templates.models import Template

from .utils import (
    MISSING_ID,
    URL,
    archive,
    assert_error,
    audit_actions,
    content_of,
    create_draft,
    create_published,
    fetch,
    manual_rule,
    new_version,
    publish,
    template_audit,
    template_body,
    url_of,
)

pytestmark = pytest.mark.django_db

#: nusxada o'zgarmasdan ko'chadigan maydonlar (kod, nom, qoidalar va avto-qoida sozlamalaridan tashqari)
COPIED_AS_IS = (
    "description",
    "kind",
    "periodicity",
    "unit",
    "appliesTo",
    "columns",
    "rows",
    "disabledCells",
    "scoring",
    "sections",
    "note",
)


def duplicate(client: APIClient, pk: int, code: str, title: str = "Nusxa") -> Any:
    return client.post(url_of(pk, "duplicate"), {"code": code, "title": title}, format="json")


def rule(rule_id: str, rule_type: str, **fields: Any) -> dict[str, Any]:
    return {"id": rule_id, "type": rule_type, "severity": "warning", "message": "Qoida buzildi", **fields}


# ───────────── POST /api/templates/<id>/duplicate ─────────────


def test_duplicate_creates_a_draft_in_a_new_family(manager: APIClient) -> None:
    source = create_published(manager, "T1", description="Tavsif", unit="nusxa", disabledCells=["2/a"], note="Eslatma")
    r = duplicate(manager, source["id"], "T1X", "Sinov shakli (nusxa)")
    assert r.status_code == 201, r.content
    copy = r.json()
    assert copy["id"] != source["id"]
    assert copy["familyId"] != source["familyId"]
    assert (copy["code"], copy["title"], copy["version"], copy["status"]) == ("T1X", "Sinov shakli (nusxa)", 1, "draft")
    assert copy["publishedAt"] is None
    for key in COPIED_AS_IS:
        assert copy[key] == source[key], key
    # o'z kodi bilan boshlangan qoida identifikatori yangi kodga ko'chgan
    assert copy["rules"] == [manual_rule("T1X")]

    assert fetch(manager, copy["id"]) == copy
    assert fetch(manager, source["id"]) == source  # manba o'zgarmagan
    assert audit_actions().count("template.duplicate") == 1


def test_duplicate_moves_own_references_to_the_new_code(manager: APIClient) -> None:
    rules = [
        rule("T1-R01", "row_compare", left="1.1", op="<=", right="2", columns="*"),
        # o'z kodiga va boshqa shaklga (J9) havola
        rule("T1-R02", "cross_table", left="T1:1/a", op="==", right="J9:org/fond.nomda"),
        # AT1 — boshqa shakl kodi (T1 bilan tugaydi, lekin T1 emas)
        rule("T1-R03", "cross_table", left="AT1:1/a", op="<=", right="T1:2/g.x"),
        rule("T1-R04", "period_change", cell="T1:1/a", maxChange=0.1),
        rule("T1-R05", "conditional_required", **{"if": "T1:1/a > 0 || (T1:2/a > 0)", "then": "T1:1/g.x"}),
        # T10-… — boshqa prefiks: «T1-» bilan boshlanmaydi
        rule("T10-R01", "row_equals", left="1.1", right="1.2", columns="*"),
    ]
    overrides = {"T1-AUTO-SUM-1": {"penalty": 2}, "T1-G-REQ": {"severity": "warning"}}
    source = create_draft(manager, "T1", rules=rules, autoRuleOverrides=overrides)

    r = duplicate(manager, source["id"], "T1X")
    assert r.status_code == 201, r.content
    copy = r.json()
    assert copy["rules"] == [
        {**rules[0], "id": "T1X-R01"},
        {**rules[1], "id": "T1X-R02", "left": "T1X:1/a"},
        {**rules[2], "id": "T1X-R03", "right": "T1X:2/g.x"},
        {**rules[3], "id": "T1X-R04", "cell": "T1X:1/a"},
        {**rules[4], "id": "T1X-R05", "if": "T1X:1/a > 0 || (T1X:2/a > 0)", "then": "T1X:1/g.x"},
        rules[5],
    ]
    assert copy["autoRuleOverrides"] == {"T1X-AUTO-SUM-1": {"penalty": 2}, "T1X-G-REQ": {"severity": "warning"}}
    # boshqa shakllarga havolalar saqlangan
    assert copy["rules"][1]["right"] == "J9:org/fond.nomda" and copy["rules"][2]["left"] == "AT1:1/a"

    after = fetch(manager, source["id"])
    assert after == source
    assert after["rules"] == rules and after["autoRuleOverrides"] == overrides


@pytest.mark.parametrize("status", ["draft", "published", "archived"])
def test_any_version_can_be_duplicated(manager: APIClient, status: str) -> None:
    source = create_draft(manager, "T1") if status == "draft" else create_published(manager, "T1")
    if status == "archived":
        source = archive(manager, source["id"])
    r = duplicate(manager, source["id"], "T2")
    assert r.status_code == 201, r.content
    assert (r.json()["status"], r.json()["version"], r.json()["code"]) == ("draft", 1, "T2")
    assert r.json()["familyId"] != source["familyId"]
    assert fetch(manager, source["id"]) == source


def test_duplicate_of_a_later_version_starts_again_from_version_one(manager: APIClient) -> None:
    v1 = create_published(manager, "T1")
    v2 = publish(manager, new_version(manager, v1["id"])["id"])
    r = duplicate(manager, v2["id"], "T2")
    assert r.status_code == 201, r.content
    copy = r.json()
    assert (copy["version"], copy["status"]) == (1, "draft")
    assert copy["familyId"] != v1["familyId"]
    assert fetch(manager, v2["id"]) == v2


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"title": "Nusxa"}, id="no-code"),
        pytest.param({"code": "T2"}, id="no-title"),
        pytest.param({"code": "T2", "title": ""}, id="blank-title"),
        pytest.param({"code": "T2", "title": "Nusxa", "nomalum": 1}, id="unknown-key"),
        pytest.param({"code": "T2", "title": "Nusxa", "description": "Tavsif"}, id="extra-template-field"),
        pytest.param({"code": "t2", "title": "Nusxa"}, id="lowercase-code"),
        pytest.param({"code": "2T", "title": "Nusxa"}, id="code-starts-with-digit"),
        pytest.param({"code": "T-2", "title": "Nusxa"}, id="code-with-dash"),
        pytest.param({"code": "A234567890123", "title": "Nusxa"}, id="code-too-long"),
        pytest.param({"code": "T1", "title": "Nusxa"}, id="code-of-the-source"),
        pytest.param({"code": "T9", "title": "Nusxa"}, id="code-of-another-family"),
    ],
)
def test_duplicate_rejects_a_bad_body_or_a_taken_code(manager: APIClient, body: dict[str, Any]) -> None:
    source = create_published(manager, "T1")
    create_draft(manager, "T9")
    actions = audit_actions()

    r = manager.post(url_of(source["id"], "duplicate"), body, format="json")
    assert_error(r, 400, "validation_error")
    assert Template.objects.count() == 2
    assert fetch(manager, source["id"]) == source
    assert audit_actions() == actions


def test_duplicate_of_a_missing_template_is_404(manager: APIClient) -> None:
    assert_error(duplicate(manager, MISSING_ID, "T2"), 404, "not_found")
    assert not Template.objects.exists()


# ───────────── POST /api/templates/<id>/archive ─────────────


def test_archive_moves_a_published_version_to_the_archive(manager: APIClient, akm: APIClient) -> None:
    published = create_published(manager, "T1")
    r = manager.post(url_of(published["id"], "archive"))
    assert r.status_code == 200, r.content
    body = r.json()
    assert (body["id"], body["status"]) == (published["id"], "archived")
    assert body["archivedAt"] is not None
    assert content_of(body) == content_of(published)
    assert (body["version"], body["familyId"], body["publishedAt"]) == (1, published["familyId"], published["publishedAt"])
    assert fetch(manager, published["id"]) == body
    assert Template.objects.get(pk=published["id"]).status == "archived"
    assert audit_actions(published["id"]) == ["template.create", "template.publish", "template.archive"]
    # arxiv versiya hammaga ochiq qoladi (eski hisobotlar unga bog'langan bo'lishi mumkin)
    assert fetch(akm, published["id"])["status"] == "archived"


def test_archiving_twice_changes_nothing_and_is_not_audited_again(manager: APIClient) -> None:
    archived = archive(manager, create_published(manager, "T1")["id"])
    again = manager.post(url_of(archived["id"], "archive"))
    assert again.status_code == 200, again.content
    assert again.json() == archived
    assert fetch(manager, archived["id"]) == archived
    assert audit_actions().count("template.archive") == 1


def test_draft_cannot_be_archived(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    assert_error(manager.post(url_of(draft["id"], "archive")), 409, "invalid_state")
    assert fetch(manager, draft["id"]) == draft
    assert "template.archive" not in audit_actions()

    # e'lon qilingan oilaning qoralamasi ham arxivlanmaydi
    next_draft = new_version(manager, create_published(manager, "T2")["id"])
    assert_error(manager.post(url_of(next_draft["id"], "archive")), 409, "invalid_state")
    assert fetch(manager, next_draft["id"]) == next_draft


def test_archive_of_a_missing_template_is_404(manager: APIClient) -> None:
    assert_error(manager.post(url_of(MISSING_ID, "archive")), 404, "not_found")


def test_code_of_a_fully_archived_family_can_be_reused(manager: APIClient) -> None:
    old = create_published(manager, "T1")
    taken = manager.post(URL, template_body("T1", title="Yangi shakl"), format="json")
    assert_error(taken, 400, "validation_error")  # oila hali arxivlanmagan — kod band

    archive(manager, old["id"])
    r = manager.post(URL, template_body("T1", title="Yangi shakl"), format="json")
    assert r.status_code == 201, r.content
    fresh = r.json()
    assert (fresh["code"], fresh["version"], fresh["status"]) == ("T1", 1, "draft")
    assert fresh["familyId"] != old["familyId"]

    # yangi oila e'lon qilinadi; eski arxiv versiya joyida va o'zgarmagan
    assert publish(manager, fresh["id"])["status"] == "published"
    assert fetch(manager, old["id"])["status"] == "archived"


def test_code_stays_taken_while_the_family_still_has_a_draft(manager: APIClient) -> None:
    """Oilaning e'lon qilingan versiyasi arxivlangan, lekin qoralamasi bor — oila «butunlay arxivlangan» emas."""
    v1 = create_published(manager, "T1")
    new_version(manager, v1["id"])
    archive(manager, v1["id"])
    assert_error(manager.post(URL, template_body("T1", title="Yangi shakl"), format="json"), 400, "validation_error")


# ───────────── DELETE /api/templates/<id> ─────────────


def test_delete_removes_a_draft(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    r = manager.delete(url_of(draft["id"]))
    assert r.status_code == 204, r.content
    assert r.content == b""
    assert not Template.objects.filter(pk=draft["id"]).exists()
    assert_error(manager.get(url_of(draft["id"])), 404, "not_found")
    assert draft["id"] not in {item["id"] for item in manager.get(URL).json()["results"]}

    (entry,) = [e for e in template_audit() if e.action == "template.delete"]
    assert entry.object_id == str(draft["id"])
    # `before`: kod, nom, versiya
    recorded = list(entry.before.values())
    assert "T1" in recorded and draft["title"] in recorded and 1 in recorded

    # ikkinchi marta — endi yo'q
    assert_error(manager.delete(url_of(draft["id"])), 404, "not_found")


@pytest.mark.parametrize("status", ["published", "archived"])
def test_only_a_draft_can_be_deleted(manager: APIClient, status: str) -> None:
    template = create_published(manager, "T1")
    if status == "archived":
        template = archive(manager, template["id"])
    body = assert_error(manager.delete(url_of(template["id"])), 409, "invalid_state")
    assert "Faqat qoralamani o'chirish mumkin" in body["detail"]
    assert Template.objects.filter(pk=template["id"]).exists()
    assert fetch(manager, template["id"]) == template
    assert "template.delete" not in audit_actions()


def test_deleting_the_draft_of_a_published_family_keeps_the_published_version(manager: APIClient) -> None:
    v1 = create_published(manager, "T1")
    draft = new_version(manager, v1["id"])
    assert manager.delete(url_of(draft["id"])).status_code == 204
    assert fetch(manager, v1["id"]) == v1
    assert list(Template.objects.values_list("pk", flat=True)) == [v1["id"]]

    # yangi versiya yana «oiladagi eng katta + 1» dan boshlanadi
    again = new_version(manager, v1["id"])
    assert (again["version"], again["familyId"]) == (2, v1["familyId"])


def test_deleting_a_draft_frees_its_code(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    assert manager.delete(url_of(draft["id"])).status_code == 204
    fresh = create_draft(manager, "T1")
    assert fresh["familyId"] != draft["familyId"]


def test_delete_of_a_missing_template_is_404(manager: APIClient) -> None:
    assert_error(manager.delete(url_of(MISSING_ID)), 404, "not_found")
