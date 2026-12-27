"""Hisobot → API javobi (docs/submissions-spec.md, 2- va 4-bo'limlar). Javob kalitlari frontend `Submission` bilan
bir xil (camelCase), id'lar — butun son.

Qisqa hisobot (ro'yxat) — qiymatlar, topilmalar, izohlar va tarixsiz; to'liq hisobot — hammasi bilan. Kim nimani ko'rishi
shu yerda EMAS — view'dagi queryset qamrov bo'yicha filtrlanadi (`scope.org_q`).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from django.db.models import Count, Q, QuerySet

from apps.campaigns import coverage
from apps.campaigns.models import Campaign, CampaignStatus
from apps.core.models import Role
from apps.core.scope import Scope
from apps.engine_api.services import clean
from apps.organizations.payloads import iso
from engine import SEVERITIES

from .models import (
    Attachment,
    CellComment,
    CommentKind,
    Justification,
    Submission,
    SubmissionEvent,
    SubmissionVersion,
)


def submissions() -> QuerySet[Submission]:
    """Javob uchun hisobotlar: e'lon va shakl bilan, izoh / fayl sonlari hisoblangan."""
    return Submission.objects.select_related("campaign", "template").annotate(
        open_comments=Count("comments", filter=Q(comments__kind=CommentKind.MANAGER, comments__resolved=False), distinct=True),
        attachment_count=Count("attachments", filter=Q(attachments__removed_at__isnull=True), distinct=True),
    )


def person(user: Any) -> dict[str, Any] | None:
    return {"id": user.pk, "fullName": user.full_name} if user is not None else None


def number(value: Any) -> Any:
    """Ball: butun qiymat — butun son (`95`), kasrli — o'zicha (`84.3`)."""
    return clean(value)


class Deadlines:
    """Tashkilotning amaldagi muddati — bitta so'rov ichida har e'lon uchun alohida uzaytirishlar bir marta o'qiladi."""

    def __init__(self) -> None:
        self._individual: dict[int, dict[int, datetime]] = {}

    def of(self, campaign: Campaign, org_id: int) -> datetime:
        if campaign.pk not in self._individual:
            self._individual[campaign.pk] = coverage.individual_deadlines(campaign)
        latest = self._individual[campaign.pk].get(org_id)
        return max(campaign.deadline, latest) if latest else campaign.deadline


def finding_counts(findings: Any) -> dict[str, int]:
    counts = dict.fromkeys(SEVERITIES, 0)
    for f in findings if isinstance(findings, list) else []:
        severity = f.get("severity") if isinstance(f, dict) else None
        if severity in counts:
            counts[severity] += 1
    return counts


def fill(s: Submission) -> dict[str, int]:
    data = s.fill or {}
    return {key: int(data.get(key) or 0) for key in ("rows", "filledRows", "cells", "filledCells")}


def sees_scores(scope: Scope, org_id: int) -> bool:
    """Boshqa tashkilotning bali AKMga berilmaydi (viloyat AKMga o'z tumaniniki ham) — javobda `null` (3-bo'lim)."""
    return scope.role != Role.AKM or scope.is_own_org(org_id)


def summary(s: Submission, scope: Scope, deadlines: Deadlines) -> dict[str, Any]:
    """Qisqa hisobot (ro'yxat elementi)."""
    return {
        "id": s.pk,
        "campaignId": s.campaign_id,
        "period": s.campaign.period,
        "orgId": s.organization_id,
        "regionId": s.region_id,
        "templateId": s.template_id,
        "templateCode": s.template.code,
        "templateVersion": s.template.number,
        "status": s.status,
        "fill": fill(s),
        "findingCounts": finding_counts(s.findings),
        "frozenScore": number(s.frozen_score) if sees_scores(scope, s.organization_id) else None,
        "lateDays": s.late_days,
        "returnCount": s.return_count,
        "firstSubmittedAt": iso(s.first_submitted_at),
        "submittedAt": iso(s.submitted_at),
        "acceptedAt": iso(s.accepted_at),
        "deadline": iso(deadlines.of(s.campaign, s.organization_id)),
        "openComments": getattr(s, "open_comments", 0),
        "attachmentCount": getattr(s, "attachment_count", 0),
        "createdAt": iso(s.created_at),
        "updatedAt": iso(s.updated_at),
        "version": s.version,
    }


def comment(c: CellComment) -> dict[str, Any]:
    return {
        "id": c.pk,
        "cell": c.cell,
        "kind": c.kind,
        "text": c.text,
        "at": iso(c.created_at),
        "author": person(c.author),
        "authorRole": c.author_role,
        "resolved": c.resolved,
        "resolvedAt": iso(c.resolved_at),
    }


def attachment(a: Attachment) -> dict[str, Any]:
    return {
        "id": a.pk,
        "name": a.name,
        "size": a.size,
        "mime": a.mime,
        "rowCode": a.row_code or None,
        "uploadedAt": iso(a.created_at),
        "uploadedBy": person(a.uploaded_by),
        "url": f"/api/submissions/{a.submission_id}/attachments/{a.pk}/download",
    }


def justification(j: Justification) -> dict[str, Any]:
    return {
        "id": j.pk,
        "findingKey": j.finding_key,
        "ruleId": j.rule_id,
        "text": j.text,
        "author": person(j.author),
        "createdAt": iso(j.created_at),
        "status": j.status,
        "valueStamp": j.value_stamp or None,
        "decidedAt": iso(j.decided_at),
        "decidedBy": person(j.decided_by),
        "decisionNote": j.decision_note or None,
    }


def event(e: SubmissionEvent, scores: bool) -> dict[str, Any]:
    return {
        "id": e.pk,
        "from": e.from_status or None,
        "to": e.to_status,
        "at": iso(e.created_at),
        "by": person(e.actor),
        "byRole": e.actor_role,
        "note": e.note or None,
        "cells": list(e.cells or []),
        "score": number(e.score) if scores else None,
    }


def version_meta(v: SubmissionVersion, scores: bool) -> dict[str, Any]:
    score = number(v.score) if scores else None
    return {"version": v.number, "at": iso(v.created_at), "score": score, "by": person(v.created_by)}


def version(v: SubmissionVersion, scope: Scope) -> dict[str, Any]:
    return {**version_meta(v, sees_scores(scope, v.submission.organization_id)), "values": v.values, "dynamicRows": v.dynamic_rows or {}}


def is_editable(s: Submission, scope: Scope) -> bool:
    """So'rov egasi shu hisobotni hozir tahrirlay oladimi: AKM, o'z tashkiloti, tahrir holati, e'lon faol."""
    return scope.is_own_org(s.organization_id) and s.editable and s.campaign.status == CampaignStatus.PUBLISHED


def submission(s: Submission, scope: Scope, deadlines: Deadlines | None = None) -> dict[str, Any]:
    """To'liq hisobot: qisqa hisobot + qiymatlar, topilmalar, izohlar, fayllar, asoslashlar, tarix, nusxalar."""
    return {
        **summary(s, scope, deadlines or Deadlines()),
        "values": s.values or {},
        "dynamicRows": s.dynamic_rows or {},
        "findings": list(s.findings or []),
        "score": s.score if sees_scores(scope, s.organization_id) else None,
        "comments": [comment(c) for c in CellComment.objects.filter(submission=s).select_related("author").order_by("id")],
        "attachments": [
            attachment(a)
            for a in Attachment.objects.filter(submission=s, removed_at__isnull=True).select_related("uploaded_by").order_by("id")
        ],
        "justifications": [
            justification(j)
            for j in Justification.objects.filter(submission=s, superseded_at__isnull=True)
            .select_related("author", "decided_by")
            .order_by("id")
        ],
        "history": [
            event(e, sees_scores(scope, s.organization_id))
            for e in SubmissionEvent.objects.filter(submission=s).select_related("actor").order_by("id")
        ],
        "versions": [
            version_meta(v, sees_scores(scope, s.organization_id))
            for v in SubmissionVersion.objects.filter(submission=s)
            .select_related("created_by")
            .defer("values", "dynamic_rows")
            .order_by("number")
        ],
        "editable": is_editable(s, scope),
    }


def bulk(items: list[Submission], scope: Scope) -> list[dict[str, Any]]:
    """Bir nechta TO'LIQ hisobot — bog'langan yozuvlar har biri uchun alohida emas, to'plab o'qiladi (sinxronlash uchun)."""
    ids = [s.pk for s in items]
    scored = {s.pk for s in items if sees_scores(scope, s.organization_id)}

    def grouped(rows: Any, convert: Any) -> dict[int, list[dict[str, Any]]]:
        out: dict[int, list[dict[str, Any]]] = {}
        for row in rows:
            out.setdefault(row.submission_id, []).append(convert(row))
        return out

    comments = grouped(CellComment.objects.filter(submission_id__in=ids).select_related("author").order_by("id"), comment)
    attachments = grouped(
        Attachment.objects.filter(submission_id__in=ids, removed_at__isnull=True).select_related("uploaded_by").order_by("id"), attachment
    )
    justifications = grouped(
        Justification.objects.filter(submission_id__in=ids, superseded_at__isnull=True)
        .select_related("author", "decided_by")
        .order_by("id"),
        justification,
    )
    history = grouped(
        SubmissionEvent.objects.filter(submission_id__in=ids).select_related("actor").order_by("id"),
        lambda e: event(e, e.submission_id in scored),
    )
    versions = grouped(
        SubmissionVersion.objects.filter(submission_id__in=ids)
        .select_related("created_by")
        .defer("values", "dynamic_rows")
        .order_by("number"),
        lambda v: version_meta(v, v.submission_id in scored),
    )
    deadlines = Deadlines()
    return [
        {
            **summary(s, scope, deadlines),
            "values": s.values or {},
            "dynamicRows": s.dynamic_rows or {},
            "findings": list(s.findings or []),
            "score": s.score if sees_scores(scope, s.organization_id) else None,
            "comments": comments.get(s.pk, []),
            "attachments": attachments.get(s.pk, []),
            "justifications": justifications.get(s.pk, []),
            "history": history.get(s.pk, []),
            "versions": versions.get(s.pk, []),
            "editable": is_editable(s, scope),
        }
        for s in items
    ]
