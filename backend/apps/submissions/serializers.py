"""So'rov va javob sxemalari (docs/submissions-spec.md). JSON maydon nomlari — camelCase.

So'rov sxemalarida noma'lum kalit jim o'tkazilmaydi (400): mijoz ball, topilma yoki holat yubora olmaydi — ular serverda
hisoblanadi. Qiymatlar jadvalining shaklga mosligi — `checks.py` da (shakl kerak bo'lgani uchun).
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.models import Role
from apps.core.serializers import UzSerializer
from apps.engine_api import validators as engine_validators
from apps.engine_api.serializers import (
    EngineInfoSerializer,
    FillSerializer,
    FindingSerializer,
    ImpactsSerializer,
    RuleErrorSerializer,
    ScoreBreakdownSerializer,
)
from apps.organizations.serializers import PersonSerializer
from apps.templates.serializers import READ_ONLY_FIELD, StrictMixin

from .models import CommentKind, JustificationStatus, SubmissionStatus

MAX_SUBMIT = 50
MAX_TEXT = 2000
DEFAULT_LIMIT = 500
MAX_LIMIT = 2000

#: mijoz yubora olmaydigan (serverda hisoblanadigan) kalitlar — aniqroq xabar uchun
SERVER_KEYS = ("id", "status", "findings", "score", "frozenScore", "lateDays", "returnCount", "fill", "submittedAt", "acceptedAt")
_SERVER = dict.fromkeys(SERVER_KEYS, READ_ONLY_FIELD)
INCLUDE_CHOICES = ("resolved", "pyramid")


# ───────────── so'rovlar ─────────────


class StrictIntegerField(serializers.IntegerField):
    """JSON butun soni — qat'iy: matn (`"5"`), mantiqiy qiymat va kasr son qabul qilinmaydi."""

    def to_internal_value(self, data: Any) -> int:
        if isinstance(data, bool) or not isinstance(data, int):
            self.fail("invalid")
        return super().to_internal_value(data)


@extend_schema_field(OpenApiTypes.BOOL)
class ConfirmField(serializers.Field):
    """Tasdiq belgisi — aynan JSON `true`: `"true"`, `1` yoki boshqa «rostga o'xshash» qiymat tasdiq hisoblanmaydi."""

    default_error_messages = {"unconfirmed": "Ma'lumotlar to'g'riligini tasdiqlang (`confirm: true`)"}

    def to_internal_value(self, data: Any) -> bool:
        if data is not True:
            self.fail("unconfirmed")
        return True

    def to_representation(self, value: Any) -> bool:
        return bool(value)


class SaveValuesSerializer(StrictMixin, UzSerializer):
    unknown_messages = _SERVER

    version = StrictIntegerField(help_text="Mijoz o'qigan `version` (mos kelmasa — 409 conflict)")
    values = serializers.JSONField(help_text="To'liq qiymatlar jadvali: {qator kodi: {ustun yo'li: qiymat}}")
    dynamicRows = serializers.JSONField(required=False, help_text="Dinamik qatorlar: {ota qator kodi: [qatorlar]}; berilmasa o'zgarmaydi")


class ValidateSerializer(StrictMixin, UzSerializer):
    unknown_messages = _SERVER

    values = serializers.JSONField(required=False, help_text="Berilmasa — saqlangan qiymatlar")
    dynamicRows = serializers.JSONField(required=False, help_text="Berilmasa — saqlangan dinamik qatorlar")
    include = serializers.ListField(
        child=serializers.ChoiceField(choices=[(x, x) for x in INCLUDE_CHOICES]),
        required=False,
        allow_empty=True,
        max_length=len(INCLUDE_CHOICES),
        help_text="Qo'shimcha: `resolved` (hisoblangan jadval), `pyramid`",
    )


class SubmitSerializer(StrictMixin, UzSerializer):
    unknown_messages = _SERVER

    ids = serializers.ListField(
        child=StrictIntegerField(min_value=1), allow_empty=False, max_length=MAX_SUBMIT, help_text="Yuboriladigan hisobotlar"
    )
    confirm = ConfirmField(help_text="«Ma'lumotlar to'g'riligini tasdiqlayman» — aynan `true` bo'lishi shart")


class CommentCreateSerializer(StrictMixin, UzSerializer):
    unknown_messages = {"resolved": READ_ONLY_FIELD, "author": READ_ONLY_FIELD, "authorRole": READ_ONLY_FIELD, "id": READ_ONLY_FIELD}

    cell = serializers.CharField(max_length=300, help_text="Katak manzili: qatorKodi/ustun.yo'li")
    text = serializers.CharField(max_length=MAX_TEXT)
    kind = serializers.ChoiceField(choices=CommentKind.choices, required=False, default=str(CommentKind.AKM))

    def validate_kind(self, value: str) -> str:
        if value == CommentKind.MANAGER:
            raise serializers.ValidationError("Boshqaruvchi izohi ko'rib chiqish jarayonida qoldiriladi")
        if value == CommentKind.IMPORT:
            raise serializers.ValidationError("Import eslatmasini qo'lda yaratib bo'lmaydi")
        return value


class JustifySerializer(StrictMixin, UzSerializer):
    unknown_messages = {
        "ruleId": READ_ONLY_FIELD,
        "valueStamp": READ_ONLY_FIELD,
        "status": READ_ONLY_FIELD,
        "id": READ_ONLY_FIELD,
    }

    findingKey = serializers.CharField(max_length=300, help_text="Topilma kaliti: ruleId@where")
    text = serializers.CharField(min_length=3, max_length=MAX_TEXT)


class AttachmentUploadSerializer(serializers.Serializer):
    """Faqat OpenAPI uchun (`multipart/form-data`); tekshiruv — `files.inspect`."""

    file = serializers.FileField(help_text="pdf, jpg, jpeg, png, doc, docx, xls, xlsx; ko'pi bilan 10 MB")
    rowCode = serializers.CharField(required=False, help_text="Qator kodi (dalil); berilmasa — butun hisobotga")


class SubmissionQuerySerializer(UzSerializer):
    campaignId = serializers.IntegerField(required=False, min_value=1)
    orgId = serializers.IntegerField(required=False, min_value=1)
    regionId = serializers.IntegerField(required=False, min_value=1)
    templateId = serializers.IntegerField(required=False, min_value=1)
    templateCode = serializers.CharField(required=False, max_length=12)
    period = serializers.CharField(required=False, max_length=16, help_text="2026-Q3, 2026-H1, 2026-Y")
    status = serializers.CharField(required=False, max_length=200, help_text="Bitta holat yoki vergul bilan bir nechta: draft,returned")
    updatedAfter = serializers.DateTimeField(required=False, help_text="`updatedAt` shundan keyin bo'lganlar")
    limit = serializers.IntegerField(required=False, default=DEFAULT_LIMIT, min_value=1, max_value=MAX_LIMIT)
    after = serializers.IntegerField(required=False, min_value=0, help_text="Shundan katta id'lilar (oldingi javobdagi nextAfter)")

    def validate_period(self, value: str) -> str:
        engine_validators.check_period(value, "period")
        return value

    def validate_status(self, value: str) -> list[str]:
        items = [x.strip() for x in value.split(",") if x.strip()]
        unknown = [x for x in items if x not in SubmissionStatus.values]
        if not items or unknown:
            raise serializers.ValidationError(
                f"Noto'g'ri holat: {', '.join(unknown) or value}. Mumkin: {', '.join(SubmissionStatus.values)}"
            )
        return items


class OrgResultQuerySerializer(UzSerializer):
    campaignId = serializers.IntegerField(min_value=1)
    orgId = serializers.IntegerField(required=False, min_value=1, help_text="AKM uchun ixtiyoriy (standart — o'z tashkiloti)")


# ───────────── javoblar (OpenAPI) ─────────────


class StoredFillSerializer(serializers.Serializer):
    rows = serializers.IntegerField(help_text="Kamida bitta kiritiladigan katagi bor qatorlar")
    filledRows = serializers.IntegerField()
    cells = serializers.IntegerField(help_text="Kiritiladigan kataklar")
    filledCells = serializers.IntegerField()


class FindingCountsSerializer(serializers.Serializer):
    block = serializers.IntegerField()
    error = serializers.IntegerField()
    warning = serializers.IntegerField()
    info = serializers.IntegerField()


class CommentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    cell = serializers.CharField()
    kind = serializers.ChoiceField(choices=CommentKind.choices)
    text = serializers.CharField()
    at = serializers.DateTimeField()
    author = PersonSerializer(allow_null=True)
    authorRole = serializers.ChoiceField(choices=Role.choices)
    resolved = serializers.BooleanField()
    resolvedAt = serializers.DateTimeField(allow_null=True)


class AttachmentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    size = serializers.IntegerField()
    mime = serializers.CharField()
    rowCode = serializers.CharField(allow_null=True)
    uploadedAt = serializers.DateTimeField()
    uploadedBy = PersonSerializer(allow_null=True)
    url = serializers.CharField(help_text="Yuklab olish yo'li (qamrov tekshiriladi)")


class JustificationSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    findingKey = serializers.CharField()
    ruleId = serializers.CharField()
    text = serializers.CharField()
    author = PersonSerializer(allow_null=True)
    createdAt = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=JustificationStatus.choices)
    valueStamp = serializers.CharField(allow_null=True)
    decidedAt = serializers.DateTimeField(allow_null=True)
    decidedBy = PersonSerializer(allow_null=True)
    decisionNote = serializers.CharField(allow_null=True)


class EventSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    to = serializers.ChoiceField(choices=SubmissionStatus.choices)
    at = serializers.DateTimeField()
    by = PersonSerializer(allow_null=True)
    byRole = serializers.CharField(help_text="akm, manager yoki bo'sh (tizim)")
    note = serializers.CharField(allow_null=True)
    cells = serializers.ListField(child=serializers.CharField())
    score = serializers.FloatField(allow_null=True)

    def get_fields(self) -> dict[str, serializers.Field]:
        fields = super().get_fields()
        # `from` — Python kalit so'zi: sinf atributi sifatida yozib bo'lmaydi
        fields["from"] = serializers.ChoiceField(choices=SubmissionStatus.choices, allow_null=True)
        return fields


class VersionMetaSerializer(serializers.Serializer):
    version = serializers.IntegerField()
    at = serializers.DateTimeField()
    score = serializers.FloatField(allow_null=True)
    by = PersonSerializer(allow_null=True)


class VersionSerializer(VersionMetaSerializer):
    values = serializers.JSONField()
    dynamicRows = serializers.JSONField()


class SubmissionSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    campaignId = serializers.IntegerField()
    period = serializers.CharField()
    orgId = serializers.IntegerField()
    regionId = serializers.IntegerField(help_text="Hisobot yaratilgan paytdagi hudud")
    templateId = serializers.IntegerField()
    templateCode = serializers.CharField()
    templateVersion = serializers.IntegerField()
    status = serializers.ChoiceField(choices=SubmissionStatus.choices)
    fill = StoredFillSerializer()
    findingCounts = FindingCountsSerializer(help_text="Oxirgi yuborishda qotirilgan topilmalar soni")
    frozenScore = serializers.FloatField(allow_null=True, help_text="Qotirilgan ball (qaytarilganlik jarimasisiz)")
    lateDays = serializers.IntegerField(allow_null=True)
    returnCount = serializers.IntegerField()
    firstSubmittedAt = serializers.DateTimeField(allow_null=True)
    submittedAt = serializers.DateTimeField(allow_null=True)
    acceptedAt = serializers.DateTimeField(allow_null=True)
    deadline = serializers.DateTimeField(help_text="Tashkilotning amaldagi muddati")
    openComments = serializers.IntegerField(help_text="Hal qilinmagan boshqaruvchi izohlari")
    attachmentCount = serializers.IntegerField()
    createdAt = serializers.DateTimeField()
    updatedAt = serializers.DateTimeField()
    version = serializers.IntegerField(help_text="Optimistik qulf")


class SubmissionSerializer(SubmissionSummarySerializer):
    values = serializers.JSONField()
    dynamicRows = serializers.JSONField()
    findings = FindingSerializer(many=True, help_text="Oxirgi yuborishda qotirilgan topilmalar")
    score = ScoreBreakdownSerializer(allow_null=True)
    comments = CommentSerializer(many=True)
    attachments = AttachmentSerializer(many=True)
    justifications = JustificationSerializer(many=True)
    history = EventSerializer(many=True)
    versions = VersionMetaSerializer(many=True)
    editable = serializers.BooleanField(help_text="So'rov egasi shu hisobotni hozir tahrirlay oladi")


class SubmissionListSerializer(serializers.Serializer):
    results = SubmissionSummarySerializer(many=True)
    nextAfter = serializers.IntegerField(allow_null=True, help_text="Keyingi sahifa uchun `after`; null — oxirgi sahifa")


class SubmitResultSerializer(serializers.Serializer):
    results = SubmissionSerializer(many=True)


class JustificationStateSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    findingKey = serializers.CharField()
    status = serializers.ChoiceField(choices=JustificationStatus.choices)
    state = serializers.CharField(help_text="pending, accepted, rejected, stale (qiymat o'zgargan) yoki orphan (topilma yo'q)")


class ProblemSerializer(serializers.Serializer):
    code = serializers.CharField(help_text="not_editable, campaign_closed, campaign_not_open, empty, blockers")
    message = serializers.CharField()


class ValidateResultSerializer(serializers.Serializer):
    submissionId = serializers.IntegerField()
    status = serializers.ChoiceField(choices=SubmissionStatus.choices)
    templateCode = serializers.CharField()
    findings = FindingSerializer(many=True)
    score = ScoreBreakdownSerializer()
    impacts = ImpactsSerializer()
    counts = FindingCountsSerializer()
    ruleErrors = RuleErrorSerializer(many=True)
    fill = FillSerializer()
    resolved = serializers.JSONField(required=False)
    pyramid = serializers.JSONField(required=False)
    justifications = JustificationStateSerializer(many=True)
    canSubmit = serializers.BooleanField()
    problems = ProblemSerializer(many=True)
    engine = EngineInfoSerializer()


class ResultPartSerializer(serializers.Serializer):
    code = serializers.CharField()
    weight = serializers.FloatField()
    submissionId = serializers.IntegerField()
    status = serializers.ChoiceField(choices=SubmissionStatus.choices)
    score = serializers.FloatField(allow_null=True)
    findings = serializers.IntegerField()
    errors = serializers.IntegerField()
    warnings = serializers.IntegerField()
    blockers = serializers.IntegerField()


class ScorePartSerializer(serializers.Serializer):
    code = serializers.CharField()
    score = serializers.FloatField(allow_null=True)
    weight = serializers.FloatField()


class OrgScoreSerializer(serializers.Serializer):
    weighted = serializers.FloatField()
    latePenalty = serializers.FloatField()
    returnPenalty = serializers.FloatField()
    total = serializers.FloatField()
    parts = ScorePartSerializer(many=True)


class OrgResultSerializer(serializers.Serializer):
    campaignId = serializers.IntegerField()
    orgId = serializers.IntegerField()
    parts = ResultPartSerializer(many=True)
    score = OrgScoreSerializer(allow_null=True)
    lateDays = serializers.IntegerField()
    returnCount = serializers.IntegerField()
    submitted = serializers.IntegerField()
    total = serializers.IntegerField()
    onTime = serializers.IntegerField()
    completeness = serializers.FloatField()


def strict_form_keys(data: Any, allowed: tuple[str, ...]) -> None:
    """`multipart/form-data` so'rovida noma'lum maydon — 400."""
    unknown = [key for key in data if key not in allowed]
    if unknown:
        raise serializers.ValidationError({str(key): ["Noma'lum maydon"] for key in unknown})
