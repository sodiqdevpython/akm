"""Shakllar API'si: `/api/templates…` (docs/templates-spec.md). Mantiq — `services.py` va `transitions.py`.

O'qish — barcha rollarga (qoralamalar faqat boshqaruvchiga ko'rinadi); o'zgartirish — faqat boshqaruvchi.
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
from apps.engine_api.serializers import PrecheckResponseSerializer

from . import payloads, services, transitions
from .models import Template, TemplateStatus
from .serializers import (
    DuplicateSerializer,
    PublishSerializer,
    TemplateCreateSerializer,
    TemplateListSerializer,
    TemplatePatchSerializer,
    TemplateQuerySerializer,
    TemplateSaveResultSerializer,
    TemplateSerializer,
)

TAG = "templates"
ROLE_REQUIRED = error("Rol tanlanmagan (`role_required`)")
MANAGER_ONLY = error("Faqat boshqaruvchi (`permission_denied`) yoki rol tanlanmagan (`role_required`)")
NOT_FOUND = error("Topilmadi (`not_found`)")
CONFLICT = error("Shakl boshqa foydalanuvchi tomonidan o'zgartirilgan (`conflict`)")


def visible(request: Request) -> QuerySet[Template]:
    """So'rov egasiga ko'rinadigan shakllar: qoralama — boshqaruvchining ish nusxasi, boshqalarga ko'rinmaydi."""
    templates = Template.objects.all()
    if current_scope(request).role != Role.MANAGER:
        templates = templates.exclude(status=TemplateStatus.DRAFT)
    return templates


def fresh(pk: int) -> dict[str, Any]:
    """Amaldan keyingi holat — bazadan qayta o'qiladi (javob aynan saqlangan narsani ko'rsatsin)."""
    return payloads.template(Template.objects.get(pk=pk))


class TemplateListView(NoStoreMixin, APIView):
    """Shakllar ro'yxati va yangi shakl yaratish."""

    allowed_roles = {"GET": None, "POST": (Role.MANAGER,)}

    @extend_schema(
        operation_id="templates_list",
        tags=[TAG],
        description=(
            "Shakllar (har bir versiya — alohida element), kod bo'yicha tabiiy tartibda, bir xil kodda yangi versiya birinchi. "
            "Standart holatda qisqa elementlar (tuzilmasiz, `rowCount`/`columnCount`/`ruleCount` bilan); `full=true` — to'liq "
            "shakl obyektlari. Qoralamalar faqat boshqaruvchiga ko'rinadi."
        ),
        parameters=[TemplateQuerySerializer],
        responses={200: TemplateListSerializer, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED},
    )
    def get(self, request: Request) -> Response:
        query = TemplateQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        q = query.validated_data

        templates = visible(request)
        if "status" in q:
            templates = templates.filter(status=q["status"])
        if "code" in q:
            templates = templates.filter(code=q["code"])
        if "familyId" in q:
            templates = templates.filter(family=q["familyId"])
        render = payloads.template if q.get("full") else payloads.summary
        return Response({"results": [render(t) for t in payloads.ordered(templates)]})

    @extend_schema(
        operation_id="templates_create",
        tags=[TAG],
        description="Yangi shakl: yangi oila, 1-versiya, qoralama. Kod arxivlanmagan oilalar orasida yagona. Faqat boshqaruvchi.",
        request=TemplateCreateSerializer,
        responses={201: TemplateSerializer, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: MANAGER_ONLY},
    )
    def post(self, request: Request) -> Response:
        t = services.create(request, request.data)
        return Response(fresh(t.pk), status=status.HTTP_201_CREATED)


class TemplateDetailView(NoStoreMixin, APIView):
    """Bitta shakl versiyasi: o'qish, qoralamani saqlash, qoralamani o'chirish."""

    allowed_roles = {"GET": None, "PATCH": (Role.MANAGER,), "DELETE": (Role.MANAGER,)}

    @extend_schema(
        operation_id="templates_retrieve",
        tags=[TAG],
        description="To'liq shakl (frontend `ReportTemplate` + `revision`). Qoralama boshqaruvchidan boshqalarga — 404.",
        responses={200: TemplateSerializer, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request, pk: int) -> Response:
        t = visible(request).filter(pk=pk).first()
        if t is None:
            raise NotFound()
        return Response(payloads.template(t))

    @extend_schema(
        operation_id="templates_update",
        tags=[TAG],
        description=(
            "Qoralamani saqlash (faqat yuborilgan maydonlar). `revision` — mijoz o'qigan qiymat (mos kelmasa `409 conflict`). "
            "E'lon qilingan yoki arxiv versiya o'zgarmaydi (`409 invalid_state`) — yangi versiya yarating. Javobdagi `precheck` — "
            "saqlangan shaklning e'lon oldi tekshiruvi: qoralama xatolar bilan ham saqlanadi, xatolar faqat e'lon qilishni to'xtatadi."
        ),
        request=TemplatePatchSerializer,
        responses={
            200: TemplateSaveResultSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("Qoralama emas yoki kod qotgan (`invalid_state`); eskirgan `revision` (`conflict`)"),
        },
    )
    def patch(self, request: Request, pk: int) -> Response:
        t = services.update(request, pk, request.data)
        saved = Template.objects.get(pk=t.pk)
        return Response({"template": payloads.template(saved), "precheck": services.run_precheck(saved)})

    @extend_schema(
        operation_id="templates_delete",
        tags=[TAG],
        description="Qoralamani o'chiradi. E'lon qilingan va arxiv versiyalar o'chirilmaydi (`409 invalid_state`). Faqat boshqaruvchi.",
        responses={
            204: None,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("Faqat qoralamani o'chirish mumkin (`invalid_state`)"),
        },
    )
    def delete(self, request: Request, pk: int) -> Response:
        transitions.remove(request, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TemplatePublishView(NoStoreMixin, APIView):
    """Qoralamani e'lon qilish."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="templates_publish",
        tags=[TAG],
        description=(
            "Qoralamani e'lon qiladi; oiladagi avvalgi e'lon qilingan versiya shu tranzaksiyada arxivga o'tadi. E'lon oldi "
            "tekshiruvida xato bo'lsa (`GET …/precheck`), kod boshqa oilada band bo'lsa yoki oilada yangiroq e'lon qilingan versiya "
            "bo'lsa — `409 invalid_state`, hech narsa o'zgarmaydi. E'lon qilingan versiya boshqa o'zgarmaydi."
        ),
        request=PublishSerializer,
        responses={
            200: TemplateSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("E'lon qilib bo'lmaydi (`invalid_state`); eskirgan `revision` (`conflict`)"),
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        body = PublishSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        t = transitions.publish(request, pk, body.validated_data.get("revision"))
        return Response(fresh(t.pk))


class TemplateNewVersionView(NoStoreMixin, APIView):
    """Yangi versiya (qoralama)."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="templates_new_version",
        tags=[TAG],
        description=(
            "Oilaning eng so'nggi versiyasidan yangi qoralama yaratadi (`version + 1`, mazmun nusxalanadi) — `201`. Oilada "
            "qoralama allaqachon bo'lsa, yangisi yaratilmaydi va o'sha qoralama qaytadi — `200`. Manba versiya o'zgarmaydi."
        ),
        request=None,
        responses={
            200: TemplateSerializer,
            201: TemplateSerializer,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("Eng so'nggi versiya emas yoki kod boshqa oilada band (`invalid_state`)"),
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        t, created = transitions.new_version(request, pk)
        return Response(fresh(t.pk), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class TemplateDuplicateView(NoStoreMixin, APIView):
    """Nusxa — yangi oila, yangi kod."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="templates_duplicate",
        tags=[TAG],
        description=(
            "Shakldan nusxa oladi: yangi oila, 1-versiya, qoralama, berilgan kod va nom. O'z kodiga havolalar (qoida "
            "identifikatorlari, `KOD:` havolalari, avtomatik qoida sozlamalari) yangi kodga ko'chiriladi; boshqa shakllarga "
            "havolalar saqlanadi."
        ),
        request=DuplicateSerializer,
        responses={201: TemplateSerializer, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: MANAGER_ONLY, 404: NOT_FOUND},
    )
    def post(self, request: Request, pk: int) -> Response:
        t = services.duplicate(request, pk, request.data)
        return Response(fresh(t.pk), status=status.HTTP_201_CREATED)


class TemplateArchiveView(NoStoreMixin, APIView):
    """E'lon qilingan versiyani arxivlash."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="templates_archive",
        tags=[TAG],
        description="E'lon qilingan versiyani arxivlaydi (o'chirish yo'q). Allaqachon arxivda bo'lsa — o'zgarishsiz qaytadi.",
        request=None,
        responses={
            200: TemplateSerializer,
            401: NOT_AUTHENTICATED,
            403: MANAGER_ONLY,
            404: NOT_FOUND,
            409: error("Qoralama arxivlanmaydi — o'chiriladi (`invalid_state`)"),
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        t = transitions.archive(request, pk)
        return Response(fresh(t.pk))


class TemplatePrecheckView(NoStoreMixin, APIView):
    """E'lon oldi tekshiruvi."""

    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="templates_precheck",
        tags=[TAG],
        description=(
            "Shakl tuzilmasi va qoidalarini tekshiradi: yo'q qator/ustunga havola, buzuq formula, takroriy kod, bo'sh «kimlar "
            "to'ldiradi» va h.k. `ok = false` bo'lsa shaklni e'lon qilib bo'lmaydi."
        ),
        responses={200: PrecheckResponseSerializer, 401: NOT_AUTHENTICATED, 403: MANAGER_ONLY, 404: NOT_FOUND},
    )
    def get(self, request: Request, pk: int) -> Response:
        t = Template.objects.filter(pk=pk).first()
        if t is None:
            raise NotFound()
        return Response(services.run_precheck(t))
