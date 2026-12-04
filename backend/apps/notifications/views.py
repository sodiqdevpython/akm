"""Bildirishnomalar API'si: `/api/notifications…` — har kim faqat o'zinikini ko'radi va belgilaydi."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.auth_views import NoStoreMixin
from apps.core.serializers import UzSerializer
from apps.core.sessions import current_role

from . import services
from .models import Kind

TAG = "notifications"


class QuerySerializer(UzSerializer):
    after = serializers.IntegerField(required=False, min_value=0, help_text="Shundan katta id'lilar (polling)")
    limit = serializers.IntegerField(required=False, default=100, min_value=1, max_value=300)


class NotificationSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    kind = serializers.ChoiceField(choices=Kind.choices)
    title = serializers.CharField()
    body = serializers.CharField()
    href = serializers.CharField()
    orgId = serializers.IntegerField(allow_null=True)
    at = serializers.DateTimeField()
    read = serializers.BooleanField()


class NotificationPageSerializer(serializers.Serializer):
    results = NotificationSerializer(many=True)
    unread = serializers.IntegerField()


COUNT = inline_serializer("NotificationCount", {"count": serializers.IntegerField()})


class NotificationListView(NoStoreMixin, APIView):
    @extend_schema(operation_id="notifications_list", tags=[TAG], parameters=[QuerySerializer], responses={200: NotificationPageSerializer})
    def get(self, request: Request) -> Response:
        """O'z bildirishnomalari — yangisi birinchi. `after` — polling uchun."""
        query = QuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        rows = services.visible(request.user, current_role(request) or "")
        unread = rows.filter(is_read=False).count()
        if "after" in query.validated_data:
            rows = rows.filter(pk__gt=query.validated_data["after"])
        page = rows.order_by("-id")[: query.validated_data["limit"]]
        return Response({"results": [services.payload(n) for n in page], "unread": unread})


class NotificationUnreadView(NoStoreMixin, APIView):
    @extend_schema(operation_id="notifications_unread_count", tags=[TAG], responses={200: COUNT})
    def get(self, request: Request) -> Response:
        return Response({"count": services.visible(request.user, current_role(request) or "").filter(is_read=False).count()})


class NotificationReadView(NoStoreMixin, APIView):
    @extend_schema(operation_id="notifications_read", tags=[TAG], request=None, responses={200: COUNT})
    def post(self, request: Request, pk: int) -> Response:
        role = current_role(request) or ""
        if not services.visible(request.user, role).filter(pk=pk).exists():
            raise NotFound()
        return Response({"count": services.mark_read(request.user, role, [pk])})


class NotificationReadAllView(NoStoreMixin, APIView):
    @extend_schema(operation_id="notifications_read_all", tags=[TAG], request=None, responses={200: COUNT})
    def post(self, request: Request) -> Response:
        return Response({"count": services.mark_read(request.user, current_role(request) or "")})
