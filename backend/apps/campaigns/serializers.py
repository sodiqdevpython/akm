"""So'rov va javob sxemalari (docs/campaigns-spec.md). JSON maydon nomlari — camelCase.

So'rov sxemalarida noma'lum kalit jim o'tkazilmaydi (400). Havolalar (shakl versiyalari, hududlar, tashkilotlar) shu
yerda bazadan topiladi — xato aynan o'sha maydon nomi ostida qaytadi.
"""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.core.serializers import NumberField, UzSerializer
from apps.engine_api import validators as engine_validators
from apps.organizations.models import Organization, OrgLevel, OrgStatus, Region
from apps.organizations.serializers import PersonSerializer
from apps.templates.models import Template, TemplateStatus
from apps.templates.serializers import READ_ONLY_FIELD, ScoringSnapshotSerializer, StrictMixin

from .models import CampaignStatus

AUDIENCE_LEVELS = (str(OrgLevel.REGION), str(OrgLevel.DISTRICT))
DEFAULT_REMINDERS = [3, 1]
MAX_TEMPLATES = 50
MAX_REGIONS = 100
MAX_ORGS = 1000
MAX_REMINDERS = 10
MIN_YEAR, MAX_YEAR = 2000, 2100

#: mijoz yubora olmaydigan (server boshqaradigan) kalitlar — aniqroq xabar uchun
READ_ONLY_KEYS = (
    "id",
    "status",
    "version",
    "scoringSnapshot",
    "extensions",
    "createdBy",
    "createdAt",
    "updatedAt",
    "publishedAt",
    "publishedBy",
    "closedAt",
    "closedBy",
)
_READ_ONLY = dict.fromkeys(READ_ONLY_KEYS, READ_ONLY_FIELD)


def check_period(value: str) -> str:
    """Davr kaliti: yaroqliligi — dvigatel API'si bilan bitta qoidada (`engine_api.validators.check_period`)."""
    engine_validators.check_period(value, "period")
    if not MIN_YEAR <= int(value[:4]) <= MAX_YEAR:
        raise serializers.ValidationError(f"Yil {MIN_YEAR}–{MAX_YEAR} oralig'ida bo'lishi kerak")
    return value


# ───────────── so'rov bo'laklari ─────────────


class TemplateRefSerializer(StrictMixin, UzSerializer):
    unknown_messages: dict[str, str] = {}

    templateId = serializers.IntegerField(min_value=1, help_text="Shakl versiyasi (faqat `published` holatidagi)")
    version = serializers.IntegerField(min_value=1, required=False, help_text="Berilsa — shakl versiyasiga teng bo'lishi shart")


class AudienceInputSerializer(StrictMixin, UzSerializer):
    """Qamrov ta'rifi. `orgIds` bo'sh bo'lmasa — faqat shu tashkilotlar (`levels` va `regionIds` hisobga olinmaydi)."""

    unknown_messages: dict[str, str] = {}

    levels = serializers.ListField(
        child=serializers.ChoiceField(choices=[(level, level) for level in AUDIENCE_LEVELS]),
        allow_empty=True,
        max_length=8,
        help_text="Tashkilot darajalari: region, district",
    )
    regionIds = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=True,
        required=False,
        max_length=MAX_REGIONS,
        help_text="Bo'sh — hamma hudud",
    )
    orgIds = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=True, required=False, max_length=MAX_ORGS, help_text="Aniq tashkilotlar"
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        levels = [level for level in AUDIENCE_LEVELS if level in attrs["levels"]]  # takrorsiz, doimiy tartibda
        region_ids = sorted(set(attrs.get("regionIds") or []))
        org_ids = sorted(set(attrs.get("orgIds") or []))

        regions = list(Region.objects.filter(pk__in=region_ids).order_by("pk"))
        missing = sorted(set(region_ids) - {r.pk for r in regions})
        if missing:
            raise serializers.ValidationError({"regionIds": [f"Bunday hudud yo'q: {', '.join(map(str, missing))}"]})

        orgs = list(Organization.objects.filter(pk__in=org_ids).order_by("pk"))
        missing = sorted(set(org_ids) - {o.pk for o in orgs})
        if missing:
            raise serializers.ValidationError({"orgIds": [f"Bunday tashkilot yo'q: {', '.join(map(str, missing))}"]})
        for org in orgs:
            if org.level == OrgLevel.NATIONAL:
                raise serializers.ValidationError({"orgIds": [f"{org.short_name} hisobot topshirmaydi — qamrovga kiritilmaydi"]})
            if org.status != OrgStatus.ACTIVE:
                raise serializers.ValidationError({"orgIds": [f"{org.short_name} arxivlangan — qamrovga faqat faol tashkilot kiradi"]})

        if not org_ids and not levels:
            raise serializers.ValidationError({"levels": ["Kamida bitta darajani yoki aniq tashkilotlarni ko'rsating"]})
        return {"levels": levels, "regions": regions, "organizations": orgs}


class LatePolicySerializer(StrictMixin, UzSerializer):
    unknown_messages: dict[str, str] = {}

    perDay = NumberField(min_value=0, help_text="Kechikkan har kun uchun ayirma")
    cap = NumberField(min_value=0, help_text="Kechikish uchun eng ko'p ayirma")
    graceDays = NumberField(min_value=0, help_text="Jarimasiz kunlar")


# ───────────── e'lon: yaratish va tahrirlash ─────────────


class CampaignContentSerializer(UzSerializer):
    """E'lonning o'zgartiriladigan maydonlari (yaratish va tahrirlash uchun umumiy)."""

    title = serializers.CharField(max_length=300)
    period = serializers.CharField(
        max_length=16,
        required=False,
        help_text="Ixtiyoriy (2026-12-04 dan): berilmasa — joriy yil (2026-Y). Bir davrga bir nechta e'lon bo'lishi mumkin",
    )
    templateIds = TemplateRefSerializer(many=True, allow_empty=False, max_length=MAX_TEMPLATES)
    audience = AudienceInputSerializer()
    opensAt = serializers.DateTimeField(help_text="Shu paytgacha AKMlar hisobot yubora olmaydi")
    deadline = serializers.DateTimeField(help_text="Umumiy muddat (ochilish vaqtidan keyin)")
    reminders = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=60),
        allow_empty=True,
        required=False,
        max_length=MAX_REMINDERS,
        help_text="Muddatdan necha kun oldin eslatiladi (standart: 3 va 1)",
    )
    latePolicy = LatePolicySerializer(required=False, help_text="Berilmasa — joriy global sozlamalardagi `late`")

    def validate_period(self, value: str) -> str:
        return check_period(value)

    def validate_reminders(self, value: list[int]) -> list[int]:
        return sorted(set(value), reverse=True)

    def validate_templateIds(self, value: list[dict[str, Any]]) -> list[Template]:
        found = {t.pk: t for t in Template.objects.filter(pk__in=[item["templateId"] for item in value])}
        templates: list[Template] = []
        for item in value:
            template = found.get(item["templateId"])
            if template is None:
                raise serializers.ValidationError(f"Shakl topilmadi: {item['templateId']}")
            if template.status != TemplateStatus.PUBLISHED:
                raise serializers.ValidationError(
                    f"«{template.code}» v{template.number} — {template.get_status_display().lower()}: "
                    "faqat e'lon qilingan shakl versiyasi tanlanadi"
                )
            if "version" in item and item["version"] != template.number:
                raise serializers.ValidationError(
                    f"«{template.code}»: bu yozuv v{template.number}, so'rovda v{item['version']} ko'rsatilgan"
                )
            templates.append(template)
        # bir shakl ikki marta yoki bir xil kodli ikki versiya — e'londa har bir shakl (kod) faqat bitta versiyada bo'ladi
        seen: set[str] = set()
        for template in templates:
            if template.code in seen:
                raise serializers.ValidationError(
                    f"«{template.code}» shaklining bir nechta versiyasi tanlangan — har bir shakldan faqat bittasini qoldiring"
                )
            seen.add(template.code)
        return templates

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        engine_validators.reject_broken_text({"title": attrs.get("title", "")}, "e'lon")
        if "opensAt" in attrs and "deadline" in attrs:
            check_dates(attrs["opensAt"], attrs["deadline"])
        return attrs


def check_dates(opens_at: Any, deadline: Any) -> None:
    if deadline <= opens_at:
        raise serializers.ValidationError({"deadline": ["Muddat ochilish sanasidan keyin bo'lishi kerak"]})


class CampaignCreateSerializer(StrictMixin, CampaignContentSerializer):
    """Yangi e'lon (qoralama)."""

    unknown_messages = _READ_ONLY


class CampaignPatchSerializer(StrictMixin, CampaignContentSerializer):
    """Qoralamani tahrirlash: `version` majburiy + faqat o'zgartiriladigan maydonlar."""

    optional_except = ("version",)
    unknown_messages = {key: text for key, text in _READ_ONLY.items() if key != "version"}

    version = serializers.IntegerField(min_value=1, help_text="Mijoz o'qigan `version` (mos kelmasa — 409 conflict)")


# ───────────── amallar ─────────────


class CampaignPublishSerializer(StrictMixin, UzSerializer):
    unknown_messages: dict[str, str] = {}

    version = serializers.IntegerField(min_value=1, required=False, help_text="Berilsa va bazadagidan farq qilsa — 409 conflict")


class CampaignExtendSerializer(StrictMixin, UzSerializer):
    unknown_messages: dict[str, str] = {}

    orgId = serializers.IntegerField(min_value=1, allow_null=True, help_text="Tashkilot; null — barcha tashkilotlar uchun")
    deadline = serializers.DateTimeField(help_text="Yangi muddat — amaldagidan keyin bo'lishi shart")
    reason = serializers.CharField(min_length=3, max_length=500, help_text="Sabab (majburiy)")


class CampaignCloseSerializer(StrictMixin, UzSerializer):
    unknown_messages: dict[str, str] = {}

    includeExtended = serializers.BooleanField(
        required=False, default=False, help_text="Uzaytirilgan muddati hali tugamagan tashkilotlar bilan birga yopish (tasdiq)"
    )
    version = serializers.IntegerField(min_value=1, required=False, help_text="Berilsa va bazadagidan farq qilsa — 409 conflict")


class CampaignRemindSerializer(StrictMixin, UzSerializer):
    unknown_messages: dict[str, str] = {}

    orgIds = serializers.ListField(child=serializers.IntegerField(min_value=1), allow_empty=False, max_length=MAX_ORGS)


class CampaignQuerySerializer(UzSerializer):
    status = serializers.ChoiceField(choices=CampaignStatus.choices, required=False)
    period = serializers.CharField(max_length=16, required=False, help_text="Davr kaliti: 2026-Q3, 2026-H1, 2026-Y")
    year = serializers.IntegerField(min_value=MIN_YEAR, max_value=MAX_YEAR, required=False)

    def validate_period(self, value: str) -> str:
        return check_period(value)


# ───────────── javob sxemalari (OpenAPI) ─────────────


class CampaignTemplateRefSerializer(serializers.Serializer):
    templateId = serializers.IntegerField(help_text="Shakl versiyasi yozuvi")
    version = serializers.IntegerField(help_text="Shakl versiyasi (1, 2, 3 …)")
    code = serializers.CharField()
    title = serializers.CharField()
    status = serializers.ChoiceField(choices=TemplateStatus.choices, help_text="Shakl versiyasining joriy holati")


class AudienceSerializer(serializers.Serializer):
    levels = serializers.ListField(child=serializers.ChoiceField(choices=[(level, level) for level in AUDIENCE_LEVELS]))
    regionIds = serializers.ListField(child=serializers.IntegerField(), help_text="Bo'sh — hamma hudud")
    orgIds = serializers.ListField(child=serializers.IntegerField(), help_text="Bo'sh bo'lmasa — faqat shu tashkilotlar")


class LatePolicyResponseSerializer(serializers.Serializer):
    perDay = NumberField()
    cap = NumberField()
    graceDays = NumberField()


class ExtensionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    orgId = serializers.IntegerField(allow_null=True, help_text="null — barcha tashkilotlar uchun")
    deadline = serializers.DateTimeField(help_text="Yangi muddat")
    previousDeadline = serializers.DateTimeField(help_text="Uzaytirishdan oldingi amaldagi muddat")
    reason = serializers.CharField()
    at = serializers.DateTimeField()
    by = PersonSerializer(allow_null=True)


class CampaignSerializer(serializers.Serializer):
    """E'lon (frontend `Campaign` + `version`)."""

    id = serializers.IntegerField()
    title = serializers.CharField()
    period = serializers.CharField()
    status = serializers.ChoiceField(choices=CampaignStatus.choices)
    templateIds = CampaignTemplateRefSerializer(many=True, help_text="E'londagi shakllar — aniq versiya bilan")
    audience = AudienceSerializer()
    opensAt = serializers.DateTimeField()
    deadline = serializers.DateTimeField(help_text="Umumiy muddat; tashkilot uchun amaldagi muddat — `extensions` bilan")
    reminders = serializers.ListField(child=serializers.IntegerField())
    latePolicy = LatePolicyResponseSerializer()
    extensions = ExtensionSerializer(many=True, help_text="AKM uchun — faqat umumiy va o'z qamrovidagi tashkilotlarniki")
    scoringSnapshot = ScoringSnapshotSerializer(allow_null=True, help_text="E'lon qilingan paytdagi ball sozlamalari; qoralamada null")
    createdBy = PersonSerializer(allow_null=True)
    createdAt = serializers.DateTimeField()
    updatedAt = serializers.DateTimeField()
    publishedAt = serializers.DateTimeField(allow_null=True)
    publishedBy = PersonSerializer(allow_null=True)
    closedAt = serializers.DateTimeField(allow_null=True)
    closedBy = PersonSerializer(allow_null=True)
    version = serializers.IntegerField(help_text="Optimistik qulf hisoblagichi")


class CampaignListSerializer(serializers.Serializer):
    results = CampaignSerializer(many=True)


class ExtendedOrgSerializer(serializers.Serializer):
    orgId = serializers.IntegerField()
    shortName = serializers.CharField()
    deadline = serializers.DateTimeField(help_text="Tashkilotning amaldagi muddati")


class ClosePreviewSerializer(serializers.Serializer):
    organizations = serializers.IntegerField(help_text="Qamrovdagi tashkilotlar")
    expectedReports = serializers.IntegerField(help_text="Kutilayotgan hisobotlar (tashkilot × shakl)")
    deadlinePending = serializers.BooleanField(help_text="Umumiy muddat hali tugamagan")
    extendedOrgs = ExtendedOrgSerializer(many=True, help_text="Alohida uzaytirilgan muddati hali tugamagan tashkilotlar")
    unsent = serializers.IntegerField(allow_null=True, help_text="`not_started` va `draft` hisobotlar; qoralamada null")
    returned = serializers.IntegerField(allow_null=True, help_text="`returned` hisobotlar; qoralamada null")
    awaitingReview = serializers.IntegerField(allow_null=True, help_text="`submitted` va `in_review` hisobotlar; qoralamada null")


class RemindResultSerializer(serializers.Serializer):
    count = serializers.IntegerField(help_text="Eslatma yo'llangan tashkilotlar soni")
    orgIds = serializers.ListField(child=serializers.IntegerField())
    delivered = serializers.BooleanField(help_text="Bildirishnomalar haqiqatan yozildimi — 8-bosqichgacha false")


class StatusCountsSerializer(serializers.Serializer):
    """Hisobot holatlari soni — yetti holatning hammasi (0 bo'lsa ham)."""

    not_started = serializers.IntegerField()
    draft = serializers.IntegerField()
    submitted = serializers.IntegerField()
    in_review = serializers.IntegerField()
    returned = serializers.IntegerField()
    accepted = serializers.IntegerField()
    missed = serializers.IntegerField()


class MonitoringSummarySerializer(serializers.Serializer):
    organizations = serializers.IntegerField()
    expectedReports = serializers.IntegerField()
    statusCounts = StatusCountsSerializer(allow_null=True, help_text="Hisobot holatlari soni; hisobotlar yo'q bo'lsa (qoralama) null")


class MonitoringTemplateSerializer(serializers.Serializer):
    templateId = serializers.IntegerField()
    code = serializers.CharField()
    title = serializers.CharField()
    version = serializers.IntegerField()
    expectedReports = serializers.IntegerField()


class MonitoringRegionSerializer(serializers.Serializer):
    regionId = serializers.IntegerField()
    organizations = serializers.IntegerField()
    expectedReports = serializers.IntegerField()


class MonitoringOrganizationSerializer(serializers.Serializer):
    orgId = serializers.IntegerField()
    name = serializers.CharField()
    shortName = serializers.CharField()
    level = serializers.ChoiceField(choices=OrgLevel.choices)
    regionId = serializers.IntegerField()
    parentId = serializers.IntegerField(allow_null=True)
    deadline = serializers.DateTimeField(help_text="Tashkilotning amaldagi muddati")
    extended = serializers.BooleanField(help_text="Muddat shu tashkilot uchun alohida uzaytirilgan")
    templateCodes = serializers.ListField(child=serializers.CharField())
    expectedReports = serializers.IntegerField()
    statusCounts = StatusCountsSerializer(allow_null=True, help_text="Hisobot holatlari soni; hisobotlar yo'q bo'lsa (qoralama) null")


class MonitoringSerializer(serializers.Serializer):
    campaignId = serializers.IntegerField()
    status = serializers.ChoiceField(choices=CampaignStatus.choices)
    summary = MonitoringSummarySerializer()
    templates = MonitoringTemplateSerializer(many=True)
    regions = MonitoringRegionSerializer(many=True)
    organizations = MonitoringOrganizationSerializer(many=True, help_text="Faqat so'rov egasi qamrovidagi tashkilotlar")
