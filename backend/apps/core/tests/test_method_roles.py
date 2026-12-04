"""`HasRole`: bitta yo'ldagi har xil usullarga har xil rollar; holat to'qnashuvi xatosi (409 `invalid_state`).

Spetsifikatsiya: DRF-BACKEND-REJA.md 2.3 (ruxsatlar jadvali: masalan tashkilotlar ro'yxatini hamma o'qiydi, yaratish —
faqat boshqaruvchi: bitta yo'l `/api/organizations`, ikki usul), 5-bo'lim (holatga mos kelmagan amal bajarilmaydi).
"""

from __future__ import annotations

import pytest
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from apps.core.exceptions import StateConflict, exception_handler
from apps.core.models import Role
from apps.core.permissions import HasRole

from .utils import create_user


class Library(APIView):
    """GET — istalgan rol; POST — faqat boshqaruvchi; DELETE handler'i bor, lekin ro'yxatga kiritilmagan."""

    permission_classes = [HasRole]
    allowed_roles = {"GET": None, "POST": (Role.MANAGER,)}

    def get(self, request):
        return Response({"ok": True})

    def post(self, request):
        return Response({"ok": True}, status=201)

    def delete(self, request):
        return Response(status=204)


def call(method: str, role: str) -> int:
    request = getattr(APIRequestFactory(), method)("/x")
    request.session = {}
    force_authenticate(request, user=create_user("kimdir", [role]))
    return Library.as_view()(request).status_code


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("method", "role", "status"),
    [
        ("get", "akm", 200),
        ("get", "leader", 200),
        ("get", "manager", 200),
        ("head", "akm", 200),  # HEAD — GET bilan bir xil
        ("post", "manager", 201),
        ("post", "akm", 403),
        ("post", "leader", 403),
        # handler bor, lekin rollar ro'yxatida yo'q — yopiq (unutilgan usul ochilib qolmasin)
        ("delete", "manager", 403),
        # handler ham yo'q — DRF odatdagidek 405 qaytaradi
        ("put", "manager", 405),
        ("patch", "akm", 405),
    ],
)
def test_roles_per_method(method: str, role: str, status: int) -> None:
    assert call(method, role) == status


def test_state_conflict_is_409_with_its_own_code_and_message() -> None:
    response = exception_handler(StateConflict("Tashkilot allaqachon arxivlangan"), {})
    assert response is not None
    assert response.status_code == 409
    assert response.data == {"detail": "Tashkilot allaqachon arxivlangan", "code": "invalid_state"}
    # optimistik qulf to'qnashuvidan (`conflict`) farq qiladi
    assert exception_handler(StateConflict(), {}).data["code"] == "invalid_state"
