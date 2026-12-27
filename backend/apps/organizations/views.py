"""Tashkilotlar API'si: `/api/regions`, `/api/organizations…`. Mantiq — `services.py`, javoblar — `payloads.py`.

Ruxsat: rol — `allowed_roles` (`HasRole`), tashkilot bo'yicha qamrov — `current_scope(request)` (`apps/core/scope.py`).
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.auth_views import NoStoreMixin
from apps.core.models import Role
from apps.core.permissions import current_scope
from apps.core.schema import NOT_AUTHENTICATED, VALIDATION_ERROR, error
from apps.core.scope import Scope

from . import building, confirmation, payloads, services
from .models import OrgStatus, ProfileChangeRequest, Region
from .serializers import (
    BuildingDataPatchSerializer,
    DecisionResultSerializer,
    DecisionSerializer,
    MoveSerializer,
    OrganizationCardSerializer,
    OrganizationCreateSerializer,
    OrganizationListSerializer,
    OrganizationPatchSerializer,
    OrganizationQuerySerializer,
    ProfileRequestListSerializer,
    ProfileRequestQuerySerializer,
    ProfileUpdateResultSerializer,
    RegionListSerializer,
)

TAG = "organizations"
ROLE_REQUIRED = error("Rol tanlanmagan (`role_required`)")
MANAGER_ONLY = error("Faqat boshqaruvchi (`permission_denied`) yoki rol tanlanmagan (`role_required`)")
NOT_FOUND = error("Topilmadi (`not_found`)")


def fresh_card(org_id: int, scope: Scope) -> dict[str, Any]:
    """Amaldan keyingi holat — bazadan qayta o'qiladi (javob aynan saqlangan narsani ko'rsatsin)."""
    return payloads.card(payloads.organizations().get(pk=org_id), scope)


class RegionListView(NoStoreMixin, APIView):
    """Hududlar ma'lumotnomasi: 12 viloyat, Qoraqalpog'iston Respublikasi va Toshkent shahri."""

    @extend_schema(
        operation_id="regions_list", tags=[TAG], responses={200: RegionListSerializer, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED}
    )
    def get(self, request: Request) -> Response:
        return Response({"results": [payloads.region(r) for r in Region.objects.order_by("position", "id")]})


class OrganizationListView(NoStoreMixin, APIView):
    """Tashkilotlar ma'lumotnomasi va yangi tashkilot yaratish."""

    allowed_roles = {"GET": None, "POST": (Role.MANAGER,)}

    @extend_schema(
        operation_id="organizations_list",
        tags=[TAG],
        description=(
            "Barcha tashkilotlar (Milliy kutubxona → viloyat AKM → uning tumanlari tartibida). Ro'yxat hammaga to'liq, lekin "
            "profil tafsilotlari faqat qamrovdagilarda: tuman AKM — o'ziniki, viloyat AKM — o'zi va tumanlari, boshqaruvchi "
            "va rahbar — hammasi. Qolganlarida `restricted: true` — faqat nomi, darajasi, hududi."
        ),
        parameters=[OrganizationQuerySerializer],
        responses={200: OrganizationListSerializer, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED},
    )
    def get(self, request: Request) -> Response:
        query = OrganizationQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        q = query.validated_data
        scope = current_scope(request)

        orgs = payloads.organizations()
        if "level" in q:
            orgs = orgs.filter(level=q["level"])
        if "regionId" in q:
            orgs = orgs.filter(region_id=q["regionId"])
        if "parentId" in q:
            orgs = orgs.filter(parent_id=q["parentId"])
        if "status" in q:
            orgs = orgs.filter(status=q["status"])
        if "q" in q:
            # faqat hammaga ko'rinadigan maydonlar bo'yicha: yashirin maydon (direktor, telefon) orqali topib bo'lmaydi
            orgs = orgs.filter(Q(name__icontains=q["q"]) | Q(short_name__icontains=q["q"]))
        return Response({"results": [payloads.organization(org, scope) for org in payloads.ordered(orgs)]})

    @extend_schema(
        operation_id="organizations_create",
        tags=[TAG],
        description="Yangi viloyat yoki tuman (shahar) AKM. Yuqori tashkilot hudud bo'yicha aniqlanadi. Faqat boshqaruvchi.",
        request=OrganizationCreateSerializer,
        responses={201: OrganizationCardSerializer, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: MANAGER_ONLY},
    )
    def post(self, request: Request) -> Response:
        body = OrganizationCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        org = services.create(request, body.validated_data)
        return Response(fresh_card(org.pk, current_scope(request)), status=status.HTTP_201_CREATED)


class OrganizationDetailView(NoStoreMixin, APIView):
    """Tashkilot kartasi va profilni o'zgartirish."""

    allowed_roles = {"GET": None, "PATCH": (Role.AKM, Role.MANAGER)}

    @extend_schema(
        operation_id="organizations_retrieve",
        tags=[TAG],
        description="Tashkilot kartasi: reestr maydonlari, profil va o'zgarishlar tarixi. Qamrovdan tashqarida — qisqartirilgan (`restricted`).",
        responses={200: OrganizationCardSerializer, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request, pk: int) -> Response:
        org = payloads.organizations().filter(pk=pk).first()
        if org is None:
            raise NotFound()
        return Response(payloads.card(org, current_scope(request)))

    @extend_schema(
        operation_id="organizations_update",
        tags=[TAG],
        description=(
            "Profilni o'zgartirish (faqat yuborilgan maydonlar). **Boshqaruvchi** — darhol saqlanadi (`request: null`), `name`, "
            "`shortName`, `type` ni ham o'zgartira oladi. **AKM** — faqat o'z tashkiloti va faqat `profile.*`: o'zgarish profilga "
            "yozilmaydi, moderatsiya so'rovi yaratiladi (`request.status = pending`); kutilayotgan so'rov bo'lsa, u bekor qilinib, "
            "maydonlari yangisiga qo'shiladi. `version` — mijoz o'qigan versiya (mos kelmasa `409 conflict`)."
        ),
        request=OrganizationPatchSerializer,
        responses={
            200: ProfileUpdateResultSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: error(
                "Boshqa tashkilot, rahbar yoki AKM reestr maydonini o'zgartirmoqchi (`permission_denied`); rol tanlanmagan (`role_required`)"
            ),
            404: NOT_FOUND,
            409: error("Tashkilot boshqa foydalanuvchi tomonidan o'zgartirilgan (`conflict`)"),
        },
    )
    def patch(self, request: Request, pk: int) -> Response:
        scope = current_scope(request)
        org, pending = services.update_profile(request, scope, pk, request.data)
        return Response({"organization": fresh_card(org.pk, scope), "request": payloads.profile_request(pending) if pending else None})


class _StatusView(NoStoreMixin, APIView):
    allowed_roles = (Role.MANAGER,)
    target_status: str

    def post(self, request: Request, pk: int) -> Response:
        org = services.set_status(request, pk, self.target_status)
        return Response(fresh_card(org.pk, current_scope(request)))


STATUS_RESPONSES = {200: OrganizationCardSerializer, 401: NOT_AUTHENTICATED, 403: MANAGER_ONLY, 404: NOT_FOUND}


class OrganizationArchiveView(_StatusView):
    """Arxivlash: tashkilot o'chirilmaydi, tarixi saqlanadi."""

    target_status = str(OrgStatus.ARCHIVED)

    @extend_schema(
        operation_id="organizations_archive",
        tags=[TAG],
        description="Tashkilotni arxivlaydi (o'chirish yo'q). Allaqachon arxivda bo'lsa — o'zgarishsiz qaytadi. Faqat boshqaruvchi.",
        request=None,
        responses={**STATUS_RESPONSES, 409: error("Milliy kutubxona yoki ostida faol tashkilotlari bor (`invalid_state`)")},
    )
    def post(self, request: Request, pk: int) -> Response:
        return super().post(request, pk)


class OrganizationActivateView(_StatusView):
    """Arxivdan qaytarish."""

    target_status = str(OrgStatus.ACTIVE)

    @extend_schema(
        operation_id="organizations_activate",
        tags=[TAG],
        description="Arxivlangan tashkilotni qayta faollashtiradi. Faqat boshqaruvchi.",
        request=None,
        responses={**STATUS_RESPONSES, 409: error("Yuqori tashkilot arxivda yoki hududda boshqa faol viloyat AKM bor (`invalid_state`)")},
    )
    def post(self, request: Request, pk: int) -> Response:
        return super().post(request, pk)


class OrganizationMoveView(NoStoreMixin, APIView):
    """Tuman (shahar) AKMni boshqa hududga ko'chirish."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="organizations_move",
        tags=[TAG],
        description=(
            "Tuman (shahar) AKMni boshqa hududga ko'chiradi: `regionId` va `parentId` (yangi hududning viloyat AKMi) o'zgaradi. "
            "Eski hisobotlar o'z joyida qoladi. Faqat boshqaruvchi."
        ),
        request=MoveSerializer,
        responses={
            200: OrganizationCardSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("Viloyat AKM yoki Milliy kutubxona ko'chirilmaydi (`invalid_state`)"),
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        body = MoveSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        org = services.move(request, pk, body.validated_data["regionId"])
        return Response(fresh_card(org.pk, current_scope(request)))


class ProfileRequestListView(NoStoreMixin, APIView):
    """Profil o'zgarishlari bo'yicha moderatsiya so'rovlari."""

    @extend_schema(
        operation_id="profile_requests_list",
        tags=[TAG],
        description="Moderatsiya so'rovlari, yangisi birinchi. Boshqaruvchi va rahbar — hammasi; AKM — faqat o'z tashkilotiniki.",
        parameters=[ProfileRequestQuerySerializer],
        responses={200: ProfileRequestListSerializer, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED},
    )
    def get(self, request: Request) -> Response:
        query = ProfileRequestQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        q = query.validated_data
        scope = current_scope(request)

        requests = ProfileChangeRequest.objects.select_related("requested_by", "decided_by").order_by("-id")
        if not scope.unrestricted:
            # faqat o'z tashkiloti: viloyat AKM ham tumanlarining so'rovlarini ko'rmaydi
            requests = requests.filter(organization_id=scope.org_id) if scope.org_id is not None else requests.none()
        if "status" in q:
            requests = requests.filter(status=q["status"])
        if "orgId" in q:
            requests = requests.filter(organization_id=q["orgId"])
        return Response({"results": [payloads.profile_request(item) for item in requests]})


class ProfileRequestDecisionView(NoStoreMixin, APIView):
    """Moderatsiya qarori."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="profile_requests_decide",
        tags=[TAG],
        description="Kutilayotgan so'rovni tasdiqlaydi (o'zgarishlar profilga yoziladi) yoki rad etadi. Qaror bir marta beriladi. Faqat boshqaruvchi.",
        request=DecisionSerializer,
        responses={
            200: DecisionResultSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("Qaror allaqachon berilgan yoki so'rov bekor qilingan (`invalid_state`)"),
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        body = DecisionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        item = services.decide(request, pk, body.validated_data["decision"], body.validated_data.get("note", ""))
        fresh = ProfileChangeRequest.objects.select_related("requested_by", "decided_by").get(pk=item.pk)
        return Response(
            {"request": payloads.profile_request(fresh), "organization": fresh_card(item.organization_id, current_scope(request))}
        )


class OrganizationPhotoFileView(NoStoreMixin, APIView):
    """Serverda saqlangan tashkilot surati (docs/org-import-spec.md 1-bo'lim)."""

    @extend_schema(
        operation_id="organizations_photo_file",
        tags=[TAG],
        description="Surat fayli. Tashkilot qamrovdan tashqarida, surat olib tashlangan yoki fayli yo'q bo'lsa — 404.",
        responses={
            (200, "image/jpeg"): OpenApiResponse(response=OpenApiTypes.BINARY, description="Rasm"),
            401: NOT_AUTHENTICATED,
            403: ROLE_REQUIRED,
            404: NOT_FOUND,
        },
    )
    def get(self, request: Request, pk: int, photo_id: int) -> FileResponse:
        photo = services.photo_for_download(current_scope(request), pk, photo_id)
        try:
            handle = photo.file.open("rb")
        except FileNotFoundError as e:
            raise NotFound() from e
        response = FileResponse(handle, content_type=services.photo_mime(photo.file.name))
        response["Content-Disposition"] = "inline"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class OrganizationBuildingView(NoStoreMixin, APIView):
    """Tashkilot binosi ma'lumotlari: biriktirilgan shakl qiymatlari va savolnomalar (docs/org-building-spec.md)."""

    allowed_roles = {"GET": None, "PATCH": (Role.AKM, Role.MANAGER)}

    @extend_schema(
        operation_id="organizations_building",
        tags=[TAG],
        description="«Bino» shakli qiymatlari (savolnomadan yoki qabul qilingan hisobotdan) va import qilingan savolnomalar. "
        "Tashkilot qamrovdan tashqarida bo'lsa — 404.",
        responses={200: OpenApiTypes.OBJECT, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request, pk: int) -> Response:
        return Response(building.payload(current_scope(request), pk))

    @extend_schema(
        operation_id="organizations_building_update",
        tags=[TAG],
        description="Tahrir — boshqaruvchi yoki AKM (faqat o'ziniki, `confirmed: true` bilan): «Bino» shakli qiymatlari (`form`) va / yoki savolnoma mazmuni (`questionnaire`) to'liq "
        "almashtiriladi. `id: null` — «Qo'shimcha maydonlar» yozuvi yaratiladi. `version` — mijoz o'qigan versiya (yozuv yo'q "
        "bo'lsa 0). Javob — `GET` dagi ko'rinish.",
        request=BuildingDataPatchSerializer,
        responses={
            200: OpenApiTypes.OBJECT,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: error("Boshqa tashkilot yoki rahbar (`permission_denied`); rol tanlanmagan (`role_required`)"),
            404: NOT_FOUND,
            409: error("Ma'lumot boshqa foydalanuvchi tomonidan o'zgartirilgan (`conflict`)"),
        },
    )
    def patch(self, request: Request, pk: int) -> Response:
        scope = current_scope(request)
        building.ensure_exists(pk)
        confirmation.authorize(scope, pk)
        body = BuildingDataPatchSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        confirmation.require(scope, pk, body.validated_data.get("confirmed"))
        building.edit(request, scope, pk, body.validated_data)
        return Response(building.payload(scope, pk))


class OrganizationConfirmView(NoStoreMixin, APIView):
    """AKM: «ma'lumotlarni tekshirdim, to'g'ri» (docs/passport-spec.md 4.1)."""

    allowed_roles = (Role.AKM,)

    @extend_schema(
        operation_id="organizations_confirm",
        tags=[TAG],
        description="O'z tashkiloti ma'lumotlari (pasport, bino, profil) to'g'riligini tasdiqlash. Kim va qachon tasdiqlagani saqlanadi.",
        request=None,
        responses={
            200: OpenApiTypes.OBJECT,
            401: NOT_AUTHENTICATED,
            403: error("AKM emas yoki boshqa tashkilot (`permission_denied`)"),
            404: NOT_FOUND,
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        confirmation.authorize(current_scope(request), pk)
        with transaction.atomic():
            confirmation.confirm(request, pk)
        return Response({"confirmation": confirmation.payload(pk)})
