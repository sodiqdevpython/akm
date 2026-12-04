"""Aniqlashtirishlar: spetsifikatsiyaning 8-bo'limidagi qarorlar (testlar yozilayotganda topilgan noaniq joylar).

Spetsifikatsiya: docs/templates-spec.md 8-bo'lim — har bir xatboshi alohida qaror; bu fayldagi bo'limlar shu tartibda:
standart qiymatlar va javob shakli, model darajasidagi himoya, ro'yxat, yaratish, saqlash, e'lon qilish, nusxa, audit, seed.
"""

from __future__ import annotations

import io
import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.templates.models import PublishedTemplateImmutable, Template
from engine.seed import seed_templates

from .utils import (
    MISSING_ID,
    TEMPLATE_KEYS,
    TEMPLATE_TYPE,
    URL,
    archive,
    assert_error,
    audit_actions,
    create_draft,
    create_published,
    fetch,
    listing,
    make_template,
    manual_rule,
    new_version,
    patch,
    precheck,
    publish,
    save,
    snapshot,
    template_audit,
    template_body,
    url_of,
)

pytestmark = pytest.mark.django_db

TASHKENT = ZoneInfo("Asia/Tashkent")
LONG_AGO = datetime(2020, 1, 1, 9, 0, tzinfo=TASHKENT)
SEED_RUN = datetime(2026, 3, 5, 10, 30, tzinfo=TASHKENT)
PREFIX = "E'lon qilib bo'lmaydi:"
TIME_KEYS = ("publishedAt", "archivedAt", "createdAt", "updatedAt")
SEED_CODES = [template["code"] for template in seed_templates()]


def seed() -> None:
    call_command("seed_templates", stdout=io.StringIO())


def without(node: dict[str, Any], key: str) -> dict[str, Any]:
    return {k: v for k, v in node.items() if k != key}


def duplicate(client: APIClient, pk: int, code: str, title: str = "Nusxa") -> Any:
    return client.post(url_of(pk, "duplicate"), {"code": code, "title": title}, format="json")


# ───────────── standart qiymatlar va javob shakli (2, 4.2) ─────────────


def test_omitted_optional_fields_get_their_defaults(manager: APIClient) -> None:
    r = manager.post(URL, {"code": "T1", "title": "Yangi shakl"}, format="json")
    assert r.status_code == 201, r.content
    body = r.json()
    assert body["unit"] is None and body["sections"] is None
    assert (body["description"], body["note"]) == ("", "")
    assert fetch(manager, body["id"]) == body


def test_every_template_response_has_every_key(manager: APIClient) -> None:
    """Barcha kalitlar har doim bor (bo'sh bo'lsa ham); vaqtlar — ISO satr yoki null."""
    blank = manager.post(URL, {"code": "T1", "title": "Bo'sh shakl"}, format="json").json()
    valid = create_draft(manager, "T2")
    published = publish(manager, valid["id"])
    next_draft = new_version(manager, published["id"])
    existing = manager.post(url_of(published["id"], "new-version"))
    copy = duplicate(manager, published["id"], "T3")
    assert (existing.status_code, copy.status_code) == (200, 201)

    responses: dict[str, dict[str, Any]] = {
        "create": blank,
        "detail": fetch(manager, blank["id"]),
        "save": save(manager, blank, title="Hali ham bo'sh shakl")["template"],
        "publish": published,
        "new-version (201)": next_draft,
        "new-version (200)": existing.json(),
        "duplicate": copy.json(),
        "archive": archive(manager, published["id"]),
    }
    for index, item in enumerate(listing(manager, "?full=true")):
        responses[f"list[{index}]"] = item

    for name, template in responses.items():
        assert set(template) >= TEMPLATE_KEYS, (name, sorted(TEMPLATE_KEYS - set(template)))
        for key in TIME_KEYS:
            value = template[key]
            assert value is None or isinstance(value, str), (name, key)
            if value is not None:
                datetime.fromisoformat(value)
        assert template["createdAt"] is not None and template["updatedAt"] is not None, name


def test_engine_dict_has_every_key_of_the_api_object_except_revision(manager: APIClient) -> None:
    """2-bo'lim: «API javobidagi shakl obyekti = shu dict + revision» — bo'sh maydonlar ham dict'da bor."""
    blank = manager.post(URL, {"code": "T1", "title": "Bo'sh shakl"}, format="json").json()
    engine_dict = Template.objects.get(pk=blank["id"]).to_engine_dict()
    assert set(engine_dict) >= TEMPLATE_KEYS - {"revision"}
    for key in TEMPLATE_KEYS - {"revision", "familyId", *TIME_KEYS}:
        assert engine_dict[key] == blank[key], key
    assert str(engine_dict["familyId"]) == blank["familyId"]


def test_seeded_templates_also_have_every_key() -> None:
    """Seed'dagi shakllarda `unit`, `description`, `sections`, `note` bo'lmasligi mumkin — javobda baribir bor."""
    seed()
    by_code = {template["code"]: template for template in seed_templates()}
    rows = list(Template.objects.all())
    assert len(rows) == len(by_code) == 11
    for row in rows:
        stored, source = row.to_engine_dict(), by_code[row.code]
        assert set(stored) >= TEMPLATE_KEYS - {"revision"}, row.code
        for key, default in (("unit", None), ("sections", None), ("description", ""), ("note", "")):
            assert stored[key] == source.get(key, default), (row.code, key)


def test_structure_is_stored_exactly_as_sent(manager: APIClient) -> None:
    sent = template_body("T1")
    created = create_draft(manager, "T1")
    for key in ("columns", "rows", "rules"):
        assert created[key] == sent[key], key
    # server kalit qo'shmaydi (masalan `enabled`, `penalty`, `children`) va olib tashlamaydi
    assert set(created["columns"][0]) == {"key", "label"}
    assert set(created["rows"][1]) == {"code", "label"}
    assert set(created["rules"][0]) == set(sent["rules"][0])
    assert Template.objects.get(pk=created["id"]).to_engine_dict()["rules"] == sent["rules"]


@pytest.mark.parametrize("code", [code for code in SEED_CODES if code not in ("J7", "J8")])
def test_real_seed_structures_round_trip_verbatim(manager: APIClient, code: str) -> None:
    """Haqiqiy shakllar (ko'p qavatli ustunlar, formulalar, `enabled`/`penalty` li qoidalar) ham aynan saqlanadi."""
    source = next(template for template in seed_templates() if template["code"] == code)
    body = {key: source[key] for key in ("code", "title", "kind", "periodicity", "columns", "rows", "rules")}
    r = manager.post(URL, body, format="json")
    assert r.status_code == 201, r.content
    created = r.json()
    stored = Template.objects.get(pk=created["id"]).to_engine_dict()
    for key in ("columns", "rows", "rules"):
        assert created[key] == source[key], key
        assert stored[key] == source[key], key
    assert fetch(manager, created["id"]) == created


def test_structure_saved_with_patch_is_also_verbatim(manager: APIClient) -> None:
    source = next(template for template in seed_templates() if template["code"] == "J1")
    draft = create_draft(manager, "T1")
    saved = save(manager, draft, columns=source["columns"], rows=source["rows"], rules=source["rules"])["template"]
    for key in ("columns", "rows", "rules"):
        assert saved[key] == source[key], key
    assert fetch(manager, draft["id"]) == saved


# ───────────── model darajasidagi himoya (2) ─────────────


@pytest.mark.parametrize("status", ["published", "archived"])
@pytest.mark.parametrize("value", [LONG_AGO, None], ids=["another-time", "null"])
def test_published_at_is_protected_on_non_drafts(status: str, value: datetime | None) -> None:
    pk = make_template("T1", status=status).pk
    before = snapshot(pk)
    row = Template.objects.get(pk=pk)
    row.published_at = value
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        row.save()
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        Template.objects.filter(pk=pk).update(published_at=value)
    assert snapshot(pk) == before


def test_archiving_cannot_move_published_at() -> None:
    pk = make_template("T1", status="published").pk
    before = snapshot(pk)
    row = Template.objects.get(pk=pk)
    row.status, row.archived_at, row.published_at = "archived", timezone.now(), LONG_AGO
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        row.save()
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        Template.objects.filter(pk=pk).update(status="archived", archived_at=timezone.now(), published_at=LONG_AGO)
    assert snapshot(pk) == before


ILLEGAL_TRANSITIONS = [("published", "draft"), ("archived", "published"), ("archived", "draft")]


@pytest.mark.parametrize(("start", "target"), ILLEGAL_TRANSITIONS)
def test_queryset_update_refuses_illegal_transitions(start: str, target: str) -> None:
    pk = make_template("T1", status=start).pk
    before = snapshot(pk)
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        Template.objects.filter(pk=pk).update(status=target)
    assert snapshot(pk) == before


@pytest.mark.parametrize(("start", "target"), ILLEGAL_TRANSITIONS)
def test_save_refuses_illegal_transitions(start: str, target: str) -> None:
    pk = make_template("T1", status=start).pk
    before = snapshot(pk)
    row = Template.objects.get(pk=pk)
    row.status = target
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        row.save()
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        row.save(update_fields=["status"])
    assert snapshot(pk) == before


def test_queryset_update_refuses_an_illegal_transition_inside_a_mixed_selection() -> None:
    published = make_template("T1", status="published").pk
    make_template("T2", status="draft")
    before = snapshot(published)
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        Template.objects.all().update(status="draft")
    assert snapshot(published) == before


def test_published_to_archived_is_allowed_with_queryset_update() -> None:
    pk = make_template("T1", status="published").pk
    before = snapshot(pk)
    now = timezone.now()
    assert Template.objects.filter(pk=pk).update(status="archived", archived_at=now) == 1
    after = snapshot(pk)
    assert (after["status"], after["archived_at"]) == ("archived", now)
    # mazmun joyida
    for field in ("code", "title", "number", "family", "columns", "rows", "rules", "published_at"):
        assert after[field] == before[field], field


def test_published_to_archived_is_allowed_with_save() -> None:
    pk = make_template("T1", status="published").pk
    before = snapshot(pk)
    row = Template.objects.get(pk=pk)
    row.status, row.archived_at = "archived", timezone.now()
    row.save()
    after = snapshot(pk)
    assert after["status"] == "archived" and after["archived_at"] is not None
    for field in ("code", "title", "number", "family", "columns", "rows", "rules", "published_at"):
        assert after[field] == before[field], field


@pytest.mark.parametrize("status", ["published", "archived"])
@pytest.mark.parametrize(
    "fields",
    [["title"], ["note"], ["published_at"], ["status", "archived_at"], ["updated_at"]],
    ids=lambda fields: "+".join(fields),
)
def test_bulk_update_refuses_a_non_draft_row_whatever_the_field(status: str, fields: list[str]) -> None:
    pk = make_template("T1", status=status).pk
    before = snapshot(pk)
    row = Template.objects.get(pk=pk)
    row.title, row.note, row.published_at = "Yashirin tahrir", "Izoh", LONG_AGO
    row.status, row.archived_at, row.updated_at = "archived", timezone.now(), timezone.now()
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        Template.objects.bulk_update([row], fields)
    assert snapshot(pk) == before


def test_bulk_update_refuses_a_list_that_contains_a_non_draft() -> None:
    draft = Template.objects.get(pk=make_template("T1").pk)
    published = Template.objects.get(pk=make_template("T2", status="published").pk)
    before = snapshot(published.pk)
    draft.note = published.note = "Hammasiga izoh"
    with pytest.raises(PublishedTemplateImmutable), transaction.atomic():
        Template.objects.bulk_update([draft, published], ["note"])
    assert snapshot(published.pk) == before


def test_bulk_update_of_drafts_is_allowed() -> None:
    first = Template.objects.get(pk=make_template("T1").pk)
    second = Template.objects.get(pk=make_template("T2").pk)
    first.title, second.title = "Birinchi", "Ikkinchi"
    Template.objects.bulk_update([first, second], ["title"])
    assert list(Template.objects.order_by("code").values_list("title", flat=True)) == ["Birinchi", "Ikkinchi"]


def test_draft_row_is_not_restricted_at_model_level() -> None:
    """Biznes qoidalari (masalan «qoralama arxivlanmaydi») — `transitions.py` da; model faqat e'lon qilinganini himoyalaydi."""
    # mazmun, shu jumladan `published_at`, `number` va `family`
    pk = make_template("T1").pk
    row = Template.objects.get(pk=pk)
    family = uuid.uuid4()
    row.title, row.code, row.number, row.family, row.published_at = "Yangi nom", "T9", 4, family, LONG_AGO
    row.save()
    after = snapshot(pk)
    assert (after["title"], after["code"], after["number"], after["family"], after["published_at"]) == (
        "Yangi nom",
        "T9",
        4,
        family,
        LONG_AGO,
    )

    # qoralamadan to'g'ridan-to'g'ri arxivga — `save()` bilan ham, `update()` bilan ham
    direct = Template.objects.get(pk=make_template("T2").pk)
    direct.status, direct.archived_at = "archived", timezone.now()
    direct.save()
    assert snapshot(direct.pk)["status"] == "archived"

    other = make_template("T3").pk
    assert Template.objects.filter(pk=other).update(status="published", published_at=timezone.now()) == 1
    assert snapshot(other)["status"] == "published"


# ───────────── ro'yxat (4.1) ─────────────


@pytest.mark.parametrize("value", ["abc", "12345", "0b0f4f0e-3c56-4a43-9f0c"])
def test_list_rejects_a_family_id_that_is_not_a_uuid(manager: APIClient, value: str) -> None:
    create_draft(manager, "T1")
    assert_error(manager.get(f"{URL}?familyId={value}"), 400, "validation_error")


def test_code_filter_is_an_exact_match(manager: APIClient) -> None:
    for code in ("J1", "J10", "J1X", "AJ1"):
        create_draft(manager, code)
    assert [item["code"] for item in listing(manager, "?code=J1")] == ["J1"]
    assert [item["code"] for item in listing(manager, "?code=J10")] == ["J10"]
    assert listing(manager, "?code=J") == []
    assert listing(manager, "?code=A23456789012") == []  # 12 belgi — yaroqli qiymat, bunday shakl yo'q


def test_code_filter_longer_than_twelve_characters_is_rejected(manager: APIClient) -> None:
    create_draft(manager, "T1")
    assert_error(manager.get(f"{URL}?code=A234567890123"), 400, "validation_error")


def test_unknown_query_parameters_are_ignored(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    published = create_published(manager, "T2")
    assert listing(manager, "?nomalum=1&page=7&q=fond") == listing(manager)
    assert [item["id"] for item in listing(manager, "?nomalum=1&status=draft")] == [draft["id"]]
    assert [item["id"] for item in listing(manager, "?status=published&sort=title")] == [published["id"]]


def test_natural_order_example_from_the_spec(manager: APIClient) -> None:
    for code in ("J10", "J1X", "J2", "J", "J1"):
        create_draft(manager, code)
    assert [item["code"] for item in listing(manager)] == ["J", "J1", "J1X", "J2", "J10"]


def test_natural_order_key(manager: APIClient) -> None:
    """Kalit: (harfli boshlanish, sonli qism — yo'q bo'lsa har qanday sondan oldin, qolgan qism alifbo bo'yicha)."""
    for code in ("J1X", "A10", "J10", "IR", "J1A", "J", "A2", "J2", "J1"):
        create_draft(manager, code)
    assert [item["code"] for item in listing(manager)] == ["A2", "A10", "IR", "J", "J1", "J1A", "J1X", "J2", "J10"]


# ───────────── yaratish (4.2) ─────────────


def test_empty_applies_to_is_accepted_but_blocks_publishing(manager: APIClient) -> None:
    r = manager.post(URL, template_body("T1", appliesTo=[]), format="json")
    assert r.status_code == 201, r.content
    draft = r.json()
    assert draft["appliesTo"] == []

    check = precheck(manager, draft["id"])
    assert check["ok"] is False
    assert any(issue["level"] == "error" and "Kimlar to'ldiradi" in issue["message"] for issue in check["issues"])

    body = assert_error(manager.post(url_of(draft["id"], "publish")), 409, "invalid_state")
    assert body["detail"].startswith(PREFIX) and "Kimlar to'ldiradi" in body["detail"]
    assert fetch(manager, draft["id"]) == draft

    # tuzatilgach — e'lon qilinadi
    save(manager, draft, appliesTo=["district"])
    assert publish(manager, draft["id"])["status"] == "published"


BAD_RULES = [
    pytest.param(without(manual_rule("T1", 2), "id"), id="no-id"),
    pytest.param(manual_rule("T1", 2, id=""), id="blank-id"),
    pytest.param(manual_rule("T1", 2, id=None), id="null-id"),
    pytest.param(manual_rule("T1", 2, id=7), id="numeric-id"),
    pytest.param(without(manual_rule("T1", 2), "type"), id="no-type"),
    pytest.param(manual_rule("T1", 2, type=""), id="blank-type"),
    pytest.param(manual_rule("T1", 2, type=None), id="null-type"),
    pytest.param(without(manual_rule("T1", 2), "severity"), id="no-severity"),
    pytest.param(manual_rule("T1", 2, severity="fatal"), id="unknown-severity"),
    pytest.param(manual_rule("T1", 2, severity=""), id="blank-severity"),
]

EMPTY_NODE_KEYS = [
    pytest.param({"columns": [{"key": "", "label": "A"}]}, id="column-key"),
    pytest.param({"columns": [{"key": "g", "label": "G", "children": [{"key": "", "label": "X"}]}]}, id="nested-column-key"),
    pytest.param({"rows": [{"code": "", "label": "Jami"}]}, id="row-code"),
    pytest.param({"rows": [{"code": "1", "label": "Jami", "children": [{"code": "", "label": "Ichki"}]}]}, id="nested-row-code"),
]


@pytest.mark.parametrize("bad", BAD_RULES)
def test_create_requires_id_type_and_known_severity_in_every_rule(manager: APIClient, bad: dict[str, Any]) -> None:
    # birinchi qoida to'g'ri — har bir qoida tekshirilishi kerak
    r = manager.post(URL, template_body("T1", rules=[manual_rule("T1"), bad]), format="json")
    assert_error(r, 400, "validation_error")
    assert not Template.objects.exists()
    assert template_audit() == []


def test_every_known_severity_is_accepted(manager: APIClient) -> None:
    rules = [manual_rule("T1", n, severity=severity) for n, severity in enumerate(("block", "error", "warning", "info"), start=1)]
    created = create_draft(manager, "T1", rules=rules)
    assert created["rules"] == rules


@pytest.mark.parametrize("over", EMPTY_NODE_KEYS)
def test_create_rejects_empty_column_key_and_row_code(manager: APIClient, over: dict[str, Any]) -> None:
    r = manager.post(URL, template_body("T1", **over), format="json")
    assert_error(r, 400, "validation_error")
    assert not Template.objects.exists()


@pytest.mark.parametrize("bad", BAD_RULES)
def test_save_applies_the_same_rule_checks(manager: APIClient, bad: dict[str, Any]) -> None:
    draft = create_draft(manager, "T1")
    assert_error(patch(manager, draft["id"], {"revision": 1, "rules": [manual_rule("T1"), bad]}), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft


@pytest.mark.parametrize("fields", EMPTY_NODE_KEYS)
def test_save_rejects_empty_column_key_and_row_code(manager: APIClient, fields: dict[str, Any]) -> None:
    draft = create_draft(manager, "T1")
    assert_error(patch(manager, draft["id"], {"revision": 1, **fields}), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft


# ───────────── saqlash (4.3) ─────────────


@pytest.mark.parametrize("body", [{}, {"title": "Yangi nom"}], ids=["empty", "fields-only"])
def test_missing_revision_is_reported_in_errors_revision(manager: APIClient, body: dict[str, Any]) -> None:
    draft = create_draft(manager, "T1")
    error = assert_error(patch(manager, draft["id"], body), 400, "validation_error")
    assert "revision" in error["errors"], error
    assert fetch(manager, draft["id"]) == draft


def test_stale_revision_is_a_conflict_even_when_nothing_would_change(manager: APIClient) -> None:
    """Versiya tekshiruvi o'zgarishni aniqlashdan oldin: «hech narsa o'zgarmagan → 200» eskirgan nusxaga tegishli emas."""
    draft = create_draft(manager, "T1")
    current = save(manager, draft, title="Yangi nom")["template"]
    actions = audit_actions()

    same_values = {key: current[key] for key in ("title", "columns", "rows", "rules", "appliesTo")}
    for body in ({"revision": 1}, {"revision": 1, "title": "Yangi nom"}, {"revision": 1, **same_values}, {"revision": 99, **same_values}):
        assert_error(patch(manager, draft["id"], body), 409, "conflict")
    assert fetch(manager, draft["id"]) == current
    assert audit_actions() == actions

    # joriy revision bilan o'sha tana — o'zgarishsiz 200
    r = patch(manager, draft["id"], {"revision": current["revision"], **same_values})
    assert r.status_code == 200 and r.json()["template"]["revision"] == current["revision"]


# ───────────── e'lon qilish (4.4) ─────────────


@pytest.mark.parametrize(
    "body",
    [{"nomalum": 1}, {"revision": 1, "nomalum": 1}, {"revision": 1, "title": "Yangi nom"}, {"force": True}],
    ids=["unknown", "revision+unknown", "revision+template-field", "force"],
)
def test_publish_rejects_unknown_body_keys(manager: APIClient, body: dict[str, Any]) -> None:
    draft = create_draft(manager, "T1")
    assert_error(manager.post(url_of(draft["id"], "publish"), body, format="json"), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft
    assert "template.publish" not in audit_actions()


def test_publish_and_archive_grow_the_revision_by_exactly_one(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    assert publish(manager, draft["id"])["revision"] == draft["revision"] + 1 == 2

    edited = save(manager, create_draft(manager, "T2"), title="Tahrirlangan")["template"]
    published = publish(manager, edited["id"], revision=edited["revision"])
    assert published["revision"] == edited["revision"] + 1 == 3
    assert Template.objects.get(pk=edited["id"]).version == 3

    archived = archive(manager, edited["id"])
    assert archived["revision"] == published["revision"] + 1 == 4
    # ikkinchi marta arxivlash — o'zgarishsiz
    assert archive(manager, edited["id"])["revision"] == 4


def test_version_archived_by_a_publish_also_grows_by_one(manager: APIClient) -> None:
    v1 = create_published(manager, "T1")
    v2 = publish(manager, new_version(manager, v1["id"])["id"])
    assert v2["revision"] == 2
    superseded = fetch(manager, v1["id"])
    assert (superseded["status"], superseded["revision"]) == ("archived", v1["revision"] + 1)


# tekshiruvlar tartibi: qoralamami → revision → kod bandligi → oilada yangiroq e'lon qilingan versiya → precheck


def post_publish(client: APIClient, pk: int, body: dict[str, Any] | None = None) -> Any:
    return client.post(url_of(pk, "publish"), body or {}, format="json")


@pytest.mark.parametrize("status", ["published", "archived"])
def test_order_state_is_checked_before_the_revision(manager: APIClient, status: str) -> None:
    template = create_published(manager, "T1")
    if status == "archived":
        template = archive(manager, template["id"])
    body = assert_error(post_publish(manager, template["id"], {"revision": 99}), 409, "invalid_state")
    assert "Faqat qoralamani e'lon qilish mumkin" in body["detail"]
    assert fetch(manager, template["id"]) == template


def test_order_state_is_checked_before_the_code(manager: APIClient) -> None:
    """Arxiv versiya, kodi esa boshqa oilada qayta ishlatilgan: sabab — «qoralama emas»."""
    old = archive(manager, create_published(manager, "T1")["id"])
    create_draft(manager, "T1")
    body = assert_error(post_publish(manager, old["id"]), 409, "invalid_state")
    assert "Faqat qoralamani e'lon qilish mumkin" in body["detail"]


def test_order_revision_is_checked_before_the_code(manager: APIClient) -> None:
    create_published(manager, "T1")
    draft = make_template("T1", status="draft")  # band kodli qoralama (API bunga yo'l qo'ymaydi)
    assert_error(post_publish(manager, draft.pk, {"revision": 99}), 409, "conflict")
    assert Template.objects.get(pk=draft.pk).status == "draft"


def test_order_revision_is_checked_before_the_newer_version(manager: APIClient) -> None:
    family = uuid.uuid4()
    make_template("T1", status="published", number=3, family=family)
    stale = make_template("T1", status="draft", number=2, family=family)
    assert_error(post_publish(manager, stale.pk, {"revision": 99}), 409, "conflict")
    assert Template.objects.get(pk=stale.pk).status == "draft"


def test_order_revision_is_checked_before_the_precheck(manager: APIClient) -> None:
    blank = manager.post(URL, {"code": "T1", "title": "Bo'sh shakl"}, format="json").json()
    assert precheck(manager, blank["id"])["ok"] is False
    assert_error(post_publish(manager, blank["id"], {"revision": 99}), 409, "conflict")
    # to'g'ri revision bilan — endi precheck sababi ko'rinadi
    body = assert_error(post_publish(manager, blank["id"], {"revision": blank["revision"]}), 409, "invalid_state")
    assert body["detail"].startswith(PREFIX)
    assert fetch(manager, blank["id"]) == blank


def test_order_code_is_checked_before_the_newer_version(manager: APIClient) -> None:
    """Sun'iy holat: qoralamaning kodi boshqa oilada band VA oilada undan yangiroq e'lon qilingan versiya bor."""
    family = uuid.uuid4()
    make_template("T1", status="published", number=3, family=family)
    stale = make_template("T9", status="draft", number=2, family=family)
    make_template("T9", status="published")  # boshqa oila — T9 band
    body = assert_error(post_publish(manager, stale.pk), 409, "invalid_state")
    assert "eski versiyani e'lon qilib bo'lmaydi" not in body["detail"]
    assert not body["detail"].startswith(PREFIX)
    assert Template.objects.get(pk=stale.pk).status == "draft"


def test_order_code_is_checked_before_the_precheck(manager: APIClient) -> None:
    create_published(manager, "T1")
    broken = make_template("T1", status="draft", applies_to=[], columns=[], rows=[], rules=[])
    assert precheck(manager, broken.pk)["ok"] is False
    body = assert_error(post_publish(manager, broken.pk), 409, "invalid_state")
    assert not body["detail"].startswith(PREFIX)  # sabab — kod bandligi, precheck emas
    assert Template.objects.get(pk=broken.pk).status == "draft"


def test_order_newer_version_is_checked_before_the_precheck(manager: APIClient) -> None:
    family = uuid.uuid4()
    make_template("T1", status="published", number=3, family=family)
    stale = make_template("T1", status="draft", number=2, family=family, applies_to=[])
    assert precheck(manager, stale.pk)["ok"] is False
    body = assert_error(post_publish(manager, stale.pk), 409, "invalid_state")
    assert "eski versiyani e'lon qilib bo'lmaydi" in body["detail"]
    assert not body["detail"].startswith(PREFIX)


# ───────────── nusxa (4.6) ─────────────


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"code": "T2"},
        {"code": "yomon kod", "title": "Nusxa"},
        {"code": "T2", "title": "Nusxa", "nomalum": 1},
        {"code": "T1", "title": "Nusxa"},
    ],
    ids=["empty", "no-title", "bad-code", "unknown-key", "taken-code"],
)
def test_duplicate_of_a_missing_id_is_404_before_the_body_is_checked(manager: APIClient, body: dict[str, Any]) -> None:
    create_draft(manager, "T1")
    assert_error(manager.post(url_of(MISSING_ID, "duplicate"), body, format="json"), 404, "not_found")
    assert Template.objects.count() == 1


@pytest.mark.parametrize("status", ["draft", "published", "archived"])
def test_copy_starts_with_revision_one_and_no_dates(manager: APIClient, status: str) -> None:
    source = save(manager, create_draft(manager, "T1"), note="Manba bir marta tahrirlangan")["template"]
    if status != "draft":
        source = publish(manager, source["id"])
    if status == "archived":
        source = archive(manager, source["id"])
    assert source["revision"] > 1

    r = duplicate(manager, source["id"], "T2")
    assert r.status_code == 201, r.content
    copy = r.json()
    assert (copy["revision"], copy["publishedAt"], copy["archivedAt"]) == (1, None, None)
    assert (copy["status"], copy["version"], copy["note"]) == ("draft", 1, "Manba bir marta tahrirlangan")
    assert Template.objects.get(pk=copy["id"]).version == 1


def test_duplicate_rewrites_only_what_the_frontend_rewrites(manager: APIClient) -> None:
    rules: list[dict[str, Any]] = [
        # `cross_table` emas, `cell`/`if`/`then` yo'q — `left`/`right` ichidagi «T1:» tegilmaydi
        {
            "id": "T1-R01",
            "type": "row_equals",
            "left": "T1:1",
            "right": "T1:2",
            "columns": "*",
            "severity": "error",
            "message": "T1:1 va T1:2 qatorlari teng bo'lishi kerak (T1-R01)",
        },
        {
            "id": "T1-R02",
            "type": "col_compare",
            "left": "T1:a",
            "op": "<=",
            "right": "T1:g.x",
            "rows": "*",
            "severity": "warning",
            "message": "T1:a ustuni T1:g.x dan oshmasligi kerak",
        },
        # `cross_table` — havolalar ko'chadi, xabar matni esa yo'q
        {
            "id": "T1-R03",
            "type": "cross_table",
            "left": "T1:1/a",
            "op": "==",
            "right": "T1:2/a",
            "severity": "error",
            "message": "T1:1/a katagi T1:2/a ga teng emas",
        },
        {
            "id": "T1-R04",
            "type": "period_change",
            "cell": "T1:1/a",
            "maxChange": 0.1,
            "severity": "warning",
            "message": "T1:1/a oldingi davrga nisbatan keskin o'zgargan",
        },
    ]
    source = create_draft(manager, "T1", rules=rules)

    r = duplicate(manager, source["id"], "T1X")
    assert r.status_code == 201, r.content
    copy = r.json()
    assert copy["rules"] == [
        {**rules[0], "id": "T1X-R01"},
        {**rules[1], "id": "T1X-R02"},
        {**rules[2], "id": "T1X-R03", "left": "T1X:1/a", "right": "T1X:2/a"},
        {**rules[3], "id": "T1X-R04", "cell": "T1X:1/a"},
    ]
    assert [rule["message"] for rule in copy["rules"]] == [rule["message"] for rule in rules]
    assert (copy["rules"][0]["left"], copy["rules"][0]["right"]) == ("T1:1", "T1:2")
    assert (copy["rules"][1]["left"], copy["rules"][1]["right"]) == ("T1:a", "T1:g.x")
    assert fetch(manager, source["id"]) == source


# ───────────── audit (6) ─────────────


def test_create_audit_points_at_the_new_template(manager: APIClient) -> None:
    created = create_draft(manager, "T1")
    (entry,) = [e for e in template_audit() if e.action == "template.create"]
    assert (entry.object_type, entry.object_id) == (TEMPLATE_TYPE, str(created["id"]))


def test_new_version_audit_points_at_the_new_draft_and_names_the_source(manager: APIClient) -> None:
    source = create_published(manager, "T1")
    draft = new_version(manager, source["id"])
    (entry,) = [e for e in template_audit() if e.action == "template.new_version"]
    assert (entry.object_type, entry.object_id) == (TEMPLATE_TYPE, str(draft["id"]))
    assert str(entry.before["sourceId"]) == str(source["id"])


def test_duplicate_audit_points_at_the_copy_and_names_the_source(manager: APIClient) -> None:
    source = create_published(manager, "T1")
    r = duplicate(manager, source["id"], "T2")
    assert r.status_code == 201, r.content
    (entry,) = [e for e in template_audit() if e.action == "template.duplicate"]
    assert (entry.object_type, entry.object_id) == (TEMPLATE_TYPE, str(r.json()["id"]))
    assert str(entry.before["sourceId"]) == str(source["id"])


def test_delete_audit_keeps_code_title_version_status_and_family(manager: APIClient) -> None:
    v1 = create_published(manager, "T1")
    draft = new_version(manager, v1["id"])
    assert manager.delete(url_of(draft["id"])).status_code == 204
    (entry,) = [e for e in template_audit() if e.action == "template.delete"]
    assert entry.object_id == str(draft["id"])
    assert entry.before == {
        "code": "T1",
        "title": draft["title"],
        "version": 2,
        "status": "draft",
        "familyId": draft["familyId"],
    }


def test_seed_audit_rows_have_neither_actor_nor_role() -> None:
    seed()
    entries = list(AuditLog.objects.filter(action="template.seed"))
    assert len(entries) == 11
    for entry in entries:
        assert entry.actor_id is None
        assert entry.role == ""


# ───────────── seed (7) ─────────────


def test_seeded_published_templates_carry_the_seed_run_time(manager: APIClient) -> None:
    with time_machine.travel(SEED_RUN, tick=False):
        seed()

    published = Template.objects.filter(status="published")
    drafts = Template.objects.filter(status="draft")
    assert (published.count(), drafts.count()) == (10, 1)  # J7 2026-11-22 dan e'lon qilingan shakl
    assert {row.published_at for row in published} == {SEED_RUN}  # seed bajarilgan vaqt (fayldagi sana emas)
    assert sorted((row.code, row.published_at) for row in drafts) == [("J8", None)]

    for item in listing(manager, "?full=true"):
        if item["status"] == "published":
            assert datetime.fromisoformat(item["publishedAt"]) == SEED_RUN, item["code"]
        else:
            assert item["code"] in ("J7", "J8") and item["publishedAt"] is None
        assert item["archivedAt"] is None
