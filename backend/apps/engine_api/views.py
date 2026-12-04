"""Tekshiruv va ball dvigateli — holatsiz endpointlar (bazaga hech narsa yozilmaydi).

Frontenddagi TS dvigatel jonli tekshiruv uchun qoladi; server natijasi asosiy. Ikkalasi bir xil golden fayl bilan
sinaladi, shuning uchun bu endpointlar javobi brauzerdagi hisob bilan aynan mos kelishi kerak.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import ParseError, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer
from rest_framework.views import APIView

from engine import ExprError

from . import serializers as s
from . import services
from .permissions import EnginePermission, EngineThrottle
from .validators import reject_broken_text


class EngineView(APIView):
    permission_classes = [EnginePermission]
    throttle_classes = [EngineThrottle]

    request_serializer: type[Serializer]
    handler: Callable[[dict], dict]

    def run(self, request: Request) -> Response:
        try:
            data = request.data
            reject_broken_text(data)
        except RecursionError:
            raise ParseError() from None
        ser = self.request_serializer(data=data)
        ser.is_valid(raise_exception=True)
        try:
            return Response(type(self).handler(ser.validated_data))
        except ExprError as e:
            # hisoblanadigan ustun formulasi buzuq — shablon xatosi (e'londan oldin /precheck ushlaydi)
            raise ValidationError(f"Shablondagi formula xato: {e}") from None
        except RecursionError:
            raise ValidationError("Shablon tuzilmasi juda chuqur yoki murakkab") from None


class MetaView(APIView):
    """Dvigatel ma'lumotnomasi: qoida turlari, jiddiylik darajalari, KPI ro'yxati, standart ball sozlamalari."""

    permission_classes = [EnginePermission]
    throttle_classes = [EngineThrottle]

    @extend_schema(operation_id="engine_meta", tags=["engine"], responses=s.MetaResponseSerializer)
    def get(self, request: Request) -> Response:
        return Response(services.engine_meta())


class ValidateView(EngineView):
    """Bitta shaklni saqlamasdan tekshiradi: topilmalar, ball taqsimoti, to'ldirilganlik."""

    request_serializer = s.ValidateRequestSerializer
    handler = staticmethod(services.run_validate)  # type: ignore[assignment]

    @extend_schema(
        operation_id="engine_validate", tags=["engine"], request=s.ValidateRequestSerializer, responses=s.ValidateResponseSerializer
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return self.run(request)


class ValidateSetView(EngineView):
    """Bir tashkilotning bir davrdagi barcha shakllarini birga tekshiradi (jadvallararo qoidalar bilan)
    va e'lon bo'yicha yakuniy ballni hisoblaydi."""

    request_serializer = s.ValidateSetRequestSerializer
    handler = staticmethod(services.run_validate_set)  # type: ignore[assignment]

    @extend_schema(
        operation_id="engine_validate_set",
        tags=["engine"],
        request=s.ValidateSetRequestSerializer,
        responses=s.ValidateSetResponseSerializer,
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return self.run(request)


class PrecheckView(EngineView):
    """Shablon tuzilmasi va qoidalarini e'lon qilishdan oldin tekshiradi (konstruktor diagnostikasi)."""

    request_serializer = s.PrecheckRequestSerializer
    handler = staticmethod(services.run_precheck)  # type: ignore[assignment]

    @extend_schema(
        operation_id="engine_precheck", tags=["engine"], request=s.PrecheckRequestSerializer, responses=s.PrecheckResponseSerializer
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return self.run(request)


class KpiView(EngineView):
    """Berilgan qiymatlar jadvallaridan 20 ta KPI ni hisoblaydi."""

    request_serializer = s.KpiRequestSerializer
    handler = staticmethod(services.run_kpi)  # type: ignore[assignment]

    @extend_schema(operation_id="engine_kpi", tags=["engine"], request=s.KpiRequestSerializer, responses=s.KpiResponseSerializer)
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return self.run(request)
