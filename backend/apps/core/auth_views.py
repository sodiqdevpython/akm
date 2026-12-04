"""Kirish, chiqish, joriy sessiya va rol tanlash: `/api/auth/*`.

Kirish — login va parol (argon2). Muvaffaqiyatli kirganda httpOnly sessiya cookie'si o'rnatiladi (8 soat mutlaq,
30 daqiqa faoliyatsizlik — `apps/core/sessions.py`). Bir nechta roli bor foydalanuvchi `POST /api/auth/role` orqali
rol tanlaydi; har bir so'rov tanlangan rol bilan tekshiriladi.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.middleware.csrf import get_token
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from . import audit, sessions, throttling
from .authentication import enforce_csrf
from .exceptions import LoginThrottled, RoleNotAssigned
from .models import normalize_login
from .net import client_ip
from .schema import NOT_AUTHENTICATED, VALIDATION_ERROR, error
from .scope import scope_for
from .serializers import LoginSerializer, RoleSerializer, SessionSerializer


class NoStoreMixin:
    """Foydalanuvchiga tegishli javoblar brauzer yoki proksi keshida saqlanmasin."""

    def finalize_response(self, request: Request, response: Response, *args: Any, **kwargs: Any) -> Response:
        response = super().finalize_response(request, response, *args, **kwargs)  # type: ignore[misc]
        response["Cache-Control"] = "no-store"
        return response


def session_payload(user: Any, session: Any) -> dict[str, Any]:
    role = sessions.role_of(user, session)
    expires_at, idle_expires_at = sessions.expiry(session)
    payload = {
        "user": user,
        "role": role,
        "scope": scope_for(user, role).as_dict() if role else None,
        "expiresAt": expires_at,
        "idleExpiresAt": idle_expires_at,
    }
    return SessionSerializer(payload).data


class LoginView(NoStoreMixin, APIView):
    """Login va parol bilan kirish.

    Xato sababi oshkor qilinmaydi (noto'g'ri parol, yo'q yoki faol bo'lmagan foydalanuvchi — bir xil 401).
    Urinishlar cheklangan: 10 daqiqada bitta login uchun 8 ta, bitta IP'dan 20 ta xato → 429 (`Retry-After`)."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="auth_login",
        tags=["auth"],
        request=LoginSerializer,
        responses={
            200: SessionSerializer,
            400: VALIDATION_ERROR,
            401: error("Login yoki parol noto'g'ri (`authentication_failed`)"),
            403: error("CSRF tekshiruvidan o'tmadi (`csrf_failed`)"),
            429: error("Urinishlar juda ko'p (`throttled`); `Retry-After` sarlavhasi — soniyalarda"),
        },
    )
    def post(self, request: Request) -> Response:
        enforce_csrf(request)
        ser = LoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        login = normalize_login(ser.validated_data["login"])
        ip = client_ip(request)

        wait = throttling.blocked_seconds(login, ip)
        if wait:
            raise LoginThrottled(wait)

        user = authenticate(request._request, username=login, password=ser.validated_data["password"])
        if user is None:
            throttling.record_failure(login, ip)
            # jurnalga faqat mavjud foydalanuvchi yoziladi: noma'lum login matni saqlanmaydi (unga parol yozib
            # yuborilgan bo'lishi mumkin)
            known = get_user_model().objects.filter(login=login).first()
            audit.record("auth.login_failed", request=request, obj=known)
            raise AuthenticationFailed()

        # Har bir kirish — yangi sessiya: shu brauzerdagi oldingi sessiya (o'sha foydalanuvchiniki bo'lsa ham) yopiladi,
        # shunda eski cookie nusxasi qayta kirish bilan uzaymaydi.
        request.session.flush()
        auth_login(request._request, user)
        sessions.start(request._request, user, remember=bool(ser.validated_data.get("remember")))
        now = timezone.now()
        # queryset orqali: kirish — profil o'zgarishi emas (versiya oshmaydi)
        get_user_model().objects.filter(pk=user.pk).update(last_login=now)
        user.last_login = now
        audit.record("auth.login", request=request, actor=user, role=sessions.role_of(user, request.session) or "", obj=user)
        return Response(session_payload(user, request.session))


class LogoutView(NoStoreMixin, APIView):
    """Chiqish: sessiya bazadan o'chiriladi, cookie tozalanadi. Sessiya bo'lmasa ham 204."""

    permission_classes = [AllowAny]

    @extend_schema(operation_id="auth_logout", tags=["auth"], request=None, responses={204: OpenApiResponse(description="Chiqildi")})
    def post(self, request: Request) -> Response:
        if request.user.is_authenticated:
            audit.record("auth.logout", request=request, obj=request.user)
            auth_logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(NoStoreMixin, APIView):
    """Joriy foydalanuvchi, tanlangan rol, qamrov va sessiya muddatlari.

    Javob (401 bo'lsa ham) `akm_csrftoken` cookie'sini o'rnatadi — frontend ilovani shu so'rov bilan boshlaydi."""

    permission_classes = [AllowAny]

    @extend_schema(operation_id="auth_me", tags=["auth"], responses={200: SessionSerializer, 401: NOT_AUTHENTICATED})
    def get(self, request: Request) -> Response:
        get_token(request._request)
        if not request.user.is_authenticated:
            raise NotAuthenticated()
        return Response(session_payload(request.user, request.session))


class RoleView(NoStoreMixin, APIView):
    """Rol tanlash yoki almashtirish (faqat foydalanuvchiga berilgan rollardan)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="auth_role",
        tags=["auth"],
        request=RoleSerializer,
        responses={
            200: SessionSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: error("Bu rol sizga berilmagan (`role_not_assigned`)"),
        },
    )
    def post(self, request: Request) -> Response:
        ser = RoleSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        role = ser.validated_data["role"]
        if not request.user.has_role(role):
            raise RoleNotAssigned()
        previous = sessions.current_role(request)
        sessions.select_role(request, role)
        if role != previous:
            audit.record("auth.role", request=request, role=role, obj=request.user, before={"role": previous}, after={"role": role})
        return Response(session_payload(request.user, request.session))
