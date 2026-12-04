"""Hisobotlar: hisobot (bitta tashkilot × bitta e'lon × bitta shakl versiyasi) va unga bog'langan yozuvlar.

Spetsifikatsiya: docs/submissions-spec.md; reja: frontend/docs/DRF-BACKEND-REJA.md 4.5-bo'lim, 5-bo'lim («Hisobot»).

    not_started ──► draft ──► submitted ──► in_review ──► accepted
                      ▲           └────────────┬──► returned ──► (qayta yuborish) submitted
    e'lon yopilganda: not_started / draft / returned ──► missed;  muddat uzaytirilganda: missed ──► not_started

Holat faqat `transitions.py` orqali o'zgaradi. Hech narsa o'chirilmaydi (23-invariant): hisobot va unga bog'langan
yozuvlar `delete()` ga xato beradi; fayl `removed_at`, almashtirilgan asoslash `superseded_at` bilan belgilanadi.
Yuborish nusxalari va holat tarixi — faqat qo'shiladi (`HistoryImmutable`).
"""

from __future__ import annotations

import uuid
from pathlib import PurePosixPath
from typing import Any

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel, Role


class SubmissionStatus(models.TextChoices):
    NOT_STARTED = "not_started", "Boshlanmagan"
    DRAFT = "draft", "Qoralama"
    SUBMITTED = "submitted", "Yuborilgan"
    IN_REVIEW = "in_review", "Ko'rib chiqilmoqda"
    RETURNED = "returned", "Qaytarilgan"
    ACCEPTED = "accepted", "Qabul qilingan"
    MISSED = "missed", "Muddati o'tgan"


# holatlar oddiy matn sifatida (solishtirish, to'plamlar va tur tekshiruvi uchun)
NOT_STARTED = str(SubmissionStatus.NOT_STARTED)
DRAFT = str(SubmissionStatus.DRAFT)
SUBMITTED = str(SubmissionStatus.SUBMITTED)
IN_REVIEW = str(SubmissionStatus.IN_REVIEW)
RETURNED = str(SubmissionStatus.RETURNED)
ACCEPTED = str(SubmissionStatus.ACCEPTED)
MISSED = str(SubmissionStatus.MISSED)

#: AKM tahrirlay oladigan holatlar (1-invariant)
EDITABLE: tuple[str, ...] = (NOT_STARTED, DRAFT, RETURNED)
#: yuborilgan — qiymatlari qulflangan holatlar
LOCKED: tuple[str, ...] = (SUBMITTED, IN_REVIEW, ACCEPTED)
#: boshqaruvchi qarorini kutayotgan holatlar
REVIEWABLE: tuple[str, ...] = (SUBMITTED, IN_REVIEW)
#: yakuniy holatlar (`missed` faqat muddat uzaytirilganda qayta ochiladi)
FINAL: tuple[str, ...] = (ACCEPTED, MISSED)


class CommentKind(models.TextChoices):
    AKM = "akm", "AKM izohi"
    MANAGER = "manager", "Boshqaruvchi izohi"
    IMPORT = "import", "Import eslatmasi"
    NA_REASON = "na_reason", "«Tatbiq etilmaydi» sababi"


class JustificationStatus(models.TextChoices):
    PENDING = "pending", "Qaror kutilmoqda"
    ACCEPTED = "accepted", "Qabul qilingan"
    REJECTED = "rejected", "Rad etilgan"


# ───────────── himoya ─────────────


class NeverDeleted(RuntimeError):
    """Hisobot va unga bog'langan yozuvlar o'chirilmaydi (23-invariant)."""

    def __init__(self, what: str = "Hisobot") -> None:
        super().__init__(f"{what} o'chirilmaydi — tarix saqlanishi shart")


class HistoryImmutable(RuntimeError):
    """Yuborish nusxasi va holat tarixi — faqat qo'shiladi: mavjud yozuv o'zgartirilmaydi."""

    def __init__(self, what: str = "Tarix yozuvi") -> None:
        super().__init__(f"{what} o'zgartirilmaydi — faqat qo'shiladi")


class NeverDeletedQuerySet(models.QuerySet):
    def delete(self) -> tuple[int, dict[str, int]]:
        raise NeverDeleted(str(self.model._meta.verbose_name).capitalize())


class AppendOnlyQuerySet(NeverDeletedQuerySet):
    def update(self, **kwargs: Any) -> int:
        raise HistoryImmutable(str(self.model._meta.verbose_name).capitalize())

    def bulk_update(self, objs: Any, fields: Any, batch_size: int | None = None) -> int:
        raise HistoryImmutable(str(self.model._meta.verbose_name).capitalize())


class NeverDeletedMixin(models.Model):
    class Meta:
        abstract = True

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise NeverDeleted(str(self._meta.verbose_name).capitalize())


class AppendOnlyMixin(NeverDeletedMixin):
    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding or kwargs.get("force_update") or kwargs.get("update_fields") is not None:
            raise HistoryImmutable(str(self._meta.verbose_name).capitalize())
        kwargs["force_insert"] = True  # mavjud pk ustidan yozib yuborilmasin
        super().save(*args, **kwargs)


# ───────────── hisobot ─────────────


class Submission(NeverDeletedMixin, BaseModel):
    """Hisobot. `values` — joriy qiymatlar; `findings` / `score` / `frozen_score` — OXIRGI YUBORISHDA serverda
    hisoblanib qotirilgan natija (7-invariant). `region` — yaratilgan paytdagi hudud: tashkilot keyin boshqa hududga
    ko'chirilsa ham hisobot «joyida qoladi» (yig'indilar shundan hisoblanadi)."""

    campaign = models.ForeignKey("campaigns.Campaign", verbose_name="e'lon", on_delete=models.PROTECT, related_name="submissions")
    organization = models.ForeignKey(
        "organizations.Organization", verbose_name="tashkilot", on_delete=models.PROTECT, related_name="submissions"
    )
    region = models.ForeignKey(
        "organizations.Region",
        verbose_name="hudud (yaratilgan paytdagi)",
        on_delete=models.PROTECT,
        related_name="submissions",
    )
    template = models.ForeignKey(
        "report_templates.Template", verbose_name="shakl versiyasi", on_delete=models.PROTECT, related_name="submissions"
    )
    status = models.CharField("holat", max_length=16, choices=SubmissionStatus.choices, default=SubmissionStatus.NOT_STARTED)

    values = models.JSONField("qiymatlar", default=dict, blank=True, help_text="{qator kodi: {ustun yo'li: qiymat}}")
    dynamic_rows = models.JSONField("dinamik qatorlar", default=dict, blank=True, help_text="{ota qator kodi: [qatorlar]}")
    fill = models.JSONField("to'ldirilganlik", default=dict, blank=True, help_text="{rows, filledRows, cells, filledCells}")

    findings = models.JSONField("qotirilgan topilmalar", default=list, blank=True)
    score = models.JSONField("qotirilgan ball tafsiloti", null=True, blank=True, default=None)
    frozen_score = models.FloatField("qotirilgan ball", null=True, blank=True)
    late_days = models.PositiveIntegerField("kechikish kunlari", null=True, blank=True)
    return_count = models.PositiveIntegerField("qaytarilganlar soni", default=0)

    first_submitted_at = models.DateTimeField("birinchi yuborilgan", null=True, blank=True)
    submitted_at = models.DateTimeField("yuborilgan", null=True, blank=True)
    accepted_at = models.DateTimeField("qabul qilingan", null=True, blank=True)

    objects = NeverDeletedQuerySet.as_manager()

    class Meta:
        verbose_name = "hisobot"
        verbose_name_plural = "hisobotlar"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["campaign", "status"], name="submission_campaign_status_idx"),
            models.Index(fields=["organization", "campaign"], name="submission_org_campaign_idx"),
            models.Index(fields=["updated_at"], name="submission_updated_idx"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["campaign", "organization", "template"], name="submission_one_per_org_template"),
            models.CheckConstraint(condition=Q(status__in=SubmissionStatus.values), name="submission_status_known"),
        ]

    def __str__(self) -> str:
        return f"#{self.pk} ({self.status})"

    @property
    def editable(self) -> bool:
        return self.status in EDITABLE


# ───────────── yuborish nusxasi ─────────────


class SubmissionVersion(AppendOnlyMixin, models.Model):
    """Har bir yuborishdagi qiymatlar nusxasi va qotirilgan ball (10-invariant). Faqat qo'shiladi."""

    submission = models.ForeignKey(Submission, verbose_name="hisobot", on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField("nusxa raqami")
    values = models.JSONField("qiymatlar")
    dynamic_rows = models.JSONField("dinamik qatorlar", default=dict, blank=True)
    score = models.FloatField("ball")
    created_at = models.DateTimeField("qachon", auto_now_add=True, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="kim", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        verbose_name = "yuborish nusxasi"
        verbose_name_plural = "yuborish nusxalari"
        ordering = ["submission_id", "number"]
        constraints = [models.UniqueConstraint(fields=["submission", "number"], name="submission_version_number_unique")]

    def __str__(self) -> str:
        return f"#{self.submission_id} v{self.number}"


# ───────────── holat tarixi ─────────────


class SubmissionEvent(AppendOnlyMixin, models.Model):
    """Holat o'tishi: kimdan, kimga, kim, qachon, sabab, kataklar. Faqat qo'shiladi.

    `signature` — E-IMZO imzosi uchun joy (reja 13-bo'lim); hozircha har doim bo'sh."""

    submission = models.ForeignKey(Submission, verbose_name="hisobot", on_delete=models.PROTECT, related_name="events")
    from_status = models.CharField("oldingi holat", max_length=16, choices=SubmissionStatus.choices, blank=True)
    to_status = models.CharField("yangi holat", max_length=16, choices=SubmissionStatus.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="kim",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        help_text="Bo'sh — tizim",
    )
    actor_role = models.CharField("rol", max_length=16, blank=True, choices=Role.choices)
    note = models.TextField("sabab", blank=True)
    cells = models.JSONField("kataklar", default=list, blank=True, help_text="Qaytarishda izoh qoldirilgan kataklar")
    score = models.FloatField("shu paytdagi ball", null=True, blank=True)
    signature = models.JSONField("imzo (E-IMZO)", null=True, blank=True, default=None)
    created_at = models.DateTimeField("qachon", auto_now_add=True, editable=False)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        verbose_name = "holat o'tishi"
        verbose_name_plural = "holat tarixi"
        ordering = ["id"]
        indexes = [models.Index(fields=["submission", "id"], name="submission_event_idx")]

    def __str__(self) -> str:
        return f"#{self.submission_id}: {self.from_status} → {self.to_status}"


# ───────────── katak izohi ─────────────


class CellComment(NeverDeletedMixin, BaseModel):
    """Katak izohi. `resolved` — hal qilingan (yoki `na_reason` uchun — yangisi bilan almashtirilgan)."""

    submission = models.ForeignKey(Submission, verbose_name="hisobot", on_delete=models.PROTECT, related_name="comments")
    cell = models.CharField("katak", max_length=300, help_text="qatorKodi/ustun.yo'li")
    kind = models.CharField("turi", max_length=16, choices=CommentKind.choices, default=CommentKind.AKM)
    text = models.TextField("matn")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="muallif", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    author_role = models.CharField("muallif roli", max_length=16, blank=True, choices=Role.choices)
    resolved = models.BooleanField("hal qilingan", default=False)
    resolved_at = models.DateTimeField("hal qilingan vaqt", null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="hal qilgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = NeverDeletedQuerySet.as_manager()

    class Meta:
        verbose_name = "katak izohi"
        verbose_name_plural = "katak izohlari"
        ordering = ["id"]
        indexes = [models.Index(fields=["submission", "resolved"], name="cell_comment_open_idx")]
        constraints = [models.CheckConstraint(condition=Q(kind__in=CommentKind.values), name="cell_comment_kind_known")]

    def __str__(self) -> str:
        return f"#{self.submission_id} {self.cell}: {self.text[:40]}"


# ───────────── fayl ─────────────


def attachment_path(instance: Attachment, filename: str) -> str:
    """`submissions/<e'lon>/<tashkilot>/<hisobot>/<tasodifiy nom>.<kengaytma>` — asl nom yo'lga tushmaydi."""
    s = instance.submission
    suffix = PurePosixPath(filename).suffix.lower()
    return f"submissions/{s.campaign_id}/{s.organization_id}/{s.pk}/{uuid.uuid4().hex}{suffix}"


class Attachment(NeverDeletedMixin, BaseModel):
    """Hisobotga biriktirilgan fayl. Mazmuni `MEDIA_ROOT` da, bazada faqat havola. O'chirilganda — `removed_at`."""

    submission = models.ForeignKey(Submission, verbose_name="hisobot", on_delete=models.PROTECT, related_name="attachments")
    file = models.FileField("fayl", upload_to=attachment_path, max_length=300)
    name = models.CharField("asl nomi", max_length=200)
    size = models.PositiveBigIntegerField("hajmi, bayt")
    mime = models.CharField("turi", max_length=120)
    row_code = models.CharField("qator kodi", max_length=200, blank=True, help_text="Bo'sh — butun hisobotga tegishli")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="yuklagan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    removed_at = models.DateTimeField("olib tashlangan", null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="olib tashlagan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = NeverDeletedQuerySet.as_manager()

    class Meta:
        verbose_name = "fayl"
        verbose_name_plural = "fayllar"
        ordering = ["id"]
        indexes = [models.Index(fields=["submission", "removed_at"], name="attachment_active_idx")]

    def __str__(self) -> str:
        return f"#{self.submission_id} {self.name}"


# ───────────── asoslash ─────────────


class Justification(NeverDeletedMixin, BaseModel):
    """Topilmaga (ogohlantirishga) AKM yozgan asos. `value_stamp` — yozilgan paytdagi topilma muhri: qiymat o'zgarsa
    asoslash eskiradi (`engine.justification_state` → 'stale'). Qaror maydonlarini 7-bosqich (`review`) to'ldiradi.

    Bitta topilma kalitiga bitta AMALDAGI asoslash: yangisi yozilganda eskisi `superseded_at` bilan belgilanadi."""

    submission = models.ForeignKey(Submission, verbose_name="hisobot", on_delete=models.PROTECT, related_name="justifications")
    finding_key = models.CharField("topilma kaliti", max_length=300, help_text="ruleId@where")
    rule_id = models.CharField("qoida", max_length=200)
    text = models.TextField("matn")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="muallif", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    status = models.CharField("holat", max_length=16, choices=JustificationStatus.choices, default=JustificationStatus.PENDING)
    value_stamp = models.CharField("qiymatlar muhri", max_length=64, blank=True)
    decided_at = models.DateTimeField("qaror vaqti", null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="qaror bergan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    decision_note = models.TextField("qaror izohi", blank=True)
    superseded_at = models.DateTimeField("almashtirilgan", null=True, blank=True)

    objects = NeverDeletedQuerySet.as_manager()

    class Meta:
        verbose_name = "asoslash"
        verbose_name_plural = "asoslashlar"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["submission", "finding_key"], condition=Q(superseded_at__isnull=True), name="justification_one_current"
            ),
            models.CheckConstraint(condition=Q(status__in=JustificationStatus.values), name="justification_status_known"),
        ]

    def __str__(self) -> str:
        return f"#{self.submission_id} {self.finding_key} ({self.status})"
