"""E'lonlar API'si: `/api/campaigns…` (docs/campaigns-spec.md). Mantiq — `services.py` va `transitions.py`.

O'qish — barcha rollarga (qoralamalar faqat boshqaruvchiga; AKM boshqa tashkilotlarning alohida uzaytirishlarini
ko'rmaydi); o'zgartirish — faqat boshqaruvchi.
"""

from __future__ import annotations

from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.auth_views import NoStoreMixin
from apps.core.models import Role
from apps.core.permissions import current_scope
from apps.core.schema import NOT_AUTHENTICATED, VALIDATION_ERROR, error

from . import payloads, services, transitions
from .models import Campaign, CampaignStatus
from .serializers import (
    CampaignCloseSerializer,
    CampaignCreateSerializer,
    CampaignExtendSerializer,
    CampaignListSerializer,
    CampaignPatchSerializer,
    CampaignPublishSerializer,
    CampaignQuerySerializer,
    CampaignRemindSerializer,
    CampaignSerializer,
    ClosePreviewSerializer,
    MonitoringSerializer,
    RemindResultSerializer,
)

TAG = "campaigns"
ROLE_REQUIRED = error("Rol tanlanmagan (`role_required`)")
MANAGER_ONLY = error("Faqat boshqaruvchi (`permission_denied`) yoki rol tanlanmagan (`role_required`)")
NOT_FOUND = error("Topilmadi (`not_found`)")


def visible(request: Request) -> QuerySet[Campaign]:
    """So'rov egasiga ko'rinadigan e'lonlar: qoralama — boshqaruvchining ish nusxasi, boshqalarga ko'rinmaydi."""
    campaigns = payloads.campaigns()
    if current_scope(request).role != Role.MANAGER:
        campaigns = campaigns.exclude(status=CampaignStatus.DRAFT)
    return campaigns


def found(request: Request, pk: int) -> Campaign:
    campaign = visible(request).filter(pk=pk).first()
    if campaign is None:
        raise NotFound()
    return campaign


def fresh(request: Request, pk: int) -> dict[str, Any]:
    """Amaldan keyingi holat — bazadan qayta o'qiladi (javob aynan saqlangan narsani ko'rsatsin)."""
    return payloads.campaign(payloads.campaigns().get(pk=pk), current_scope(request))


class CampaignListView(NoStoreMixin, APIView):
    """E'lonlar ro'yxati va yangi e'lon (qoralama) yaratish."""

    allowed_roles = {"GET": None, "POST": (Role.MANAGER,)}

    @extend_schema(
        operation_id="campaigns_list",
        tags=[TAG],
        description=(
            "E'lonlar — davr bo'yicha yangisi birinchi. Qoralamalar faqat boshqaruvchiga ko'rinadi. AKM uchun `extensions` da "
            "faqat umumiy va o'z qamrovidagi tashkilotlarga berilgan uzaytirishlar bo'ladi."
        ),
        parameters=[CampaignQuerySerializer],
        responses={200: CampaignListSerializer, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED},
    )
    def get(self, request: Request) -> Response:
        query = CampaignQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        q = query.validated_data

        campaigns = visible(request)
        if "status" in q:
            campaigns = campaigns.filter(status=q["status"])
        if "period" in q:
            campaigns = campaigns.filter(period=q["period"])
        if "year" in q:
            campaigns = campaigns.filter(period__startswith=f"{q['year']}-")
        scope = current_scope(request)
        return Response({"results": [payloads.campaign(c, scope) for c in payloads.ordered(campaigns)]})

    @extend_schema(
        operation_id="campaigns_create",
        tags=[TAG],
        description=(
            "Yangi e'lon — qoralama. Shakllar faqat e'lon qilingan versiyalardan tanlanadi, har bir shakl (kod) bir marta. "
            "Shu davr uchun e'lon qilingan yoki yopilgan e'lon bo'lsa — `400`. Faqat boshqaruvchi."
        ),
        request=CampaignCreateSerializer,
        responses={201: CampaignSerializer, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: MANAGER_ONLY},
    )
    def post(self, request: Request) -> Response:
        campaign = services.create(request, request.data)
        return Response(fresh(request, campaign.pk), status=status.HTTP_201_CREATED)


class CampaignDetailView(NoStoreMixin, APIView):
    """Bitta e'lon: o'qish, qoralamani tahrirlash, qoralamani o'chirish."""

    allowed_roles = {"GET": None, "PATCH": (Role.MANAGER,), "DELETE": (Role.MANAGER,)}

    @extend_schema(
        operation_id="campaigns_retrieve",
        tags=[TAG],
        description="E'lon (frontend `Campaign` + `version`). Qoralama boshqaruvchidan boshqalarga — 404.",
        responses={200: CampaignSerializer, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request, pk: int) -> Response:
        return Response(payloads.campaign(found(request, pk), current_scope(request)))

    @extend_schema(
        operation_id="campaigns_update",
        tags=[TAG],
        description=(
            "Qoralamani tahrirlash (faqat yuborilgan maydonlar; `templateIds` va `audience` to'liq almashtiriladi). `version` — "
            "mijoz o'qigan qiymat (mos kelmasa `409 conflict`). E'lon qilingan yoki yopilgan e'lon tahrirlanmaydi "
            "(`409 invalid_state`)."
        ),
        request=CampaignPatchSerializer,
        responses={
            200: CampaignSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("Qoralama emas (`invalid_state`); eskirgan `version` (`conflict`)"),
        },
    )
    def patch(self, request: Request, pk: int) -> Response:
        campaign = services.update(request, pk, request.data)
        return Response(fresh(request, campaign.pk))

    @extend_schema(
        operation_id="campaigns_delete",
        tags=[TAG],
        description="Qoralamani o'chiradi. E'lon qilingan va yopilgan e'lon o'chirilmaydi (`409 invalid_state`). Faqat boshqaruvchi.",
        responses={
            204: None,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("Faqat qoralama e'lonni o'chirish mumkin (`invalid_state`)"),
        },
    )
    def delete(self, request: Request, pk: int) -> Response:
        transitions.remove(request, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CampaignPublishView(NoStoreMixin, APIView):
    """Qoralamani e'lon qilish."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="campaigns_publish",
        tags=[TAG],
        description=(
            "Qoralamani e'lon qiladi — bir marta. Shu paytdagi global ball sozlamalari `scoringSnapshot` ga qotiriladi. Davr band "
            "bo'lsa, shakl versiyasi arxivlangan bo'lsa yoki qamrovda hisobot yaratiladigan tashkilot bo'lmasa — "
            "`409 invalid_state`, hech narsa o'zgarmaydi. Shu tranzaksiyada har bir tashkilot × shakl uchun hisobot yaratiladi; bildirishnoma — 8-bosqichda."
        ),
        request=CampaignPublishSerializer,
        responses={
            200: CampaignSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("E'lon qilib bo'lmaydi (`invalid_state`); eskirgan `version` (`conflict`)"),
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        campaign = transitions.publish(request, pk, request.data)
        return Response(fresh(request, campaign.pk))


class CampaignExtendView(NoStoreMixin, APIView):
    """Muddatni uzaytirish."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="campaigns_extend",
        tags=[TAG],
        description=(
            "Faol e'lon muddatini uzaytiradi: `orgId: null` — hamma uchun (umumiy `deadline` yangilanadi), aks holda bitta "
            "tashkilot uchun. Yangi muddat amaldagidan keyin bo'lishi shart. Yopilgan e'londa uzaytirish yo'q."
        ),
        request=CampaignExtendSerializer,
        responses={
            200: CampaignSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("Faqat faol e'lon muddati uzaytiriladi (`invalid_state`)"),
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        campaign = transitions.extend(request, pk, request.data)
        return Response(fresh(request, campaign.pk))


class CampaignClosePreviewView(NoStoreMixin, APIView):
    """Yopishdan oldin ko'rish."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="campaigns_close_preview",
        tags=[TAG],
        description=(
            "Yopish oldi xulosasi: qamrov, kutilayotgan hisobotlar soni, umumiy muddat tugaganmi, alohida uzaytirilgan muddati "
            "hali tugamagan tashkilotlar (ular bo'lsa yopish `includeExtended` tasdig'ini talab qiladi). Hisobot holatlari "
            "soni (`unsent`, `returned`, `awaitingReview`) — qoralamada `null`."
        ),
        responses={200: ClosePreviewSerializer, 401: NOT_AUTHENTICATED, 403: MANAGER_ONLY, 404: NOT_FOUND},
    )
    def get(self, request: Request, pk: int) -> Response:
        return Response(services.close_preview(found(request, pk)))


class CampaignCloseView(NoStoreMixin, APIView):
    """E'lonni yopish."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="campaigns_close",
        tags=[TAG],
        description=(
            "Faol e'lonni yopadi (yakuniy holat). Alohida uzaytirilgan muddati hali tugamagan tashkilotlar bo'lsa — "
            "`includeExtended: true` bilan (`409 confirmation_required`). Yuborilmagan hisobotlar `missed` bo'ladi."
        ),
        request=CampaignCloseSerializer,
        responses={
            200: CampaignSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("Faol emas (`invalid_state`); tasdiq kerak (`confirmation_required`); eskirgan `version` (`conflict`)"),
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        campaign = transitions.close(request, pk, request.data)
        return Response(fresh(request, campaign.pk))


class CampaignRemindView(NoStoreMixin, APIView):
    """Eslatma yuborish."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="campaigns_remind",
        tags=[TAG],
        description=(
            "Faol e'lon bo'yicha tanlangan tashkilotlarga eslatma. Nishonlar — so'ralganlardan qamrovdagi va ishi qolganlari. "
            "`delivered` — bildirishnomalar haqiqatan yozildimi: 8-bosqichgacha `false` (eslatma faqat audit jurnalida qayd etiladi)."
        ),
        request=CampaignRemindSerializer,
        responses={
            200: RemindResultSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("Eslatma faqat faol e'lon bo'yicha yuboriladi (`invalid_state`)"),
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        return Response(services.remind(request, pk, request.data))


class CampaignMonitoringView(NoStoreMixin, APIView):
    """E'lon monitoringi."""

    @extend_schema(
        operation_id="campaigns_monitoring",
        tags=[TAG],
        description=(
            "E'lon qamrovi: tashkilotlar (amaldagi muddati bilan), shakllar va hududlar bo'yicha kutilayotgan hisobotlar soni. "
            "So'rov egasining qamrovi bo'yicha filtrlanadi (tuman AKM — o'zi, viloyat AKM — o'zi va tumanlari). Hisobot holatlari "
            "(`statusCounts`) — haqiqiy hisobotlardan. Qoralama uchun (faqat boshqaruvchi) — «e'lon qilinsa nima bo'ladi» rejasi."
        ),
        responses={200: MonitoringSerializer, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request, pk: int) -> Response:
        return Response(services.monitoring(found(request, pk), current_scope(request)))
