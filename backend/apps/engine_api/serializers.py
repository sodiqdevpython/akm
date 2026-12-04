"""So'rov va javob sxemalari (OpenAPI shartnomasi shulardan yaratiladi).

Shablon, qiymatlar va sozlamalar — erkin tuzilmali JSON (bazada ham JSONB); ularning ichki tuzilmasi
`validators.py` da tekshiriladi. Maydon nomlari frontend turlari (`types/domain.ts`) bilan bir xil — camelCase.
"""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.core.serializers import UzSerializer

from . import validators as v
from .services import default_settings

INCLUDE_CHOICES = ("resolved", "pyramid")


def _json(help_text: str, **kwargs: Any) -> serializers.JSONField:
    return serializers.JSONField(help_text=help_text, **kwargs)


TEMPLATE_INPUT_HELP = (
    "Bitta shakl: {template, values, dynamicRows?, attachments?, period?}. "
    "template — ReportTemplate (columns, rows, rules …); values — {qator kodi: {ustun yo'li: qiymat}}; "
    "qiymat: son | matn | 'NA' | {a, b} | null."
)


class IncludeMixin(UzSerializer):
    include = serializers.ListField(
        child=serializers.ChoiceField(choices=INCLUDE_CHOICES),
        required=False,
        default=list,
        help_text="Qo'shimcha: 'resolved' (hisoblangan jadval), 'pyramid' (ko'rsatkichlar piramidasi)",
    )


class SettingsMixin(UzSerializer):
    settings = _json("Ball sozlamalari (ScoringSettings). Berilmasa — standart (seed) sozlamalar.", required=False, allow_null=True)

    def validate_settings(self, value: Any) -> dict:
        return default_settings() if value is None else v.check_settings(value)

    def validate(self, attrs: dict) -> dict:
        attrs.setdefault("settings", default_settings())
        return attrs


class ValidateRequestSerializer(IncludeMixin, SettingsMixin):
    current = _json("Tekshiriladigan shakl. " + TEMPLATE_INPUT_HELP)
    previous = _json("Oldingi davr (period_change, period_unchanged, min_fill uchun)", required=False, allow_null=True)
    subPeriods = _json("Yig'ma davr ichidagi choraklar (period_cumulative uchun)", required=False, default=list)
    related = _json("Shu tashkilot/davrning boshqa shakllari (cross_table uchun)", required=False, default=list)
    justifications = _json("Asoslashlar: [{findingKey, status, valueStamp?}]", required=False, default=list)

    def validate_current(self, value: Any) -> dict:
        return v.check_input(value, "current")

    def validate_previous(self, value: Any) -> dict | None:
        return None if value is None else v.check_input(value, "previous")

    def validate_subPeriods(self, value: Any) -> list[dict]:
        return v.check_inputs(value, "subPeriods")

    def validate_related(self, value: Any) -> list[dict]:
        return v.check_inputs(value, "related")

    def validate_justifications(self, value: Any) -> list[dict]:
        return v.check_justifications(value)


class CampaignOptionsSerializer(UzSerializer):
    lateDays = serializers.FloatField(required=False, min_value=0, default=0, help_text="Kechikish kunlari (Toshkent kalendar kunlari)")
    returnCount = serializers.IntegerField(required=False, min_value=0, default=0, help_text="Necha marta qaytarilgan")
    latePolicy = _json("E'lonning kechikish siyosati: {perDay, cap, graceDays}", required=False, allow_null=True)

    def validate_latePolicy(self, value: Any) -> dict | None:
        return v.check_late_policy(value, "campaign.latePolicy")


class ValidateSetRequestSerializer(IncludeMixin, SettingsMixin):
    inputs = _json("Bir tashkilotning bir davrdagi barcha shakllari. Har biri: " + TEMPLATE_INPUT_HELP)
    previous = _json("{shakl kodi: oldingi davr shakli}", required=False, default=dict)
    subPeriods = _json("{shakl kodi: [chorak shakllari]}", required=False, default=dict)
    justifications = _json("{shakl kodi: [asoslashlar]}", required=False, default=dict)
    campaign = CampaignOptionsSerializer(required=False)

    def validate_inputs(self, value: Any) -> list[dict]:
        inputs = v.check_inputs(value, "inputs", required=True)
        if not inputs:
            raise serializers.ValidationError("inputs: kamida bitta shakl kerak")
        codes = [i["template"]["code"] for i in inputs]
        dup = sorted({c for c in codes if codes.count(c) > 1})
        if dup:
            raise serializers.ValidationError(f"inputs: shakl kodlari takrorlangan: {', '.join(dup)}")
        return inputs

    def validate_previous(self, value: Any) -> dict:
        if not isinstance(value, dict):
            raise serializers.ValidationError("previous: obyekt bo'lishi kerak: {shakl kodi: shakl}")
        return {code: v.check_input(x, f"previous.{code}") for code, x in value.items() if x is not None}

    def validate_subPeriods(self, value: Any) -> dict:
        if not isinstance(value, dict):
            raise serializers.ValidationError("subPeriods: obyekt bo'lishi kerak: {shakl kodi: [shakllar]}")
        return {code: v.check_inputs(xs, f"subPeriods.{code}") for code, xs in value.items()}

    def validate_justifications(self, value: Any) -> dict:
        if not isinstance(value, dict):
            raise serializers.ValidationError("justifications: obyekt bo'lishi kerak: {shakl kodi: [asoslashlar]}")
        return {code: v.check_justifications(xs, f"justifications.{code}") for code, xs in value.items()}


class PrecheckRequestSerializer(SettingsMixin):
    template = _json("Tekshiriladigan shablon (ReportTemplate)")
    templates = _json("Boshqa shablonlar — cross_table havolalarini tekshirish uchun", required=False, default=list)
    values = _json("Sinov qiymatlari (qoidalar shularda ishga tushiriladi)", required=False, allow_null=True)
    dynamicRows = _json("Dinamik qatorlar", required=False, allow_null=True)
    run = serializers.BooleanField(required=False, default=True, help_text="Qoidalarni sinov qiymatlarida ishga tushirish")

    def validate_template(self, value: Any) -> dict:
        # Bu endpointning vazifasi aynan buzuq shablonni tashxislash — shuning uchun faqat eng zarur tuzilma
        # (obyekt, ro'yxatlar) talab qilinadi; qolgan muammolar javobda `issues` sifatida qaytadi.
        if not isinstance(value, dict):
            raise serializers.ValidationError("template: shablon obyekt bo'lishi kerak")
        for key in ("columns", "rows", "rules"):
            if value.get(key) is not None and not isinstance(value[key], list):
                raise serializers.ValidationError(f"template.{key}: ro'yxat bo'lishi kerak")
        for key, walker in (("columns", _only_dicts), ("rows", _only_dicts), ("rules", _only_dicts)):
            walker(value.get(key) or [], f"template.{key}", 1)
        return value

    def validate_templates(self, value: Any) -> list[dict]:
        if not isinstance(value, list):
            raise serializers.ValidationError("templates: ro'yxat bo'lishi kerak")
        if len(value) > v.MAX_INPUTS:
            raise serializers.ValidationError(f"templates: shablonlar juda ko'p (ko'pi bilan {v.MAX_INPUTS})")
        return [v.check_template(t, f"templates[{i}]") for i, t in enumerate(value)]

    def validate_values(self, value: Any) -> dict:
        return v.check_values(value)

    def validate_dynamicRows(self, value: Any) -> dict | None:
        return v.check_dynamic_rows(value)


def _only_dicts(nodes: list, path: str, depth: int) -> None:
    if depth > v.MAX_DEPTH:
        raise serializers.ValidationError(f"{path}: daraxt juda chuqur (ko'pi bilan {v.MAX_DEPTH} daraja)")
    for i, n in enumerate(nodes):
        if not isinstance(n, dict):
            raise serializers.ValidationError(f"{path}[{i}]: obyekt bo'lishi kerak")
        kids = n.get("children")
        if kids is not None:
            if not isinstance(kids, list):
                raise serializers.ValidationError(f"{path}[{i}].children: ro'yxat bo'lishi kerak")
            _only_dicts(kids, f"{path}[{i}].children", depth + 1)


class KpiSubmissionsSerializer(UzSerializer):
    expected = serializers.FloatField(min_value=0)
    onTime = serializers.FloatField(min_value=0)


class KpiRequestSerializer(UzSerializer):
    data = _json("{shakl kodi: samarali (hisoblangan) qiymatlar jadvali}")
    population = serializers.FloatField(required=False, allow_null=True, min_value=0, help_text="Hudud aholisi (aholi qamrovi uchun)")
    submissions = KpiSubmissionsSerializer(required=False, allow_null=True)
    qualityIndex = serializers.FloatField(required=False, allow_null=True)
    period = serializers.CharField(required=False, allow_null=True, help_text="Davr: 2026-Q3 | 2026-H1 | 2026-Y")

    def validate_data(self, value: Any) -> dict:
        if not isinstance(value, dict):
            raise serializers.ValidationError("data: obyekt bo'lishi kerak: {shakl kodi: qiymatlar}")
        return {code: v.check_values(grid, f"data.{code}") for code, grid in value.items()}

    def validate_period(self, value: Any) -> str | None:
        return v.check_period(value)


# ───────────── javob sxemalari (faqat hujjat/OpenAPI uchun) ─────────────


class AutoFixSerializer(serializers.Serializer):
    label = serializers.CharField()
    patches = serializers.ListField(child=serializers.JSONField(), help_text="[{row, col, value}]")


class FindingSerializer(serializers.Serializer):
    key = serializers.CharField(help_text="Barqaror kalit: ruleId@where — asoslash va izohlar shunga bog'lanadi")
    ruleId = serializers.CharField()
    ruleType = serializers.CharField()
    templateCode = serializers.CharField()
    severity = serializers.ChoiceField(choices=["block", "error", "warning", "info"])
    penalty = serializers.FloatField()
    cells = serializers.ListField(child=serializers.CharField(), help_text='To\'liq manzillar: "J2:2/yosh.y6_15"')
    where = serializers.CharField()
    expected = serializers.JSONField(allow_null=True)
    actual = serializers.JSONField(allow_null=True)
    diff = serializers.FloatField(allow_null=True)
    message = serializers.CharField()
    autoFix = AutoFixSerializer(required=False)
    auto = serializers.BooleanField(required=False)
    stamp = serializers.CharField(help_text="Qiymatlar muhri — qiymat o'zgarsa eski asoslash eskiradi")


class RuleDeductionSerializer(serializers.Serializer):
    ruleId = serializers.CharField()
    severity = serializers.CharField()
    findings = serializers.IntegerField()
    raw = serializers.FloatField()
    restored = serializers.FloatField()
    capped = serializers.FloatField()
    message = serializers.CharField()


class EmptyRequiredSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    penalty = serializers.FloatField()


class ScoreBreakdownSerializer(serializers.Serializer):
    base = serializers.FloatField()
    deductions = RuleDeductionSerializer(many=True)
    emptyRequired = EmptyRequiredSerializer()
    blockers = serializers.IntegerField()
    total = serializers.FloatField()


class RuleErrorSerializer(serializers.Serializer):
    ruleId = serializers.CharField()
    message = serializers.CharField()


class FillSerializer(serializers.Serializer):
    rows = serializers.IntegerField()
    filledRows = serializers.IntegerField()
    cells = serializers.IntegerField()
    filledCells = serializers.IntegerField()
    firstCell = serializers.JSONField(allow_null=True)
    share = serializers.FloatField()


class ImpactsSerializer(serializers.Serializer):
    byKey = serializers.DictField(child=serializers.JSONField())
    bySeverity = serializers.DictField(child=serializers.FloatField())


class EngineInfoSerializer(serializers.Serializer):
    version = serializers.CharField()


class TemplateResultSerializer(serializers.Serializer):
    templateCode = serializers.CharField()
    findings = FindingSerializer(many=True)
    score = ScoreBreakdownSerializer()
    impacts = ImpactsSerializer()
    counts = serializers.DictField(child=serializers.IntegerField())
    ruleErrors = RuleErrorSerializer(many=True)
    fill = FillSerializer()
    canSubmit = serializers.BooleanField(help_text="Bloklovchi xato yo'q va shakl bo'sh emas")
    resolved = serializers.JSONField(required=False)
    pyramid = serializers.JSONField(required=False)


class ValidateResponseSerializer(TemplateResultSerializer):
    engine = EngineInfoSerializer()


class CampaignScoreSerializer(serializers.Serializer):
    weighted = serializers.FloatField()
    latePenalty = serializers.FloatField()
    returnPenalty = serializers.FloatField()
    total = serializers.FloatField()
    parts = serializers.ListField(child=serializers.JSONField())


class ValidateSetResponseSerializer(serializers.Serializer):
    results = serializers.DictField(child=TemplateResultSerializer())
    campaignScore = CampaignScoreSerializer()
    canSubmit = serializers.BooleanField()
    engine = EngineInfoSerializer()


class PrecheckIssueSerializer(serializers.Serializer):
    key = serializers.CharField()
    level = serializers.ChoiceField(choices=["error", "warning"])
    message = serializers.CharField()
    target = serializers.JSONField()
    ruleId = serializers.CharField(required=False)


class PrecheckResponseSerializer(serializers.Serializer):
    issues = PrecheckIssueSerializer(many=True)
    errors = serializers.IntegerField()
    warnings = serializers.IntegerField()
    ok = serializers.BooleanField()


class KpiResponseSerializer(serializers.Serializer):
    kpis = serializers.DictField(child=serializers.FloatField(allow_null=True))


class MetaResponseSerializer(serializers.Serializer):
    version = serializers.CharField()
    ruleTypes = serializers.ListField(child=serializers.JSONField())
    severities = serializers.ListField(child=serializers.CharField())
    kpis = serializers.ListField(child=serializers.JSONField())
    defaultSettings = serializers.JSONField()
