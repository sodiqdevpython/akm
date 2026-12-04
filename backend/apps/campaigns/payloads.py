"""E'lon → API javobi (docs/campaigns-spec.md). Javob kalitlari frontend `Campaign` bilan bir xil (camelCase).

Ko'rinish qoidasi shu yerda: AKM boshqa tashkilotlarga berilgan alohida muddat uzaytirishlarini (sababi bilan) ko'rmaydi
(prototip: `services/visibility.ts → redactCampaign`). Qamrov — faqat `Scope` orqali.
"""

from __future__ import annotations

from collections.abc import Iterable
from functools import cmp_to_key
from typing import Any

from django.db.models import QuerySet

from apps.core.scope import Scope
from apps.organizations.payloads import iso
from apps.templates import payloads as template_payloads
from engine.periods import compare_periods

from .models import Campaign, CampaignAudience, DeadlineExtension


def campaigns() -> QuerySet[Campaign]:
    """Javob uchun e'lonlar: shakllar, qamrov va uzaytirishlar oldindan yuklangan."""
    return Campaign.objects.select_related("created_by", "published_by", "closed_by", "audience").prefetch_related(
        "template_links__template", "audience__regions", "audience__organizations", "extensions__created_by"
    )


def person(user: Any) -> dict[str, Any] | None:
    return {"id": user.pk, "fullName": user.full_name} if user is not None else None


def audience(campaign: Campaign) -> dict[str, Any]:
    try:
        item: CampaignAudience = campaign.audience
    except CampaignAudience.DoesNotExist:
        return {"levels": [], "regionIds": [], "orgIds": []}
    return {
        "levels": [level for level in ("region", "district") if level in item.levels],
        "regionIds": sorted(r.pk for r in item.regions.all()),
        "orgIds": sorted(o.pk for o in item.organizations.all()),
    }


def template_refs(campaign: Campaign) -> list[dict[str, Any]]:
    templates = template_payloads.ordered(link.template for link in campaign.template_links.all())
    return [{"templateId": t.pk, "version": t.number, "code": t.code, "title": t.title, "status": t.status} for t in templates]


def extension(item: DeadlineExtension) -> dict[str, Any]:
    return {
        "id": item.pk,
        "orgId": item.organization_id,
        "deadline": iso(item.deadline),
        "previousDeadline": iso(item.previous_deadline),
        "reason": item.reason,
        "at": iso(item.created_at),
        "by": person(item.created_by),
    }


def visible_extensions(campaign: Campaign, scope: Scope) -> list[DeadlineExtension]:
    """Umumiy uzaytirishlar — hammaga; alohida uzaytirish — faqat shu tashkilot qamrovda bo'lsa."""
    items = sorted(campaign.extensions.all(), key=lambda e: e.pk)
    return [e for e in items if e.organization_id is None or scope.can_read_org(e.organization_id)]


def campaign(c: Campaign, scope: Scope) -> dict[str, Any]:
    return {
        "id": c.pk,
        "title": c.title,
        "period": c.period,
        "status": c.status,
        "templateIds": template_refs(c),
        "audience": audience(c),
        "opensAt": iso(c.opens_at),
        "deadline": iso(c.deadline),
        "reminders": list(c.reminders or []),
        "latePolicy": c.late_policy,
        "extensions": [extension(e) for e in visible_extensions(c, scope)],
        "scoringSnapshot": c.scoring_snapshot,
        "createdBy": person(c.created_by),
        "createdAt": iso(c.created_at),
        "updatedAt": iso(c.updated_at),
        "publishedAt": iso(c.published_at),
        "publishedBy": person(c.published_by),
        "closedAt": iso(c.closed_at),
        "closedBy": person(c.closed_by),
        "version": c.version,
    }


def ordered(items: Iterable[Campaign]) -> list[Campaign]:
    """Davr bo'yicha yangisi birinchi (xronologik tartib — `engine.periods.compare_periods`), bir xil davrda — yangi id birinchi."""

    def compare(a: Campaign, b: Campaign) -> int:
        return compare_periods(b.period, a.period) or (b.pk - a.pk)

    return sorted(items, key=cmp_to_key(compare))
