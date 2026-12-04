"""E'lonlar ustidagi amallar: yaratish, qoralamani tahrirlash, eslatma, yopish oldi xulosasi, monitoring.

Holat o'tishlari (e'lon qilish, uzaytirish, yopish, o'chirish) — `transitions.py`. Har bir o'zgartiruvchi amal bitta
tranzaksiyada bajariladi va audit jurnaliga yoziladi (`apps.core.audit.record`).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request

from apps.core import audit
from apps.core.exceptions import StateConflict, VersionConflict
from apps.core.scope import Scope
from apps.organizations.models import Organization, Region
from apps.organizations.payloads import iso
from apps.templates import scoring_settings
from apps.templates.models import Template
from engine.periods import period_title

from . import coverage, hooks, payloads
from .models import Campaign, CampaignAudience, CampaignStatus, CampaignTemplate
from .serializers import DEFAULT_REMINDERS, CampaignCreateSerializer, CampaignPatchSerializer, CampaignRemindSerializer, check_dates

#: JSON kaliti → model maydoni (oddiy maydonlar; shakllar va qamrov alohida saqlanadi)
FIELD_MAP: dict[str, str] = {
    "title": "title",
    "period": "period",
    "opensAt": "opens_at",
    "deadline": "deadline",
    "reminders": "reminders",
    "latePolicy": "late_policy",
}


def locked(pk: int) -> Campaign:
    """E'lonni tranzaksiya oxirigacha qulflab o'qiydi (amallar ketma-ket bajarilsin). Yo'q bo'lsa — 404."""
    obj = Campaign.objects.select_for_update().filter(pk=pk).first()
    if obj is None:
        raise NotFound()
    return obj


def lock_period(period: str) -> None:
    """Shu davrdagi barcha e'lonlarni (id tartibida) qulflaydi — «davr bo'shmi» tekshiruvi va yozish orasiga boshqa
    tranzaksiya kirmasin. Yakuniy kafolat — bazadagi qisman unikal indeks."""
    list(Campaign.objects.select_for_update().filter(period=period).order_by("pk").values_list("pk", flat=True))


def period_holder(period: str, exclude: int | None = None) -> Campaign | None:
    """Shu davr uchun e'lon qilingan yoki yopilgan e'lon (qoralamalar hisobga olinmaydi — 16-invariant)."""
    taken = Campaign.objects.filter(period=period).exclude(status=CampaignStatus.DRAFT)
    if exclude is not None:
        taken = taken.exclude(pk=exclude)
    return taken.first()


def period_problem(period: str, exclude: int | None = None) -> str | None:
    holder = period_holder(period, exclude)
    return f"{period_title(period)} uchun e'lon allaqachon mavjud: «{holder.title}»" if holder else None


def _plain(value: Any) -> Any:
    """Serializer natijasi (`OrderedDict`) → oddiy lug'at (JSONB ga yozish va solishtirish uchun)."""
    return dict(value)


# ───────────── shakllar va qamrovni yozish (faqat qoralamada) ─────────────


def _set_templates(campaign: Campaign, templates: Sequence[Template]) -> None:
    campaign.template_links.all().delete()
    for template in templates:
        CampaignTemplate.objects.create(campaign=campaign, template=template, code=template.code)


def _set_audience(campaign: Campaign, audience: dict[str, Any]) -> None:
    item, _created = CampaignAudience.objects.get_or_create(campaign=campaign, defaults={"levels": audience["levels"]})
    if item.levels != audience["levels"]:
        item.levels = audience["levels"]
        item.save(update_fields=["levels"])
    item.regions.set(audience["regions"])
    item.organizations.set(audience["organizations"])


def _audience_ids(audience: dict[str, Any]) -> dict[str, Any]:
    """Tekshirilgan qamrov (obyektlar) → JSON ko'rinishi (`payloads.audience` bilan bir xil)."""
    regions: Sequence[Region] = audience["regions"]
    organizations: Sequence[Organization] = audience["organizations"]
    return {
        "levels": audience["levels"],
        "regionIds": sorted(r.pk for r in regions),
        "orgIds": sorted(o.pk for o in organizations),
    }


def _template_summary(templates: Sequence[Template]) -> list[dict[str, Any]]:
    return [{"templateId": t.pk, "code": t.code, "version": t.number} for t in templates]


# ───────────── yaratish ─────────────


@transaction.atomic
def create(request: Request, data: Any) -> Campaign:
    """`POST /api/campaigns` — yangi qoralama."""
    body = CampaignCreateSerializer(data=data)
    body.is_valid(raise_exception=True)
    values = body.validated_data

    lock_period(values["period"])
    problem = period_problem(values["period"])
    if problem:
        raise serializers.ValidationError({"period": [problem]})

    late_policy = _plain(values["latePolicy"]) if "latePolicy" in values else scoring_settings.current()["late"]
    campaign = Campaign.objects.create(
        title=values["title"],
        period=values["period"],
        opens_at=values["opensAt"],
        deadline=values["deadline"],
        reminders=values.get("reminders", list(DEFAULT_REMINDERS)),
        late_policy=late_policy,
        created_by=request.user,
    )
    _set_templates(campaign, values["templateIds"])
    _set_audience(campaign, values["audience"])
    audit.record(
        "campaign.create",
        request=request,
        obj=campaign,
        after={
            "title": campaign.title,
            "period": campaign.period,
            "templateIds": _template_summary(values["templateIds"]),
            "audience": _audience_ids(values["audience"]),
            "opensAt": iso(campaign.opens_at),
            "deadline": iso(campaign.deadline),
        },
    )
    return campaign


# ───────────── qoralamani tahrirlash ─────────────


@transaction.atomic
def update(request: Request, pk: int, data: Any) -> Campaign:
    """`PATCH /api/campaigns/<id>` — faqat qoralama. Tartib: mavjudlik → holat → tana → version → natijaviy holat."""
    campaign = locked(pk)
    if campaign.status != CampaignStatus.DRAFT:
        raise StateConflict("Faqat qoralama e'lonni tahrirlash mumkin")

    body = CampaignPatchSerializer(data=data)
    body.is_valid(raise_exception=True)
    values = dict(body.validated_data)
    version = values.pop("version")
    if campaign.version != version:
        raise VersionConflict()

    # natijaviy holat: yuborilmagan maydonlar bazadagi qiymati bilan
    check_dates(values.get("opensAt", campaign.opens_at), values.get("deadline", campaign.deadline))
    period = values.get("period", campaign.period)
    lock_period(period)
    problem = period_problem(period, exclude=campaign.pk)
    if problem:
        raise serializers.ValidationError({"period": [problem]})

    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    fields: list[str] = []
    for key, field in FIELD_MAP.items():
        if key not in values:
            continue
        new = _plain(values[key]) if key == "latePolicy" else values[key]
        old = getattr(campaign, field)
        if old == new:
            continue
        before[key], after[key] = audit_value(old), audit_value(new)
        setattr(campaign, field, new)
        fields.append(field)

    current = payloads.campaigns().get(pk=campaign.pk)
    new_templates: Sequence[Template] | None = None
    if "templateIds" in values:
        old_ids = sorted(link.template_id for link in current.template_links.all())
        if old_ids != sorted(t.pk for t in values["templateIds"]):
            new_templates = values["templateIds"]
            before["templateIds"] = _template_summary([link.template for link in current.template_links.all()])
            after["templateIds"] = _template_summary(new_templates)
    new_audience: dict[str, Any] | None = None
    if "audience" in values:
        old_audience = payloads.audience(current)
        if old_audience != _audience_ids(values["audience"]):
            new_audience = values["audience"]
            before["audience"], after["audience"] = old_audience, _audience_ids(new_audience)

    if not after:
        return campaign

    # shakllar yoki qamrov o'zgarsa ham e'lon versiyasi oshadi (butun e'lon — bitta qulf birligi)
    campaign.save_versioned(expected_version=version, update_fields=fields)
    if new_templates is not None:
        _set_templates(campaign, new_templates)
    if new_audience is not None:
        _set_audience(campaign, new_audience)
    audit.record("campaign.update", request=request, obj=campaign, before=before, after=after)
    return campaign


def audit_value(value: Any) -> Any:
    return iso(value) if hasattr(value, "isoformat") else value


# ───────────── eslatma ─────────────


@transaction.atomic
def remind(request: Request, pk: int, data: Any) -> dict[str, Any]:
    """`POST /api/campaigns/<id>/remind` — faqat faol e'londa va faqat qamrovdagi, ishi qolgan tashkilotlarga.

    Bildirishnomalar 8-bosqichda: hozir `hooks.on_reminded` hech narsa yozmaydi va javobda `delivered: false` qaytadi —
    eslatma faqat audit jurnalida qayd etiladi."""
    campaign = locked(pk)
    if campaign.status != CampaignStatus.PUBLISHED:
        raise StateConflict("Eslatma faqat faol e'lon bo'yicha yuboriladi")
    body = CampaignRemindSerializer(data=data)
    body.is_valid(raise_exception=True)

    wanted = set(body.validated_data["orgIds"])
    covered = [org_id for org_id in coverage.current(campaign).org_ids if org_id in wanted]
    targets = sorted(hooks.remaining_org_ids(campaign, covered))
    delivered = False
    if targets:
        delivered = bool(hooks.on_reminded(campaign, targets))
        audit.record("campaign.remind", request=request, obj=campaign, after={"orgIds": targets, "delivered": delivered})
    return {"count": len(targets), "orgIds": targets, "delivered": delivered}


# ───────────── yopish oldi xulosasi ─────────────


#: hisobot holatlari (JSON kalitlari) — `apps.submissions.models.SubmissionStatus` bilan bir xil tartibda
REPORT_STATUSES: tuple[str, ...] = ("not_started", "draft", "submitted", "in_review", "returned", "accepted", "missed")


def status_counts(statuses: Sequence[str] | None) -> dict[str, int] | None:
    """Hisobot holatlari soni — yetti holatning hammasi kalit sifatida (0 bo'lsa ham). Hisobotlar yo'q bo'lsa — None
    («0 ta» emas: ma'lumot yo'q)."""
    if statuses is None:
        return None
    counts = dict.fromkeys(REPORT_STATUSES, 0)
    for status in statuses:
        if status in counts:
            counts[status] += 1
    return counts


def close_preview(campaign: Campaign) -> dict[str, Any]:
    """Yopishdan oldingi xulosa (tasdiqlash oynasi va `transitions.close` tekshiruvi uchun).

    Qamrov — amaldagi (`coverage.current`: e'lon qilingan e'londa hisobotlardan); hisobot sonlari (`unsent`, `returned`,
    `awaitingReview`) — hisobotlar holatidan; hisobotlar yo'q bo'lsa (qoralama) — `null`."""
    plan = coverage.current(campaign)
    now = timezone.now()
    individual = coverage.individual_deadlines(campaign)
    # alohida uzaytirilgan muddati hali tugamagan, qamrovdagi tashkilotlar …
    pending = [org for org in plan.organizations if org.pk in individual and individual[org.pk] > now]
    # … va ulardan ishi qolganlari (yuborilmagan hisoboti borlar)
    remaining = set(hooks.remaining_org_ids(campaign, [org.pk for org in pending]))
    counts = status_counts(None if plan.statuses is None else list(plan.statuses.values()))
    return {
        "organizations": len(plan.organizations),
        "expectedReports": plan.reports,
        "deadlinePending": campaign.deadline > now,
        "extendedOrgs": [
            {"orgId": org.pk, "shortName": org.short_name, "deadline": iso(max(campaign.deadline, individual[org.pk]))}
            for org in pending
            if org.pk in remaining
        ],
        "unsent": None if counts is None else counts["not_started"] + counts["draft"],
        "returned": None if counts is None else counts["returned"],
        "awaitingReview": None if counts is None else counts["submitted"] + counts["in_review"],
    }


# ───────────── monitoring ─────────────


def monitoring(campaign: Campaign, scope: Scope) -> dict[str, Any]:
    """E'lon monitoringi: amaldagi qamrov (`coverage.current`), kutilayotgan hisobotlar va ularning holatlari soni
    (`statusCounts`; hisobotlar yo'q bo'lsa — qoralama — `null`).

    So'rov egasining qamrovi bo'yicha filtrlanadi: AKM faqat o'z tashkilotini (viloyat AKM — tumanlarini ham) ko'radi,
    yig'ma sonlar ham faqat ko'rinadigan tashkilotlar bo'yicha."""
    plan = coverage.current(campaign)
    visible_statuses: list[str] | None = None if plan.statuses is None else []
    individual = coverage.individual_deadlines(campaign)
    codes = {t.pk: t.code for t in plan.templates}

    by_org: dict[int, list[int]] = {}
    for org_id, template_id in plan.pairs:
        by_org.setdefault(org_id, []).append(template_id)

    per_template = dict.fromkeys(codes, 0)
    per_region: dict[int, dict[str, int]] = {}
    organizations: list[dict[str, Any]] = []
    for org in plan.organizations:
        if not scope.can_read_org(org.pk):
            continue
        template_ids = by_org[org.pk]
        for template_id in template_ids:
            per_template[template_id] += 1
        region = per_region.setdefault(org.region_id, {"organizations": 0, "expectedReports": 0})
        region["organizations"] += 1
        region["expectedReports"] += len(template_ids)
        deadline = max(campaign.deadline, individual.get(org.pk, campaign.deadline))
        org_statuses: list[str] | None = None
        if plan.statuses is not None and visible_statuses is not None:
            org_statuses = [plan.statuses[(org.pk, template_id)] for template_id in template_ids]
            visible_statuses.extend(org_statuses)
        organizations.append(
            {
                "orgId": org.pk,
                "name": org.name,
                "shortName": org.short_name,
                "level": org.level,
                "regionId": org.region_id,
                "parentId": org.parent_id,
                "deadline": iso(deadline),
                "extended": deadline > campaign.deadline,
                "templateCodes": [codes[template_id] for template_id in template_ids],
                "expectedReports": len(template_ids),
                "statusCounts": status_counts(org_statuses),
            }
        )

    return {
        "campaignId": campaign.pk,
        "status": campaign.status,
        "summary": {
            "organizations": len(organizations),
            "expectedReports": sum(item["expectedReports"] for item in organizations),
            "statusCounts": status_counts(visible_statuses),
        },
        "templates": [
            {"templateId": t.pk, "code": t.code, "title": t.title, "version": t.number, "expectedReports": per_template[t.pk]}
            for t in plan.templates
        ],
        "regions": [{"regionId": region_id, **counts} for region_id, counts in per_region.items()],
        "organizations": organizations,
    }
