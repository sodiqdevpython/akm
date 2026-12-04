"""E'lon holati o'tishlari — YAGONA joy (docs/campaigns-spec.md, 1- va 6-bo'limlar):

    draft ──(publish)──► published ──(close)──► closed
      │                      └─(extend) — muddatni uzaytirish (holat o'zgarmaydi)
      └─(remove) — faqat qoralama

Har bir o'tish bitta tranzaksiyada, e'lon yozuvi qulflangan holda (`select_for_update`) bajariladi va audit jurnaliga
yoziladi. View'da `status` maydonini to'g'ridan-to'g'ri o'zgartirish taqiqlangan (model ham bunga yo'l qo'ymaydi).

Tekshiruv tartibi hamma amalda bir xil: mavjudlik (404) → holat (409 `invalid_state`) → tana (400) → `version`
(409 `conflict`) → amalning o'z qoidalari.

Hisobotlar (6-bosqich — ulangan) va bildirishnomalar (8-bosqich) shu yerdagi `hooks.*` chaqiruvlariga ulanadi — tranzaksiya
ichida.
"""

from __future__ import annotations

from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request

from apps.core import audit
from apps.core.exceptions import ConfirmationRequired, StateConflict, VersionConflict
from apps.organizations.payloads import iso
from apps.templates import scoring_settings
from apps.templates.models import TemplateStatus

from . import coverage, hooks, services
from .models import Campaign, CampaignStatus, DeadlineExtension
from .serializers import CampaignCloseSerializer, CampaignExtendSerializer, CampaignPublishSerializer


@transaction.atomic
def publish(request: Request, pk: int, data: Any = None) -> Campaign:
    """Qoralamani e'lon qiladi — bir marta (17-invariant). Shu paytdagi global ball sozlamalari `scoring_snapshot` ga
    qotiriladi (18-invariant); shakl versiyalari allaqachon aniq yozuvlarga bog'langan va shu paytdan o'zgarmaydi."""
    period = Campaign.objects.filter(pk=pk).values_list("period", flat=True).first()
    if period is None:
        raise NotFound()
    services.lock_period(period)  # bir davr uchun kelgan ikki «e'lon qilish» ketma-ket bajariladi
    campaign = services.locked(pk)
    if campaign.status != CampaignStatus.DRAFT:
        raise StateConflict("E'lon allaqachon e'lon qilingan")

    body = CampaignPublishSerializer(data={} if data is None else data)
    body.is_valid(raise_exception=True)
    version = body.validated_data.get("version")
    if version is not None and campaign.version != version:
        raise VersionConflict()

    if campaign.period != period:  # qulf olinguncha davri o'zgartirilgan qoralama
        services.lock_period(campaign.period)
    problem = services.period_problem(campaign.period, exclude=campaign.pk)
    if problem:
        raise StateConflict(problem)

    # shakl yozuvlari qulflanadi: shu orada arxivlash bilan to'qnashmasin (`templates.transitions.archive` ham qulflaydi)
    links = list(campaign.template_links.select_related("template").select_for_update(of=("self", "template")))
    templates = [link.template for link in links]
    stale = [t for t in templates if t.status != TemplateStatus.PUBLISHED]
    if not templates or stale:
        if not templates:
            raise StateConflict("E'londa shakl yo'q — kamida bitta shakl tanlang")
        t = stale[0]
        raise StateConflict(
            f"«{t.code}» v{t.number} endi e'lon qilingan holatda emas ({t.get_status_display().lower()}) — "
            "e'lonni tahrirlab, shaklning amaldagi versiyasini tanlang"
        )

    plan = coverage.plan(campaign)
    if not plan.reports:
        raise StateConflict("Qamrovda hisobot yaratiladigan tashkilot yo'q")

    campaign.status = CampaignStatus.PUBLISHED
    campaign.published_at = timezone.now()
    # loyiha egasi qarori (2026-12-04): hisobot yuborilgan paytdan darhol ochiq — kelajakdagi ochilish sanasi bo'lmaydi
    if campaign.opens_at > campaign.published_at:
        campaign.opens_at = campaign.published_at
    campaign.published_by = request.user
    campaign.scoring_snapshot = scoring_settings.current()
    try:
        with transaction.atomic():
            campaign.save(update_fields=["status", "published_at", "published_by", "scoring_snapshot", "opens_at"])
    except IntegrityError as e:  # qisman unikal indeks: shu davr bir vaqtda boshqa e'lon bilan band qilingan
        raise StateConflict(f"{campaign.period}: bu davr uchun e'lon allaqachon mavjud") from e

    hooks.on_published(campaign, plan)  # hisobotlar (`not_started`); 8-bosqich: bildirishnoma
    audit.record(
        "campaign.publish",
        request=request,
        obj=campaign,
        before={"status": CampaignStatus.DRAFT},
        after={
            "status": CampaignStatus.PUBLISHED,
            "period": campaign.period,
            "title": campaign.title,
            "organizations": len(plan.org_ids),
            "reports": plan.reports,
        },
    )
    return campaign


@transaction.atomic
def extend(request: Request, pk: int, data: Any) -> Campaign:
    """Muddatni uzaytiradi — hamma uchun (`orgId: null`, umumiy `deadline` yangilanadi) yoki bitta tashkilot uchun.
    Yangi muddat amaldagidan keyin bo'lishi shart (20-invariant); yopilgan e'londa uzaytirish yo'q."""
    campaign = services.locked(pk)
    if campaign.status != CampaignStatus.PUBLISHED:
        raise StateConflict("Faqat faol e'lon muddatini uzaytirish mumkin")

    body = CampaignExtendSerializer(data=data)
    body.is_valid(raise_exception=True)
    org_id, deadline, reason = body.validated_data["orgId"], body.validated_data["deadline"], body.validated_data["reason"]

    if org_id is not None and org_id not in coverage.current(campaign).org_ids:
        raise serializers.ValidationError({"orgId": ["Tashkilot topilmadi yoki e'lon qamrovida emas"]})
    current = coverage.effective_deadline(campaign, org_id)
    if deadline <= current:
        raise serializers.ValidationError({"deadline": ["Yangi muddat amaldagi muddatdan keyin bo'lishi kerak"]})

    extension = DeadlineExtension.objects.create(
        campaign=campaign, organization_id=org_id, deadline=deadline, previous_deadline=current, reason=reason, created_by=request.user
    )
    if org_id is None:
        campaign.deadline = deadline
        campaign.save(update_fields=["deadline"])
    else:
        campaign.save(update_fields=["updated_at"])  # e'lon versiyasi oshadi: mijozdagi nusxa eskirgani bilinsin

    hooks.on_extended(campaign, extension)  # `missed` → `not_started`; 8-bosqich: bildirishnoma
    audit.record(
        "campaign.extend",
        request=request,
        obj=campaign,
        before={"deadline": iso(current)},
        after={"orgId": org_id, "deadline": iso(deadline), "reason": reason},
    )
    return campaign


@transaction.atomic
def close(request: Request, pk: int, data: Any = None) -> Campaign:
    """Faol e'lonni yopadi (yakuniy holat). Alohida uzaytirilgan muddati hali tugamagan tashkilotlar bo'lsa — faqat
    `includeExtended` tasdig'i bilan."""
    campaign = services.locked(pk)
    if campaign.status != CampaignStatus.PUBLISHED:
        raise StateConflict("Faqat faol e'lonni yopish mumkin")

    body = CampaignCloseSerializer(data={} if data is None else data)
    body.is_valid(raise_exception=True)
    version = body.validated_data.get("version")
    if version is not None and campaign.version != version:
        raise VersionConflict()

    include_extended = body.validated_data["includeExtended"]
    extended = services.close_preview(campaign)["extendedOrgs"]
    if extended and not include_extended:
        raise ConfirmationRequired(f"{len(extended)} ta tashkilotning uzaytirilgan muddati hali tugamagan — yopishni alohida tasdiqlang")

    campaign.status = CampaignStatus.CLOSED
    campaign.closed_at = timezone.now()
    campaign.closed_by = request.user
    campaign.save(update_fields=["status", "closed_at", "closed_by"])

    hooks.on_closed(campaign)  # yuborilmaganlar → `missed`; 8-bosqich: `deadline_missed`
    audit.record(
        "campaign.close",
        request=request,
        obj=campaign,
        before={"status": CampaignStatus.PUBLISHED},
        after={
            "status": CampaignStatus.CLOSED,
            "includeExtended": include_extended,
            "extendedOrgIds": [item["orgId"] for item in extended],
        },
    )
    return campaign


@transaction.atomic
def remove(request: Request, pk: int) -> None:
    """Qoralamani o'chiradi (shakl bog'lanishlari va qamrovi bilan). E'lon qilingan va yopilgan e'lon o'chirilmaydi."""
    campaign = services.locked(pk)
    if campaign.status != CampaignStatus.DRAFT:
        raise StateConflict("Faqat qoralama e'lonni o'chirish mumkin")
    before = {"title": campaign.title, "period": campaign.period, "status": campaign.status}
    object_id = campaign.pk
    campaign.delete()
    audit.record("campaign.delete", request=request, object_type=Campaign._meta.label_lower, object_id=object_id, before=before)
