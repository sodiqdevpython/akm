"""Qamrov — e'lon bo'yicha qaysi tashkilot qaysi shaklni topshiradi. YAGONA joy (docs/campaigns-spec.md, 3-bo'lim).

Prototipda: `frontend/services/api.ts` → `audienceOrgs`, `publishPlan`; `frontend/services/evaluation.ts` → `effectiveDeadline`.

`plan(campaign)` — JORIY reestrdan reja («hozir e'lon qilinsa nima bo'ladi»): qoralama va e'lon qilishning o'zi uchun.
E'lon qilinganda `hooks.on_published` shu reja (`Plan.pairs`) bo'yicha hisobotlarni yaratadi va qamrov QOTADI:
`current(campaign)` — e'lonning amaldagi qamrovi — e'lon qilingan / yopilgan e'lon uchun hisobotlardan o'qiladi
(keyin arxivlangan tashkilot qamrovda qoladi, keyin yaratilgani kirmaydi). Monitoring, yopish-preview, uzaytirish va
eslatma `current()` dan foydalanadi.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.db.models import Max

from apps.organizations import payloads as org_payloads
from apps.organizations.models import Organization, OrgLevel, OrgStatus
from apps.templates import payloads as template_payloads
from apps.templates.models import Template

from . import hooks
from .models import Campaign, CampaignAudience, CampaignStatus


@dataclass(frozen=True)
class Plan:
    """E'lon rejasi: qamrovdagi tashkilotlar × ularning darajasiga tegishli shakllar."""

    #: kamida bitta juftligi bor tashkilotlar — hudud tartibida (viloyat AKM, keyin tumanlari)
    organizations: list[Organization]
    #: e'londagi barcha shakllar — kod bo'yicha tabiiy tartibda (IR, J1, J2, …, J10)
    templates: list[Template]
    #: (tashkilot id, shakl id) — tashkilotlar tartibi × shakllar tartibi
    pairs: list[tuple[int, int]]
    #: (tashkilot id, shakl id) → hisobot holati; None — hisobotlar yo'q (qoralama yoki reja)
    statuses: dict[tuple[int, int], str] | None = None

    @property
    def org_ids(self) -> list[int]:
        return [org.pk for org in self.organizations]

    @property
    def reports(self) -> int:
        return len(self.pairs)


def campaign_templates(campaign: Campaign) -> list[Template]:
    """E'londagi shakl versiyalari, kod bo'yicha tabiiy tartibda."""
    links = campaign.template_links.select_related("template")
    return template_payloads.ordered(link.template for link in links)


def audience_organizations(campaign: Campaign) -> list[Organization]:
    """Qamrovdagi tashkilotlar: faqat FAOL va Milliy kutubxonadan boshqalari.

    Qamrovda aniq tashkilotlar ko'rsatilgan bo'lsa — faqat o'shalar (darajalar va hududlar hisobga olinmaydi);
    aks holda — daraja bo'yicha, hududlar ko'rsatilgan bo'lsa — faqat o'sha hududlardagilar."""
    try:
        audience: CampaignAudience = campaign.audience
    except CampaignAudience.DoesNotExist:
        return []
    orgs = Organization.objects.filter(status=OrgStatus.ACTIVE).exclude(level=OrgLevel.NATIONAL)
    org_ids = list(audience.organizations.values_list("pk", flat=True))
    if org_ids:
        orgs = orgs.filter(pk__in=org_ids)
    else:
        orgs = orgs.filter(level__in=list(audience.levels))
        region_ids = list(audience.regions.values_list("pk", flat=True))
        if region_ids:
            orgs = orgs.filter(region_id__in=region_ids)
    return list(org_payloads.ordered(orgs))


def plan(campaign: Campaign) -> Plan:
    """E'lon qilinganda yaratiladigan hisobotlar rejasi (joriy reestrdan)."""
    templates = campaign_templates(campaign)
    organizations: list[Organization] = []
    pairs: list[tuple[int, int]] = []
    for org in audience_organizations(campaign):
        matching = [t.pk for t in templates if org.level in (t.applies_to or [])]
        if matching:
            organizations.append(org)
            pairs.extend((org.pk, template_id) for template_id in matching)
    return Plan(organizations=organizations, templates=templates, pairs=pairs)


def current(campaign: Campaign) -> Plan:
    """E'lonning AMALDAGI qamrovi. Qoralama uchun — `plan()` (joriy reestr). E'lon qilingan / yopilgan e'lon uchun —
    e'lon paytida yaratilgan hisobotlardan (qotgan): tashkilotlar va juftliklar hisobotlar bilan aynan mos, `statuses` —
    ularning holati. Hisoboti umuman bo'lmagan e'lon (6-bosqichdan oldin e'lon qilingan) uchun — `plan()`."""
    if campaign.status == CampaignStatus.DRAFT:
        return plan(campaign)
    rows = hooks.report_rows(campaign)
    if not rows:
        return plan(campaign)
    templates = campaign_templates(campaign)
    position = {t.pk: index for index, t in enumerate(templates)}
    by_org: dict[int, list[int]] = {}
    statuses: dict[tuple[int, int], str] = {}
    for org_id, template_id, status in rows:
        by_org.setdefault(org_id, []).append(template_id)
        statuses[(org_id, template_id)] = status
    organizations = list(org_payloads.ordered(Organization.objects.filter(pk__in=by_org)))
    pairs = [
        (org.pk, template_id)
        for org in organizations
        for template_id in sorted(by_org[org.pk], key=lambda pk: position.get(pk, len(position)))
    ]
    return Plan(organizations=organizations, templates=templates, pairs=pairs, statuses=statuses)


def individual_deadlines(campaign: Campaign) -> dict[int, datetime]:
    """Alohida uzaytirilgan tashkilotlar: tashkilot id → unga berilgan eng kechki muddat."""
    rows = campaign.extensions.filter(organization__isnull=False).values("organization_id").annotate(latest=Max("deadline"))
    return {row["organization_id"]: row["latest"] for row in rows}


def effective_deadline(campaign: Campaign, org_id: Any) -> datetime:
    """Tashkilot uchun amaldagi muddat: umumiy muddat va shu tashkilotga berilgan alohida uzaytirishlarning eng kechkisi.
    (Umumiy uzaytirish `campaign.deadline` ning o'zini o'zgartiradi.)"""
    if org_id is None:
        return campaign.deadline
    latest = campaign.extensions.filter(organization_id=org_id).aggregate(latest=Max("deadline"))["latest"]
    return max(campaign.deadline, latest) if latest else campaign.deadline
