from __future__ import annotations

from django.conf import settings
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView


class EnginePermission(BasePermission):
    """Dvigatel endpointlari holatsiz hisob qiladi (bazaga yozmaydi), lekin CPU sarflaydi.

    ENGINE_API_PUBLIC=True  — hammaga ochiq (dev/test);
    aks holda               — faqat tizimga kirgan foydalanuvchiga (sessiya: `apps.core.authentication`). Hisob holatsiz,
                              shuning uchun rol va qamrov talab qilinmaydi — istalgan rolli foydalanuvchi ishlata oladi.
    """

    message = "Bu amal uchun tizimga kirish kerak"

    def has_permission(self, request: Request, view: APIView) -> bool:
        if getattr(settings, "ENGINE_API_PUBLIC", False):
            return True
        user = getattr(request, "user", None)
        return bool(user is not None and getattr(user, "is_authenticated", False))


class EngineThrottle(SimpleRateThrottle):
    """Mijoz (foydalanuvchi yoki IP) bo'yicha so'rovlar cheklovi. Kesh — Django'ning ichki LocMemCache'i."""

    scope = "engine"

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            ident = f"u{user.pk}"
        else:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
