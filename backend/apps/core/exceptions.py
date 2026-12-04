"""Yagona xato formati — barcha javoblar JSON va o'zbek tilida (lotin).

    {"detail": "O'qiladigan xabar", "code": "validation_error", "errors": {"maydon": ["…"]}}

`errors` faqat tekshiruv xatolarida (400) bo'ladi.

Holat kodlari: 400 — noto'g'ri ma'lumot; 401 — tizimga kirilmagan yoki sessiya tugagan; 403 — ruxsat yo'q
(`permission_denied`, `role_required`, `role_not_assigned`, `csrf_failed`); 404; 409 — bir vaqtda o'zgartirish
(`conflict`), amal obyekt holatiga to'g'ri kelmaydi (`invalid_state`) yoki alohida tasdiq kerak
(`confirmation_required`); 429 — urinishlar/so'rovlar juda ko'p
(`throttled`, `Retry-After` sarlavhasi bilan).
"""

from __future__ import annotations

import logging
import math
from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404, HttpRequest, JsonResponse
from rest_framework import exceptions, status
from rest_framework.response import Response

logger = logging.getLogger(__name__)

_MESSAGES: dict[type, str] = {
    exceptions.ParseError: "So'rov tanasi JSON formatida emas",
    exceptions.NotAuthenticated: "Tizimga kirilmagan",
    exceptions.AuthenticationFailed: "Login yoki parol noto'g'ri",
    exceptions.PermissionDenied: "Bu amal uchun ruxsat yo'q",
    exceptions.NotFound: "Topilmadi",
    exceptions.MethodNotAllowed: "Bu so'rov usuli ruxsat etilmagan",
    exceptions.NotAcceptable: "So'ralgan javob formati qo'llab-quvvatlanmaydi",
    exceptions.UnsupportedMediaType: "So'rov formati qo'llab-quvvatlanmaydi (application/json kerak)",
}


SESSION_EXPIRED = "Sessiya muddati tugadi. Qaytadan kiring"


class VersionConflict(exceptions.APIException):
    """Optimistik qulf: yozuv mijoz o'qigandan keyin boshqa birov tomonidan o'zgartirilgan."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Ma'lumot boshqa foydalanuvchi tomonidan o'zgartirilgan. Sahifani yangilab, qayta urinib ko'ring"
    default_code = "conflict"


class StateConflict(exceptions.APIException):
    """Amal obyektning joriy holatiga to'g'ri kelmaydi (masalan: qaror allaqachon berilgan; ostida faol tumanlari bor
    tashkilotni arxivlash). Optimistik qulfdan (`conflict`) farqi: qayta o'qib urinish yordam bermaydi."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Amalni hozirgi holatda bajarib bo'lmaydi"
    default_code = "invalid_state"


class ConfirmationRequired(exceptions.APIException):
    """Amal xavfli oqibatga ega va so'rovda aniq tasdiq yo'q (masalan: uzaytirilgan muddati tugamagan tashkilotlari bor
    e'lonni yopish). Mijoz foydalanuvchidan tasdiq olib, so'rovni tasdiq bayrog'i bilan qayta yuboradi."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Bu amal alohida tasdiq talab qiladi"
    default_code = "confirmation_required"


class RoleRequired(exceptions.PermissionDenied):
    """Bir nechta roli bor foydalanuvchi hali rol tanlamagan."""

    default_detail = "Avval rolni tanlang"
    default_code = "role_required"


class RoleNotAssigned(exceptions.PermissionDenied):
    default_detail = "Bu rol sizga berilmagan"
    default_code = "role_not_assigned"


class CsrfFailed(exceptions.PermissionDenied):
    default_detail = "CSRF tekshiruvidan o'tmadi. Sahifani yangilab, qayta urinib ko'ring"
    default_code = "csrf_failed"


class LoginThrottled(exceptions.APIException):
    """Kirish urinishlari chegarasi to'ldi. `wait` — soniyalar (javobda `Retry-After`)."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_code = "throttled"

    def __init__(self, wait: int) -> None:
        self.wait = wait
        super().__init__(f"Urinishlar juda ko'p. {max(1, math.ceil(wait / 60))} daqiqadan keyin qayta urinib ko'ring")


def _first_message(data: Any) -> str | None:
    """Ichma-ich xatolar tuzilmasidan birinchi matnni topadi (umumiy `detail` uchun)."""
    if isinstance(data, str):
        return data
    if isinstance(data, list):
        for x in data:
            m = _first_message(x)
            if m:
                return m
    if isinstance(data, dict):
        for x in data.values():
            m = _first_message(x)
            if m:
                return m
    return None


def exception_handler(exc: Exception, context: dict) -> Response | None:
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    # Bu yerda import qilinadi: `rest_framework.views` yuklanayotganda standart autentifikatsiya sinfi
    # (apps.core.authentication) shu modulni import qiladi — modul boshida import qilinsa aylanma bog'liqlik bo'ladi.
    from rest_framework.views import exception_handler as drf_exception_handler

    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # kutilmagan xato → 500 (server_error); tafsilot mijozga chiqmaydi

    if isinstance(exc, exceptions.ValidationError):
        errors = response.data
        if isinstance(errors, list):
            errors = {"non_field_errors": errors}
        response.data = {
            "detail": _first_message(errors) or "Ma'lumotlar noto'g'ri",
            "code": "validation_error",
            "errors": errors,
        }
        return response

    if isinstance(exc, exceptions.Throttled):
        wait = f" {int(exc.wait) + 1} soniyadan keyin urinib ko'ring." if exc.wait else ""
        detail = f"So'rovlar juda ko'p.{wait}"
    elif isinstance(exc, exceptions.UnsupportedMediaType):
        # endpoint qaysi formatni kutishi view'dan olinadi (fayl yuklash — multipart/form-data, qolganlari — JSON)
        expected = ", ".join(str(p.media_type) for p in getattr(context.get("view"), "parser_classes", None) or [])
        detail = f"So'rov formati qo'llab-quvvatlanmaydi ({expected or 'application/json'} kerak)"
    else:
        detail = _MESSAGES.get(type(exc)) or str(getattr(exc, "detail", "")) or "Xatolik yuz berdi"
    code = getattr(exc, "default_code", "error")
    if type(exc) is exceptions.NotAuthenticated and _session_expired(context):
        # cookie bor edi, lekin sessiya muddati o'tgan (yoki yaroqsiz) — mijoz kirish sahifasiga yo'naltiradi
        detail, code = SESSION_EXPIRED, "session_expired"
    # ayrim xatolar tuzilgan tafsilot bilan keladi (masalan yuborishdagi `problems`) — `exc.extra` javobga qo'shiladi
    extra = getattr(exc, "extra", None)
    response.data = {"detail": detail, "code": code, **(extra if isinstance(extra, dict) else {})}
    return response


def _session_expired(context: dict) -> bool:
    request = context.get("request")
    return bool(getattr(getattr(request, "_request", request), "akm_session_expired", False))


def csrf_failure(request: HttpRequest, reason: str = "") -> JsonResponse:
    """DRF'dan tashqaridagi view'lar uchun (CSRF_FAILURE_VIEW). DRF view'larida — `CsrfFailed`."""
    return JsonResponse({"detail": CsrfFailed.default_detail, "code": CsrfFailed.default_code}, status=status.HTTP_403_FORBIDDEN)


def not_found(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    return JsonResponse({"detail": "Topilmadi", "code": "not_found"}, status=status.HTTP_404_NOT_FOUND)


def server_error(request: HttpRequest) -> JsonResponse:
    return JsonResponse(
        {"detail": "Serverda kutilmagan xatolik yuz berdi", "code": "server_error"},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
