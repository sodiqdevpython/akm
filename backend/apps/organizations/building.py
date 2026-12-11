"""Tashkilot binosi ma'lumotlari — YAGONA yozish joyi (docs/org-building-spec.md).

- `OrganizationFormData`: tashkilotga biriktirilgan shakl qiymatlari (hozircha «Bino»). Manba — savolnoma importi
  (`apply_import`) yoki qabul qilingan hisobot (`record_report`, `apps.submissions.transitions` chaqiradi).
- `BuildingQuestionnaire`: import qilingan savolnoma (hujjat) mazmuni (`save_questionnaire`).

Bu modul `apps.submissions` / `apps.templates` ni import qilmaydi (bog'liqlik: submissions → organizations).
"""

from __future__ import annotations

from typing import Any

from rest_framework.exceptions import NotFound

from apps.core import audit
from apps.core.scope import Scope

from .models import BuildingQuestionnaire, FormDataSource, Organization, OrganizationFormData
from .payloads import iso

LINKED_FORMS: tuple[str, ...] = ("BINO",)
FORM_DATA_OBJECT_TYPE = "organizations.formdata"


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


def _audit(record: OrganizationFormData, before: dict[str, Any], actor: Any = None, role: str | None = None) -> None:
    audit.record(
        "organization.form_data",
        actor=actor,
        role=role,
        object_type=FORM_DATA_OBJECT_TYPE,
        object_id=record.organization_id,
        before=before,
        after={"formCode": record.form_code, "source": record.source, "note": record.note, "values": record.values},
    )


def apply_import(org: Organization, form_code: str, values: dict[str, Any], note: str, *, write: bool = True) -> dict[str, Any] | None:
    """Savolnomadan: yozuv manbasi `report` bo'lmasa, qiymatlar birlashtiriladi (import qiymati ustun). Qaytaradi:
    o'zgargan kataklar `{"qator/ustun": yangi}` yoki `None` (tegilmadi — hisobot ma'lumoti bor). O'zgarish bo'lmasa —
    hech narsa yozilmaydi (qayta import idempotent). `write=False` — faqat reja (`--dry-run`)."""
    record = form_data(org.pk, form_code)
    if record is not None and record.source == FormDataSource.REPORT:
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


def save_questionnaire(org: Organization, source: str, sections: list[dict[str, Any]], *, write: bool = True) -> bool:
    """Savolnoma mazmuni (fayl nomi bo'yicha bitta yozuv). Qaytaradi: o'zgarish bormi (o'zgarmagan bo'lsa — yozilmaydi).
    `write=False` — faqat reja."""
    record = BuildingQuestionnaire.objects.filter(organization=org, source=source).first()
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
    return True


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
        }
        for r in OrganizationFormData.objects.filter(organization_id=org_id)
    }
    questionnaires = [
        {"source": q.source, "updatedAt": iso(q.updated_at), "sections": q.sections}
        for q in BuildingQuestionnaire.objects.filter(organization_id=org_id).order_by("id")
    ]
    return {"forms": forms, "questionnaires": questionnaires}
