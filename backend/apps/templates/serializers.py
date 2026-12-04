"""So'rov va javob sxemalari (`docs/templates-spec.md`). JSON maydon nomlari — camelCase.

So'rov sxemalarida noma'lum kalit jim o'tkazilmaydi (400). Tuzilma (ustun/qator daraxtlari, qoidalar) —
`apps/engine_api/validators.py` dagi umumiy tekshiruvlar orqali: dvigatel API'si va shakllar bir xil qoidani ishlatadi.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from rest_framework import serializers

from apps.core.serializers import NumberField, UzSerializer
from apps.engine_api import validators as v
from apps.engine_api.serializers import PrecheckResponseSerializer
from apps.organizations.models import OrgLevel

from .models import APPLIES_TO, CODE_MESSAGE, CODE_PATTERN, Periodicity, TemplateKind, TemplateStatus

UNKNOWN_FIELD = "Noma'lum maydon"
READ_ONLY_FIELD = "Bu maydonni o'zgartirib bo'lmaydi"

#: mijoz yubora olmaydigan (server boshqaradigan) kalitlar — aniqroq xabar uchun
READ_ONLY_KEYS = ("id", "familyId", "version", "status", "publishedAt", "archivedAt", "createdAt", "updatedAt")

MAX_SECTIONS = 50


class StrictMixin:
    """Sxemada yo'q kalit → 400. `optional_except` berilsa, undan boshqa barcha maydonlar ixtiyoriy (qisman so'rov)."""

    #: None — maydonlarning o'z `required` qiymati; kortej — faqat shular majburiy
    optional_except: tuple[str, ...] | None = None
    unknown_messages: Mapping[str, str] = dict.fromkeys(READ_ONLY_KEYS, READ_ONLY_FIELD)

    def get_fields(self) -> dict[str, serializers.Field]:
        fields = super().get_fields()  # type: ignore[misc]
        if self.optional_except is not None:
            for name, field in fields.items():
                field.required = name in self.optional_except
        return fields

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, Mapping):
            unknown = [key for key in data if key not in self.fields]  # type: ignore[attr-defined]
            if unknown:
                raise serializers.ValidationError({str(key): [self.unknown_messages.get(str(key), UNKNOWN_FIELD)] for key in unknown})
        return super().to_internal_value(data)  # type: ignore[misc]


def code_field(**kwargs: Any) -> serializers.RegexField:
    return serializers.RegexField(CODE_PATTERN, max_length=12, error_messages={"invalid": CODE_MESSAGE}, **kwargs)


def title_field(**kwargs: Any) -> serializers.CharField:
    return serializers.CharField(max_length=300, **kwargs)


class TemplateContentSerializer(UzSerializer):
    """Shaklning o'zgartiriladigan maydonlari (yaratish va saqlash uchun umumiy)."""

    code = code_field(help_text="Shakl kodi: J1, J10, IR … Arxivlanmagan oilalar orasida yagona")
    title = title_field()
    description = serializers.CharField(max_length=5000, allow_blank=True, required=False)
    kind = serializers.ChoiceField(choices=TemplateKind.choices, required=False)
    periodicity = serializers.ChoiceField(choices=Periodicity.choices, required=False)
    unit = serializers.CharField(max_length=50, allow_blank=True, allow_null=True, required=False)
    appliesTo = serializers.ListField(
        child=serializers.ChoiceField(choices=OrgLevel.choices),
        allow_empty=True,
        required=False,
        max_length=len(APPLIES_TO),
        help_text="Shaklni to'ldiradigan tashkilot darajalari. Bo'sh bo'lsa shaklni e'lon qilib bo'lmaydi",
    )
    columns = serializers.JSONField(required=False, help_text="Ustunlar daraxti (ColumnNode[])")
    rows = serializers.JSONField(required=False, help_text="Qatorlar daraxti (RowNode[])")
    rules = serializers.JSONField(required=False, help_text="Qo'lda yozilgan qoidalar (Rule[]). Avtomatik qoidalar bu yerda saqlanmaydi")
    disabledCells = serializers.JSONField(required=False, help_text='Yopiq kataklar: ["qatorKodi/ustun.yo\'li"]')
    scoring = serializers.JSONField(required=False, help_text="{maxScore, weight, severityPenalty?}")
    autoRuleOverrides = serializers.JSONField(required=False, help_text="{qoidaId: {penalty?, severity?}} — avtomatik qoidalar sozlamasi")
    sections = serializers.JSONField(required=False, allow_null=True, help_text="Reja–fakt bo'limlari (matnlar ro'yxati) yoki null")
    note = serializers.CharField(max_length=5000, allow_blank=True, required=False)

    def validate_appliesTo(self, value: list[str]) -> list[str]:
        return [level for level in APPLIES_TO if level in value]  # takrorsiz, doimiy tartibda

    def validate_unit(self, value: str | None) -> str:
        return (value or "").strip()

    def validate_columns(self, value: Any) -> list:
        v.check_columns(value, "columns")
        return value

    def validate_rows(self, value: Any) -> list:
        v.check_rows(value, "rows")
        return value

    def validate_rules(self, value: Any) -> list:
        v.check_rules(value, "rules")
        return value

    def validate_disabledCells(self, value: Any) -> list[str]:
        if value is None:
            raise serializers.ValidationError("disabledCells: matnlar ro'yxati bo'lishi kerak")
        return v.check_disabled_cells(value, "disabledCells")

    def validate_scoring(self, value: Any) -> dict:
        if value is None:
            raise serializers.ValidationError("scoring: obyekt bo'lishi kerak")
        return v.check_scoring(value, "scoring")

    def validate_autoRuleOverrides(self, value: Any) -> dict:
        if value is None:
            raise serializers.ValidationError("autoRuleOverrides: obyekt bo'lishi kerak")
        return v.check_overrides(value, "autoRuleOverrides")

    def validate_sections(self, value: Any) -> list[str] | None:
        if value is None:
            return None
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            raise serializers.ValidationError("sections: matnlar ro'yxati yoki null bo'lishi kerak")
        if len(value) > MAX_SECTIONS:
            raise serializers.ValidationError(f"sections: bo'limlar juda ko'p (ko'pi bilan {MAX_SECTIONS})")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        # juftlanmagan surrogate belgili matn bazaga (JSONB) ham, javobga ham yozilmaydi
        v.reject_broken_text(attrs, "shakl")
        return attrs


class TemplateCreateSerializer(StrictMixin, TemplateContentSerializer):
    """Yangi shakl (qoralama): `code` va `title` majburiy, qolganlari ixtiyoriy."""


class TemplatePatchSerializer(StrictMixin, TemplateContentSerializer):
    """Qoralamani saqlash: `revision` majburiy + faqat o'zgartiriladigan maydonlar."""

    optional_except = ("revision",)

    revision = serializers.IntegerField(min_value=1, help_text="Mijoz o'qigan `revision` (mos kelmasa — 409 conflict)")


class PublishSerializer(StrictMixin, UzSerializer):
    revision = serializers.IntegerField(min_value=1, required=False, help_text="Berilsa va bazadagidan farq qilsa — 409 conflict")


class DuplicateSerializer(StrictMixin, UzSerializer):
    code = code_field(help_text="Nusxaning yangi (band bo'lmagan) kodi")
    title = title_field()


class TemplateQuerySerializer(UzSerializer):
    status = serializers.ChoiceField(choices=TemplateStatus.choices, required=False)
    code = serializers.CharField(max_length=12, required=False)
    familyId = serializers.UUIDField(required=False)
    full = serializers.BooleanField(required=False, default=False, help_text="true — har bir element to'liq shakl obyekti")


# ───────────── javob sxemalari (OpenAPI) ─────────────


class TemplateScoringSerializer(serializers.Serializer):
    maxScore = serializers.FloatField(required=False)
    weight = serializers.FloatField(required=False)
    severityPenalty = serializers.DictField(child=serializers.FloatField(), required=False)


class TemplateBaseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    familyId = serializers.UUIDField(help_text="Bir shaklning barcha versiyalarida bir xil")
    code = serializers.CharField()
    title = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    kind = serializers.ChoiceField(choices=TemplateKind.choices)
    periodicity = serializers.ChoiceField(choices=Periodicity.choices)
    version = serializers.IntegerField(help_text="Shakl versiyasi (1, 2, 3 …)")
    status = serializers.ChoiceField(choices=TemplateStatus.choices)
    unit = serializers.CharField(allow_null=True)
    appliesTo = serializers.ListField(child=serializers.ChoiceField(choices=OrgLevel.choices))
    scoring = TemplateScoringSerializer()
    createdAt = serializers.DateTimeField()
    updatedAt = serializers.DateTimeField()
    publishedAt = serializers.DateTimeField(allow_null=True)
    archivedAt = serializers.DateTimeField(allow_null=True)
    revision = serializers.IntegerField(help_text="Optimistik qulf hisoblagichi — `PATCH` da qaytarib yuboriladi")


class TemplateSerializer(TemplateBaseSerializer):
    """To'liq shakl (frontend `ReportTemplate` + `revision`)."""

    columns = serializers.ListField(child=serializers.JSONField(), help_text="ColumnNode[]")
    rows = serializers.ListField(child=serializers.JSONField(), help_text="RowNode[]")
    rules = serializers.ListField(child=serializers.JSONField(), help_text="Rule[]")
    disabledCells = serializers.ListField(child=serializers.CharField())
    autoRuleOverrides = serializers.DictField(child=serializers.JSONField())
    sections = serializers.ListField(child=serializers.CharField(), allow_null=True)
    note = serializers.CharField(allow_blank=True)


class TemplateSummarySerializer(TemplateBaseSerializer):
    """Ro'yxat elementi: tuzilmasiz, hajmi bilan."""

    rowCount = serializers.IntegerField(help_text="Barcha qator tugunlari soni")
    columnCount = serializers.IntegerField(help_text="Barg ustunlar soni")
    ruleCount = serializers.IntegerField(help_text="Qo'lda yozilgan qoidalar soni")


class TemplateListSerializer(serializers.Serializer):
    results = TemplateSummarySerializer(many=True, help_text="`full=true` bo'lsa — to'liq shakl obyektlari")


class TemplateSaveResultSerializer(serializers.Serializer):
    template = TemplateSerializer()
    precheck = PrecheckResponseSerializer(help_text="Saqlangan shaklning e'lon oldi tekshiruvi (`ok` — e'lon qilish mumkin)")


# ───────────── global ball sozlamalari (docs/campaigns-spec.md, 4-bo'lim) ─────────────
# Tuzilma (kalitlar, turlar) shu yerda tekshiriladi; qiymat qoidalari (manfiy emas, yig'indilar) —
# `scoring_settings.problems()` da, prototipdagi `settingsProblems` bilan bir xil xabarlar bilan.

MAX_TEMPLATE_WEIGHTS = 200
SETTINGS_TEXT = 100


class SeverityItemSerializer(StrictMixin, UzSerializer):
    penalty = NumberField(help_text="Bitta topilma uchun ayirma (≥ 0)")
    label = serializers.CharField(max_length=SETTINGS_TEXT, allow_blank=True, required=False)
    blocksSubmit = serializers.BooleanField(required=False, help_text="Yuborishni to'xtatadi")
    justifiable = serializers.BooleanField(required=False, help_text="AKM izoh bilan asoslashi mumkin")


class SeveritySettingsSerializer(StrictMixin, UzSerializer):
    block = SeverityItemSerializer()
    error = SeverityItemSerializer()
    warning = SeverityItemSerializer()
    info = SeverityItemSerializer()


class EmptyRequiredCellSerializer(StrictMixin, UzSerializer):
    penalty = NumberField(help_text="Bitta bo'sh majburiy katak uchun ayirma")
    cap = NumberField(help_text="Bo'sh kataklar uchun eng ko'p ayirma")


class LateSettingsSerializer(StrictMixin, UzSerializer):
    perDay = NumberField(help_text="Kechikkan har kun uchun ayirma")
    cap = NumberField(help_text="Kechikish uchun eng ko'p ayirma")
    graceDays = NumberField(help_text="Jarimasiz kunlar")


class ReturnedForRevisionSerializer(StrictMixin, UzSerializer):
    penalty = NumberField(help_text="Qaytarilganlik uchun ayirma (e'lon baliga, bir marta)")


class JustificationSettingsSerializer(StrictMixin, UzSerializer):
    restoresPenaltyWhenAccepted = serializers.BooleanField(help_text="Asoslash qabul qilinsa ogohlantirish jarimasi qaytadi")
    acceptedBy = serializers.CharField(max_length=SETTINGS_TEXT, allow_blank=True, required=False)


class QualityIndexSerializer(StrictMixin, UzSerializer):
    completeness = NumberField(help_text="To'liqlik ulushi")
    consistency = NumberField(help_text="Muvofiqlik (ball) ulushi")
    timeliness = NumberField(help_text="O'z vaqtida topshirish ulushi")


class ScoringSettingsBodySerializer(UzSerializer):
    """Ball sozlamalari obyekti (frontend `ScoringSettings`, `updatedAt` siz)."""

    base = NumberField(positive=True, help_text="Boshlang'ich ball (odatda 100)")
    severity = SeveritySettingsSerializer(help_text="Jiddiylik darajalari bo'yicha ayirmalar")
    perRuleCap = NumberField(help_text="Bitta qoida bo'yicha eng ko'p ayirma")
    emptyRequiredCell = EmptyRequiredCellSerializer()
    late = LateSettingsSerializer(help_text="Kechikish siyosati (yangi e'lon uchun standart)")
    returnedForRevision = ReturnedForRevisionSerializer()
    justification = JustificationSettingsSerializer()
    templateWeights = serializers.DictField(child=NumberField(), help_text="{shakl kodi: vazn}; yo'q kod uchun vazn 10")
    qualityIndex = QualityIndexSerializer(help_text="Ulushlar yig'indisi 1 bo'lishi shart")

    def validate_templateWeights(self, value: dict[str, Any]) -> dict[str, Any]:
        if len(value) > MAX_TEMPLATE_WEIGHTS:
            raise serializers.ValidationError(f"Vaznlar juda ko'p (ko'pi bilan {MAX_TEMPLATE_WEIGHTS})")
        bad = [code for code in value if not re.match(CODE_PATTERN, str(code))]
        if bad:
            raise serializers.ValidationError(f"«{bad[0]}» — shakl kodi emas. {CODE_MESSAGE}")
        return value


class ScoringSettingsWriteSerializer(StrictMixin, ScoringSettingsBodySerializer):
    """`PUT /api/settings/scoring` tanasi: sozlamalarning hammasi (to'liq almashtirish) + `version`."""

    unknown_messages = {"updatedAt": READ_ONLY_FIELD}

    version = serializers.IntegerField(min_value=1, help_text="Mijoz o'qigan `version` (mos kelmasa — 409 conflict)")


class ScoringSnapshotSerializer(ScoringSettingsBodySerializer):
    """E'longa qotirilgan sozlamalar (`Campaign.scoringSnapshot`)."""

    updatedAt = serializers.DateTimeField(help_text="Sozlamalar oxirgi o'zgartirilgan vaqt")


class ScoringSettingsSerializer(ScoringSnapshotSerializer):
    """Joriy global sozlamalar."""

    version = serializers.IntegerField(help_text="Optimistik qulf hisoblagichi — `PUT` da qaytarib yuboriladi")
