"""Global ball sozlamalari API'si: `/api/settings/scoring` (docs/campaigns-spec.md, 4-bo'lim).

O'qish — barcha rollarga (jonli ball hisobi va «Qoidalar va ball» sahifasi uchun); o'zgartirish — faqat boshqaruvchi.
Mantiq — `scoring_settings.py`.
"""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.auth_views import NoStoreMixin
from apps.core.models import Role
from apps.core.schema import NOT_AUTHENTICATED, VALIDATION_ERROR, error

from . import scoring_settings
from .serializers import ScoringSettingsSerializer, ScoringSettingsWriteSerializer

TAG = "settings"


class ScoringSettingsView(NoStoreMixin, APIView):
    """Global ball sozlamalari: jarimalar, cheklovlar, shakl vaznlari, sifat indeksi ulushlari."""

    allowed_roles = {"GET": None, "PUT": (Role.MANAGER,)}

    @extend_schema(
        operation_id="settings_scoring_retrieve",
        tags=[TAG],
        description=(
            "Joriy global ball sozlamalari (frontend `ScoringSettings`) + `version`. Bazada yozuv bo'lmasa, seed qiymatlari bilan "
            "yaratiladi. E'lon qilingan e'lon bu qiymatlarni emas, o'zining `scoringSnapshot` ini ishlatadi."
        ),
        responses={200: ScoringSettingsSerializer, 401: NOT_AUTHENTICATED, 403: error("Rol tanlanmagan (`role_required`)")},
    )
    def get(self, request: Request) -> Response:
        return Response(scoring_settings.payload())

    @extend_schema(
        operation_id="settings_scoring_update",
        tags=[TAG],
        description=(
            "Sozlamalarni to'liq almashtiradi (barcha kalitlar majburiy). Qoidalar: manfiy qiymat yo'q; sifat indeksi ulushlari "
            "yig'indisi 1 (±0.001); e'lon qilingan shakllar vaznlari yig'indisi 0 dan katta. `version` — mijoz o'qigan qiymat "
            "(mos kelmasa `409 conflict`). O'zgarish faqat keyingi e'lon qilishlarga ta'sir qiladi — e'lon qilingan e'lonlarning "
            "`scoringSnapshot` i o'zgarmaydi. Faqat boshqaruvchi."
        ),
        request=ScoringSettingsWriteSerializer,
        responses={
            200: ScoringSettingsSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: error("Faqat boshqaruvchi (`permission_denied`) yoki rol tanlanmagan (`role_required`)"),
            409: error("Sozlamalar boshqa foydalanuvchi tomonidan o'zgartirilgan (`conflict`)"),
        },
    )
    def put(self, request: Request) -> Response:
        row = scoring_settings.update(request, request.data)
        return Response(scoring_settings.payload(row))
