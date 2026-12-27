"""Tashkilot binosi ma'lumotlari — YAGONA yozish joyi (docs/org-building-spec.md).

- `OrganizationFormData`: tashkilotga biriktirilgan shakl qiymatlari (hozircha «Bino»). Manba — savolnoma importi
  (`apply_import`), qabul qilingan hisobot (`record_report`, `apps.submissions.transitions` chaqiradi) yoki
  boshqaruvchi tahriri (`edit`).
- `BuildingQuestionnaire`: import qilingan savolnoma (hujjat) mazmuni (`save_questionnaire`) va boshqaruvchi qo'shgan
  «Qo'shimcha maydonlar» (`MANUAL_SOURCE`); tahriri — `edit`.

Bu modul `apps.submissions` / `apps.templates` ni import qilmaydi (bog'liqlik: submissions → organizations).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound
from rest_framework.request import Request

from apps.core import audit
from apps.core.exceptions import VersionConflict
from apps.core.scope import Scope

from . import confirmation
from .models import BuildingQuestionnaire, FormDataSource, Organization, OrganizationFormData
from .payloads import iso

LINKED_FORMS: tuple[str, ...] = ("BINO",)
FORM_DATA_OBJECT_TYPE = "organizations.formdata"
#: boshqaruvchi qo'shgan «Qo'shimcha maydonlar» yozuvining manba nomi (tashkilotda bittadan ko'p emas)
MANUAL_SOURCE = "Qo'lda kiritilgan"
#: bu manbalardagi shakl qiymatlariga savolnoma importi tegmaydi
PROTECTED_SOURCES = (FormDataSource.REPORT, FormDataSource.MANUAL)


def is_linked(form_code: str) -> bool:
    return form_code in LINKED_FORMS


def clean_values(values: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Bo'sh qiymatlarsiz nusxa: `{qator: {ustun: qiymat}}` (bo'sh qator ham tashlanadi)."""
    out: dict[str, dict[str, Any]] = {}
    for row, cols in (values or {}).items():
        if not isinstance(cols, dict):
            continue
        kept = {col: v for col, v in cols.items() if v is not None and v != "" and v != []}
        if kept:
            out[str(row)] = kept
    return out


def file_paths(columns: list[dict[str, Any]], prefix: str = "") -> set[str]:
    """Shakl ustunlari daraxtidagi fayl ustunlari yo'llari (`a.b`) — ular tashkilot yozuviga olinmaydi."""
    out: set[str] = set()
    for c in columns or []:
        path = f"{prefix}{c.get('key')}"
        if c.get("children"):
            out |= file_paths(c["children"], f"{path}.")
        elif c.get("valueType") == "file":
            out.add(path)
    return out


def without_files(values: dict[str, Any], columns: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    files = file_paths(columns)
    return clean_values(
        {row: {c: v for c, v in cols.items() if c not in files} for row, cols in (values or {}).items() if isinstance(cols, dict)}
    )


def form_data(org_id: int, form_code: str) -> OrganizationFormData | None:
    return OrganizationFormData.objects.filter(organization_id=org_id, form_code=form_code).first()


def _audit(
    record: OrganizationFormData, before: dict[str, Any], actor: Any = None, role: str | None = None, request: Request | None = None
) -> None:
    audit.record(
        "organization.form_data",
        request=request,
        actor=actor,
        role=role,
        object_type=FORM_DATA_OBJECT_TYPE,
        object_id=record.organization_id,
        before=before,
        after={"formCode": record.form_code, "source": record.source, "note": record.note, "values": record.values},
    )


def apply_import(org: Organization, form_code: str, values: dict[str, Any], note: str, *, write: bool = True) -> dict[str, Any] | None:
    """Savolnomadan: yozuv manbasi `report` / `manual` bo'lmasa, qiymatlar birlashtiriladi (import qiymati ustun).
    Qaytaradi: o'zgargan kataklar `{"qator/ustun": yangi}` yoki `None` (tegilmadi — hisobot yoki boshqaruvchi kiritgani
    bor). O'zgarish bo'lmasa — hech narsa yozilmaydi (qayta import idempotent). `write=False` — faqat reja (`--dry-run`)."""
    record = form_data(org.pk, form_code)
    if record is not None and record.source in PROTECTED_SOURCES:
        return None
    merged = clean_values(record.values) if record is not None else {}
    changed: dict[str, Any] = {}
    for row, cols in clean_values(values).items():
        for col, value in cols.items():
            if merged.get(row, {}).get(col) != value:
                merged.setdefault(row, {})[col] = value
                changed[f"{row}/{col}"] = value
    if not changed or not write:
        return changed
    if record is None:
        record = OrganizationFormData(organization=org, form_code=form_code, source=FormDataSource.IMPORT)
    before = {"source": record.source, "note": record.note, "values": record.values} if record.pk else {}
    record.values, record.note, record.source = merged, note, FormDataSource.IMPORT
    record.save()
    _audit(record, before)
    confirmation.invalidate(org.pk)
    return changed


def record_report(
    org_id: int,
    form_code: str,
    values: dict[str, Any],
    columns: list[dict[str, Any]],
    *,
    submission_id: int,
    note: str,
    actor: Any,
    role: str | None,
) -> None:
    """Bog'langan shakldagi hisobot qabul qilindi: tashkilot yozuvi shu hisobot qiymatlari bilan almashtiriladi
    (fayl ustunlari va bo'sh qiymatlarsiz). Qabul qilish tranzaksiyasi ichida."""
    if not is_linked(form_code):
        return
    record = OrganizationFormData.objects.select_for_update().filter(organization_id=org_id, form_code=form_code).first()
    before = {"source": record.source, "note": record.note, "values": record.values} if record else {}
    if record is None:
        record = OrganizationFormData(organization_id=org_id, form_code=form_code)
    record.values = without_files(values, columns)
    record.source, record.note, record.submission_id = FormDataSource.REPORT, note, submission_id
    record.save()
    _audit(record, before, actor=actor, role=role)


def save_questionnaire(org: Organization, source: str, sections: list[dict[str, Any]], *, write: bool = True) -> bool | None:
    """Savolnoma mazmuni (fayl nomi bo'yicha bitta yozuv). Qaytaradi: o'zgarish bormi (o'zgarmagan bo'lsa — yozilmaydi);
    `None` — boshqaruvchi tahrirlagan, tegilmadi. `write=False` — faqat reja."""
    record = BuildingQuestionnaire.objects.filter(organization=org, source=source).first()
    if record is not None and record.edited_at is not None:
        return None
    if record is not None and record.sections == sections:
        return False
    if not write:
        return True
    if record is None:
        record = BuildingQuestionnaire(organization=org, source=source)
    record.sections = sections
    record.save()
    audit.record(
        "organization.questionnaire",
        object_type=FORM_DATA_OBJECT_TYPE,
        object_id=org.pk,
        after={"source": source, "sections": len(sections), "rows": sum(len(s.get("rows", [])) for s in sections)},
    )
    confirmation.invalidate(org.pk)
    return True


# ───────────── boshqaruvchi tahriri (docs/org-building-spec.md 4.2) ─────────────


def clean_sections(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Bo'sh qatorlar (nomi ham, qiymati ham yo'q) va nomsiz bo'sh bo'limlarsiz nusxa."""
    out = []
    for section in sections:
        rows = [[label, value] for label, value in section["rows"] if label or value]
        if rows or section["title"]:
            out.append({"title": section["title"], "rows": rows})
    return out


def ensure_exists(org_id: int) -> None:
    """Mavjudlik (404) tana tekshiruvidan (400) oldin aniqlanadi."""
    if not Organization.objects.filter(pk=org_id).exists():
        raise NotFound()


@transaction.atomic
def edit(request: Request, scope: Scope, org_id: int, data: Mapping[str, Any]) -> None:
    """Boshqaruvchi yoki (tasdiqlab) AKMning o'zi tahriri: `form` va / yoki `questionnaire` (tekshirilgan `BuildingDataPatchSerializer` ma'lumoti) yozuvni
    to'liq almashtiradi. Versiya mos kelmasa — 409, hech narsa yozilmaydi."""
    org = Organization.objects.filter(pk=org_id).first()
    if org is None:
        raise NotFound()
    changed = False
    if form := data.get("form"):
        changed |= _edit_form(request, org, form["code"], clean_values(form["values"]), form["version"])
    if questionnaire := data.get("questionnaire"):
        changed |= _edit_questionnaire(
            request, org, questionnaire["id"], clean_sections(questionnaire["sections"]), questionnaire["version"]
        )
    confirmation.after_edit(request, scope, org_id, changed)


def _save(record: OrganizationFormData | BuildingQuestionnaire, version: int, fields: list[str]) -> None:
    """Yangi yozuv (versiya 0) — qo'shiladi; mavjudi — faqat o'qilgan versiya ustiga. Orada boshqa birov yozgan bo'lsa — 409."""
    if record.pk is not None:
        record.save_versioned(expected_version=version, update_fields=fields)
        return
    try:
        with transaction.atomic():
            record.save()
    except IntegrityError as e:
        raise VersionConflict() from e


def _edit_form(request: Request, org: Organization, code: str, values: dict[str, dict[str, Any]], version: int) -> bool:
    """Qaytaradi: o'zgarish yozildimi."""
    record = form_data(org.pk, code)
    if version != (record.version if record is not None else 0):
        raise VersionConflict()
    if values == (record.values if record is not None else {}):
        return False
    before = {"source": record.source, "note": record.note, "values": record.values} if record is not None else {}
    if record is None:
        record = OrganizationFormData(organization=org, form_code=code)
    record.values, record.source, record.submission_id = values, FormDataSource.MANUAL, None
    record.note = str(request.user.full_name or request.user.login)[:300]
    _save(record, version, ["values", "source", "submission_id", "note"])
    _audit(record, before, request=request)
    return True


def _edit_questionnaire(request: Request, org: Organization, pk: int | None, sections: list[dict[str, Any]], version: int) -> bool:
    """Qaytaradi: o'zgarish yozildimi."""
    records = BuildingQuestionnaire.objects.filter(organization=org)
    if pk is None:
        record = records.filter(source=MANUAL_SOURCE).first()
    else:
        record = records.filter(pk=pk).first()
        if record is None:
            raise NotFound()
    if version != (record.version if record is not None else 0):
        raise VersionConflict()
    if sections == (record.sections if record is not None else []):
        return False
    before = {"source": record.source, "sections": record.sections} if record is not None else {}
    if record is None:
        record = BuildingQuestionnaire(organization=org, source=MANUAL_SOURCE)
    record.sections, record.edited_by, record.edited_at = sections, request.user, timezone.now()
    _save(record, version, ["sections", "edited_by", "edited_at"])
    audit.record(
        "organization.questionnaire",
        request=request,
        object_type=FORM_DATA_OBJECT_TYPE,
        object_id=org.pk,
        before=before,
        after={"source": record.source, "sections": sections},
    )
    return True


# ───────────── javob ─────────────


def payload(scope: Scope, org_id: int) -> dict[str, Any]:
    """`GET /api/organizations/{id}/building`: qamrovdan tashqarida — 404."""
    if not scope.can_read_org(org_id) or not Organization.objects.filter(pk=org_id).exists():
        raise NotFound()
    forms = {
        r.form_code: {
            "values": r.values,
            "source": r.source,
            "note": r.note,
            "submissionId": str(r.submission_id) if r.submission_id else None,
            "updatedAt": iso(r.updated_at),
            "version": r.version,
        }
        for r in OrganizationFormData.objects.filter(organization_id=org_id)
    }
    questionnaires = [
        {
            "id": str(q.pk),
            "version": q.version,
            "source": q.source,
            "manual": q.source == MANUAL_SOURCE,
            "editedBy": q.edited_by.full_name if q.edited_by else None,
            "editedAt": iso(q.edited_at),
            "updatedAt": iso(q.updated_at),
            "sections": q.sections,
        }
        for q in BuildingQuestionnaire.objects.filter(organization_id=org_id).select_related("edited_by").order_by("id")
    ]
    return {"forms": forms, "questionnaires": questionnaires}
