"""Hisobotlar ustidagi amallar: o'qish (qamrov), avtosaqlash, saqlamasdan tekshirish, izohlar, fayllar, asoslash.

Holat o'tishlari (birinchi saqlashdagi `not_started → draft`, yuborish, e'lon amallari) — `transitions.py`. Har bir
o'zgartiruvchi amal bitta tranzaksiyada, hisobot yozuvi qulflangan holda bajariladi va audit jurnaliga yoziladi.

Tekshiruv tartibi hamma amalda bir xil (docs/submissions-spec.md, 3-bo'lim): mavjudlik / qamrov (404) → egalik (403) →
holat (409 `invalid_state`) → tana (400) → `version` (409 `conflict`) → amalning o'z qoidalari.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request

from apps.campaigns.models import Campaign, CampaignStatus
from apps.core import audit
from apps.core.exceptions import StateConflict, VersionConflict
from apps.core.models import Role
from apps.core.permissions import current_scope
from apps.core.scope import Scope
from apps.core.sessions import current_role
from apps.engine_api.services import clean, result_payload
from apps.organizations.models import Organization
from engine import __version__ as ENGINE_VERSION

from . import checks, evaluation, files, hooks, payloads, transitions
from .models import (
    EDITABLE,
    FINAL,
    MISSED,
    NOT_STARTED,
    REVIEWABLE,
    Attachment,
    CellComment,
    CommentKind,
    Justification,
    Submission,
    SubmissionVersion,
)
from .serializers import CommentCreateSerializer, JustifySerializer, SaveValuesSerializer, ValidateSerializer, strict_form_keys

#: auditda nechtagacha o'zgargan katak qiymati bilan yoziladi (qolgani — faqat soni)
AUDIT_CELLS = 100

LOCKED_VALUES = "Yuborilgan hisobot qiymatlarini o'zgartirib bo'lmaydi"
TOO_LATE = "Hisobot muddati o'tgan"
CAMPAIGN_CLOSED = "E'lon yopilgan"


# ───────────── o'qish va egalik ─────────────


def readable(scope: Scope, pk: int, *, lock: bool = False) -> Submission:
    """Qamrovdagi hisobot; yo'q yoki qamrovdan tashqarida — 404 (mavjudligi ham oshkor qilinmaydi — 22-invariant)."""
    rows = Submission.objects.select_related("campaign", "template").filter(scope.org_q("organization_id"))
    if lock:
        rows = rows.select_for_update(of=("self",))
    sub = rows.filter(pk=pk).first()
    if sub is None:
        raise NotFound()
    return sub


def owned(request: Request, pk: int) -> Submission:
    """AKMning o'z tashkiloti hisoboti — qulflangan. Qamrovda emas — 404; o'ziniki emas (viloyat AKM → tuman) — 403."""
    scope = current_scope(request)
    sub = readable(scope, pk, lock=True)
    if not scope.is_own_org(sub.organization_id):
        raise PermissionDenied()
    return sub


def require_editable(sub: Submission, locked_message: str) -> None:
    """1-invariant: hisobot mazmuni faqat `not_started` / `draft` / `returned` holatida o'zgaradi."""
    if sub.status not in EDITABLE:
        raise StateConflict(TOO_LATE if sub.status == MISSED else locked_message)
    if sub.campaign.status != CampaignStatus.PUBLISHED:
        raise StateConflict(CAMPAIGN_CLOSED)


def touch(sub: Submission) -> None:
    """Izoh / fayl / asoslash o'zgardi: `updated_at` yangilanadi, `version` (qiymatlar qulfi) — yo'q."""
    now = timezone.now()
    Submission.objects.filter(pk=sub.pk).update(updated_at=now)
    sub.updated_at = now


# ───────────── avtosaqlash ─────────────


@transaction.atomic
def save_values(request: Request, pk: int, data: Any) -> Submission:
    """`PATCH /api/submissions/<id>/values` — to'liq qiymatlar jadvalini saqlaydi; birinchi (o'zgarishli) saqlash
    `not_started → draft`. Dvigatel ishga tushmaydi — to'liq tekshiruv `validate` va yuborishda."""
    sub = owned(request, pk)
    require_editable(sub, LOCKED_VALUES)

    body = SaveValuesSerializer(data=data)
    body.is_valid(raise_exception=True)
    template = sub.template.to_engine_dict()
    rows = checks.dynamic_rows(template, body.validated_data["dynamicRows"]) if "dynamicRows" in body.validated_data else sub.dynamic_rows
    values = checks.values(template, rows, body.validated_data["values"])

    if sub.version != body.validated_data["version"]:
        raise VersionConflict()
    if values == sub.values and rows == sub.dynamic_rows:
        return sub  # o'zgarishsiz: versiya ham, holat ham o'zgarmaydi

    changes = checks.changed_cells(sub.values or {}, values)
    listed = changes[:AUDIT_CELLS]
    rows_changed = rows != sub.dynamic_rows
    sub.values = values
    sub.dynamic_rows = rows
    sub.fill = evaluation.fill_of(template, values, rows)
    fields = ["values", "dynamic_rows", "fill"]
    if sub.status == NOT_STARTED:
        transitions.start(request, sub)
        fields.append("status")
    sub.save(update_fields=fields)
    audit.record(
        "submission.save",
        request=request,
        obj=sub,
        before={"cells": {cell: old for cell, old, _ in listed}},
        after={"cells": {cell: new for cell, _, new in listed}, "changed": len(changes), "dynamicRowsChanged": rows_changed},
    )
    return sub


# ───────────── saqlamasdan tekshirish ─────────────


def validate(request: Request, pk: int, data: Any) -> dict[str, Any]:
    """`POST /api/submissions/<id>/validate` — hisobotni serverda (to'liq kontekst bilan) tekshiradi; hech narsa
    saqlanmaydi. `values` / `dynamicRows` berilsa — saqlangan qiymatlar o'rniga shular."""
    sub = readable(current_scope(request), pk)
    body = ValidateSerializer(data={} if data is None else data)
    body.is_valid(raise_exception=True)
    template = sub.template.to_engine_dict()
    rows = checks.dynamic_rows(template, body.validated_data["dynamicRows"]) if "dynamicRows" in body.validated_data else sub.dynamic_rows
    values = checks.values(template, rows, body.validated_data["values"]) if "values" in body.validated_data else sub.values

    result = evaluation.evaluate(sub, values=values, dynamic_rows=rows)
    out = result_payload(result.result, result.settings, result.justifications, set(body.validated_data.get("include") or []))
    # har bir tekshiruv alohida: holat, e'lon, bo'shlik, bloklovchilar
    checks_done = [transitions.status_problem(sub), transitions.campaign_problem(sub, timezone.now())]
    problems = [p for p in checks_done if p] + transitions.content_problems(sub, result)
    out.update(
        submissionId=sub.pk,
        status=sub.status,
        justifications=evaluation.justification_states(result.findings, result.justifications),
        canSubmit=not problems,
        problems=problems,
        engine={"version": ENGINE_VERSION},
    )
    return clean(out)


# ───────────── izohlar ─────────────


@transaction.atomic
def add_comment(request: Request, pk: int, data: Any) -> CellComment:
    """AKM izohi (`akm`) yoki «tatbiq etilmaydi» sababi (`na_reason`) — faqat tahrir holatida."""
    sub = owned(request, pk)
    require_editable(sub, "Yuborilgan hisobotga izoh qo'shib bo'lmaydi")
    body = CommentCreateSerializer(data=data)
    body.is_valid(raise_exception=True)
    kind = body.validated_data["kind"]
    cell = checks.cell(checks.model_of(sub.template.to_engine_dict(), sub.dynamic_rows), body.validated_data["cell"])

    now = timezone.now()
    if kind == CommentKind.NA_REASON:
        # bitta katakda bitta amaldagi sabab: avvalgisi «hal qilingan» bo'ladi (o'chirilmaydi)
        CellComment.objects.filter(submission=sub, cell=cell, kind=CommentKind.NA_REASON, resolved=False).update(
            resolved=True, resolved_at=now, resolved_by=request.user, updated_at=now
        )
    comment = CellComment.objects.create(
        submission=sub, cell=cell, kind=kind, text=body.validated_data["text"], author=request.user, author_role=current_role(request) or ""
    )
    touch(sub)
    audit.record("submission.comment", request=request, obj=sub, after={"commentId": comment.pk, "cell": cell, "kind": kind})
    return comment


@transaction.atomic
def resolve_comment(request: Request, pk: int, comment_id: int) -> CellComment:
    """Izohni «hal qilingan» deb belgilaydi: AKM — o'z hisobotida va tahrir holatida; boshqaruvchi — yakuniy bo'lmagan
    istalgan holatda."""
    scope = current_scope(request)
    sub = readable(scope, pk, lock=True)
    if scope.role == Role.MANAGER:
        if sub.status in FINAL:
            raise StateConflict("Hisobot yakunlangan — izohni o'zgartirib bo'lmaydi")
    else:
        if not scope.is_own_org(sub.organization_id):
            raise PermissionDenied()
        require_editable(sub, "Yuborilgan hisobot izohini o'zgartirib bo'lmaydi")
    comment = CellComment.objects.select_related("author").filter(submission=sub, pk=comment_id).first()
    if comment is None:
        raise NotFound()
    if comment.resolved:
        return comment
    comment.resolved = True
    comment.resolved_at = timezone.now()
    comment.resolved_by = request.user
    comment.save(update_fields=["resolved", "resolved_at", "resolved_by"])
    touch(sub)
    audit.record("submission.comment_resolve", request=request, obj=sub, after={"commentId": comment.pk, "cell": comment.cell})
    return comment


# ───────────── fayllar ─────────────


@transaction.atomic
def add_attachment(request: Request, pk: int) -> Attachment:
    """Fayl yuklash (`multipart/form-data`: `file`, `rowCode?`) — faqat tahrir holatida; hajm, tur va mazmun tekshiriladi."""
    sub = owned(request, pk)
    require_editable(sub, "Yuborilgan hisobotga fayl qo'shib bo'lmaydi")
    strict_form_keys(request.data, ("file", "rowCode"))
    upload = request.FILES.get("file")
    if upload is None:
        raise serializers.ValidationError({"file": ["Fayl yuborilmagan"]})
    name, mime = files.inspect(upload)
    row_code = str(request.data.get("rowCode") or "").strip()
    if row_code:
        checks.row_code(checks.model_of(sub.template.to_engine_dict(), sub.dynamic_rows), row_code)
    limit = files.max_count()
    if Attachment.objects.filter(submission=sub, removed_at__isnull=True).count() >= limit:
        raise serializers.ValidationError({"file": [f"Bitta hisobotga ko'pi bilan {limit} ta fayl biriktiriladi"]})

    attachment = Attachment(submission=sub, name=name, size=upload.size, mime=mime, row_code=row_code, uploaded_by=request.user)
    attachment.file.save(name, upload, save=False)  # diskdagi nom — tasodifiy (`attachment_path`)
    attachment.save()
    touch(sub)
    audit.record(
        "submission.attachment_add",
        request=request,
        obj=sub,
        after={"attachmentId": attachment.pk, "name": name, "size": attachment.size, "mime": mime, "rowCode": row_code or None},
    )
    return attachment


def attachment_for_download(request: Request, pk: int, attachment_id: int) -> Attachment:
    """Yuklab olinadigan fayl — faqat qamrovdagi hisobotniki va olib tashlanmagani (22-invariant)."""
    sub = readable(current_scope(request), pk)
    attachment = Attachment.objects.filter(submission=sub, pk=attachment_id, removed_at__isnull=True).first()
    if attachment is None:
        raise NotFound()
    return attachment


@transaction.atomic
def remove_attachment(request: Request, pk: int, attachment_id: int) -> None:
    """Faylni olib tashlaydi (yozuv va fayl saqlanib qoladi — `removed_at`) — faqat tahrir holatida."""
    sub = owned(request, pk)
    require_editable(sub, "Yuborilgan hisobotdan faylni o'chirib bo'lmaydi")
    attachment = Attachment.objects.filter(submission=sub, pk=attachment_id, removed_at__isnull=True).first()
    if attachment is None:
        raise NotFound()
    attachment.removed_at = timezone.now()
    attachment.removed_by = request.user
    attachment.save(update_fields=["removed_at", "removed_by"])
    touch(sub)
    audit.record("submission.attachment_remove", request=request, obj=sub, before={"attachmentId": attachment.pk, "name": attachment.name})


# ───────────── asoslash ─────────────


def _justifiable(severity: str, settings: dict[str, Any]) -> bool:
    """Asoslanadigan jiddiylik: sozlamalardagi `justifiable` bayrog'i; hech birida bo'lmasa — faqat `warning`."""
    levels = settings.get("severity") or {}
    flagged = {name for name, conf in levels.items() if isinstance(conf, dict) and conf.get("justifiable")}
    return severity in (flagged or {"warning"})


@transaction.atomic
def justify(request: Request, pk: int, data: Any) -> Justification:
    """Topilmani asoslash. Topilma SERVERDA aniqlanadi (mijozdan faqat kalit va matn): tahrir holatida — joriy
    qiymatlar bo'yicha jonli tekshiruv, yuborilgan hisobotda — qotirilgan topilmalar. `value_stamp` — topilma muhri:
    qiymat o'zgarsa asoslash eskiradi."""
    sub = owned(request, pk)
    if sub.status in FINAL:
        raise StateConflict("Hisobot yakunlangan — asoslash yozib bo'lmaydi")
    body = JustifySerializer(data=data)
    body.is_valid(raise_exception=True)
    key = body.validated_data["findingKey"]

    settings: dict[str, Any] = sub.campaign.scoring_snapshot or {}
    findings = evaluation.evaluate(sub).findings if sub.status in EDITABLE else list(sub.findings or [])
    finding = next((f for f in findings if f.get("key") == key), None)
    if finding is None:
        raise serializers.ValidationError({"findingKey": ["Bunday topilma yo'q — qiymatlar o'zgargan bo'lishi mumkin"]})
    if not _justifiable(str(finding.get("severity")), settings):
        raise serializers.ValidationError({"findingKey": ["Bu darajadagi topilmani asoslab bo'lmaydi — faqat ogohlantirish asoslanadi"]})

    now = timezone.now()
    Justification.objects.filter(submission=sub, finding_key=key, superseded_at__isnull=True).update(superseded_at=now, updated_at=now)
    justification = Justification.objects.create(
        submission=sub,
        finding_key=key,
        rule_id=str(finding.get("ruleId") or ""),
        text=body.validated_data["text"],
        author=request.user,
        value_stamp=str(finding.get("stamp") or ""),
    )
    touch(sub)
    audit.record(
        "submission.justify",
        request=request,
        obj=sub,
        after={"justificationId": justification.pk, "findingKey": key, "ruleId": justification.rule_id},
    )
    if sub.status in REVIEWABLE:
        hooks.on_justified(sub, justification)  # 8-bosqich: boshqaruvchiga `justification_received`
    return justification


# ───────────── yuborish nusxasi, e'lon bali ─────────────


def version_of(request: Request, pk: int, number: int) -> SubmissionVersion:
    sub = readable(current_scope(request), pk)
    version = SubmissionVersion.objects.select_related("created_by").filter(submission=sub, number=number).first()
    if version is None:
        raise NotFound()
    return version


def org_result(request: Request, campaign_id: int, org_id: int | None) -> dict[str, Any]:
    """Tashkilotning e'lon bo'yicha bali — faqat qamrovdagi tashkilot uchun, AKM — faqat o'ziniki (aks holda 404)."""
    scope = current_scope(request)
    if org_id is None:
        org_id = scope.org_id
    if org_id is None:
        raise serializers.ValidationError({"orgId": ["Bu maydon majburiy"]})
    campaign = Campaign.objects.exclude(status=CampaignStatus.DRAFT).filter(pk=campaign_id).first()
    if (
        campaign is None
        or not payloads.sees_scores(scope, org_id)
        or not scope.can_read_org(org_id)
        or not Organization.objects.filter(pk=org_id).exists()
    ):
        raise NotFound()
    result = evaluation.org_campaign_result(campaign, org_id)
    if result is None:
        raise NotFound()
    return result


# ───────────── oldingi hisobotdan to'ldirish ─────────────


def prefill_source(request: Request, pk: int) -> dict[str, Any] | None:
    """Yangi hisobotni oldindan to'ldirish manbasi. Hech narsa yozilmaydi: mijoz qiymatlarni o'z tahririga qo'yadi,
    foydalanuvchi tekshirib, avtosaqlash orqali saqlaydi. Topilmasa — `None`. Faqat AKMning o'z hisoboti.

    Manbalar (yangisi olinadi):
    1. shu tashkilotning shu kodli boshqa e'londagi oxirgi yuborish nusxasi (`SubmissionVersion`);
    2. bog'langan shakl («Bino») uchun — tashkilotga biriktirilgan qiymatlar (docs/org-building-spec.md 5-bo'lim).
    `auto` — bog'langan shakl: bo'sh hisobot ochilganda mijoz o'zi to'ldiradi.
    """
    from apps.organizations import building

    scope = current_scope(request)
    sub = readable(scope, pk)
    if not scope.is_own_org(sub.organization_id):
        raise PermissionDenied()
    code = sub.template.code
    linked = building.is_linked(code)
    version = (
        SubmissionVersion.objects.select_related("submission__campaign", "submission__template")
        .filter(
            submission__organization_id=sub.organization_id,
            submission__template__code=code,
        )
        .exclude(submission__campaign_id=sub.campaign_id)
        .order_by("-created_at", "-pk")
        .first()
    )
    record = building.form_data(sub.organization_id, code) if linked else None
    if record is not None and not record.values:
        record = None
    if record is not None and (version is None or record.updated_at > version.created_at):
        return {
            "kind": "organization",
            "auto": True,
            "submissionId": None,
            "campaignTitle": "Tashkilot ma'lumotlari",
            "note": record.note,
            "source": record.source,
            "period": "",
            "submittedAt": record.updated_at.isoformat(),
            "values": record.values,
            "dynamicRows": {},
        }
    if version is None:
        return None
    source = version.submission
    return {
        "kind": "report",
        "auto": linked,
        "submissionId": str(source.pk),
        "campaignTitle": source.campaign.title,
        "note": "",
        "source": "report",
        "period": source.campaign.period,
        "submittedAt": version.created_at.isoformat(),
        "values": version.values or {},
        "dynamicRows": version.dynamic_rows or {},
    }
