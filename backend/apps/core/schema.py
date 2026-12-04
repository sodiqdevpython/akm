"""OpenAPI (drf-spectacular) kengaytmalari. `CoreConfig.ready()` da yuklanadi."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.utils import OpenApiResponse
from rest_framework import serializers


class SessionScheme(OpenApiAuthenticationExtension):
    target_class = "apps.core.authentication.SessionAuthentication"
    name = "cookieAuth"

    def get_security_definition(self, auto_schema: Any) -> dict[str, str]:
        return {"type": "apiKey", "in": "cookie", "name": settings.SESSION_COOKIE_NAME}


class ErrorSerializer(serializers.Serializer):
    """Yagona xato formati (`apps/core/exceptions.py`)."""

    detail = serializers.CharField(help_text="O'qiladigan xabar (o'zbekcha)")
    code = serializers.CharField(help_text="Mashina o'qiydigan kod: validation_error, not_authenticated, permission_denied …")
    errors = serializers.DictField(required=False, help_text="Faqat 400 da: maydon → xabarlar")


def error(description: str) -> OpenApiResponse:
    return OpenApiResponse(response=ErrorSerializer, description=description)


NOT_AUTHENTICATED = error("Tizimga kirilmagan (`not_authenticated`) yoki sessiya muddati tugagan (`session_expired`)")
VALIDATION_ERROR = error("Ma'lumotlar noto'g'ri (`validation_error`)")
