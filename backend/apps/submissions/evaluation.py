"""Hisobotni baholash: dvigatelga kerakli kontekstni yig'adi va natijani qaytaradi. YAGONA joy
(docs/submissions-spec.md, 6-bo'lim; prototip: `frontend/services/evaluation.ts`).

Kontekst faqat SHU tashkilotning hisobotlaridan yig'iladi:
    current      — tekshirilayotgan hisobot (shakli, qiymatlari, dinamik qatorlari, fayllari);
    related      — shu e'londagi boshqa shakllari (`not_started` va `missed` dan tashqari);
    previous     — oldingi davr (`engine.previous_stock_period`) hisoboti (`missed` bo'lmasa);
    sub_periods  — yig'ma davr choraklari (`engine.sub_quarters`), `missed` va `not_started` dan tashqari;
    settings     — e'lonning `scoring_snapshot` i (global sozlamalar EMAS — 18-invariant).

Ball va topilmalar yuborish paytida shu yerda hisoblanib qotiriladi (7-invariant); mijoz yuborgan ballga ishonilmaydi.

Jadval tekshiruvi o'chirilgan bo'lsa (`apps.core.system_settings.validation_enabled()` — Django admin'dagi belgi), qoidalar
ishlamaydi: topilmalar bo'sh, ball jarimasiz. Shu paytda yuborilgan hisobotlarda topilmasiz natija qotadi.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from django.utils import timezone

from apps.campaigns import coverage
from apps.campaigns.models import Campaign, CampaignStatus
from apps.core import system_settings
from apps.engine_api.services import blocks_submit, clean
from apps.templates import payloads as template_payloads
from engine import (
    FillStats,
    TemplateInput,
    ValidateResult,
    campaign_score,
    fill_stats,
    get_model,
    justification_state,
    prepare,
    previous_stock_period,
    sub_quarters,
    template_score,
    validate,
)
from engine.scoring import DEFAULT_TEMPLATE_WEIGHT

from .models import LOCKED, MISSED, NOT_STARTED, Attachment, Justification, Submission

#: shu ulushdagi ko'rsatkich qatorlari to'ldirilsa shakl to'liq hisoblanadi (prototip `FILL_FULL_AT`)
FILL_FULL_AT = 0.6

_SKIP_RELATED = (NOT_STARTED, MISSED)


@dataclass
class Evaluation:
    """Bitta hisobotning jonli bahosi."""

    submission: Submission
    settings: dict[str, Any]
    result: ValidateResult
    #: JSON'ga tayyor topilmalar
    findings: list[dict[str, Any]]
    #: ScoreBreakdown
    score: dict[str, Any]
    #: ball uchun ishlatilgan asoslashlar: [{id, findingKey, status, valueStamp}]
    justifications: list[dict[str, Any]] = field(default_factory=list)

    @property
    def fill(self) -> FillStats:
        return fill_stats(self.result.data.model, self.result.data.raw)

    @property
    def blocking(self) -> list[dict[str, Any]]:
        """Yuborishni to'xtatadigan topilmalar (`blocksSubmit`; standart — faqat `block`)."""
        return [f for f in self.findings if blocks_submit(f["severity"], self.settings)]

    @property
    def empty(self) -> bool:
        """Shakl butunlay bo'sh: kiritiladigan kataklardan birortasi to'ldirilmagan (yoki dvigatel `not_empty` topilmasini
        bergan — qoidaning jiddiyligi o'zgartirilgan bo'lsa ham)."""
        stats = self.fill
        return bool(stats.cells and stats.filled_cells == 0) or any(f.get("ruleType") == "not_empty" for f in self.findings)


# ───────────── dvigatel kirishi ─────────────


def _attachment_rows(submission_ids: Iterable[int]) -> dict[int, list[dict[str, Any]]]:
    """Hisobot id → dvigatel uchun fayllar (`[{rowCode}]`); olib tashlanganlari hisobga kirmaydi."""
    out: dict[int, list[dict[str, Any]]] = {}
    rows = Attachment.objects.filter(submission_id__in=list(submission_ids), removed_at__isnull=True).values_list(
        "submission_id", "row_code"
    )
    for submission_id, row_code in rows.order_by("id"):
        out.setdefault(submission_id, []).append({"rowCode": row_code} if row_code else {})
    return out


def _input(
    sub: Submission, period: str, attachments: dict[int, list[dict[str, Any]]], values: Any = None, dynamic_rows: Any = None
) -> TemplateInput:
    rows = sub.dynamic_rows if dynamic_rows is None else dynamic_rows
    return TemplateInput(
        template=sub.template.to_engine_dict(),
        values=sub.values if values is None else values,
        dynamic_rows=rows or None,
        attachments=attachments.get(sub.pk, []),
        period=period,
    )


def find_by_period(org_id: int, period: str, code: str) -> Submission | None:
    """Shu tashkilotning shu davrdagi e'londa shu kodli shakl bo'yicha hisoboti (shaklning istalgan versiyasi)."""
    return (
        Submission.objects.select_related("template")
        .filter(organization_id=org_id, campaign__period=period, template__code=code)
        .exclude(campaign__status=CampaignStatus.DRAFT)
        .order_by("-id")
        .first()
    )


def current_justifications(sub: Submission) -> list[dict[str, Any]]:
    """Amaldagi (almashtirilmagan) asoslashlar — dvigatel kutadigan ko'rinishda."""
    rows = Justification.objects.filter(submission_id=sub.pk, superseded_at__isnull=True).order_by("id")
    return [{"id": j.pk, "findingKey": j.finding_key, "status": j.status, "valueStamp": j.value_stamp or None} for j in rows]


def evaluate(sub: Submission, *, values: Any = None, dynamic_rows: Any = None) -> Evaluation:
    """Hisobotni serverda baholaydi. `values` / `dynamic_rows` berilsa — saqlangan qiymatlar o'rniga shular (saqlamasdan
    tekshirish uchun)."""
    campaign: Campaign = sub.campaign
    period = campaign.period
    code = sub.template.code
    settings: dict[str, Any] = campaign.scoring_snapshot or {}

    siblings = list(
        Submission.objects.select_related("template")
        .filter(campaign_id=sub.campaign_id, organization_id=sub.organization_id)
        .exclude(pk=sub.pk)
        .exclude(status__in=_SKIP_RELATED)
    )
    siblings = sorted(siblings, key=lambda s: template_payloads.sort_key(s.template))

    prev_period = previous_stock_period(period)
    prev = find_by_period(sub.organization_id, prev_period, code)
    if prev is not None and prev.status == MISSED:
        prev = None

    quarters: list[tuple[str, Submission]] = []
    for quarter in sub_quarters(period):
        found = find_by_period(sub.organization_id, quarter, code)
        if found is not None and found.status not in _SKIP_RELATED:
            quarters.append((quarter, found))

    involved = [sub.pk, *(s.pk for s in siblings), *(s.pk for _, s in quarters)]
    if prev is not None:
        involved.append(prev.pk)
    attachments = _attachment_rows(involved)

    current = _input(sub, period, attachments, values, dynamic_rows)
    if not system_settings.validation_enabled():
        # Django admin'da «Jadval tekshiruvi yoqilgan» belgisi olib tashlangan: qoidalar umuman ishlamaydi — topilmasiz,
        # ball jarimasiz. To'ldirilganlik (va bo'sh shakl tekshiruvi) uchun faqat jadval modeli tayyorlanadi.
        result = ValidateResult(findings=[], data=prepare(current))
    else:
        result = validate(
            current,
            settings,
            previous=_input(prev, prev_period, attachments) if prev is not None else None,
            sub_periods=[_input(s, quarter, attachments) for quarter, s in quarters],
            related=[_input(s, period, attachments) for s in siblings],
        )
    justifications = current_justifications(sub)
    findings = clean(result.findings)
    score = clean(template_score(result.findings, settings, justifications))
    return Evaluation(submission=sub, settings=settings, result=result, findings=findings, score=score, justifications=justifications)


def justification_states(findings: list[dict[str, Any]], justifications: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Asoslashlarning joriy topilmalarga nisbatan holati: `stale` (qiymat o'zgargan), `orphan` (topilma endi yo'q) yoki
    asoslashning o'z holati."""
    by_key = {f["key"]: f for f in findings}
    out = []
    for j in justifications:
        finding = by_key.get(j["findingKey"])
        state = "orphan" if finding is None else justification_state(j, finding)
        out.append({"id": j["id"], "findingKey": j["findingKey"], "status": j["status"], "state": state})
    return out


# ───────────── to'ldirilganlik ─────────────


def fill_of(template: dict[str, Any], values: Any, dynamic_rows: Any) -> dict[str, int]:
    """Hisobotda saqlanadigan to'ldirilganlik statistikasi (`Submission.fill`)."""
    stats = fill_stats(get_model(template, dynamic_rows or None), values or {})
    return {"rows": stats.rows, "filledRows": stats.filled_rows, "cells": stats.cells, "filledCells": stats.filled_cells}


def fill_ratio(sub: Submission) -> float:
    """To'ldirilganlik (0..1): to'ldirilgan ko'rsatkich qatorlari ulushi / FILL_FULL_AT (prototip `fillRatio`)."""
    if sub.status == MISSED:
        return 0.0
    fill = sub.fill or {}
    rows = fill.get("rows") or 0
    if not rows:
        return 1.0
    return min(1.0, (fill.get("filledRows") or 0) / max(1.0, rows * FILL_FULL_AT))


# ───────────── tashkilotning e'lon bo'yicha bali ─────────────


def _counts(findings: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "findings": len(findings),
        "errors": sum(1 for f in findings if f.get("severity") == "error"),
        "warnings": sum(1 for f in findings if f.get("severity") == "warning"),
        "blockers": sum(1 for f in findings if f.get("severity") == "block"),
    }


def org_campaign_result(campaign: Campaign, org_id: int) -> dict[str, Any] | None:
    """Tashkilotning e'lon bo'yicha bali: shakllar vaznli o'rtachasi − kechikish − qaytarilganlik
    (prototip `orgCampaignResult`). Hisoboti bo'lmasa — None.

    Qaytarilganlik jarimasi shakl baliga emas, faqat shu yerda — e'lon balida ayriladi (9-invariant)."""
    subs = list(Submission.objects.select_related("template", "campaign").filter(campaign=campaign, organization_id=org_id))
    if not subs:
        return None
    subs.sort(key=lambda s: template_payloads.sort_key(s.template))
    settings: dict[str, Any] = campaign.scoring_snapshot or {}
    weights = settings.get("templateWeights") or {}
    open_now = campaign.status == CampaignStatus.PUBLISHED and timezone.now() <= coverage.effective_deadline(campaign, org_id)

    parts: list[dict[str, Any]] = []
    for s in subs:
        findings: list[dict[str, Any]] = []
        score: Any
        if s.status == MISSED:
            score = 0
        elif s.status == NOT_STARTED:
            # e'lon ochiq va muddat o'tmagan — boshlanmagan shakl hali baholanmaydi; muddatdan keyin 0
            score = None if open_now else 0
        elif s.status in LOCKED and s.frozen_score is not None:
            score, findings = s.frozen_score, list(s.findings or [])
        else:
            live = evaluate(s)
            score, findings = live.score["total"], live.findings
        parts.append(
            {
                "code": s.template.code,
                "weight": weights.get(s.template.code, DEFAULT_TEMPLATE_WEIGHT),
                "submissionId": s.pk,
                "status": s.status,
                "score": score,
                **_counts(findings),
            }
        )

    late = max((s.late_days or 0) for s in subs)
    returns = sum(s.return_count for s in subs)
    scored = [{"code": p["code"], "score": p["score"], "weight": p["weight"]} for p in parts if p["score"] is not None]
    total = campaign_score(scored, settings, late_days=late, return_count=returns, late_policy=campaign.late_policy) if scored else None
    sent = [s for s in subs if s.status in LOCKED]
    return clean(
        {
            "campaignId": campaign.pk,
            "orgId": org_id,
            "parts": parts,
            "score": total,
            "lateDays": late,
            "returnCount": returns,
            "submitted": len(sent),
            "total": len(subs),
            "onTime": sum(1 for s in sent if not s.late_days),
            "completeness": round(sum(fill_ratio(s) for s in subs) / len(subs), 4),
        }
    )
