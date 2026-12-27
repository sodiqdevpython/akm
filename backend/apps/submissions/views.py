"""Hisobotlar API'si: `/api/submissions…` (docs/submissions-spec.md). Mantiq — `services.py` va `transitions.py`.

O'qish — barcha rollarga, qamrov bo'yicha (tuman AKM — o'ziniki; viloyat AKM — o'zi va tumanlari; boshqaruvchi va rahbar —
hammasi). Yozish — faqat AKM va faqat o'z tashkilotining hisoboti: rahbar hech narsani o'zgartirmaydi, boshqaruvchi
qiymatlarni tahrirlamaydi (istisno — izohni hal qilish).
"""

from __future__ import annotations

from typing import Any

from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.auth_views import NoStoreMixin
from apps.core.models import Role
from apps.core.permissions import current_scope
from apps.core.schema import NOT_AUTHENTICATED, VALIDATION_ERROR, error

from . import payloads, services, transitions
from .serializers import (
    AttachmentSerializer,
    AttachmentUploadSerializer,
    CommentCreateSerializer,
    CommentSerializer,
    JustificationSerializer,
    JustifySerializer,
    OrgResultQuerySerializer,
    OrgResultSerializer,
    SaveValuesSerializer,
    SubmissionListSerializer,
    SubmissionQuerySerializer,
    SubmissionSerializer,
    SubmitResultSerializer,
    SubmitSerializer,
    ValidateResultSerializer,
    ValidateSerializer,
    VersionSerializer,
)

TAG = "submissions"
AKM_ONLY = (Role.AKM,)
ROLE_REQUIRED = error("Rol tanlanmagan (`role_required`)")
NOT_FOUND = error("Topilmadi yoki qamrovdan tashqarida (`not_found`)")
OWNER_ONLY = error(
    "Faqat AKM va faqat o'z tashkilotining hisoboti (`permission_denied`): boshqaruvchi, rahbar va tumanining hisobotini "
    "ochgan viloyat AKM o'zgartira olmaydi; yoki rol tanlanmagan (`role_required`)"
)
NOT_EDITABLE = error("Hisobot tahrir holatida emas yoki e'lon yopilgan (`invalid_state`)")


LIST_FILTERS = {
    "campaignId": "campaign_id",
    "orgId": "organization_id",
    "regionId": "region_id",
    "templateId": "template_id",
    "templateCode": "template__code",
    "period": "campaign__period",
    "status": "status__in",
    "updatedAfter": "updated_at__gt",
    "after": "pk__gt",
}


def fresh(request: Request, pk: int) -> dict[str, Any]:
    """Amaldan keyingi holat — bazadan qayta o'qiladi (javob aynan saqlangan narsani ko'rsatsin)."""
    return payloads.submission(payloads.submissions().get(pk=pk), current_scope(request))


class SubmissionListView(NoStoreMixin, APIView):
    """Hisobotlar ro'yxati (qamrov bo'yicha)."""

    @extend_schema(
        operation_id="submissions_list",
        tags=[TAG],
        description=(
            "Hisobotlar — qisqa ko'rinishda (qiymatlar, topilmalar, izohlar va tarixsiz), `id` o'sish tartibida. Faqat so'rov "
            "egasining qamrovidagilar: tuman AKM — o'ziniki, viloyat AKM — o'zi va tumanlari, boshqaruvchi va rahbar — hammasi. "
            "Sahifalash: `limit` va `after` (javobdagi `nextAfter`)."
        ),
        parameters=[SubmissionQuerySerializer],
        responses={200: SubmissionListSerializer, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED},
    )
    def get(self, request: Request) -> Response:
        query = SubmissionQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        q = query.validated_data

        rows = payloads.submissions().filter(current_scope(request).org_q("organization_id"))
        filters = LIST_FILTERS
        for key, lookup in filters.items():
            if key in q:
                rows = rows.filter(**{lookup: q[key]})
        limit = q["limit"]
        page = list(rows.order_by("pk")[: limit + 1])
        more = len(page) > limit
        page = page[:limit]
        deadlines = payloads.Deadlines()
        return Response(
            {
                "results": [payloads.summary(s, current_scope(request), deadlines) for s in page],
                "nextAfter": page[-1].pk if more and page else None,
            }
        )


class SubmissionDumpView(NoStoreMixin, APIView):
    """To'liq hisobotlar to'plami (sinxronlash uchun) — qamrov bo'yicha."""

    @extend_schema(
        operation_id="submissions_dump",
        tags=[TAG],
        description=(
            "Qamrovdagi hisobotlar TO'LIQ ko'rinishda (qiymatlar, izohlar, fayllar, asoslashlar, tarix) — frontend do'konini "
            "to'ldirish va `updatedAfter` bilan yangilanishlarni olish uchun. Filtr va sahifalash ro'yxatdagi kabi."
        ),
        parameters=[SubmissionQuerySerializer],
        responses={200: SubmitResultSerializer},
    )
    def get(self, request: Request) -> Response:
        query = SubmissionQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        q = query.validated_data
        scope = current_scope(request)
        rows = payloads.submissions().filter(scope.org_q("organization_id"))
        for key, lookup in LIST_FILTERS.items():
            if key in q:
                rows = rows.filter(**{lookup: q[key]})
        limit = q["limit"]
        page = list(rows.order_by("pk")[: limit + 1])
        more = len(page) > limit
        page = page[:limit]
        return Response({"results": payloads.bulk(page, scope), "nextAfter": page[-1].pk if more and page else None})


class SubmissionDetailView(NoStoreMixin, APIView):
    """Bitta hisobot."""

    @extend_schema(
        operation_id="submissions_retrieve",
        tags=[TAG],
        description=(
            "To'liq hisobot: qiymatlar, dinamik qatorlar, izohlar, fayllar, asoslashlar, holat tarixi, yuborish nusxalari. "
            "`findings` / `score` / `frozenScore` — oxirgi yuborishda serverda qotirilgan natija; joriy qiymatlar bo'yicha jonli "
            "natija — `validate`. Qamrovdan tashqaridagi hisobot — 404."
        ),
        responses={200: SubmissionSerializer, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request, pk: int) -> Response:
        services.readable(current_scope(request), pk)
        return Response(fresh(request, pk))


class SubmissionValuesView(NoStoreMixin, APIView):
    """Avtosaqlash."""

    allowed_roles = AKM_ONLY

    @extend_schema(
        operation_id="submissions_save_values",
        tags=[TAG],
        description=(
            "Qiymatlar jadvalini to'liq saqlaydi (avtosaqlash). Faqat `not_started` / `draft` / `returned` holatida; birinchi "
            "(o'zgarishli) saqlash `not_started → draft`. `version` — mijoz o'qigan qiymat: bazadagidan farq qilsa `409 conflict` "
            "(hech kimning ma'lumoti jim yo'qolmaydi). Noma'lum qator / ustun — 400. Dvigatel ishga tushmaydi."
        ),
        request=SaveValuesSerializer,
        responses={
            200: SubmissionSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: OWNER_ONLY,
            404: NOT_FOUND,
            409: error("Tahrir holatida emas (`invalid_state`); eskirgan `version` (`conflict`)"),
        },
    )
    def patch(self, request: Request, pk: int) -> Response:
        services.save_values(request, pk, request.data)
        return Response(fresh(request, pk))


class SubmissionValidateView(NoStoreMixin, APIView):
    """Saqlamasdan tekshirish."""

    @extend_schema(
        operation_id="submissions_validate",
        tags=[TAG],
        description=(
            "Hisobotni serverda to'liq kontekst bilan tekshiradi (shu tashkilotning shu e'londagi boshqa shakllari, oldingi davr, "
            "yig'ma davr choraklari; sozlamalar — e'lonning `scoringSnapshot` i). Hech narsa saqlanmaydi. `values` / `dynamicRows` "
            "berilsa — saqlangan qiymatlar o'rniga shular. `problems` — hozir yuborishga nima to'sqinlik qiladi."
        ),
        request=ValidateSerializer,
        responses={200: ValidateResultSerializer, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def post(self, request: Request, pk: int) -> Response:
        return Response(services.validate(request, pk, request.data))


class SubmissionSubmitView(NoStoreMixin, APIView):
    """Yuborish."""

    allowed_roles = AKM_ONLY

    @extend_schema(
        operation_id="submissions_submit",
        tags=[TAG],
        description=(
            "Bir yoki bir nechta hisobotni yuboradi — «hammasi yoki hech biri»: bittasida muammo bo'lsa (`409 invalid_state`, "
            "`problems` ro'yxati bilan) hech narsa yozilmaydi. Ball va topilmalar serverda hisoblanib qotiriladi; kechikish — "
            "birinchi yuborishdan; har yuborishda qiymatlar nusxasi saqlanadi. `confirm: true` — ma'lumotlar to'g'riligini tasdiqlash."
        ),
        request=SubmitSerializer,
        responses={
            200: SubmitResultSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: OWNER_ONLY,
            404: NOT_FOUND,
            409: error("Yuborib bo'lmaydi (`invalid_state`): javobda `problems` — har bir muammoli hisobot"),
        },
    )
    def post(self, request: Request) -> Response:
        subs = transitions.submit(request, request.data)
        scope = current_scope(request)
        deadlines = payloads.Deadlines()
        by_id = {s.pk: s for s in payloads.submissions().filter(pk__in=[s.pk for s in subs])}
        return Response({"results": [payloads.submission(by_id[s.pk], scope, deadlines) for s in subs]})


class CommentListView(NoStoreMixin, APIView):
    """Katak izohi qo'shish."""

    allowed_roles = AKM_ONLY

    @extend_schema(
        operation_id="submissions_comment_create",
        tags=[TAG],
        description=(
            "AKM izohi (`akm`) yoki «tatbiq etilmaydi» sababi (`na_reason`). Faqat tahrir holatida. `na_reason` yozilganda shu "
            "katakdagi avvalgi sabab `resolved` bo'ladi. Boshqaruvchi izohi — ko'rib chiqish jarayonida (7-bosqich)."
        ),
        request=CommentCreateSerializer,
        responses={
            201: CommentSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: OWNER_ONLY,
            404: NOT_FOUND,
            409: NOT_EDITABLE,
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        comment = services.add_comment(request, pk, request.data)
        return Response(payloads.comment(comment), status=status.HTTP_201_CREATED)


class CommentResolveView(NoStoreMixin, APIView):
    """Izohni hal qilingan deb belgilash."""

    allowed_roles = (Role.AKM, Role.MANAGER)

    @extend_schema(
        operation_id="submissions_comment_resolve",
        tags=[TAG],
        description=(
            "Izohni «hal qilingan» deb belgilaydi. AKM — o'z tashkilotining hisobotida va tahrir holatida; boshqaruvchi — yakuniy "
            "bo'lmagan istalgan holatda. Allaqachon hal qilingan izoh — o'zgarishsiz `200`."
        ),
        request=None,
        responses={
            200: CommentSerializer,
            401: NOT_AUTHENTICATED,
            403: error("Ruxsat yo'q (`permission_denied`) yoki rol tanlanmagan (`role_required`)"),
            404: NOT_FOUND,
            409: error("Hisobot holati yo'l qo'ymaydi (`invalid_state`)"),
        },
    )
    def post(self, request: Request, pk: int, comment_id: int) -> Response:
        return Response(payloads.comment(services.resolve_comment(request, pk, comment_id)))


class AttachmentListView(NoStoreMixin, APIView):
    """Fayl yuklash."""

    allowed_roles = AKM_ONLY
    parser_classes = [MultiPartParser]

    @extend_schema(
        operation_id="submissions_attachment_create",
        tags=[TAG],
        description=(
            "Hisobotga fayl biriktiradi (`multipart/form-data`). Faqat tahrir holatida. Ruxsat etilgan turlar: pdf, jpg, jpeg, "
            "png, doc, docx, xls, xlsx; ko'pi bilan 10 MB; hisobotga ko'pi bilan 30 ta. Tur kengaytmadan aniqlanadi va fayl "
            "mazmuni shu turga mosligi tekshiriladi."
        ),
        request={"multipart/form-data": AttachmentUploadSerializer},
        responses={
            201: AttachmentSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: OWNER_ONLY,
            404: NOT_FOUND,
            409: NOT_EDITABLE,
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        attachment = services.add_attachment(request, pk)
        return Response(payloads.attachment(attachment), status=status.HTTP_201_CREATED)


class AttachmentDetailView(NoStoreMixin, APIView):
    """Faylni olib tashlash."""

    allowed_roles = AKM_ONLY

    @extend_schema(
        operation_id="submissions_attachment_delete",
        tags=[TAG],
        description="Faylni hisobotdan olib tashlaydi (yozuv saqlanib qoladi). Faqat tahrir holatida.",
        responses={204: None, 401: NOT_AUTHENTICATED, 403: OWNER_ONLY, 404: NOT_FOUND, 409: NOT_EDITABLE},
    )
    def delete(self, request: Request, pk: int, attachment_id: int) -> Response:
        services.remove_attachment(request, pk, attachment_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AttachmentDownloadView(NoStoreMixin, APIView):
    """Faylni yuklab olish (qamrov bo'yicha)."""

    @extend_schema(
        operation_id="submissions_attachment_download",
        tags=[TAG],
        description=(
            "Fayl mazmuni. Faqat qamrovdagi hisobotning olib tashlanmagan fayli; aks holda 404. Fayllar boshqa hech qanday yo'l "
            "bilan tarqatilmaydi."
        ),
        responses={
            (200, "application/octet-stream"): OpenApiResponse(response=OpenApiTypes.BINARY, description="Fayl mazmuni"),
            401: NOT_AUTHENTICATED,
            403: ROLE_REQUIRED,
            404: NOT_FOUND,
        },
    )
    def get(self, request: Request, pk: int, attachment_id: int) -> FileResponse:
        attachment = services.attachment_for_download(request, pk, attachment_id)
        try:
            handle = attachment.file.open("rb")
        except FileNotFoundError as e:
            raise NotFound() from e
        response = FileResponse(handle, as_attachment=True, filename=attachment.name, content_type=attachment.mime)
        response["X-Content-Type-Options"] = "nosniff"
        return response


class JustificationListView(NoStoreMixin, APIView):
    """Topilmani asoslash."""

    allowed_roles = AKM_ONLY

    @extend_schema(
        operation_id="submissions_justify",
        tags=[TAG],
        description=(
            "Topilmani (ogohlantirishni) asoslaydi. Topilma serverda aniqlanadi: `ruleId` va `valueStamp` mijozdan olinmaydi. "
            "Qiymat keyin o'zgarsa asoslash eskiradi. Shu kalitdagi avvalgi asoslash almashtiriladi. `accepted` / `missed` "
            "hisobotda — `409`."
        ),
        request=JustifySerializer,
        responses={
            201: JustificationSerializer,
            400: VALIDATION_ERROR,
            401: NOT_AUTHENTICATED,
            403: OWNER_ONLY,
            404: NOT_FOUND,
            409: error("Hisobot yakunlangan (`invalid_state`)"),
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        justification = services.justify(request, pk, request.data)
        return Response(payloads.justification(justification), status=status.HTTP_201_CREATED)


class VersionDetailView(NoStoreMixin, APIView):
    """Yuborish nusxasi."""

    @extend_schema(
        operation_id="submissions_version_retrieve",
        tags=[TAG],
        description="Yuborish nusxasi — o'sha paytdagi qiymatlar va qotirilgan ball.",
        responses={200: VersionSerializer, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request, pk: int, number: int) -> Response:
        return Response(payloads.version(services.version_of(request, pk, number), current_scope(request)))


class PrefillSourceView(NoStoreMixin, APIView):
    """Oldingi hisobotdan to'ldirish manbai."""

    allowed_roles = AKM_ONLY

    @extend_schema(
        operation_id="submissions_prefill_source",
        tags=[TAG],
        description=(
            "Shu tashkilotning shu turdagi (shakl kodi bir xil) boshqa e'londagi eng oxirgi yuborilgan hisoboti qiymatlari — "
            "yangi hisobotni oldindan to'ldirish uchun. «Bino» shaklida tashkilotga biriktirilgan ma'lumot yangiroq bo'lsa — "
            "o'sha (`kind: organization`). `auto` — bo'sh hisobot ochilganda o'zi to'ldiriladi. Hech narsa saqlanmaydi. "
            "Yo'q bo'lsa — `{source: null}`."
        ),
        responses={200: OpenApiTypes.OBJECT, 401: NOT_AUTHENTICATED, 403: OWNER_ONLY, 404: NOT_FOUND},
    )
    def get(self, request: Request, pk: int) -> Response:
        return Response({"source": services.prefill_source(request, pk)})


class OrgResultView(NoStoreMixin, APIView):
    """Tashkilotning e'lon bo'yicha bali."""

    @extend_schema(
        operation_id="submissions_org_result",
        tags=[TAG],
        description=(
            "Tashkilotning e'lon bo'yicha bali: shakllar vaznli o'rtachasi − kechikish − qaytarilganlik (jarima faqat shu yerda, "
            "e'lon balida ayriladi). `orgId` — AKM uchun ixtiyoriy (standart o'z tashkiloti). "
            "Qamrovdan tashqaridagi tashkilot, AKM uchun — o'zidan boshqa har qanday tashkilot — 404."
        ),
        parameters=[OrgResultQuerySerializer],
        responses={200: OrgResultSerializer, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request) -> Response:
        query = OrgResultQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return Response(services.org_result(request, query.validated_data["campaignId"], query.validated_data.get("orgId")))
