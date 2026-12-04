"""Hisobot e'lonlari: e'lon, uning shakllari (aniq versiya), qamrovi va muddat uzaytirishlari.

Spetsifikatsiya: docs/campaigns-spec.md; reja: frontend/docs/DRF-BACKEND-REJA.md 4.4-bo'lim.

    draft ──(e'lon qilish)──► published ──(yopish)──► closed
      └─(o'chirish) — faqat qoralama

17–18-invariantlar MODEL darajasida ham himoyalangan: e'lon qilingan e'lonning davri, shakllari, qamrovi, kechikish
siyosati va qotirilgan ball sozlamalari (`scoring_snapshot`) o'zgarmaydi; holat faqat oldinga yuradi; umumiy muddat faqat
kechroqqa suriladi. View'ni chetlab o'tgan kod ham buni buzolmaydi. Holat o'tishlari — faqat `transitions.py` orqali.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q
from django.db.models.signals import m2m_changed

from apps.core.models import BaseModel
from apps.organizations.models import Organization, Region

#: davr kalitining umumiy ko'rinishi ("2026-Q3", "2026-H1", "2026-Y"; kelajakda "2026-9M" kabi yig'ma davr ham sig'adi).
#: Qaysi kalitlar yaroqli ekani bu yerda EMAS — `apps/engine_api/validators.py::check_period` da (bitta joy).
PERIOD_SHAPE = r"^[0-9]{4}-[A-Z0-9]{1,8}$"


class CampaignStatus(models.TextChoices):
    DRAFT = "draft", "Qoralama"
    PUBLISHED = "published", "E'lon qilingan"
    CLOSED = "closed", "Yopilgan"


#: e'lon qilingandan keyin o'zgarmaydigan maydonlar
FROZEN_FIELDS: tuple[str, ...] = (
    "title",
    "period",
    "opens_at",
    "reminders",
    "late_policy",
    "scoring_snapshot",
    "published_at",
    "published_by",
    "created_by",
)
#: yopilgandan keyin o'zgarmaydigan maydonlar (qo'shimcha)
CLOSED_FIELDS: tuple[str, ...] = ("deadline", "closed_at", "closed_by")


class PublishedCampaignImmutable(RuntimeError):
    """E'lon qilingan (yoki yopilgan) e'lonning qotgan qismini o'zgartirishga urinish (17–18-invariantlar)."""

    def __init__(self, fields: Iterable[str] = ()) -> None:
        names = ", ".join(sorted(fields))
        super().__init__(
            "E'lon qilingan e'lon o'zgarmaydi — faqat qoralama tahrirlanadi" + (f" (o'zgartirilmoqchi: {names})" if names else "")
        )


class CampaignNotDeletable(RuntimeError):
    """Faqat qoralama o'chiriladi: e'lon qilingan e'londa hisobotlar bor."""

    def __init__(self) -> None:
        super().__init__("Faqat qoralama e'lonni o'chirish mumkin")


class ExtensionImmutable(RuntimeError):
    """Muddat uzaytirish yozuvi — tarix: faqat qo'shiladi (faol e'longa), o'zgartirilmaydi va o'chirilmaydi."""

    def __init__(self, message: str = "Muddat uzaytirish yozuvi o'zgartirilmaydi va o'chirilmaydi") -> None:
        super().__init__(message)


def _status_change_allowed(old: str, new: str) -> bool:
    """Qoralama bo'lmagan e'lon uchun yagona ruxsat etilgan o'tish: published → closed."""
    return old == new or (old == CampaignStatus.PUBLISHED and new == CampaignStatus.CLOSED)


def _field_names(names: Iterable[str]) -> set[str]:
    """`created_by_id` → `created_by` (maydon nomi ham, ustun nomi ham berilishi mumkin)."""
    return {name[:-3] if name.endswith("_id") else name for name in names}


class CampaignQuerySet(models.QuerySet):
    def update(self, **kwargs: Any) -> int:
        names = _field_names(kwargs)
        frozen_names = sorted(names & set(FROZEN_FIELDS))
        if frozen_names or names & {"status", *CLOSED_FIELDS}:
            locked = self.exclude(status=CampaignStatus.DRAFT)
            if frozen_names and locked.exists():
                raise PublishedCampaignImmutable(frozen_names)
            if "status" in kwargs:
                new = kwargs["status"]
                changing = locked.exclude(status=new)
                # qoralama bo'lmaganlardan holati o'zgaradiganlari: faqat published → closed mumkin
                if changing.exists() and (new != CampaignStatus.CLOSED or changing.exclude(status=CampaignStatus.PUBLISHED).exists()):
                    raise PublishedCampaignImmutable(["status"])
            closed = locked.filter(status=CampaignStatus.CLOSED)
            if names & set(CLOSED_FIELDS) and closed.exists():
                raise PublishedCampaignImmutable(sorted(names & set(CLOSED_FIELDS)))
            # e'lon qilingan e'lonning umumiy muddati faqat kechroqqa suriladi
            if "deadline" in kwargs and locked.filter(deadline__gt=kwargs["deadline"]).exists():
                raise PublishedCampaignImmutable(["deadline"])
        return super().update(**kwargs)

    def delete(self) -> tuple[int, dict[str, int]]:
        if self.exclude(status=CampaignStatus.DRAFT).exists():
            raise CampaignNotDeletable()
        return super().delete()

    def bulk_update(self, objs: Any, fields: Any, batch_size: int | None = None) -> int:
        objs = list(objs)
        if objs:
            locked = self.model._base_manager.filter(pk__in=[o.pk for o in objs]).exclude(status=CampaignStatus.DRAFT)
            if locked.exists():
                raise PublishedCampaignImmutable(fields)
        return super().bulk_update(objs, fields, batch_size=batch_size)


class Campaign(BaseModel):
    """Hisobot e'loni: ma'lum davr uchun hisobot topshirish chaqiruvi.

    `deadline` — UMUMIY muddat (umumiy uzaytirishda yangilanadi); tashkilot uchun amaldagi muddat —
    `coverage.effective_deadline()` (alohida uzaytirishlar bilan). `scoring_snapshot` — e'lon qilingan paytdagi global
    ball sozlamalari nusxasi: sozlamalar keyin o'zgarsa ham shu e'lon o'sha qoidalar bilan baholanadi."""

    title = models.CharField("nomi", max_length=300)
    period = models.CharField("davr", max_length=16, help_text="2026-Q3 (chorak), 2026-H1 (yarim yil), 2026-Y (yil)")
    status = models.CharField("holat", max_length=16, choices=CampaignStatus.choices, default=CampaignStatus.DRAFT)
    opens_at = models.DateTimeField("ochilish vaqti", help_text="Shu paytgacha AKMlar hisobot yubora olmaydi")
    deadline = models.DateTimeField("umumiy muddat")
    reminders = ArrayField(
        models.PositiveSmallIntegerField(), verbose_name="eslatmalar", default=list, blank=True, help_text="Muddatdan necha kun oldin"
    )
    late_policy = models.JSONField("kechikish siyosati", default=dict, help_text="{perDay, cap, graceDays}")
    scoring_snapshot = models.JSONField("qotirilgan ball sozlamalari", null=True, blank=True, default=None)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="yaratgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    published_at = models.DateTimeField("e'lon qilingan", null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="e'lon qilgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    closed_at = models.DateTimeField("yopilgan", null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="yopgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = CampaignQuerySet.as_manager()

    class Meta:
        verbose_name = "hisobot e'loni"
        verbose_name_plural = "hisobot e'lonlari"
        # ichki saqlash yo'llari (`save_versioned`) ham himoyalangan queryset orqali o'tsin
        base_manager_name = "objects"
        ordering = ["-id"]
        indexes = [models.Index(fields=["status", "-id"], name="campaign_status_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=CampaignStatus.values), name="campaign_status_known"),
            models.CheckConstraint(condition=Q(period__regex=PERIOD_SHAPE), name="campaign_period_shape"),
            models.CheckConstraint(condition=Q(deadline__gt=models.F("opens_at")), name="campaign_deadline_after_open"),
            # 16-invariant: bitta davrga bitta e'lon qilingan / yopilgan e'lon (qoralamalar hisobga kirmaydi)
            models.UniqueConstraint(fields=["period"], condition=~Q(status="draft"), name="campaign_one_per_period"),
            # 18-invariant: e'lon qilingan e'londa ball sozlamalari qotirilgan bo'ladi
            models.CheckConstraint(
                condition=Q(status="draft") | Q(scoring_snapshot__isnull=False, published_at__isnull=False),
                name="campaign_published_has_snapshot",
            ),
            models.CheckConstraint(condition=~Q(status="closed") | Q(closed_at__isnull=False), name="campaign_closed_has_time"),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.period}, {self.status})"

    # ───────────── 17–18-invariantlar ─────────────

    def _stored(self) -> dict[str, Any] | None:
        columns = [self._meta.get_field(name).attname for name in (*FROZEN_FIELDS, *CLOSED_FIELDS)]
        return type(self)._base_manager.filter(pk=self.pk).values("status", *columns).first()

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            old = self._stored()
            if old is not None and old["status"] != CampaignStatus.DRAFT:
                update_fields = kwargs.get("update_fields")
                written = None if update_fields is None else _field_names(update_fields)

                def changed(names: Iterable[str]) -> list[str]:
                    out = []
                    for name in names:
                        column = self._meta.get_field(name).attname
                        if (written is None or name in written) and old[column] != getattr(self, column):
                            out.append(name)
                    return out

                frozen = changed(FROZEN_FIELDS)
                if old["status"] == CampaignStatus.CLOSED:
                    frozen += changed(CLOSED_FIELDS)
                if frozen:
                    raise PublishedCampaignImmutable(frozen)
                if (written is None or "status" in written) and not _status_change_allowed(old["status"], self.status):
                    raise PublishedCampaignImmutable(["status"])
                if changed(["deadline"]) and self.deadline < old["deadline"]:
                    raise PublishedCampaignImmutable(["deadline"])
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        old = self._stored()
        if old is not None and old["status"] != CampaignStatus.DRAFT:
            raise CampaignNotDeletable()
        return super().delete(*args, **kwargs)


# ───────────── e'lonning qotadigan qismlari: shakllar va qamrov ─────────────


def _require_draft(campaign_id: Any, what: str) -> None:
    """E'lon qoralama bo'lmasa — uning shakllari va qamrovi o'zgarmaydi."""
    status = Campaign._base_manager.filter(pk=campaign_id).values_list("status", flat=True).first()
    if status is not None and status != CampaignStatus.DRAFT:
        raise PublishedCampaignImmutable([what])


class DraftOnlyQuerySet(models.QuerySet):
    """E'lon qoralama bo'lmasa, unga tegishli yozuvlarni queryset orqali ham o'zgartirib / o'chirib bo'lmaydi."""

    def _guard(self) -> None:
        if self.exclude(campaign__status=CampaignStatus.DRAFT).exists():
            raise PublishedCampaignImmutable([self.model._meta.model_name])

    def update(self, **kwargs: Any) -> int:
        self._guard()
        return super().update(**kwargs)

    def delete(self) -> tuple[int, dict[str, int]]:
        self._guard()
        return super().delete()

    def bulk_update(self, objs: Any, fields: Any, batch_size: int | None = None) -> int:
        objs = list(objs)
        for campaign_id in {o.campaign_id for o in objs}:
            _require_draft(campaign_id, self.model._meta.model_name)
        return super().bulk_update(objs, fields, batch_size=batch_size)


class DraftOnlyModel(BaseModel):
    """E'lonning qoralama paytidagina o'zgaradigan qismi (shakl bog'lanishi, qamrov)."""

    objects = DraftOnlyQuerySet.as_manager()

    class Meta:
        abstract = True

    campaign_id: Any

    def save(self, *args: Any, **kwargs: Any) -> None:
        _require_draft(self.campaign_id, self._meta.model_name)
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        _require_draft(self.campaign_id, self._meta.model_name)
        return super().delete(*args, **kwargs)


class CampaignTemplate(DraftOnlyModel):
    """E'londagi shakl — ANIQ versiya: `Template` ning har bir yozuvi shaklning bitta versiyasi.

    E'lon qilingan versiya mazmuni o'zgarmaydi (19-invariant), shuning uchun e'londagi shakl ham o'zgarmaydi. Shakl
    keyin arxivlansa ham (yangi versiya chiqsa) e'lon o'zi bog'langan versiya bilan davom etadi. `code` — shakl kodi
    nusxasi: «e'londa shakl kodlari takrorlanmaydi» (16-invariant) baza cheklovi bilan ham kafolatlanadi."""

    campaign = models.ForeignKey(Campaign, verbose_name="e'lon", on_delete=models.CASCADE, related_name="template_links")
    template = models.ForeignKey(
        "report_templates.Template", verbose_name="shakl versiyasi", on_delete=models.PROTECT, related_name="campaign_links"
    )
    code = models.CharField("shakl kodi", max_length=12)

    class Meta:
        verbose_name = "e'londagi shakl"
        verbose_name_plural = "e'londagi shakllar"
        base_manager_name = "objects"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["campaign", "template"], name="campaign_template_uniq"),
            models.UniqueConstraint(fields=["campaign", "code"], name="campaign_template_code_uniq"),
        ]

    def __str__(self) -> str:
        return f"{self.campaign_id}: {self.code}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self.code:
            self.code = self.template.code
        super().save(*args, **kwargs)


class CampaignAudience(DraftOnlyModel):
    """Qamrov TA'RIFI: darajalar, hududlar, aniq tashkilotlar. Qaysi tashkilotlar amalda kirishi —
    `coverage.audience_organizations()` (faqat faol tashkilotlar; `organizations` bo'sh bo'lmasa — faqat o'shalar)."""

    campaign = models.OneToOneField(Campaign, verbose_name="e'lon", on_delete=models.CASCADE, related_name="audience")
    levels = ArrayField(models.CharField(max_length=16), verbose_name="darajalar", default=list, blank=True)
    regions = models.ManyToManyField(Region, verbose_name="hududlar", blank=True, related_name="+")
    organizations = models.ManyToManyField(Organization, verbose_name="tashkilotlar", blank=True, related_name="+")

    class Meta:
        verbose_name = "e'lon qamrovi"
        verbose_name_plural = "e'lon qamrovlari"
        base_manager_name = "objects"
        constraints = [
            models.CheckConstraint(condition=Q(levels__contained_by=["region", "district"]), name="campaign_audience_levels_known"),
        ]

    def __str__(self) -> str:
        return f"{self.campaign_id}: {', '.join(self.levels)}"


def _audience_lists_frozen(sender: Any, instance: Any, action: str, **kwargs: Any) -> None:
    """Qamrovning hududlar / tashkilotlar ro'yxati ham e'lon qilingandan keyin o'zgarmaydi."""
    if action.startswith("pre_") and isinstance(instance, CampaignAudience):
        _require_draft(instance.campaign_id, "audience")


m2m_changed.connect(_audience_lists_frozen, sender=CampaignAudience.regions.through, dispatch_uid="campaign_audience_regions_frozen")
m2m_changed.connect(
    _audience_lists_frozen, sender=CampaignAudience.organizations.through, dispatch_uid="campaign_audience_organizations_frozen"
)


# ───────────── muddat uzaytirish ─────────────


class ExtensionQuerySet(models.QuerySet):
    def update(self, **kwargs: Any) -> int:
        raise ExtensionImmutable()

    def delete(self) -> tuple[int, dict[str, int]]:
        raise ExtensionImmutable()

    def bulk_update(self, objs: Any, fields: Any, batch_size: int | None = None) -> int:
        raise ExtensionImmutable()


class DeadlineExtension(BaseModel):
    """Muddat uzaytirish yozuvi. `organization` bo'sh — barcha tashkilotlar uchun (shunda e'lonning umumiy `deadline` i
    ham yangilanadi). Yozuv — tarix: faqat qo'shiladi."""

    campaign = models.ForeignKey(Campaign, verbose_name="e'lon", on_delete=models.PROTECT, related_name="extensions")
    organization = models.ForeignKey(
        Organization,
        verbose_name="tashkilot",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        help_text="Bo'sh — barcha tashkilotlar uchun",
    )
    deadline = models.DateTimeField("yangi muddat")
    previous_deadline = models.DateTimeField("oldingi amaldagi muddat")
    reason = models.TextField("sabab")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="uzaytirgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = ExtensionQuerySet.as_manager()

    class Meta:
        verbose_name = "muddat uzaytirish"
        verbose_name_plural = "muddat uzaytirishlar"
        base_manager_name = "objects"
        ordering = ["id"]
        indexes = [models.Index(fields=["campaign", "organization"], name="extension_campaign_org_idx")]
        constraints = [
            # 20-invariant: uzaytirilgan muddat amaldagidan keyin bo'ladi
            models.CheckConstraint(condition=Q(deadline__gt=models.F("previous_deadline")), name="extension_moves_forward"),
        ]

    def __str__(self) -> str:
        return f"{self.campaign_id}: {self.organization_id or 'hammasi'} → {self.deadline:%Y-%m-%d %H:%M}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding or kwargs.get("force_update") or kwargs.get("update_fields") is not None:
            raise ExtensionImmutable()
        status = Campaign._base_manager.filter(pk=self.campaign_id).values_list("status", flat=True).first()
        if status != CampaignStatus.PUBLISHED:
            raise ExtensionImmutable("Faqat faol (e'lon qilingan) e'lon muddati uzaytiriladi")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise ExtensionImmutable()
