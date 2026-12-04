"""Autentifikatsiya qatlami (DRF). Hozir — sessiya cookie'si (login + parol bilan ochiladi).

E-IMZO, SMS va OneID keyin shu qatlamga qo'shiladi (yangi kirish usuli sessiyani xuddi shunday ochadi yoki yangi
`authentication class` qo'shiladi) — view'lar va ruxsatlar o'zgarmaydi.
"""

from __future__ import annotations

import logging

from rest_framework import authentication, exceptions
from rest_framework.request import Request

from .exceptions import CsrfFailed

logger = logging.getLogger(__name__)


class SessionAuthentication(authentication.SessionAuthentication):
    """Django sessiyasi bo'yicha foydalanuvchi. Muddat (8 soat / 30 daqiqa) — `SessionLifetimeMiddleware` da.

    Tizimga kirgan foydalanuvchining o'zgartiruvchi so'rovlarida (POST, PATCH …) CSRF tokeni tekshiriladi."""

    def authenticate_header(self, request: Request) -> str:
        # tizimga kirilmagan bo'lsa 403 emas, 401 qaytsin (frontend kirish sahifasiga yo'naltiradi)
        return "Session"

    def enforce_csrf(self, request: Request) -> None:
        try:
            super().enforce_csrf(request)
        except exceptions.PermissionDenied as e:
            logger.warning("CSRF rad etildi (%s %s): %s", request.method, request.path, e.detail)
            raise CsrfFailed() from None


def enforce_csrf(request: Request) -> None:
    """Tizimga kirmagan mijoz uchun ham CSRF tekshiruvi (kirish endpointi: «login CSRF» hujumiga qarshi)."""
    SessionAuthentication().enforce_csrf(request)
