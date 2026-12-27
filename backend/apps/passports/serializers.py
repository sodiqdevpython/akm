from __future__ import annotations

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.serializers import UzSerializer
from apps.organizations.serializers import PatchMixin

from .catalog import FIELDS


@extend_schema_field(OpenApiTypes.OBJECT)
class PassportValuesField(serializers.Field):
    """`{maydon kaliti: son | true/false | null}` — har bir qiymat `services.edit` da maydon turi bo'yicha tekshiriladi."""

    default_error_messages = {"invalid": "Obyekt kutilgan", "empty": "O'zgarish yuborilmadi"}

    def to_internal_value(self, data: Any) -> dict[str, Any]:
        if not isinstance(data, dict) or len(data) > len(FIELDS) * 2:
            self.fail("invalid")
        if not data:
            self.fail("empty")
        return {str(key): value for key, value in data.items()}

    def to_representation(self, value: Any) -> Any:
        return value


class PassportPatchSerializer(PatchMixin, UzSerializer):
    always_required = ("version", "values")
    version = serializers.IntegerField(min_value=0, help_text="Mijoz o'qigan versiya; yozuv yo'q bo'lsa — 0")
    values = PassportValuesField(help_text="Faqat o'zgargan maydonlar; null — qo'lda kiritilgani olib tashlanadi")
    confirmed = serializers.BooleanField(help_text="AKM uchun majburiy: ma'lumotlar to'g'riligini tasdiqlayman")
