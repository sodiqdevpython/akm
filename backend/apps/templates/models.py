"""Hisobot shakllari: har bir yozuv — shaklning bitta VERSIYASI (ustun/qator daraxtlari, qoidalar, ball sozlamasi).

Spetsifikatsiya: docs/templates-spec.md; reja: frontend/docs/DRF-BACKEND-REJA.md 4.3-bo'lim.

19-invariant: e'lon qilingan (yoki arxivlangan) versiyaning mazmuni hech qachon o'zgarmaydi — o'zgarish faqat yangi
versiya orqali. Bu yerda u MODEL darajasida himoyalangan (`save`, `QuerySet.update`, `delete`): view'ni chetlab
o'tgan kod ham buzolmaydi. Holat o'tishlari — faqat `transitions.py` orqali.

Shu yerda global ball sozlamalari (`ScoringSettings`) ham turadi — shakllarni baholash qoidalari (docs/campaigns-spec.md,
4-bo'lim): `campaigns` ularni faqat o'qiydi va e'lon paytida nusxalaydi.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import BaseModel

CODE_PATTERN = r"^[A-Z][A-Z0-9]{0,11}$"
CODE_MESSAGE = "Kod lotin harfi bilan boshlanishi va faqat katta harf/raqamdan iborat bo'lishi kerak (ko'pi bilan 12 belgi)"

#: shaklni kimlar to'ldiradi (tashkilot darajalari; `organizations.OrgLevel` qiymatlari bilan bir xil)
APPLIES_TO = ("national", "region", "district")


class TemplateStatus(models.TextChoices):
    DRAFT = "draft", "Qoralama"
    PUBLISHED = "published", "E'lon qilingan"
    ARCHIVED = "archived", "Arxiv"


class TemplateKind(models.TextChoices):
    MATRIX = "matrix", "Jadval (qatorlar × ustunlar)"
    SINGLE_ROW = "single_row", "Bitta qator"
    DYNAMIC_LIST = "dynamic_list", "Dinamik ro'yxat"
    PLAN_FACT = "plan_fact", "Reja–fakt"
    # 2026-11-30: «Модуллар.docx» — jadval emas, ketma-ket savollar (forma) ko'rinishida to'ldiriladi; ma'lumot tuzilmasi
    # (qatorlar × ustunlar) va dvigatel o'zgarmaydi, farq faqat to'ldirish ekranida (frontend ReportForm)
    FORM = "form", "Forma (anketa)"


class Periodicity(models.TextChoices):
    QUARTER = "quarter", "Chorak"
    HALF_YEAR = "half_year", "Yarim yil"
    YEAR = "year", "Yil"


def default_scoring() -> dict[str, Any]:
    return {"maxScore": 100, "weight": 10}


def default_applies_to() -> list[str]:
    return ["region", "district"]


#: e'lon qilingandan keyin o'zgarmaydigan maydonlar (mazmun)
CONTENT_FIELDS: tuple[str, ...] = (
    "family",
    "code",
    "title",
    "description",
    "kind",
    "periodicity",
    "number",
    "unit",
    "applies_to",
    "columns",
    "rows",
    "rules",
    "disabled_cells",
    "scoring",
    "auto_rule_overrides",
    "sections",
    "note",
    "published_at",
)


class PublishedTemplateImmutable(RuntimeError):
    """E'lon qilingan yoki arxivlangan versiyani o'zgartirishga urinish (19-invariant)."""

    def __init__(self, fields: Iterable[str] = ()) -> None:
        names = ", ".join(sorted(fields))
        super().__init__(
            "E'lon qilingan shakl versiyasi o'zgarmaydi — yangi versiya yarating" + (f" (o'zgartirilmoqchi: {names})" if names else "")
        )


class TemplateNotDeletable(RuntimeError):
    """Faqat qoralama o'chiriladi; e'lon qilingan va arxiv versiyalar tarix sifatida saqlanadi."""

    def __init__(self) -> None:
        super().__init__("Faqat qoralamani o'chirish mumkin — e'lon qilingan shakl arxivlanadi")


def _status_change_allowed(old: str, new: str) -> bool:
    """Qoralama bo'lmagan yozuv uchun yagona ruxsat etilgan o'tish: published → archived."""
    return old == new or (old == TemplateStatus.PUBLISHED and new == TemplateStatus.ARCHIVED)


class TemplateQuerySet(models.QuerySet):
    def update(self, **kwargs: Any) -> int:
        content = sorted(set(kwargs) & set(CONTENT_FIELDS))
        if content or "status" in kwargs:
            frozen = self.exclude(status=TemplateStatus.DRAFT)
            if content and frozen.exists():
                raise PublishedTemplateImmutable(content)
            if "status" in kwargs:
                new = kwargs["status"]
                # qoralama bo'lmaganlardan holati o'zgaradiganlari: faqat published → archived mumkin
                changing = frozen.exclude(status=new)
                if new != TemplateStatus.ARCHIVED and changing.exists():
                    raise PublishedTemplateImmutable(["status"])
        return super().update(**kwargs)

    def delete(self) -> tuple[int, dict[str, int]]:
        if self.exclude(status=TemplateStatus.DRAFT).exists():
            raise TemplateNotDeletable()
        return super().delete()

    def bulk_update(self, objs: Any, fields: Any, batch_size: int | None = None) -> int:
        objs = list(objs)
        if objs:
            frozen = self.model._base_manager.filter(pk__in=[o.pk for o in objs]).exclude(status=TemplateStatus.DRAFT)
            if frozen.exists():
                raise PublishedTemplateImmutable(fields)
        return super().bulk_update(objs, fields, batch_size=batch_size)


class Template(BaseModel):
    """Shaklning bitta versiyasi. `family` — bir shaklning barcha versiyalarini bog'laydi; `number` — versiya raqami.

    DIQQAT: `version` (BaseModel) — optimistik qulf hisoblagichi (API'da `revision`); shakl versiyasi — `number`
    (API'da `version`, frontend `ReportTemplate.version`)."""

    family = models.UUIDField("oila", default=uuid.uuid4, db_index=True, help_text="Bir shaklning barcha versiyalarida bir xil")
    code = models.CharField("kod", max_length=12, validators=[RegexValidator(CODE_PATTERN, CODE_MESSAGE)])
    title = models.CharField("nomi", max_length=300)
    description = models.TextField("tavsif", blank=True)
    kind = models.CharField("turi", max_length=16, choices=TemplateKind.choices, default=TemplateKind.MATRIX)
    periodicity = models.CharField("davriylik", max_length=16, choices=Periodicity.choices, default=Periodicity.QUARTER)
    number = models.PositiveIntegerField("versiya raqami", default=1)
    status = models.CharField("holat", max_length=16, choices=TemplateStatus.choices, default=TemplateStatus.DRAFT)
    unit = models.CharField("o'lchov birligi", max_length=50, blank=True)
    applies_to = ArrayField(models.CharField(max_length=16), verbose_name="kimlar to'ldiradi", default=default_applies_to, blank=True)

    # ── tuzilma (frontend `ReportTemplate` bilan bir xil JSON) ──
    columns = models.JSONField("ustunlar daraxti", default=list, blank=True)
    rows = models.JSONField("qatorlar daraxti", default=list, blank=True)
    rules = models.JSONField("qoidalar", default=list, blank=True)
    disabled_cells = models.JSONField("yopiq kataklar", default=list, blank=True)
    scoring = models.JSONField("ball sozlamasi", default=default_scoring, blank=True)
    auto_rule_overrides = models.JSONField("avtomatik qoidalar sozlamasi", default=dict, blank=True)
    sections = models.JSONField("bo'limlar (reja–fakt)", null=True, blank=True, default=None)
    note = models.TextField("izoh", blank=True)

    published_at = models.DateTimeField("e'lon qilingan", null=True, blank=True)
    archived_at = models.DateTimeField("arxivlangan", null=True, blank=True)

    objects = TemplateQuerySet.as_manager()

    class Meta:
        verbose_name = "hisobot shakli"
        verbose_name_plural = "hisobot shakllari"
        # ichki saqlash yo'llari (`save_versioned`) ham himoyalangan queryset orqali o'tsin
        base_manager_name = "objects"
        ordering = ["code", "-number"]
        indexes = [
            models.Index(fields=["status"], name="template_status_idx"),
            models.Index(fields=["code", "-number"], name="template_code_idx"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["family", "number"], name="template_family_number_uniq"),
            models.UniqueConstraint(fields=["family"], condition=Q(status="draft"), name="template_one_draft_per_family"),
            models.UniqueConstraint(fields=["family"], condition=Q(status="published"), name="template_one_published_per_family"),
            models.UniqueConstraint(fields=["code"], condition=Q(status="published"), name="template_one_published_per_code"),
            models.UniqueConstraint(fields=["code"], condition=Q(status="draft"), name="template_one_draft_per_code"),
            models.CheckConstraint(condition=Q(number__gte=1), name="template_number_positive"),
            models.CheckConstraint(condition=Q(code__regex=CODE_PATTERN), name="template_code_format"),
            models.CheckConstraint(condition=Q(status__in=TemplateStatus.values), name="template_status_known"),
            models.CheckConstraint(condition=Q(kind__in=TemplateKind.values), name="template_kind_known"),
            models.CheckConstraint(condition=Q(periodicity__in=Periodicity.values), name="template_periodicity_known"),
            models.CheckConstraint(condition=Q(applies_to__contained_by=list(APPLIES_TO)), name="template_applies_to_known"),
        ]

    def __str__(self) -> str:
        return f"{self.code} v{self.number} ({self.status})"

    # ───────────── 19-invariant ─────────────

    def _stored(self) -> dict[str, Any] | None:
        return type(self)._base_manager.filter(pk=self.pk).values("status", *CONTENT_FIELDS).first()

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            old = self._stored()
            if old is not None and old["status"] != TemplateStatus.DRAFT:
                update_fields = kwargs.get("update_fields")
                names = CONTENT_FIELDS if update_fields is None else [f for f in CONTENT_FIELDS if f in update_fields]
                changed = [name for name in names if old[name] != getattr(self, name)]
                if changed:
                    raise PublishedTemplateImmutable(changed)
                writes_status = update_fields is None or "status" in update_fields
                if writes_status and not _status_change_allowed(old["status"], self.status):
                    raise PublishedTemplateImmutable(["status"])
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        old = self._stored()
        if old is not None and old["status"] != TemplateStatus.DRAFT:
            raise TemplateNotDeletable()
        return super().delete(*args, **kwargs)

    # ───────────── dvigatel uchun ─────────────

    def to_engine_dict(self) -> dict[str, Any]:
        """Dvigatelga (`engine.validate`, `engine.template_precheck`) beriladigan dict — frontend `ReportTemplate`
        bilan bir xil camelCase kalitlar. API javobidagi shakl obyekti ham shu (+ `revision`)."""
        return {
            "id": self.pk,
            "familyId": str(self.family),
            "code": self.code,
            "title": self.title,
            "description": self.description,
            "kind": self.kind,
            "periodicity": self.periodicity,
            "version": self.number,
            "status": self.status,
            "unit": self.unit or None,
            "columns": self.columns,
            "rows": self.rows,
            "rules": self.rules,
            "disabledCells": self.disabled_cells,
            "scoring": self.scoring,
            "appliesTo": list(self.applies_to or []),
            "autoRuleOverrides": self.auto_rule_overrides,
            "sections": self.sections,
            "note": self.note,
            "createdAt": _iso(self.created_at),
            "updatedAt": _iso(self.updated_at),
            "publishedAt": _iso(self.published_at),
            "archivedAt": _iso(self.archived_at),
        }


def _iso(value: Any) -> str | None:
    """Vaqt — Toshkent vaqti bilan ISO ko'rinishida (boshqa endpointlardagi kabi)."""
    return timezone.localtime(value).isoformat() if value else None


# ───────────── global ball sozlamalari ─────────────


class ScoringSettingsNotDeletable(RuntimeError):
    """Global ball sozlamalari yozuvi o'chirilmaydi — faqat o'zgartiriladi."""

    def __init__(self) -> None:
        super().__init__("Ball sozlamalari o'chirilmaydi")


class ScoringSettingsQuerySet(models.QuerySet):
    def delete(self) -> tuple[int, dict[str, int]]:
        raise ScoringSettingsNotDeletable()


class ScoringSettings(BaseModel):
    """Global ball sozlamalari (jarimalar, cheklovlar, shakl vaznlari, sifat indeksi) — bazada BITTA yozuv (`pk = 1`).

    `data` — frontend `ScoringSettings` bilan bir xil JSON (`updatedAt` siz). O'qish va yozish faqat
    `apps/templates/scoring_settings.py` orqali (`current()`, `update()`); spetsifikatsiya: docs/campaigns-spec.md, 4-bo'lim.
    E'lon (campaign) e'lon qilinganda shu qiymatlar uning `scoring_snapshot` iga qotiriladi."""

    SINGLETON_PK = 1

    data = models.JSONField("sozlamalar")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="o'zgartirgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = ScoringSettingsQuerySet.as_manager()

    class Meta:
        db_table = "scoring_settings"
        verbose_name = "ball sozlamalari"
        verbose_name_plural = "ball sozlamalari"
        constraints = [models.CheckConstraint(condition=Q(id=1), name="scoring_settings_singleton")]

    def __str__(self) -> str:
        return f"Ball sozlamalari (v{self.version})"

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise ScoringSettingsNotDeletable()
