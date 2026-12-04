"""Analitika (9-bosqich): tashkilotlar natijalari va reytingi, hududlar kesimi, yig'ma jadval, KPI.

Keshsiz: ball va topilmalar yuborish / qabul paytida allaqachon hisoblanib bazaga yozilgan — bu yerda tayyor raqamlar
o'qiladi (dvigatel 1 800 ta hisobot uchun qayta ishlamaydi). Yig'ma QIYMATLAR faqat qabul qilingan hisobotlardan
(21-invariant). Reyting bali — yuborilgan (qotirilgan) va `missed` (0) shakllardan: e'lon davomida ham ko'rinsin;
`acceptedScore` — faqat qabul qilinganlardan.

Qamrov: boshqaruvchi va rahbar — hammasi; AKM — natijalar jadvalida o'z HUDUDIDAGI tashkilotlar (faqat yig'ma natija,
qiymatlarsiz — reja 2.2 «hududdagi o'rin»); qiymatli yig'ma jadval va KPI — faqat `scope_for` qamrovidagi tashkilotlardan.
"""

from __future__ import annotations

from typing import Any

from rest_framework.exceptions import NotFound

from apps.campaigns import coverage
from apps.campaigns.models import Campaign, CampaignStatus
from apps.core.models import Role
from apps.core.scope import Scope
from apps.engine_api.services import clean
from apps.organizations.models import Organization, Region
from apps.organizations.payloads import ordered
from apps.submissions.evaluation import fill_ratio
from apps.submissions.models import ACCEPTED, LOCKED, MISSED, Submission
from apps.templates import payloads as template_payloads
from engine import KPIS, KpiContext, aggregate_grids, campaign_score, compute_kpis, get_model, quality_index, resolve_grid
from engine.scoring import DEFAULT_TEMPLATE_WEIGHT

STATUSES = ("not_started", "draft", "submitted", "in_review", "returned", "accepted", "missed")


def campaign_or_404(pk: int) -> Campaign:
    campaign = Campaign.objects.exclude(status=CampaignStatus.DRAFT).filter(pk=pk).first()
    if campaign is None:
        raise NotFound()
    return campaign


def _score(parts: list[dict[str, Any]], campaign: Campaign, late: int, returns: int) -> Any:
    if not parts:
        return None
    settings = campaign.scoring_snapshot or {}
    return campaign_score(parts, settings, late_days=late, return_count=returns, late_policy=campaign.late_policy)["total"]


def org_results(campaign: Campaign) -> list[dict[str, Any]]:
    """Har bir tashkilotning e'lon bo'yicha natijasi (barcha tashkilotlar; qamrov filtri — chaqiruvchida)."""
    settings = campaign.scoring_snapshot or {}
    weights = settings.get("templateWeights") or {}
    rows = (
        Submission.objects.filter(campaign=campaign)
        .select_related("template")
        .only("organization_id", "region_id", "status", "frozen_score", "late_days", "return_count", "fill", "template__code")
    )
    by_org: dict[int, list[Submission]] = {}
    for s in rows:
        by_org.setdefault(s.organization_id, []).append(s)
    orgs = {o.pk: o for o in Organization.objects.filter(pk__in=by_org).only("name", "short_name", "level", "parent_id")}

    out: list[dict[str, Any]] = []
    for org_id, subs in by_org.items():
        sent, final = [], []
        for s in subs:
            weight = weights.get(s.template.code, DEFAULT_TEMPLATE_WEIGHT)
            if s.status == MISSED:
                part = {"code": s.template.code, "score": 0, "weight": weight}
                sent.append(part)
                final.append(part)
            elif s.status in LOCKED and s.frozen_score is not None:
                part = {"code": s.template.code, "score": s.frozen_score, "weight": weight}
                sent.append(part)
                if s.status == ACCEPTED:
                    final.append(part)
        late = max((s.late_days or 0) for s in subs)
        returns = sum(s.return_count for s in subs)
        submitted = [s for s in subs if s.status in LOCKED]
        on_time = sum(1 for s in submitted if not s.late_days)
        completeness = sum(fill_ratio(s) for s in subs) / len(subs)
        score = _score(sent, campaign, late, returns)
        counts = dict.fromkeys(STATUSES, 0)
        for s in subs:
            counts[s.status] = counts.get(s.status, 0) + 1
        org = orgs.get(org_id)
        out.append(
            {
                "orgId": org_id,
                "name": org.name if org else "",
                "shortName": org.short_name if org else "",
                "level": org.level if org else "",
                "regionId": subs[0].region_id,
                "score": score,
                "acceptedScore": _score(final, campaign, late, returns),
                "completeness": round(completeness, 4),
                "onTimeShare": round(on_time / len(subs), 4),
                "qualityIndex": quality_index(completeness * 100, score or 0, on_time / len(subs) * 100, settings) if settings else None,
                "submitted": len(submitted),
                "accepted": counts["accepted"],
                "total": len(subs),
                "lateDays": late,
                "returnCount": returns,
                "statusCounts": counts,
            }
        )

    def ranked(items: list[dict[str, Any]], key: str) -> None:
        scored = sorted((r for r in items if r["score"] is not None), key=lambda r: (-r["score"], r["shortName"]))
        for index, row in enumerate(scored):
            row[key] = index + 1

    for row in out:
        row["rank"] = None
        row["regionRank"] = None
    ranked(out, "rank")
    for region_id in {r["regionId"] for r in out}:
        ranked([r for r in out if r["regionId"] == region_id], "regionRank")
    order = {o.pk: i for i, o in enumerate(ordered(Organization.objects.filter(pk__in=by_org)))}
    out.sort(key=lambda r: order.get(r["orgId"], 0))
    return out


def _avg(values: list[Any]) -> Any:
    numbers = [v for v in values if v is not None]
    return round(sum(numbers) / len(numbers), 1) if numbers else None


def results(campaign: Campaign, scope: Scope, user: Any) -> dict[str, Any]:
    """Natijalar jadvali + hududlar kesimi. AKM faqat o'z hududini ko'radi (yig'ma natijalar, qiymatlarsiz)."""
    rows = org_results(campaign)
    if scope.role == Role.AKM:
        region_id = getattr(getattr(user, "organization", None), "region_id", None)
        rows = [r for r in rows if r["regionId"] == region_id]
    names = {r.pk: r.name for r in Region.objects.all()}
    regions: list[dict[str, Any]] = []
    for region_id in dict.fromkeys(r["regionId"] for r in rows):
        items = [r for r in rows if r["regionId"] == region_id]
        regions.append(
            {
                "regionId": region_id,
                "name": names.get(region_id, ""),
                "organizations": len(items),
                "avgScore": _avg([r["score"] for r in items]),
                "avgQuality": _avg([r["qualityIndex"] for r in items]),
                "submitted": sum(r["submitted"] for r in items),
                "accepted": sum(r["accepted"] for r in items),
                "total": sum(r["total"] for r in items),
            }
        )
    for index, region in enumerate(sorted((r for r in regions if r["avgScore"] is not None), key=lambda r: -r["avgScore"])):
        region["rank"] = index + 1
    for region in regions:
        region.setdefault("rank", None)
    total = sum(r["total"] for r in rows)
    return clean(
        {
            "campaignId": campaign.pk,
            "period": campaign.period,
            "status": campaign.status,
            "summary": {
                "organizations": len(rows),
                "avgScore": _avg([r["score"] for r in rows]),
                "avgQuality": _avg([r["qualityIndex"] for r in rows]),
                "submitted": sum(r["submitted"] for r in rows),
                "accepted": sum(r["accepted"] for r in rows),
                "total": total,
                "onTimeShare": round(sum(r["onTimeShare"] * r["total"] for r in rows) / total, 4) if total else 0,
            },
            "regions": regions,
            "results": rows,
        }
    )


# ───────────── yig'ma jadval va KPI (faqat qabul qilingan hisobotlar) ─────────────


def accepted_submissions(campaign: Campaign, scope: Scope, region_id: int | None = None, org_id: int | None = None) -> Any:
    rows = Submission.objects.filter(campaign=campaign, status=ACCEPTED).filter(scope.org_q("organization_id")).select_related("template")
    if region_id is not None:
        rows = rows.filter(region_id=region_id)
    if org_id is not None:
        rows = rows.filter(organization_id=org_id)
    return rows


def aggregates(campaign: Campaign, scope: Scope, region_id: int | None = None, org_id: int | None = None) -> list[dict[str, Any]]:
    """Har bir shakl bo'yicha qabul qilingan hisobotlarning katakma-katak yig'indisi (hisoblangan kataklar bilan)."""
    templates = coverage.campaign_templates(campaign)
    grids: dict[int, list[Any]] = {t.pk: [] for t in templates}
    orgs: dict[int, set[int]] = {t.pk: set() for t in templates}
    for s in accepted_submissions(campaign, scope, region_id, org_id):
        if s.template_id not in grids:
            continue
        model = get_model(s.template.to_engine_dict(), s.dynamic_rows or None)
        grids[s.template_id].append(resolve_grid(model, s.values or {}).values)
        orgs[s.template_id].add(s.organization_id)
    out = []
    for t in template_payloads.ordered(templates):
        template = t.to_engine_dict()
        model = get_model(template, None)
        out.append(
            {
                "templateId": t.pk,
                "code": t.code,
                "title": t.title,
                "version": t.number,
                "organizations": len(orgs[t.pk]),
                "values": clean(aggregate_grids(model, grids[t.pk])),
                "_template": template,
            }
        )
    return out


def kpis(campaign: Campaign, scope: Scope, region_id: int | None = None, org_id: int | None = None) -> dict[str, Any]:
    """20 ta KPI — qabul qilingan hisobotlar yig'indisidan."""
    data = {item["code"]: item["values"] for item in aggregates(campaign, scope, region_id, org_id)}
    subs = Submission.objects.filter(campaign=campaign).filter(scope.org_q("organization_id"))
    people = Organization.objects.filter(scope.org_q("pk")).exclude(level="national")
    if region_id is not None:
        subs, people = subs.filter(region_id=region_id), people.filter(region_id=region_id)
    if org_id is not None:
        subs, people = subs.filter(organization_id=org_id), people.filter(pk=org_id)
    expected = subs.count()
    on_time = subs.filter(status__in=LOCKED, late_days=0).count()
    if org_id is None and region_id is not None:
        population = Region.objects.filter(pk=region_id).values_list("population", flat=True).first()
    elif org_id is None and scope.unrestricted:
        population = sum(p or 0 for p in Region.objects.values_list("population", flat=True)) or None
    else:
        population = sum(p or 0 for p in people.values_list("population", flat=True)) or None
    values = compute_kpis(
        KpiContext(data=data, population=population, submissions={"expected": expected, "onTime": on_time}, period=campaign.period)
    )
    return clean(
        {
            "campaignId": campaign.pk,
            "period": campaign.period,
            "population": population,
            "kpis": [{**k.to_dict(), "value": values.get(k.code)} for k in KPIS],
        }
    )
