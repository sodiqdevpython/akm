"""Shakllar seed'i: `manage.py seed_templates`.

Spetsifikatsiya: docs/templates-spec.md 7-bo'lim — `engine.seed.seed_templates()` dagi shakllar bazaga yoziladi (9 ta
e'lon qilingan + J7/J8 bo'sh qoralama), buyruq idempotent, har bir yaratilgan shakl uchun `template.seed` audit yozuvi,
bazadan o'qilgan shakl bilan dvigatel natijasi seed'dagi shakl natijasi bilan aynan bir xil (Nodirabegim AKM, 2026-H1).
"""

from __future__ import annotations

import io
from typing import Any

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.templates.models import Template
from engine import TemplateInput, template_precheck, template_score, validate, validate_set
from engine.seed import seed_samples, seed_scoring_settings, seed_templates

from .utils import TEMPLATE_TYPE, archive, create_draft, create_published, fetch, listing, precheck

pytestmark = pytest.mark.django_db

H1, Q2 = "2026-H1", "2026-Q2"
#: Namangan namunasidagi (ballari ma'lum) shakllar
PUBLISHED_CODES = ["J1", "J2", "J3", "J4", "J5", "J6", "J9", "J10", "IR"]
#: seed e'lon qiladigan shakllar: namunadagilar + J7 (2026-11-22, Buxoro 7-ilovasidan; namunada qiymati yo'q)
SEEDED_PUBLISHED = [*PUBLISHED_CODES, "J7"]
DRAFT_CODES = ["J8"]
#: Nodirabegim AKM, 2026-H1 — shakl ballari (7-bo'lim)
SCORES = {"J1": 100, "J2": 97, "J3": 95, "J4": 100, "J5": 96, "J6": 40, "J9": 100, "J10": 100, "IR": 84}
SETTINGS = seed_scoring_settings()


def seed() -> str:
    out = io.StringIO()
    call_command("seed_templates", stdout=out)
    return out.getvalue()


def rows_state() -> list[tuple[Any, ...]]:
    return sorted(Template.objects.values_list("pk", "code", "status", "number", "version", "updated_at"))


# ───────────── buyruq ─────────────


def test_seed_creates_ten_published_templates_and_one_empty_draft() -> None:
    seed()
    assert Template.objects.count() == 11
    assert sorted(Template.objects.filter(status="published").values_list("code", flat=True)) == sorted(SEEDED_PUBLISHED)
    assert sorted(Template.objects.filter(status="draft").values_list("code", flat=True)) == DRAFT_CODES
    assert not Template.objects.exclude(number=1).exists()
    # har bir kod — alohida oila
    assert Template.objects.values("family").distinct().count() == 11
    for draft in Template.objects.filter(status="draft"):
        assert (draft.columns, draft.rows, draft.rules) == ([], [], [])


def test_seeded_content_is_the_engine_seed() -> None:
    seed()
    for source in seed_templates():
        stored = Template.objects.get(code=source["code"]).to_engine_dict()
        for key in ("code", "title", "kind", "periodicity", "version", "status", "columns", "rows", "rules", "disabledCells", "scoring"):
            assert stored[key] == source[key], (source["code"], key)
        assert stored["appliesTo"] == source["appliesTo"] == ["region", "district"]
        for optional in ("description", "unit", "sections", "note"):
            if optional in source:
                assert stored[optional] == source[optional], (source["code"], optional)


def test_seed_is_idempotent() -> None:
    seed()
    before = rows_state()
    audit = AuditLog.objects.count()

    seed()
    assert rows_state() == before  # hech narsa yaratilmagan, mavjud yozuvlar o'zgarmagan
    assert not Template.objects.exclude(version=1).exists()
    assert AuditLog.objects.count() == audit


def test_seed_skips_codes_that_already_exist_in_any_status(manager: APIClient) -> None:
    mine = create_draft(manager, "J1", title="Qo'lda yaratilgan J1")
    archived = archive(manager, create_published(manager, "J2", title="Qo'lda yaratilgan J2")["id"])
    before = {pk: fetch(manager, pk) for pk in (mine["id"], archived["id"])}

    seed()
    assert Template.objects.count() == 11
    assert list(Template.objects.filter(code="J1").values_list("pk", "status")) == [(mine["id"], "draft")]
    assert list(Template.objects.filter(code="J2").values_list("pk", "status")) == [(archived["id"], "archived")]
    assert {pk: fetch(manager, pk) for pk in before} == before
    assert AuditLog.objects.filter(action="template.seed").count() == 9


def test_every_seeded_template_is_audited_without_an_actor() -> None:
    seed()
    entries = list(AuditLog.objects.filter(action="template.seed"))
    assert len(entries) == 11
    assert {entry.object_id for entry in entries} == {str(pk) for pk in Template.objects.values_list("pk", flat=True)}
    for entry in entries:
        assert entry.actor_id is None
        assert entry.object_type == TEMPLATE_TYPE
    # seed boshqa amal (create / publish) sifatida yozilmaydi
    assert not AuditLog.objects.filter(action__startswith="template.").exclude(action="template.seed").exists()


def test_seeded_templates_through_the_api(manager: APIClient, akm: APIClient) -> None:
    seed()
    everything = listing(manager)
    assert [item["code"] for item in everything] == ["IR", "J1", "J2", "J3", "J4", "J5", "J6", "J7", "J8", "J9", "J10"]
    assert {item["version"] for item in everything} == {1}
    assert {item["code"] for item in everything if item["status"] == "draft"} == set(DRAFT_CODES)
    # AKM qoralamani (J8) ko'rmaydi
    assert [item["code"] for item in listing(akm)] == ["IR", "J1", "J2", "J3", "J4", "J5", "J6", "J7", "J9", "J10"]


def test_precheck_of_seeded_templates_is_the_engine_result(manager: APIClient) -> None:
    """Bazadagi shakllar ustidagi precheck seed'dagi shakllar ustidagi dvigatel natijasi bilan bir xil (4.8)."""
    seed()
    source = seed_templates()
    for template in source:
        row = Template.objects.get(code=template["code"])
        expected = template_precheck(template, templates=source, settings=SETTINGS)
        check = precheck(manager, row.pk)
        assert check["issues"] == expected, template["code"]
        assert check["ok"] is (template["status"] == "published"), template["code"]  # bo'sh J7/J8 e'lon qilinmaydi


# ───────────── dvigatel bilan moslik ─────────────


def h1_inputs(templates: dict[str, dict]) -> tuple[dict[str, TemplateInput], TemplateInput]:
    """2026-H1 namunasi (`engine/tests/test_expected_findings.py` dagi kabi) va J3 uchun 2-chorak."""
    samples = seed_samples()

    def make(code: str, period: str) -> TemplateInput:
        sample = next(s for s in samples if s["code"] == code and s["period"] == period)
        return TemplateInput(template=templates[code], values=sample["values"], dynamic_rows=sample.get("dynamicRows"), period=period)

    return {code: make(code, H1) for code in PUBLISHED_CODES}, make("J3", Q2)


def h1_findings(templates: dict[str, dict]) -> dict[str, list[dict]]:
    inputs, j3_q2 = h1_inputs(templates)
    return validate_set(list(inputs.values()), SETTINGS, sub_periods={"J3": [j3_q2]})


@pytest.fixture
def db_templates(db: None) -> dict[str, dict]:
    seed()
    return {row.code: row.to_engine_dict() for row in Template.objects.filter(status="published", code__in=PUBLISHED_CODES)}


def test_findings_with_database_templates_equal_findings_with_seed_templates(db_templates: dict[str, dict]) -> None:
    from_db = h1_findings(db_templates)
    from_seed = h1_findings({template["code"]: template for template in seed_templates()})
    assert sorted(from_db) == sorted(PUBLISHED_CODES)  # J7 — namunada qiymati yo'q, solishtiruvga kirmaydi
    assert any(from_seed.values())  # namunada topilmalar bor — solishtiruv bo'sh emas
    for code in PUBLISHED_CODES:
        assert from_db[code] == from_seed[code], code


def test_scores_of_the_sample_with_database_templates(db_templates: dict[str, dict]) -> None:
    findings = h1_findings(db_templates)
    assert {code: template_score(findings[code], SETTINGS)["total"] for code in PUBLISHED_CODES} == SCORES


def test_single_validate_in_full_context_gives_the_same_scores(db_templates: dict[str, dict]) -> None:
    """To'liq kontekst: qolgan 8 shakl — `related`, J3 uchun `sub_periods = [2026-Q2]`."""
    inputs, j3_q2 = h1_inputs(db_templates)
    seed_inputs, seed_q2 = h1_inputs({template["code"]: template for template in seed_templates()})
    for code in PUBLISHED_CODES:
        result = validate(
            inputs[code],
            SETTINGS,
            related=[other for key, other in inputs.items() if key != code],
            sub_periods=[j3_q2] if code == "J3" else None,
        )
        expected = validate(
            seed_inputs[code],
            SETTINGS,
            related=[other for key, other in seed_inputs.items() if key != code],
            sub_periods=[seed_q2] if code == "J3" else None,
        )
        assert result.findings == expected.findings, code
        assert template_score(result.findings, SETTINGS)["total"] == SCORES[code], code
