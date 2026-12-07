"""Xodimlar moduli: so'rov va javob serializerlari (JSON — camelCase, frontend `types` bilan bir xil)."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from rest_framework import serializers

from apps.core.serializers import UzSerializer

from .models import DepartmentLevel, DismissalReason, DocumentKind, Education, Gender

UNKNOWN_FIELD = "Noma'lum maydon"


class StrictMixin:
    """Sxemada yo'q kalit jim o'tkazib yuborilmaydi (400). `partial` — barcha maydonlar ixtiyoriy (`always_required` dan tashqari)."""

    always_required: tuple[str, ...] = ()
    partial_body = False

    def get_fields(self) -> dict[str, serializers.Field]:
        fields = super().get_fields()  # type: ignore[misc]
        if self.partial_body:
            for name, field in fields.items():
                if name not in self.always_required:
                    field.required = False
        return fields

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, Mapping):
            unknown = [key for key in data if key not in self.fields]  # type: ignore[attr-defined]
            if unknown:
                raise serializers.ValidationError({str(key): [UNKNOWN_FIELD] for key in unknown})
        return super().to_internal_value(data)  # type: ignore[misc]


class SkillsSerializer(StrictMixin, UzSerializer):
    librarySystems = serializers.BooleanField(help_text="Avtomatlashtirilgan kutubxona tizimlarida ishlay oladi")
    excel = serializers.BooleanField(help_text="Excel'da ishlay oladi")
    eResources = serializers.BooleanField(help_text="Elektron resurslar bilan ishlay oladi")
    socialMedia = serializers.BooleanField(help_text="Ijtimoiy media ko'nikmalari")


class TrainingSerializer(StrictMixin, UzSerializer):
    lastCourseAt = serializers.DateField(allow_null=True, help_text="Malaka oshirish kursini tugatgan sana (YYYY-MM-DD)")
    seminars = serializers.BooleanField(help_text="Seminarlarda qatnashgan")
    webinars = serializers.BooleanField(help_text="Vebinarlarda qatnashgan")
    certificates = serializers.BooleanField(help_text="Sertifikatlar olgan")


class EmployeeWriteSerializer(StrictMixin, UzSerializer):
    """Xodimni kiritish (`POST`) — `PATCH` da barcha maydonlar ixtiyoriy, `version` majburiy."""

    orgId = serializers.IntegerField(min_value=1, required=False, help_text="Boshqaruvchi uchun majburiy; AKM — faqat o'z tashkiloti")
    fullName = serializers.CharField(max_length=200, help_text="Familiya, ism, otasining ismi")
    birthDate = serializers.DateField(help_text="YYYY-MM-DD")
    gender = serializers.ChoiceField(choices=Gender.choices)
    departmentId = serializers.IntegerField(
        min_value=1, required=False, allow_null=True, help_text="Bo'lim (sektor) — tashkilot darajasiga mos; lavozim shu bo'lim ro'yxatidan"
    )
    positionId = serializers.IntegerField(min_value=1, required=False, allow_null=True, help_text="Ro'yxatdagi lavozim")
    positionName = serializers.CharField(
        max_length=150, required=False, allow_blank=True, help_text="«Boshqa»: ro'yxatda yo'q lavozim nomi — umumiy ro'yxatga qo'shiladi"
    )
    education = serializers.ChoiceField(choices=Education.choices)
    rate = serializers.DecimalField(max_digits=4, decimal_places=2, min_value=Decimal("0.25"), max_value=Decimal("2"), required=False)
    hiredAt = serializers.DateField(help_text="Ishga qabul qilingan sana")
    priorExperienceYears = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=Decimal("0"), max_value=Decimal("70"), required=False
    )
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    training = TrainingSerializer(required=False)
    skills = SkillsSerializer(required=False)
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    dismissedAt = serializers.DateField(required=False, allow_null=True, help_text="Ishdan bo'shatilgan sana; null — ishlayapti")
    dismissalReason = serializers.ChoiceField(choices=DismissalReason.choices, required=False, allow_blank=True)
    dismissalNote = serializers.CharField(max_length=300, required=False, allow_blank=True)


class EmployeePatchSerializer(EmployeeWriteSerializer):
    partial_body = True
    always_required = ("version",)

    version = serializers.IntegerField(min_value=1, help_text="Mijoz o'qigan versiya (optimistik qulf; mos kelmasa — 409)")


class EmployeeQuerySerializer(StrictMixin, UzSerializer):
    orgId = serializers.IntegerField(min_value=1, required=False)
    regionId = serializers.IntegerField(min_value=1, required=False)
    departmentId = serializers.IntegerField(min_value=1, required=False)
    positionId = serializers.IntegerField(min_value=1, required=False)
    status = serializers.ChoiceField(choices=[("active", "ishlayapti"), ("dismissed", "bo'shatilgan"), ("all", "hammasi")], required=False)
    management = serializers.BooleanField(required=False, help_text="Faqat boshqaruv xodimlari")
    q = serializers.CharField(max_length=100, required=False, allow_blank=True, help_text="F.I.Sh. bo'yicha qidiruv")
    page = serializers.IntegerField(min_value=1, required=False)
    pageSize = serializers.IntegerField(min_value=1, max_value=1000, required=False)


class StatsQuerySerializer(StrictMixin, UzSerializer):
    orgId = serializers.IntegerField(min_value=1, required=False)
    regionId = serializers.IntegerField(min_value=1, required=False)
    dateFrom = serializers.DateField(required=False, help_text="Kadrlar oqimi davri boshi (standart — joriy yil 1-yanvar)")
    dateTo = serializers.DateField(required=False, help_text="Kadrlar oqimi davri oxiri (standart — bugun)")


class PositionWriteSerializer(StrictMixin, UzSerializer):
    name = serializers.CharField(max_length=150)
    isManagement = serializers.BooleanField(required=False)
    isActive = serializers.BooleanField(required=False)
    order = serializers.IntegerField(min_value=0, max_value=32000, required=False)


class PositionPatchSerializer(PositionWriteSerializer):
    partial_body = True
    always_required = ("version",)

    version = serializers.IntegerField(min_value=1)


class PositionQuerySerializer(StrictMixin, UzSerializer):
    includeInactive = serializers.BooleanField(required=False)


class DepartmentQuerySerializer(StrictMixin, UzSerializer):
    orgId = serializers.IntegerField(min_value=1, required=False, help_text="Shu tashkilot darajasidagi bo'limlar")
    level = serializers.ChoiceField(choices=DepartmentLevel.choices, required=False, help_text="Daraja bo'yicha (orgId berilmasa)")


class UnitsWriteSerializer(StrictMixin, UzSerializer):
    approvedUnits = serializers.DecimalField(max_digits=7, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("10000"))


class DocumentFormSerializer(StrictMixin, UzSerializer):
    kind = serializers.ChoiceField(choices=DocumentKind.choices, required=False)
    number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    issuedAt = serializers.DateField(required=False, allow_null=True)
