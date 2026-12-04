"""Umumiy endpointlar: ildiz manzil va xizmat holati. Kirish — `auth_views.py`, audit — `audit_views.py`."""

from __future__ import annotations

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

import engine

from . import system_settings
from .auth_views import NoStoreMixin

SERVICE_VERSION = "0.4.0"


def database_status() -> str:
    """'ok' | 'error' | 'not_configured' (DATABASE_URL berilmagan)."""
    # DATABASES bo'sh bo'lsa Django o'zi "dummy" backend qo'yadi
    default = settings.DATABASES.get("default") or {}
    if default.get("ENGINE", "django.db.backends.dummy").endswith(".dummy"):
        return "not_configured"
    from django.db import connection

    try:
        connection.ensure_connection()
        return "ok"
    except Exception:
        return "error"


class IndexView(APIView):
    """Ildiz manzil: xizmat nomi va foydali havolalar (brauzerda ochilganda yo'l ko'rsatadi)."""

    permission_classes = [AllowAny]
    throttle_classes: list = []

    @extend_schema(exclude=True)
    def get(self, request: Request) -> Response:
        return Response(
            {
                "service": "akm-backend",
                "version": SERVICE_VERSION,
                "health": "/api/health",
                "docs": "/api/docs",
                "schema": "/api/schema",
                "engine": "/api/engine/meta",
            }
        )


class HealthView(APIView):
    """Xizmat holati. Frontend shu orqali DRF backend ulanganini aniqlaydi."""

    permission_classes = [AllowAny]
    throttle_classes: list = []

    @extend_schema(
        operation_id="health",
        tags=["core"],
        responses=inline_serializer(
            "Health",
            {
                "status": serializers.CharField(),
                "service": serializers.CharField(),
                "version": serializers.CharField(),
                "engine": inline_serializer(
                    "HealthEngine",
                    {"version": serializers.CharField(), "ruleTypes": serializers.IntegerField(), "public": serializers.BooleanField()},
                ),
                "database": serializers.ChoiceField(choices=["not_configured", "ok", "error"]),
                "time": serializers.DateTimeField(),
            },
        ),
    )
    def get(self, request: Request) -> Response:
        return Response(
            {
                "status": "ok",
                "service": "akm-backend",
                "version": SERVICE_VERSION,
                "engine": {
                    "version": engine.__version__,
                    "ruleTypes": len(engine.RULE_TYPES),
                    "public": bool(settings.ENGINE_API_PUBLIC),
                },
                "database": database_status(),
                "time": timezone.localtime().isoformat(timespec="seconds"),
            }
        )


class SystemSettingsView(NoStoreMixin, APIView):
    """Tizim sozlamalari (faqat o'qish; o'zgartirish — Django admin `/admin/`, faqat boshqaruvchi)."""

    @extend_schema(
        operation_id="settings_system",
        tags=["settings"],
        responses={
            200: inline_serializer(
                "SystemSettings", fields={"validationEnabled": serializers.BooleanField(), "updatedAt": serializers.DateTimeField()}
            )
        },
    )
    def get(self, request: Request) -> Response:
        """`validationEnabled: false` — jadval tekshiruvi vaqtincha o'chirilgan: topilmalar chiqmaydi, xatolar yuborishni
        to'xtatmaydi (frontend brauzerdagi jonli tekshiruvni ham o'chiradi)."""
        return Response(system_settings.payload())
