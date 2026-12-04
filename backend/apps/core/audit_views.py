"""Audit jurnalini o'qish: `GET /api/audit` — faqat boshqaruvchi. Yozish/o'zgartirish API'si yo'q."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .auth_views import NoStoreMixin
from .models import AuditLog, Role
from .permissions import HasRole
from .schema import NOT_AUTHENTICATED, VALIDATION_ERROR, error
from .serializers import AuditPageSerializer, AuditQuerySerializer


class AuditListView(NoStoreMixin, APIView):
    """Audit jurnali — yangi yozuvlar birinchi. Sahifalash: `limit` va `before` (oldingi javobdagi `nextBefore`)."""

    permission_classes = [HasRole]
    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="audit_list",
        tags=["audit"],
        parameters=[AuditQuerySerializer],
        responses={
            200: AuditPageSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: error("Faqat boshqaruvchi (`permission_denied`) yoki rol tanlanmagan (`role_required`)"),
        },
    )
    def get(self, request: Request) -> Response:
        query = AuditQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        q = query.validated_data
        limit = q["limit"]

        entries = AuditLog.objects.select_related("actor").order_by("-id")
        if "before" in q:
            entries = entries.filter(id__lt=q["before"])
        if "action" in q:
            entries = entries.filter(action=q["action"])
        if "actorId" in q:
            entries = entries.filter(actor_id=q["actorId"])
        if "objectType" in q:
            entries = entries.filter(object_type=q["objectType"])
        if "objectId" in q:
            entries = entries.filter(object_id=q["objectId"])

        rows = list(entries[: limit + 1])  # bitta ortiqcha — keyingi sahifa bor-yo'qligini bilish uchun
        page = rows[:limit]
        next_before = page[-1].id if len(rows) > limit else None
        return Response(AuditPageSerializer({"results": page, "nextBefore": next_before}).data)
