"""`/api/passports/…` — hudud (viloyat, tuman) va AKM pasportlari (docs/passport-spec.md 4-bo'lim)."""

from __future__ import annotations

from typing import Any, ClassVar

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.auth_views import NoStoreMixin
from apps.core.models import Role
from apps.core.permissions import current_scope
from apps.organizations import confirmation

from . import services
from .serializers import PassportPatchSerializer

TAG = "passports"
READERS = (Role.MANAGER, Role.LEADER)


class PassportRegionListView(NoStoreMixin, APIView):
    allowed_roles = {"GET": READERS}

    @extend_schema(operation_id="passports_regions", tags=[TAG], responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        """Viloyatlar (asosiy ko'rsatkichlari bilan) va qidiruv uchun barcha faol AKMlar."""
        return Response(services.regions_payload())


class PassportView(NoStoreMixin, APIView):
    kind: ClassVar[str]

    def get(self, request: Request, pk: int) -> Response:
        return Response(services.payload(self.kind, pk, current_scope(request)))

    def patch(self, request: Request, pk: int) -> Response:
        scope = current_scope(request)
        services.ensure_exists(self.kind, pk)
        if self.kind == services.ORGANIZATION:
            confirmation.authorize(scope, pk)
        body = PassportPatchSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        if self.kind == services.ORGANIZATION:
            confirmation.require(scope, pk, body.validated_data.get("confirmed"))
        services.edit(request, scope, self.kind, pk, body.validated_data["version"], body.validated_data["values"])
        return Response(services.payload(self.kind, pk, scope))


def _schema(name: str, what: str) -> Any:
    common: dict[str, Any] = {"tags": [TAG], "responses": {200: OpenApiTypes.OBJECT}}
    return extend_schema_view(
        get=extend_schema(operation_id=f"passports_{name}", description=f"{what} pasporti: bloklar, AKMlar, koordinatalar.", **common),
        patch=extend_schema(
            operation_id=f"passports_{name}_update",
            description=f"{what} pasportini tahrirlash (faqat yuborilgan maydonlar; `null` — avtomatik qiymatga qaytadi).",
            request=PassportPatchSerializer,
            **common,
        ),
    )


@_schema("region", "Viloyat")
class RegionPassportView(PassportView):
    kind = services.REGION
    allowed_roles = {"GET": None, "PATCH": (Role.MANAGER,)}


@_schema("district", "Tuman (shahar)")
class DistrictPassportView(PassportView):
    kind = services.DISTRICT
    allowed_roles = {"GET": None, "PATCH": (Role.MANAGER,)}


@_schema("organization", "AKM")
class OrganizationPassportView(PassportView):
    kind = services.ORGANIZATION
    allowed_roles = {"GET": None, "PATCH": (Role.AKM, Role.MANAGER)}
