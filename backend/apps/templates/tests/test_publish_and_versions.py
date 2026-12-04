"""E'lon qilish, yangi versiya va 19-invariant («e'lon qilingan versiyaning mazmuni hech qachon o'zgarmaydi»).

Spetsifikatsiya: docs/templates-spec.md — 1 (holatlar mashinasi), 2 («Baza cheklovlari», «Model darajasidagi himoya»),
3 (kod bandligi), 4.4 (`publish`), 4.5 (`new-version`). Prototip: `templatesApi.test.ts` (O16 — versiyalash,
Y15 — buzuq shablon e'lon qilinmaydi).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.templates.models import PublishedTemplateImmutable, Template, TemplateNotDeletable

from .utils import (
    MISSING_ID,
    URL,
    archive,
    assert_error,
    audit_actions,
    broken_rule,
    content_of,
    create_draft,
    create_published,
    fetch,
    listing,
    make_template,
    new_version,
    patch,
    precheck,
    publish,
    save,
    snapshot,
    template_audit,
    url_of,
)

pytestmark = pytest.mark.django_db

PREFIX = "E'lon qilib bo'lmaydi:"


# ───────────── POST /api/templates/<id>/publish ─────────────


def test_publish_makes_the_draft_published(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    r = manager.post(url_of(draft["id"], "publish"))
    assert r.status_code == 200, r.content
    body = r.json()
    assert (body["id"], body["familyId"], body["version"], body["status"]) == (draft["id"], draft["familyId"], 1, "published")
    assert body["publishedAt"] is not None and body["archivedAt"] is None
    datetime.fromisoformat(body["publishedAt"])
    assert content_of(body) == content_of(draft)
    assert body["revision"] > draft["revision"]
    assert fetch(manager, draft["id"]) == body
    assert Template.objects.get(pk=draft["id"]).status == "published"
    assert audit_actions(draft["id"]) == ["template.create", "template.publish"]


def test_publish_accepts_the_current_revision(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    saved = save(manager, draft, title="Tayyor shakl")["template"]
    published = publish(manager, draft["id"], revision=saved["revision"])
    assert (published["status"], published["title"]) == ("published", "Tayyor shakl")


def test_publish_with_a_stale_revision_is_a_conflict(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    saved = save(manager, draft, title="Boshqa oynada o'zgartirilgan")["template"]
    r = manager.post(url_of(draft["id"], "publish"), {"revision": draft["revision"]}, format="json")
    assert_error(r, 409, "conflict")
    assert fetch(manager, draft["id"]) == saved  # qoralamaligicha qoldi
    assert "template.publish" not in audit_actions()


def test_publish_of_a_missing_template_is_404(manager: APIClient) -> None:
    assert_error(manager.post(url_of(MISSING_ID, "publish")), 404, "not_found")


@pytest.mark.parametrize("status", ["published", "archived"])
def test_only_a_draft_can_be_published(manager: APIClient, status: str) -> None:
    template = create_published(manager, "T1")
    if status == "archived":
        template = archive(manager, template["id"])
    body = assert_error(manager.post(url_of(template["id"], "publish")), 409, "invalid_state")
    assert "Faqat qoralamani e'lon qilish mumkin" in body["detail"]
    assert fetch(manager, template["id"]) == template
    assert audit_actions().count("template.publish") == 1


def test_publish_error_message_counts_errors_and_quotes_the_first(manager: APIClient) -> None:
    """`E'lon qilib bo'lmaydi: N ta xato — <birinchi xato matni>` (bo'sh shakl: qatorlar ham, ustunlar ham yo'q)."""
    draft = manager.post(URL, {"code": "T1", "title": "Bo'sh shakl"}, format="json").json()
    errors = [issue for issue in precheck(manager, draft["id"])["issues"] if issue["level"] == "error"]
    assert len(errors) > 1

    body = assert_error(manager.post(url_of(draft["id"], "publish")), 409, "invalid_state")
    assert body["detail"].startswith(PREFIX)
    assert body["detail"] == f"{PREFIX} {len(errors)} ta xato — {errors[0]['message']}"
    assert fetch(manager, draft["id"]) == draft
    assert "template.publish" not in audit_actions()


def test_publish_is_refused_when_nobody_fills_the_template(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    saved = save(manager, draft, appliesTo=[])["template"]
    body = assert_error(manager.post(url_of(draft["id"], "publish")), 409, "invalid_state")
    assert body["detail"].startswith(f"{PREFIX} 1 ta xato — ")
    assert "Kimlar to'ldiradi" in body["detail"]
    assert fetch(manager, draft["id"]) == saved


def test_publish_is_refused_when_a_rule_points_to_a_missing_row(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    saved = save(manager, draft, rules=[*draft["rules"], broken_rule("T1", missing_row="404")])["template"]
    body = assert_error(manager.post(url_of(draft["id"], "publish")), 409, "invalid_state")
    assert body["detail"].startswith(PREFIX)
    assert "404" in body["detail"]
    assert fetch(manager, draft["id"]) == saved

    # qoida tuzatilgach — e'lon qilinadi
    save(manager, saved, rules=draft["rules"])
    assert publish(manager, draft["id"])["status"] == "published"


def test_precheck_warnings_do_not_block_publishing(manager: APIClient) -> None:
    draft = create_draft(manager, "T1", disabledCells=["9/a"])  # yo'q qatordagi yopiq katak — faqat ogohlantirish
    check = precheck(manager, draft["id"])
    assert (check["errors"], check["ok"]) == (0, True) and check["warnings"] >= 1
    assert publish(manager, draft["id"])["status"] == "published"


def test_publish_is_refused_when_the_code_is_taken_by_another_family(manager: APIClient) -> None:
    holder = create_published(manager, "T1")
    # API band kodli qoralamani yaratishga yo'l qo'ymaydi — holat to'g'ridan-to'g'ri bazada tayyorlanadi
    draft = make_template("T1", status="draft")
    actions = audit_actions()

    assert_error(manager.post(url_of(draft.pk, "publish")), 409, "invalid_state")
    assert Template.objects.get(pk=draft.pk).status == "draft"
    assert fetch(manager, holder["id"]) == holder
    assert audit_actions() == actions


def test_older_draft_cannot_be_published_over_a_newer_version(manager: APIClient) -> None:
    """Sun'iy holat (prototip testidagi kabi): oilada v3 e'lon qilingan, v2 raqamli qoralama bor."""
    family = uuid.uuid4()
    current = make_template("T1", status="published", number=3, family=family)
    stale = make_template("T1", status="draft", number=2, family=family)

    body = assert_error(manager.post(url_of(stale.pk, "publish")), 409, "invalid_state")
    assert "eski versiyani e'lon qilib bo'lmaydi" in body["detail"]
    assert Template.objects.get(pk=stale.pk).status == "draft"
    current.refresh_from_db()
    assert (current.status, current.archived_at) == ("published", None)
    assert template_audit() == []


def test_publishing_a_new_version_archives_the_previous_one(manager: APIClient, akm: APIClient) -> None:
    v1 = create_published(manager, "T1")
    draft = new_version(manager, v1["id"])
    save(manager, draft, title="Ikkinchi versiya")

    v2 = publish(manager, draft["id"])
    assert (v2["status"], v2["version"], v2["title"]) == ("published", 2, "Ikkinchi versiya")

    old = fetch(manager, v1["id"])
    assert old["status"] == "archived" and old["archivedAt"] is not None
    datetime.fromisoformat(old["archivedAt"])
    assert content_of(old) == content_of(v1)
    assert (old["version"], old["familyId"], old["publishedAt"]) == (1, v1["familyId"], v1["publishedAt"])

    # e'lon qilish bilan birga o'rnini bo'shatgan versiya uchun ham audit yozuvi
    assert audit_actions(v1["id"])[-1] == "template.archive" and audit_actions(v1["id"]).count("template.archive") == 1
    assert audit_actions(v2["id"])[-1] == "template.publish"
    # AKM uchun: amaldagi versiya — v2, eski hisobotlar bog'langan v1 — arxivda
    assert [(item["version"], item["status"]) for item in listing(akm, "?code=T1")] == [(2, "published"), (1, "archived")]


def test_failed_publish_of_a_new_version_changes_nothing(manager: APIClient) -> None:
    v1 = create_published(manager, "T1")
    draft = new_version(manager, v1["id"])
    broken = save(manager, draft, appliesTo=[])["template"]
    actions = audit_actions()

    assert_error(manager.post(url_of(draft["id"], "publish")), 409, "invalid_state")
    assert fetch(manager, draft["id"]) == broken
    assert fetch(manager, v1["id"]) == v1  # avvalgi versiya e'lon qilinganicha turibdi
    assert audit_actions() == actions


# ───────────── POST /api/templates/<id>/new-version ─────────────


def test_new_version_creates_a_draft_copy(manager: APIClient) -> None:
    v1 = create_published(
        manager,
        "T1",
        description="Tavsif",
        unit="nusxa",
        disabledCells=["2/a"],
        autoRuleOverrides={"T1-G-REQ": {"penalty": 2}},
        note="Eslatma",
    )
    r = manager.post(url_of(v1["id"], "new-version"))
    assert r.status_code == 201, r.content
    draft = r.json()
    assert draft["id"] != v1["id"]
    assert (draft["familyId"], draft["code"], draft["version"], draft["status"]) == (v1["familyId"], "T1", 2, "draft")
    assert (draft["publishedAt"], draft["revision"]) == (None, 1)
    assert content_of(draft) == content_of(v1)  # mazmun to'liq nusxalangan

    assert fetch(manager, draft["id"]) == draft
    assert fetch(manager, v1["id"]) == v1  # manba (holati ham) o'zgarmagan
    assert audit_actions().count("template.new_version") == 1


def test_new_version_returns_the_existing_draft(manager: APIClient) -> None:
    v1 = create_published(manager, "T1")
    first = new_version(manager, v1["id"])

    again = manager.post(url_of(v1["id"], "new-version"))
    assert again.status_code == 200, again.content
    assert again.json() == first

    on_the_draft = manager.post(url_of(first["id"], "new-version"))
    assert on_the_draft.status_code == 200, on_the_draft.content
    assert on_the_draft.json() == first

    assert Template.objects.filter(family=v1["familyId"]).count() == 2
    assert Template.objects.filter(family=v1["familyId"], status="draft").count() == 1
    assert audit_actions().count("template.new_version") == 1


def test_new_version_of_a_never_published_draft_returns_itself(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    r = manager.post(url_of(draft["id"], "new-version"))
    assert r.status_code == 200, r.content
    assert r.json() == draft
    assert Template.objects.count() == 1
    assert "template.new_version" not in audit_actions()


def test_new_version_is_created_only_from_the_latest_version(manager: APIClient) -> None:
    v1 = create_published(manager, "T1")
    v2 = publish(manager, new_version(manager, v1["id"])["id"])  # v1 arxivga o'tdi
    archived_v1 = fetch(manager, v1["id"])

    body = assert_error(manager.post(url_of(v1["id"], "new-version")), 409, "invalid_state")
    assert "eng so'nggi" in body["detail"]
    assert Template.objects.count() == 2
    assert fetch(manager, v1["id"]) == archived_v1

    v3 = new_version(manager, v2["id"])
    assert (v3["version"], v3["familyId"], v3["status"]) == (3, v1["familyId"], "draft")
    # endi oilada qoralama bor: eski versiyadan so'ralsa ham o'sha qoralama qaytadi
    r = manager.post(url_of(v1["id"], "new-version"))
    assert r.status_code == 200, r.content
    assert r.json() == v3


def test_new_version_from_an_archived_latest_version(manager: APIClient) -> None:
    v1 = archive(manager, create_published(manager, "T1")["id"])
    draft = new_version(manager, v1["id"])
    assert (draft["version"], draft["status"], draft["familyId"], draft["publishedAt"]) == (2, "draft", v1["familyId"], None)
    assert content_of(draft) == content_of(v1)
    assert fetch(manager, v1["id"]) == v1


def test_new_version_is_refused_when_the_code_was_reused_by_another_family(manager: APIClient) -> None:
    old = archive(manager, create_published(manager, "T1")["id"])
    create_draft(manager, "T1")  # oila butunlay arxivda — kod bo'sh edi, endi boshqa oilada
    actions = audit_actions()

    assert_error(manager.post(url_of(old["id"], "new-version")), 409, "invalid_state")
    assert Template.objects.count() == 2
    assert fetch(manager, old["id"]) == old
    assert audit_actions() == actions


def test_new_version_of_a_missing_template_is_404(manager: APIClient) -> None:
    assert_error(manager.post(url_of(MISSING_ID, "new-version")), 404, "not_found")


# ───────────── 19-invariant: API orqali ─────────────


@pytest.mark.parametrize("status", ["published", "archived"])
def test_published_content_cannot_be_changed_through_the_api(manager: APIClient, status: str) -> None:
    template = create_published(manager, "T1")
    if status == "archived":
        template = archive(manager, template["id"])
    changes: list[dict[str, Any]] = [
        {"title": "Yashirin tahrir"},
        {"code": "T9"},
        {"columns": []},
        {"rows": []},
        {"rules": []},
        {"scoring": {"maxScore": 100, "weight": 99}},
        {"appliesTo": ["national"]},
    ]
    for fields in changes:
        assert_error(patch(manager, template["id"], {"revision": template["revision"], **fields}), 409, "invalid_state")
    assert_error(manager.delete(url_of(template["id"])), 409, "invalid_state")
    assert fetch(manager, template["id"]) == template


def test_editing_the_next_version_never_touches_the_published_one(manager: APIClient) -> None:
    v1 = create_published(manager, "T1")
    draft = new_version(manager, v1["id"])
    save(
        manager,
        draft,
        title="Qayta ishlangan shakl",
        columns=[{"key": "z", "label": "Z"}],
        rows=[{"code": "9", "label": "To'qqizinchi"}],
        rules=[],
        appliesTo=["district"],
    )
    assert fetch(manager, v1["id"]) == v1

    publish(manager, draft["id"])
    old = fetch(manager, v1["id"])
    assert old["status"] == "archived"
    assert content_of(old) == content_of(v1)  # arxivga o'tdi, lekin mazmuni o'sha


# ───────────── 19-invariant: model darajasida (view'ni chetlab o'tganda ham) ─────────────

#: mazmun maydoni → yangi qiymat (2-bo'lim: `code` … `note`, `number`, `family`)
CONTENT_CHANGES: dict[str, Any] = {
    "code": "ZZ9",
    "title": "Boshqa nom",
    "description": "O'zgargan tavsif",
    "kind": "single_row",
    "periodicity": "year",
    "number": 7,
    "unit": "dona",
    "applies_to": ["national"],
    "columns": [{"key": "z", "label": "Z"}],
    "rows": [{"code": "9", "label": "To'qqizinchi"}],
    "rules": [],
    "disabled_cells": ["2/a"],
    "scoring": {"maxScore": 50, "weight": 1},
    "auto_rule_overrides": {"T1-G-REQ": {"penalty": 1}},
    "sections": ["I. Bo'lim"],
    "note": "Izoh",
    "family": uuid.UUID("0b0f4f0e-3c56-4a43-9f0c-6a1f4c1f7c11"),
}


def test_protection_errors_are_runtime_errors() -> None:
    assert issubclass(PublishedTemplateImmutable, RuntimeError)
    assert issubclass(TemplateNotDeletable, RuntimeError)


@pytest.mark.parametrize("status", ["published", "archived"])
@pytest.mark.parametrize("field", list(CONTENT_CHANGES))
def test_model_refuses_to_save_changed_content_of_a_non_draft(status: str, field: str) -> None:
    pk = make_template("T1", status=status).pk
    before = snapshot(pk)
    row = Template.objects.get(pk=pk)
    assert getattr(row, field) != CONTENT_CHANGES[field]
    setattr(row, field, CONTENT_CHANGES[field])
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        row.save()
    assert snapshot(pk) == before


@pytest.mark.parametrize("status", ["published", "archived"])
def test_model_refuses_a_partial_save_of_content_too(status: str) -> None:
    pk = make_template("T1", status=status).pk
    before = snapshot(pk)
    row = Template.objects.get(pk=pk)
    row.title = "Yashirin tahrir"
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        row.save(update_fields=["title"])
    assert snapshot(pk) == before


@pytest.mark.parametrize("status", ["published", "archived"])
def test_queryset_update_cannot_change_content_of_a_non_draft(status: str) -> None:
    pk = make_template("T1", status=status).pk
    before = snapshot(pk)
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        Template.objects.filter(pk=pk).update(title="Yashirin tahrir")
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        Template.objects.filter(pk=pk).update(rows=[], rules=[])
    assert snapshot(pk) == before


def test_queryset_update_refuses_a_selection_that_contains_a_non_draft() -> None:
    published = make_template("T1", status="published")
    make_template("T2", status="draft")
    before = snapshot(published.pk)
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        Template.objects.all().update(note="Hammasiga izoh")
    assert snapshot(published.pk) == before


def test_draft_can_still_be_changed_and_deleted_through_the_model() -> None:
    pk = make_template("T1").pk
    row = Template.objects.get(pk=pk)
    row.title, row.code, row.rows = "Yangi nom", "T2", []
    row.save()
    row.refresh_from_db()
    assert (row.title, row.code, row.rows, row.version) == ("Yangi nom", "T2", [], 2)

    assert Template.objects.filter(pk=pk).update(note="Izoh") == 1
    assert Template.objects.get(pk=pk).note == "Izoh"

    Template.objects.get(pk=pk).delete()
    assert not Template.objects.filter(pk=pk).exists()

    other = make_template("T3").pk
    Template.objects.filter(pk=other).delete()
    assert not Template.objects.filter(pk=other).exists()


@pytest.mark.parametrize("status", ["published", "archived"])
def test_model_refuses_to_delete_a_non_draft(status: str) -> None:
    pk = make_template("T1", status=status).pk
    make_template("T2", status="draft")
    with pytest.raises(TemplateNotDeletable), transaction.atomic():
        Template.objects.get(pk=pk).delete()
    with pytest.raises(TemplateNotDeletable), transaction.atomic():
        Template.objects.filter(pk=pk).delete()
    with pytest.raises(TemplateNotDeletable), transaction.atomic():
        Template.objects.all().delete()  # tanlovda qoralama ham bor
    assert Template.objects.filter(pk=pk).exists()


def test_published_version_can_be_archived_through_the_model() -> None:
    pk = make_template("T1", status="published").pk
    row = Template.objects.get(pk=pk)
    row.status, row.archived_at = "archived", timezone.now()
    row.save()
    row.refresh_from_db()
    assert row.status == "archived" and row.archived_at is not None
    assert row.title == "Sinov shakli T1"


def test_archiving_cannot_smuggle_in_a_content_change() -> None:
    pk = make_template("T1", status="published").pk
    before = snapshot(pk)
    row = Template.objects.get(pk=pk)
    row.status, row.archived_at, row.title = "archived", timezone.now(), "Yashirin tahrir"
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        row.save()
    assert snapshot(pk) == before


@pytest.mark.parametrize(("start", "target"), [("archived", "published"), ("published", "draft"), ("archived", "draft")])
def test_model_refuses_backward_transitions(start: str, target: str) -> None:
    pk = make_template("T1", status=start).pk
    before = snapshot(pk)
    row = Template.objects.get(pk=pk)
    row.status = target
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        row.save()
    assert snapshot(pk) == before


# ───────────── baza cheklovlari ─────────────


def test_family_and_number_are_unique_together() -> None:
    family = uuid.uuid4()
    make_template("T1", status="archived", number=1, family=family)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_template("T1", status="draft", number=1, family=family)


@pytest.mark.parametrize("status", ["draft", "published"])
def test_family_has_at_most_one_draft_and_one_published(status: str) -> None:
    family = uuid.uuid4()
    make_template("T1", status=status, number=1, family=family)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_template("T1", status=status, number=2, family=family)
    assert Template.objects.filter(family=family).count() == 1


@pytest.mark.parametrize("status", ["draft", "published"])
def test_code_has_at_most_one_draft_and_one_published_in_the_whole_table(status: str) -> None:
    make_template("T1", status=status)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_template("T1", status=status)  # boshqa oila, o'sha kod
    assert Template.objects.filter(code="T1").count() == 1


def test_constraints_allow_an_ordinary_history() -> None:
    family = uuid.uuid4()
    make_template("T1", status="archived", number=1, family=family)
    make_template("T1", status="archived", number=2, family=family)
    make_template("T1", status="published", number=3, family=family)
    make_template("T1", status="draft", number=4, family=family)
    make_template("T1", status="archived")  # butunlay arxivlangan boshqa oila — o'sha kodda
    make_template("T2", status="draft")
    make_template("T3", status="published")
    assert Template.objects.count() == 7
