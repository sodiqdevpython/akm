"""`core` so'rov va javob sxemalari. JSON maydon nomlari — camelCase (frontend turlari bilan bir xil)."""

from __future__ import annotations

import math
from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework.utils.formatting import lazy_format

from .models import Role

_MESSAGES = {
    "required": "Bu maydon majburiy",
    "null": "Bu maydon bo'sh (null) bo'lishi mumkin emas",
    "blank": "Bu maydon bo'sh bo'lishi mumkin emas",
    "invalid": "Qiymat noto'g'ri",
    "not_a_list": "Ro'yxat bo'lishi kerak",
    "not_a_dict": "Obyekt bo'lishi kerak",
    "empty": "Bo'sh bo'lishi mumkin emas",
    "invalid_choice": "«{input}» — noto'g'ri tanlov",
    "min_value": "Qiymat {min_value} dan kichik bo'lmasligi kerak",
    "max_value": "Qiymat {max_value} dan katta bo'lmasligi kerak",
    "max_length": "Uzunligi {max_length} belgidan oshmasligi kerak",
    "min_length": "Uzunligi kamida {min_length} belgi bo'lishi kerak",
    "max_string_length": "Qiymat juda uzun",
}


class UzSerializer(serializers.Serializer):
    """Standart xato matnlari o'zbek tilida (barcha modullarning so'rov serializerlari shundan meros oladi)."""

    default_error_messages = {"invalid": "Obyekt kutilgan edi, boshqa turdagi qiymat keldi"}

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            _translate(field)


def _translate(field: serializers.Field) -> None:
    for key, text in _MESSAGES.items():
        if key in field.error_messages:
            field.error_messages[key] = text
    # uzunlik/chegara tekshiruvlari maydon yaratilganda validator sifatida qo'shiladi (matni o'sha paytda olinadi),
    # shuning uchun ularning matni alohida almashtiriladi
    for validator in getattr(field, "validators", []):
        code = getattr(validator, "code", None)
        message = getattr(validator, "message", None)
        if code in _MESSAGES and isinstance(message, lazy_format):
            validator.message = lazy_format(_MESSAGES[code], *message.args, **message.kwargs)
    child = getattr(field, "child", None)
    if child is not None:
        _translate(child)


@extend_schema_field(OpenApiTypes.NUMBER)
class NumberField(serializers.Field):
    """JSON soni — qat'iy: matn (`"5"`) va mantiqiy qiymat (`true`) qabul qilinmaydi, cheksiz/NaN ham.

    DRF `FloatField` dan farqi: qiymat o'zgartirilmaydi (butun son butunligicha qoladi: `5` → `5`, `5.0` emas) —
    ball sozlamalari saqlanganidek qaytadi va dvigatelga aynan shu ko'rinishda boradi."""

    default_error_messages = {
        "not_a_number": "Son bo'lishi kerak",
        "too_small": "Qiymat {min_value} dan kichik bo'lmasligi kerak",
        "not_positive": "Qiymat 0 dan katta bo'lishi kerak",
    }
    #: bundan katta son ma'noga ega emas (va float aniqligidan chiqib ketadi)
    LIMIT = 10**15

    def __init__(self, *, min_value: float | None = None, positive: bool = False, **kwargs: Any) -> None:
        self.min_value = min_value
        self.positive = positive
        super().__init__(**kwargs)

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, bool) or not isinstance(data, (int, float)):
            self.fail("not_a_number")
        if (isinstance(data, float) and not math.isfinite(data)) or abs(data) > self.LIMIT:
            self.fail("not_a_number")
        if self.positive and data <= 0:
            self.fail("not_positive")
        if self.min_value is not None and data < self.min_value:
            self.fail("too_small", min_value=self.min_value)
        return data

    def to_representation(self, value: Any) -> Any:
        return value


# ───────────── kirish ─────────────


class LoginSerializer(UzSerializer):
    login = serializers.CharField(max_length=150, help_text="Login (katta-kichik harf farqlanmaydi)")
    password = serializers.CharField(max_length=256, trim_whitespace=False, write_only=True, style={"input_type": "password"})
    remember = serializers.BooleanField(
        required=False, default=False, help_text="«Meni eslab qol»: sessiya 8 soat / 30 daqiqa o'rniga uzoq (standart 7 kun)"
    )


class RoleSerializer(UzSerializer):
    role = serializers.ChoiceField(choices=Role.choices, help_text="Foydalanuvchiga berilgan rollardan biri")


class UserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    login = serializers.CharField()
    fullName = serializers.CharField(source="full_name")
    position = serializers.CharField()
    phone = serializers.CharField()
    roles = serializers.ListField(child=serializers.ChoiceField(choices=Role.choices))
    orgId = serializers.SerializerMethodField(help_text="Foydalanuvchi tashkiloti (AKM); boshqaruvchi va rahbarda null")

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_orgId(self, user: Any) -> Any:
        return getattr(user, "organization_id", None)


class ScopeSerializer(serializers.Serializer):
    unrestricted = serializers.BooleanField(help_text="true — barcha tashkilotlar (boshqaruvchi, rahbar)")
    orgId = serializers.IntegerField(allow_null=True, help_text="AKM foydalanuvchining o'z tashkiloti")
    orgIds = serializers.ListField(child=serializers.IntegerField(), help_text="Hisobotlari ko'rinadigan tashkilotlar")


class SessionSerializer(serializers.Serializer):
    """Joriy sessiya: foydalanuvchi, tanlangan rol, qamrov va muddatlar."""

    user = UserSerializer()
    role = serializers.ChoiceField(choices=Role.choices, allow_null=True, help_text="Tanlangan rol; null — hali tanlanmagan")
    scope = ScopeSerializer(allow_null=True, help_text="Tanlangan rol bo'yicha qamrov; rol tanlanmagan bo'lsa null")
    expiresAt = serializers.DateTimeField(help_text="Sessiyaning mutlaq muddati (kirishdan 8 soat keyin)")
    idleExpiresAt = serializers.DateTimeField(help_text="Faoliyatsizlik bo'yicha muddat (oxirgi faol so'rovdan 30 daqiqa keyin)")


# ───────────── audit ─────────────


class AuditQuerySerializer(UzSerializer):
    limit = serializers.IntegerField(required=False, default=50, min_value=1, max_value=200, help_text="Sahifa hajmi (1–200)")
    before = serializers.IntegerField(required=False, min_value=1, help_text="Shu id'dan eski yozuvlar (oldingi javobdagi nextBefore)")
    action = serializers.CharField(required=False, max_length=100, help_text="Amal, masalan auth.login")
    actorId = serializers.IntegerField(required=False, min_value=1, help_text="Amalni bajargan foydalanuvchi")
    objectType = serializers.CharField(required=False, max_length=100, help_text="Obyekt turi, masalan core.user")
    objectId = serializers.CharField(required=False, max_length=100)


class AuditActorSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    login = serializers.CharField()
    fullName = serializers.CharField(source="full_name")


class AuditEntrySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    createdAt = serializers.DateTimeField(source="created_at")
    actor = AuditActorSerializer(allow_null=True, help_text="null — tizim yoki tizimga kirmagan mijoz")
    role = serializers.CharField(help_text="Amal paytidagi rol (bo'sh bo'lishi mumkin)")
    action = serializers.CharField()
    objectType = serializers.CharField(source="object_type")
    objectId = serializers.CharField(source="object_id")
    before = serializers.JSONField(allow_null=True)
    after = serializers.JSONField(allow_null=True)
    ip = serializers.CharField(allow_null=True)


class AuditPageSerializer(serializers.Serializer):
    results = AuditEntrySerializer(many=True)
    nextBefore = serializers.IntegerField(allow_null=True, help_text="Keyingi sahifa uchun `before`; null — oxirgi sahifa")
