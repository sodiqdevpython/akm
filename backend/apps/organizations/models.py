"""Tashkilotlar reestri: hududlar, tashkilotlar daraxti, profil, suratlar, ko'chma punktlar, moderatsiya so'rovlari.

Reja: frontend/docs/DRF-BACKEND-REJA.md, 4.2-bo'lim; prototip: `frontend/types/domain.ts` (`Organization`, `OrgProfile`,
`Region`, `ModerationRequest`).

Daraxt: Milliy kutubxona (`national`, bitta) → viloyat AKMlari (`region`, har hududda bitta faol) → tuman / shahar
AKMlari (`district`). Tashkilot hech qachon o'chirilmaydi — faqat arxivlanadi (23-invariant).
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel

# ───────────── hudud ─────────────


class Region(BaseModel):
    """Hudud: 12 viloyat, Qoraqalpog'iston Respublikasi va Toshkent shahri (ma'lumotnoma)."""

    code = models.SlugField("kod", max_length=16, unique=True, help_text="Qisqa barqaror kod: nm, bu, ts …")
    name = models.CharField("nomi", max_length=200)
    short_name = models.CharField("qisqa nomi", max_length=100)
    population = models.PositiveIntegerField("aholi soni", null=True, blank=True)
    tile_x = models.PositiveSmallIntegerField("xarita katagi (ustun)", null=True, blank=True)
    tile_y = models.PositiveSmallIntegerField("xarita katagi (qator)", null=True, blank=True)
    position = models.PositiveSmallIntegerField("tartib", default=0)

    class Meta:
        verbose_name = "hudud"
        verbose_name_plural = "hududlar"
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return self.name


class District(BaseModel):
    """Tuman (shahar) hududi: bir nechta AKM shu yerda bo'lishi mumkin (docs/passport-spec.md 1-bo'lim).

    Tuman darajasidagi tashkilot saqlanganda avtomatik biriktiriladi (`Organization.save`)."""

    region = models.ForeignKey(Region, verbose_name="hudud", on_delete=models.PROTECT, related_name="districts")
    name = models.CharField("nomi", max_length=100)

    class Meta:
        verbose_name = "tuman (shahar) hududi"
        verbose_name_plural = "tuman (shahar) hududlari"
        ordering = ["region_id", "name"]
        constraints = [models.UniqueConstraint(fields=["region", "name"], name="district_region_name_unique")]

    def __str__(self) -> str:
        return self.name


def district_name(short_name: str) -> str:
    """«Kattaqo'rg'on SHAKM», «Kattaqo'rg'on tumani AKM» → «Kattaqo'rg'on»."""
    name = re.sub(r"\s+", " ", short_name).strip()
    return re.sub(r"(?:\s+(?:tumani?|shahar|shahri))?\s+(?:TAKM|SHAKM|AKM)$", "", name, flags=re.IGNORECASE)[:100] or name[:100]


# ───────────── tashkilot ─────────────


class OrgLevel(models.TextChoices):
    NATIONAL = "national", "Respublika"
    REGION = "region", "Viloyat"
    DISTRICT = "district", "Tuman (shahar)"


class OrgType(models.TextChoices):
    """Qiymatlar prototipdagi `OrgType` bilan bir xil (frontend shu matnlarni ko'rsatadi)."""

    NATIONAL = "Milliy kutubxona", "Milliy kutubxona"
    REGION = "Viloyat AKM", "Viloyat AKM"
    DISTRICT = "Tuman AKM", "Tuman AKM"
    CITY = "Shahar AKM", "Shahar AKM"


class OrgStatus(models.TextChoices):
    ACTIVE = "active", "Faol"
    ARCHIVED = "archived", "Arxivlangan"


#: qaysi darajada qaysi tur bo'lishi mumkin
TYPES_BY_LEVEL: dict[str, tuple[str, ...]] = {
    str(OrgLevel.NATIONAL): (str(OrgType.NATIONAL),),
    str(OrgLevel.REGION): (str(OrgType.REGION),),
    str(OrgLevel.DISTRICT): (str(OrgType.DISTRICT), str(OrgType.CITY)),
}


class NeverDeletedError(RuntimeError):
    """Tashkilotni o'chirishga urinish (23-invariant)."""

    def __init__(self) -> None:
        super().__init__("Tashkilot o'chirilmaydi — faqat arxivlanadi (status = archived)")


class OrganizationQuerySet(models.QuerySet):
    def delete(self) -> tuple[int, dict[str, int]]:
        raise NeverDeletedError()


class Organization(BaseModel):
    """Tashkilot: reestr maydonlari (nomi, turi, daraja, daraxtdagi o'rni, holati) va profil.

    `scope_for` shartnomasi: `pk`, `level`, `district_ids()` (`apps/core/scope.py`)."""

    # ── reestr ──
    code = models.SlugField(
        "kod",
        max_length=40,
        unique=True,
        null=True,
        blank=True,
        help_text="Seed fayli bilan moslash kaliti (mk, r-nm, d-nm-01 …); qo'lda yaratilganlarda bo'sh",
    )
    name = models.CharField("nomi", max_length=300)
    short_name = models.CharField("qisqa nomi", max_length=100)
    type = models.CharField("turi", max_length=32, choices=OrgType.choices)
    level = models.CharField("daraja", max_length=16, choices=OrgLevel.choices)
    parent = models.ForeignKey(
        "self", verbose_name="yuqori tashkilot", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    region = models.ForeignKey(Region, verbose_name="hudud", on_delete=models.PROTECT, related_name="organizations")
    status = models.CharField("holat", max_length=16, choices=OrgStatus.choices, default=OrgStatus.ACTIVE)
    district = models.ForeignKey(
        District,
        verbose_name="tuman (shahar) hududi",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="organizations",
        help_text="Tuman darajasidagi AKMga avtomatik biriktiriladi",
    )
    sigla = models.CharField(
        "sigla",
        max_length=8,
        unique=True,
        null=True,
        blank=True,
        validators=[RegexValidator(r"^[A-Z]{2,8}$", "Sigla — 2–8 ta katta lotin harfi")],
        help_text="AKM foydalanuvchining logini",
    )

    # ── profil ──
    full_name = models.CharField("to'liq rasmiy nomi", max_length=300, blank=True)
    stir = models.CharField("STIR", max_length=9, blank=True)
    founded_year = models.PositiveSmallIntegerField("tashkil etilgan yil", null=True, blank=True)
    director_name = models.CharField("direktor F.I.Sh.", max_length=200, blank=True)
    director_position = models.CharField("direktor lavozimi", max_length=200, blank=True)
    director_photo_url = models.CharField("direktor surati", max_length=500, blank=True)
    director_phone = models.CharField("direktor telefoni", max_length=32, blank=True)
    director_email = models.CharField("direktor e-pochtasi", max_length=254, blank=True)
    director_appointed_at = models.DateField("direktor tayinlangan sana", null=True, blank=True)
    director_history = models.JSONField("direktorlar tarixi", default=list, blank=True)
    address_region = models.CharField("manzil: hudud", max_length=200, blank=True)
    address_district = models.CharField("manzil: tuman", max_length=200, blank=True)
    address_street = models.CharField("manzil: ko'cha, uy", max_length=300, blank=True)
    address_landmark = models.CharField("manzil: mo'ljal", max_length=300, blank=True)
    latitude = models.FloatField("kenglik", null=True, blank=True)
    longitude = models.FloatField("uzunlik", null=True, blank=True)
    map_url = models.CharField("xarita havolasi", max_length=500, blank=True)
    phones = ArrayField(models.CharField(max_length=32), verbose_name="telefonlar", default=list, blank=True)
    email = models.CharField("e-pochta", max_length=254, blank=True)
    website = models.CharField("veb-sayt", max_length=300, blank=True)
    working_hours = models.JSONField("ish vaqti", default=list, blank=True)
    area_m2 = models.PositiveIntegerField("maydoni, m²", null=True, blank=True)
    reading_rooms = models.PositiveIntegerField("o'quv zallari", null=True, blank=True)
    seats = models.PositiveIntegerField("o'rindiqlar", null=True, blank=True)
    computers = models.PositiveIntegerField("kompyuterlar", null=True, blank=True)
    wifi = models.BooleanField("Wi-Fi", null=True, blank=True)
    social = models.JSONField("ijtimoiy tarmoqlar", default=dict, blank=True)
    population = models.PositiveIntegerField(
        "aholi soni", null=True, blank=True, help_text="Xizmat ko'rsatiladigan hudud aholisi (KPI: aholi qamrovi)"
    )

    objects = OrganizationQuerySet.as_manager()

    class Meta:
        verbose_name = "tashkilot"
        verbose_name_plural = "tashkilotlar"
        ordering = ["id"]
        indexes = [models.Index(fields=["region", "level"], name="org_region_level_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(level__in=OrgLevel.values), name="org_level_known"),
            models.CheckConstraint(condition=Q(type__in=OrgType.values), name="org_type_known"),
            models.CheckConstraint(condition=Q(status__in=OrgStatus.values), name="org_status_known"),
            # Milliy kutubxonaning yuqori tashkiloti yo'q; qolganlarida bo'lishi shart
            models.CheckConstraint(
                condition=Q(level=OrgLevel.NATIONAL, parent__isnull=True) | (~Q(level=OrgLevel.NATIONAL) & Q(parent__isnull=False)),
                name="org_parent_matches_level",
            ),
            models.UniqueConstraint(fields=["level"], condition=Q(level=OrgLevel.NATIONAL), name="org_single_national"),
            # har hududda bitta faol viloyat AKM: tumanlar va ko'chirish aynan shunga bog'lanadi
            models.UniqueConstraint(
                fields=["region"], condition=Q(level=OrgLevel.REGION, status=OrgStatus.ACTIVE), name="org_single_active_region_org"
            ),
        ]

    def __str__(self) -> str:
        return self.short_name or self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.sigla = self.sigla or None  # bo'sh qiymatlar unikal cheklovda to'qnashmasin
        if self.level == OrgLevel.DISTRICT and self.region_id and (self.district is None or self.district.region_id != self.region_id):
            self.district = District.objects.get_or_create(region_id=self.region_id, name=district_name(self.short_name))[0]
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "district"}
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise NeverDeletedError()

    def district_ids(self) -> list[int]:
        """Shu (viloyat) tashkilotga bevosita bo'ysunuvchi tuman (shahar) AKMlari — arxivlanganlari ham
        (ularning eski hisobotlari viloyat uchun ko'rinib turadi)."""
        return list(Organization.objects.filter(parent_id=self.pk, level=OrgLevel.DISTRICT).values_list("pk", flat=True))


# ───────────── profil ro'yxatlari ─────────────


class PhotoKind(models.TextChoices):
    EXTERIOR = "exterior", "Tashqi ko'rinish"
    INTERIOR = "interior", "Ichki ko'rinish"
    HALL = "hall", "O'quv zali"


class ProfileItem(BaseModel):
    """Profil ro'yxatining elementi. Olib tashlansa jismonan o'chirilmaydi — `removed_at` belgilanadi."""

    position = models.PositiveSmallIntegerField("tartib", default=0)
    removed_at = models.DateTimeField("olib tashlangan", null=True, blank=True)

    class Meta:
        abstract = True
        ordering = ["position", "id"]


def photo_path(instance: OrganizationPhoto, filename: str) -> str:
    """`org-photos/<tashkilot>/<nom>` — nomni chaqiruvchi beradi (import: mazmun sha256 + kengaytma)."""
    return f"org-photos/{instance.organization_id}/{PurePosixPath(filename).name}"


class OrganizationPhoto(ProfileItem):
    """Tashkilot surati. `file` bo'lsa — rasm serverda, `url` = `/api/organizations/<id>/photos/<pk>/file`
    (docs/org-import-spec.md 1-bo'lim); bo'lmasa `url` — brauzer omboridagi (`idb:…`) yoki tashqi havola."""

    organization = models.ForeignKey(Organization, verbose_name="tashkilot", on_delete=models.PROTECT, related_name="photos")
    url = models.CharField("havola", max_length=500)
    file = models.FileField("fayl", upload_to=photo_path, max_length=300, blank=True)
    caption = models.CharField("izoh", max_length=200, blank=True)
    kind = models.CharField("turi", max_length=16, choices=PhotoKind.choices)
    is_main = models.BooleanField("asosiy surat", default=False)

    class Meta(ProfileItem.Meta):
        verbose_name = "tashkilot surati"
        verbose_name_plural = "tashkilot suratlari"
        constraints = [models.CheckConstraint(condition=Q(kind__in=PhotoKind.values), name="org_photo_kind_known")]


class MobilePointKind(models.TextChoices):
    """Qiymatlar prototipdagi `MobilePoint.kind` bilan bir xil."""

    MOBILE = "ko'chma punkt", "Ko'chma punkt"
    BRANCH = "filial", "Filial"


class MobilePoint(ProfileItem):
    """Ko'chma kutubxona punkti yoki filial."""

    organization = models.ForeignKey(Organization, verbose_name="tashkilot", on_delete=models.PROTECT, related_name="mobile_points")
    name = models.CharField("nomi", max_length=200)
    address = models.CharField("manzil", max_length=300, blank=True)
    kind = models.CharField("turi", max_length=16, choices=MobilePointKind.choices)

    class Meta(ProfileItem.Meta):
        verbose_name = "ko'chma punkt"
        verbose_name_plural = "ko'chma punktlar"
        constraints = [models.CheckConstraint(condition=Q(kind__in=MobilePointKind.values), name="org_point_kind_known")]


# ───────────── moderatsiya ─────────────


class RequestStatus(models.TextChoices):
    PENDING = "pending", "Kutilmoqda"
    APPROVED = "approved", "Tasdiqlangan"
    REJECTED = "rejected", "Rad etilgan"
    CANCELLED = "cancelled", "Bekor qilingan"  # AKM yangi so'rov yuborgan yoki o'zgarishni qaytarib olgan


class ProfileChangeRequest(BaseModel):
    """AKMning profil o'zgarishi — boshqaruvchi tasdiqlamaguncha profilga yozilmaydi.

    `changes` — `[{"field": "profile.director.phone", "from": …, "to": …}]` (API ko'rinishidagi qiymatlar; `from` —
    so'rov paytidagi qiymat). Bitta tashkilotda bir vaqtda bitta kutilayotgan so'rov bo'ladi; yaratilgandan keyin
    so'rov mazmuni o'zgarmaydi — faqat holati (qaror yoki bekor qilish)."""

    organization = models.ForeignKey(Organization, verbose_name="tashkilot", on_delete=models.PROTECT, related_name="profile_requests")
    changes = models.JSONField("o'zgarishlar", default=list)
    status = models.CharField("holat", max_length=16, choices=RequestStatus.choices, default=RequestStatus.PENDING)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="so'ragan", on_delete=models.PROTECT, related_name="+")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="qaror bergan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    decided_at = models.DateTimeField("qaror vaqti", null=True, blank=True)
    note = models.TextField("izoh", blank=True)

    class Meta:
        verbose_name = "profil o'zgarishi so'rovi"
        verbose_name_plural = "profil o'zgarishi so'rovlari"
        ordering = ["-id"]
        indexes = [models.Index(fields=["status", "-id"], name="org_request_status_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=RequestStatus.values), name="org_request_status_known"),
            models.UniqueConstraint(fields=["organization"], condition=Q(status=RequestStatus.PENDING), name="org_single_pending_request"),
            # qaror (tasdiq yoki rad) — kim va qachon berganligi bilan birga
            models.CheckConstraint(
                condition=~Q(status__in=[RequestStatus.APPROVED, RequestStatus.REJECTED])
                | Q(decided_by__isnull=False, decided_at__isnull=False),
                name="org_request_decision_has_author",
            ),
        ]

    def __str__(self) -> str:
        return f"#{self.pk} {self.organization_id} {self.status}"


# ───────────── bino ma'lumotlari (docs/org-building-spec.md) ─────────────


class FormDataSource(models.TextChoices):
    IMPORT = "import", "Savolnomadan"
    REPORT = "report", "Qabul qilingan hisobotdan"
    MANUAL = "manual", "Boshqaruvchi qo'lda kiritgan"


class OrganizationFormData(BaseModel):
    """Tashkilotga biriktirilgan shakl qiymatlari (hozircha «Bino»): kam o'zgaradigan ma'lumot — tashkilot sahifasida
    ko'rinadi va shu shakldagi yangi hisobotni oldindan to'ldiradi. Yozish faqat `organizations/building.py` orqali."""

    organization = models.ForeignKey(Organization, verbose_name="tashkilot", on_delete=models.PROTECT, related_name="form_data")
    form_code = models.CharField("shakl kodi", max_length=32)
    values = models.JSONField("qiymatlar", default=dict, blank=True, help_text="{qator kodi: {ustun yo'li: qiymat}}")
    source = models.CharField("manba", max_length=16, choices=FormDataSource.choices)
    note = models.CharField("manba nomi", max_length=300, blank=True)
    submission_id = models.PositiveIntegerField("hisobot", null=True, blank=True, help_text="Manba — hisobot bo'lsa")

    class Meta:
        verbose_name = "tashkilot shakl ma'lumotlari"
        verbose_name_plural = "tashkilot shakl ma'lumotlari"
        ordering = ["organization_id", "form_code"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "form_code"], name="org_form_data_unique"),
            models.CheckConstraint(condition=Q(source__in=FormDataSource.values), name="org_form_data_source_known"),
        ]

    def __str__(self) -> str:
        return f"{self.organization_id} {self.form_code} ({self.source})"


class DataConfirmation(BaseModel):
    """AKMning «ma'lumotlarni tekshirdim, to'g'ri» tasdig'i — tashkilotda bitta yozuv (docs/passport-spec.md 4.1).
    Avvalgi tasdiqlar audit jurnalida. Yozish — faqat `organizations/confirmation.py`."""

    organization = models.OneToOneField(Organization, verbose_name="tashkilot", on_delete=models.PROTECT, related_name="data_confirmation")
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="tasdiqlagan", on_delete=models.PROTECT, related_name="+")
    confirmed_at = models.DateTimeField("tasdiqlangan vaqt")
    is_current = models.BooleanField(
        "amalda", default=True, help_text="Yo'q — tasdiqdan keyin ma'lumotni AKMning o'zi emas, boshqa kishi o'zgartirgan"
    )

    class Meta:
        verbose_name = "ma'lumotlar tasdig'i"
        verbose_name_plural = "ma'lumotlar tasdiqlari"
        ordering = ["organization_id"]

    def __str__(self) -> str:
        return f"{self.organization_id} {self.confirmed_at:%Y-%m-%d}"


class BuildingQuestionnaire(BaseModel):
    """Import qilingan bino savolnomasi (hujjat) — bo'limlar va qatorlar hujjatdagi tartibda, lotinda. Boshqaruvchi qo'shgan
    «Qo'shimcha maydonlar» ham shu ko'rinishda (`source` — `building.MANUAL_SOURCE`). Yozish — `organizations/building.py`."""

    organization = models.ForeignKey(
        Organization, verbose_name="tashkilot", on_delete=models.PROTECT, related_name="building_questionnaires"
    )
    source = models.CharField("fayl", max_length=300)
    sections = models.JSONField("bo'limlar", default=list, blank=True, help_text='[{"title": …, "rows": [[qator, qiymat], …]}]')
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="tahrirlagan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    edited_at = models.DateTimeField(
        "tahrirlangan vaqt", null=True, blank=True, help_text="Boshqaruvchi qo'lda tahrirlagan — qayta import tegmaydi"
    )

    class Meta:
        verbose_name = "bino savolnomasi"
        verbose_name_plural = "bino savolnomalari"
        ordering = ["organization_id", "id"]
        constraints = [models.UniqueConstraint(fields=["organization", "source"], name="org_questionnaire_unique")]

    def __str__(self) -> str:
        return f"{self.organization_id} {self.source}"
