"""Analitika API'si: `/api/analytics/campaigns/<id>/…` — natijalar va reyting, yig'ma jadval, KPI, Excel eksport."""

from __future__ import annotations

from typing import Any

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import audit
from apps.core.auth_views import NoStoreMixin
from apps.core.models import Role
from apps.core.permissions import current_scope
from apps.core.serializers import UzSerializer
from apps.organizations.models import Organization, Region

from . import export, services

TAG = "analytics"


class FilterSerializer(UzSerializer):
    regionId = serializers.IntegerField(required=False, min_value=1)
    orgId = serializers.IntegerField(required=False, min_value=1)


def filters(request: Request) -> dict[str, Any]:
    query = FilterSerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    return {"region_id": query.validated_data.get("regionId"), "org_id": query.validated_data.get("orgId")}


class ResultsView(NoStoreMixin, APIView):
    allowed_roles = (Role.MANAGER, Role.LEADER)

    @extend_schema(operation_id="analytics_results", tags=[TAG], responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, pk: int) -> Response:
        """Tashkilotlar natijalari (ball, sifat indeksi, o'rin), hududlar kesimi. Ball va reyting AKMga berilmaydi — 403."""
        return Response(services.results(services.campaign_or_404(pk)))


class AggregateView(NoStoreMixin, APIView):
    @extend_schema(operation_id="analytics_aggregate", tags=[TAG], parameters=[FilterSerializer], responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, pk: int) -> Response:
        """Qabul qilingan hisobotlarning shakllar bo'yicha yig'indisi (qamrovdagi tashkilotlardan)."""
        items = services.aggregates(services.campaign_or_404(pk), current_scope(request), **filters(request))
        return Response({"campaignId": pk, "templates": [{k: v for k, v in item.items() if not k.startswith("_")} for item in items]})


class KpiView(NoStoreMixin, APIView):
    @extend_schema(operation_id="analytics_kpi", tags=[TAG], parameters=[FilterSerializer], responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, pk: int) -> Response:
        """20 ta KPI — qabul qilingan hisobotlar yig'indisidan."""
        return Response(services.kpis(services.campaign_or_404(pk), current_scope(request), **filters(request)))


class ExportView(NoStoreMixin, APIView):
    @extend_schema(
        operation_id="analytics_export",
        tags=[TAG],
        parameters=[FilterSerializer],
        responses={
            (200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"): OpenApiResponse(response=OpenApiTypes.BINARY)
        },
    )
    def get(self, request: Request, pk: int) -> HttpResponse:
        """Excel: har bir shakl alohida varaq (yig'ma, qabul qilingan hisobotlardan) + natijalar varag'i."""
        campaign = services.campaign_or_404(pk)
        scope = current_scope(request)
        f = filters(request)
        subtitle = campaign.title
        if f["org_id"]:
            subtitle += " · " + (Organization.objects.filter(pk=f["org_id"]).values_list("short_name", flat=True).first() or "")
        elif f["region_id"]:
            subtitle += " · " + (Region.objects.filter(pk=f["region_id"]).values_list("name", flat=True).first() or "")
        rows = None
        if scope.unrestricted and not f["org_id"]:
            rows = services.results(campaign)["results"]
            if f["region_id"]:
                rows = [r for r in rows if r["regionId"] == f["region_id"]]
        content = export.workbook(services.aggregates(campaign, scope, **f), rows, subtitle)
        audit.record("analytics.export", request=request, obj=campaign, after={"regionId": f["region_id"], "orgId": f["org_id"]})
        response = HttpResponse(content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = f'attachment; filename="akm-{campaign.period}.xlsx"'
        return response
