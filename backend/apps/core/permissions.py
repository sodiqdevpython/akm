"""Ruxsatlar: rol bo'yicha. Qamrov (qaysi tashkilot) — `apps.core.scope.scope_for`.

Standart ruxsat (`REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"]`) — `HasRole`: yangi endpoint o'zi boshqacha
yozmaguncha faqat tizimga kirgan va rol tanlagan foydalanuvchiga ochiq.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from rest_framework.permissions import BasePermission
from rest_framework.request import Request

if TYPE_CHECKING:  # `rest_framework.views` shu modulni standart ruxsat sifatida yuklaydi — aylanma import bo'lmasin
    from rest_framework.views import APIView

from .exceptions import RoleRequired
from .scope import Scope, scope_for
from .sessions import current_role


class HasRole(BasePermission):
    """Tizimga kirgan va rol tanlagan foydalanuvchi. View `allowed_roles` bersa — faqat o'sha rollar.

        class AuditListView(APIView):
            allowed_roles = (Role.MANAGER,)

    Bitta yo'lda usullar har xil rollarga ochiq bo'lsa — lug'at (None — istalgan rol):

        class OrganizationListView(APIView):
            allowed_roles = {"GET": None, "POST": (Role.MANAGER,)}

    Lug'atda yo'q usul: view'da shunday handler bo'lsa — yopiq (unutilgan usul ochilib qolmasin), bo'lmasa DRF 405 qaytaradi.

    Javoblar: kirilmagan — 401; rol tanlanmagan — 403 `role_required`; rol to'g'ri kelmasa — 403 `permission_denied`.
    Tekshiruv har so'rovda TANLANGAN rol bo'yicha (foydalanuvchining boshqa rollari hisobga olinmaydi)."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        role = current_role(request)
        if role is None:
            raise RoleRequired()
        allowed: Any = getattr(view, "allowed_roles", None)
        if isinstance(allowed, Mapping):
            method = "GET" if request.method == "HEAD" else str(request.method)
            if method not in allowed:
                return getattr(view, method.lower(), None) is None
            allowed = allowed[method]
        return allowed is None or role in allowed


def current_scope(request: Request) -> Scope:
    """Joriy so'rovning qamrovi. Rol tanlanmagan bo'lsa — `RoleRequired` (403)."""
    role = current_role(request)
    if role is None:
        raise RoleRequired()
    return scope_for(request.user, role)
