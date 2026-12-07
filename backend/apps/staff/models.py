"""Xodimlar (kadrlar) moduli — spetsifikatsiya: docs/staff-spec.md.

Loyiha egasining talabi (2026-12-04): AKM rahbari har bir xodimini qo'lda kiritadi; kiritilgan ma'lumot avtomatik
tasdiqlangan (moderatsiya yo'q, javobgarlik kiritgan odamda); boshqaruvchi va rahbar istalgan paytda so'rovsiz ko'radi.
Xodim O'CHIRILMAYDI — ishdan bo'shatilsa `dismissed_at` (+ sabab) yoziladi; xato bo'lsa tahrirlab tuzatiladi.
"""

from __future__ import annotations

import uuid
from pathlib import PurePosixPath
from typing import Any

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower

from apps.core.models import BaseModel
from apps.organizations.models import Organization


class NeverDeleted(RuntimeError):
    """Xodimlar moduli yozuvlari o'chirilmaydi (faqat admin'da `raw_delete`)."""

    def __init__(self, what: str) -> None:
        super().__init__(f"{what} o'chirilmaydi")


class NeverDeletedQuerySet(models.QuerySet):
    def delete(self) -> Any:
        raise NeverDeleted(str(self.model._meta.verbose_name).capitalize())


class NeverDeletedMixin(models.Model):
    class Meta:
        abstract = True

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        raise NeverDeleted(str(self._meta.verbose_name).capitalize())


# ───────────── lavozimlar ma'lumotnomasi ─────────────


class Position(NeverDeletedMixin, BaseModel):
    """Lavozim. Faqat boshqaruvchi (va admin) boshqaradi; AKM faqat bo'lim ro'yxatidan tanlaydi (loyiha egasi, 2026-12-07)."""

    name = models.CharField("nomi", max_length=150)
    is_management = models.BooleanField("boshqaruv xodimi", default=False)
    is_active = models.BooleanField("faol", default=True, help_text="Nofaol lavozim yangi xodimga tanlanmaydi")
    position = models.PositiveSmallIntegerField("tartib", default=100)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="qo'shgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = NeverDeletedQuerySet.as_manager()

    class Meta:
        verbose_name = "lavozim"
        verbose_name_plural = "lavozimlar"
        ordering = ["-is_management", "position", "name"]
        constraints = [models.UniqueConstraint(Lower("name"), name="staff_position_name_unique_ci")]

    def __str__(self) -> str:
        return self.name


# ───────────── bo'limlar (tashkiliy tuzilma) ─────────────


class DepartmentLevel(models.TextChoices):
    """Bo'limlar ro'yxati tashkilot darajasiga qarab: viloyat (Qoraqalpog'iston, Toshkent sh.) AKM va tuman (shahar) AKM."""

    REGION = "region", "Viloyat AKM"
    DISTRICT = "district", "Tuman (shahar) AKM"


class Department(NeverDeletedMixin, BaseModel):
    """Bo'lim (xizmat) yoki uning ichidagi sektor (`parent`). Har bo'limda tanlanadigan lavozimlar — `DepartmentPosition`.

    Boshlang'ich tuzilma — «АКМ бўлимлари.docx» va «Туман АКМ бўлимлари.docx» (`0004_seed_departments`).
    """

    level = models.CharField("tashkilot darajasi", max_length=16, choices=DepartmentLevel.choices)
    name = models.CharField("nomi", max_length=200)
    parent = models.ForeignKey(
        "self", verbose_name="yuqori bo'lim", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    position = models.PositiveSmallIntegerField("tartib", default=100)
    is_active = models.BooleanField("faol", default=True, help_text="Nofaol bo'lim yangi xodimga tanlanmaydi")
    positions = models.ManyToManyField(Position, through="DepartmentPosition", related_name="departments", verbose_name="lavozimlar")

    objects = NeverDeletedQuerySet.as_manager()

    class Meta:
        verbose_name = "bo'lim"
        verbose_name_plural = "bo'limlar"
        ordering = ["level", "position", "name"]
        constraints = [
            models.UniqueConstraint("level", Lower("name"), name="staff_department_name_unique_ci"),
            models.CheckConstraint(condition=models.Q(level__in=["region", "district"]), name="staff_department_level_known"),
        ]

    def __str__(self) -> str:
        prefix = f"{self.parent.name} › " if self.parent_id and self.parent else ""
        return f"{prefix}{self.name} ({self.get_level_display()})"

    @property
    def path(self) -> str:
        return f"{self.parent.name} › {self.name}" if self.parent_id and self.parent else self.name


class DepartmentPosition(models.Model):
    """Bo'limda tanlanadigan lavozim (tartibi bilan). Ro'yxat admin'da boshqariladi; AKM yangi lavozim qo'sha olmaydi."""

    department = models.ForeignKey(Department, verbose_name="bo'lim", on_delete=models.CASCADE, related_name="links")
    position = models.ForeignKey(Position, verbose_name="lavozim", on_delete=models.PROTECT, related_name="department_links")
    order = models.PositiveSmallIntegerField("tartib", default=100)

    class Meta:
        verbose_name = "bo'lim lavozimi"
        verbose_name_plural = "bo'lim lavozimlari"
        ordering = ["department", "order", "id"]
        constraints = [models.UniqueConstraint(fields=["department", "position"], name="staff_department_position_unique")]

    def __str__(self) -> str:
        return f"{self.department.name}: {self.position.name}"


def department_level(org_level: str) -> str:
    """Tashkilot darajasi → bo'limlar ro'yxati. Respublika darajasi viloyat AKM tuzilmasidan foydalanadi."""
    return "district" if org_level == "district" else "region"


# ───────────── tasdiqlangan shtat birligi ─────────────


class StaffUnits(NeverDeletedMixin, BaseModel):
    """Tashkilotning tasdiqlangan shtat birligi (KADR: «Тасдиқланган штат бирлиги»)."""

    organization = models.OneToOneField(Organization, verbose_name="tashkilot", on_delete=models.PROTECT, related_name="staff_units")
    approved = models.DecimalField("tasdiqlangan shtat birligi", max_digits=7, decimal_places=2)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="o'zgartirgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = NeverDeletedQuerySet.as_manager()

    class Meta:
        verbose_name = "shtat birligi"
        verbose_name_plural = "shtat birliklari"

    def __str__(self) -> str:
        return f"{self.organization_id}: {self.approved}"


# ───────────── xodim ─────────────


class Gender(models.TextChoices):
    MALE = "male", "Erkak"
    FEMALE = "female", "Ayol"


class Education(models.TextChoices):
    HIGHER_SPECIALIST = "higher_specialist", "Oliy ma'lumotli (mutaxassis)"
    HIGHER_OTHER = "higher_other", "Oliy ma'lumotli (nomutaxassis)"
    SECONDARY_SPECIALIST = "secondary_specialist", "O'rta maxsus (mutaxassis)"
    SECONDARY_OTHER = "secondary_other", "O'rta maxsus (nomutaxassis)"


class DismissalReason(models.TextChoices):
    OWN_WILL = "own_will", "O'z xohishiga ko'ra"
    RELEASED = "released", "Lavozimdan ozod etilgan"
    OTHER = "other", "Boshqa sabab"


class Employee(NeverDeletedMixin, BaseModel):
    """AKM xodimi. Ishdan bo'shatilsa ham yozuv qoladi (`dismissed_at`)."""

    organization = models.ForeignKey(Organization, verbose_name="tashkilot", on_delete=models.PROTECT, related_name="employees")
    full_name = models.CharField("F.I.Sh.", max_length=200)
    birth_date = models.DateField("tug'ilgan sana")
    gender = models.CharField("jinsi", max_length=8, choices=Gender.choices)
    department = models.ForeignKey(
        Department,
        verbose_name="bo'limi",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="employees",
        help_text="Bo'lim (sektor); lavozim shu bo'lim ro'yxatidan tanlanadi",
    )
    position = models.ForeignKey(Position, verbose_name="lavozimi", on_delete=models.PROTECT, related_name="employees")
    education = models.CharField("ma'lumoti", max_length=24, choices=Education.choices)
    rate = models.DecimalField("stavka", max_digits=4, decimal_places=2, default=1, help_text="1 — to'liq stavka, 0.5 — yarim")
    hired_at = models.DateField("ishga qabul qilingan sana")
    prior_experience_years = models.DecimalField(
        "oldingi ish staji, yil", max_digits=4, decimal_places=1, default=0, help_text="Shu tashkilotgacha bo'lgan staj"
    )
    phone = models.CharField("telefon", max_length=32, blank=True)
    # malaka oshirish
    last_course_at = models.DateField("malaka oshirish kursini tugatgan sana", null=True, blank=True)
    attended_seminars = models.BooleanField("seminarlarda qatnashgan", default=False)
    attended_webinars = models.BooleanField("vebinarlarda qatnashgan", default=False)
    has_certificates = models.BooleanField("sertifikatlar olgan", default=False)
    # raqamli ko'nikmalar
    skill_library_systems = models.BooleanField("avtomatlashtirilgan kutubxona tizimlarida ishlay oladi", default=False)
    skill_excel = models.BooleanField("Excel'da ishlay oladi", default=False)
    skill_e_resources = models.BooleanField("elektron resurslar bilan ishlay oladi", default=False)
    skill_social_media = models.BooleanField("ijtimoiy media ko'nikmalari", default=False)
    note = models.TextField("izoh", blank=True)
    # ishdan bo'shatish
    dismissed_at = models.DateField("ishdan bo'shatilgan sana", null=True, blank=True)
    dismissal_reason = models.CharField("bo'shatish sababi", max_length=16, choices=DismissalReason.choices, blank=True)
    dismissal_note = models.CharField("bo'shatish izohi", max_length=300, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="kiritgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="oxirgi o'zgartirgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = NeverDeletedQuerySet.as_manager()

    class Meta:
        verbose_name = "xodim"
        verbose_name_plural = "xodimlar"
        ordering = ["full_name", "id"]
        indexes = [models.Index(fields=["organization", "dismissed_at"], name="employee_org_active_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(dismissed_at__isnull=True, dismissal_reason="") | models.Q(dismissed_at__isnull=False),
                name="employee_reason_only_when_dismissed",
            ),
        ]

    def __str__(self) -> str:
        return self.full_name


# ───────────── xodim hujjatlari (buyruqlar) ─────────────


class DocumentKind(models.TextChoices):
    HIRE_ORDER = "hire_order", "Ishga qabul qilish buyrug'i"
    OBJECTIVE = "objective", "Obyektivka"
    DISMISSAL_ORDER = "dismissal_order", "Ishdan bo'shatish buyrug'i"
    OTHER = "other", "Boshqa hujjat"


def document_path(instance: EmployeeDocument, filename: str) -> str:
    """`staff/<tashkilot>/<xodim>/<tasodifiy nom>.<kengaytma>` — asl nom yo'lga tushmaydi."""
    suffix = PurePosixPath(filename).suffix.lower()[:20]
    return f"staff/{instance.employee.organization_id}/{instance.employee_id}/{uuid.uuid4().hex}{suffix}"


class EmployeeDocument(NeverDeletedMixin, BaseModel):
    """Xodim hujjati (buyruq). Istalgan tur — bajariladigan fayldan tashqari. Olib tashlansa — `removed_at`."""

    employee = models.ForeignKey(Employee, verbose_name="xodim", on_delete=models.PROTECT, related_name="documents")
    kind = models.CharField("turi", max_length=16, choices=DocumentKind.choices, default=DocumentKind.HIRE_ORDER)
    number = models.CharField("buyruq raqami", max_length=50, blank=True)
    issued_at = models.DateField("buyruq sanasi", null=True, blank=True)
    file = models.FileField("fayl", upload_to=document_path, max_length=300)
    name = models.CharField("asl nomi", max_length=200)
    size = models.PositiveBigIntegerField("hajmi, bayt")
    mime = models.CharField("turi (MIME)", max_length=120)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="yuklagan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    removed_at = models.DateTimeField("olib tashlangan", null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="olib tashlagan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = NeverDeletedQuerySet.as_manager()

    class Meta:
        verbose_name = "xodim hujjati"
        verbose_name_plural = "xodim hujjatlari"
        ordering = ["id"]
        indexes = [models.Index(fields=["employee", "removed_at"], name="employee_document_active_idx")]

    def __str__(self) -> str:
        return f"#{self.employee_id} {self.name}"
