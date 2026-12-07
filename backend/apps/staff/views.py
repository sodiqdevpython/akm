"""Xodimlar API'si: `/api/staff/…`. Mantiq — `services.py`, javoblar — `payloads.py` (docs/staff-spec.md)."""

from __future__ import annotations

from django.http import FileResponse, HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import audit
from apps.core.auth_views import NoStoreMixin
from apps.core.models import Role
from apps.core.schema import NOT_AUTHENTICATED, VALIDATION_ERROR, error

from . import export, payloads, services
from .serializers import (
    DepartmentQuerySerializer,
    EmployeePatchSerializer,
    EmployeeQuerySerializer,
    EmployeeWriteSerializer,
    PositionPatchSerializer,
    PositionQuerySerializer,
    PositionWriteSerializer,
    StatsQuerySerializer,
    UnitsWriteSerializer,
)

TAG = "staff"
WRITERS = (Role.AKM, Role.MANAGER)
OBJECT = OpenApiResponse(response=OpenApiTypes.OBJECT)
ROLE_REQUIRED = error("Rol tanlanmagan (`role_required`)")
FORBIDDEN = error("Ruxsat yo'q: rahbar faqat o'qiydi, AKM — faqat o'z tashkiloti (`permission_denied`)")
MANAGER_ONLY = error("Faqat boshqaruvchi (`permission_denied`)")
NOT_FOUND = error("Topilmadi yoki qamrovdan tashqarida (`not_found`)")
CONFLICT = error("Eskirgan versiya (`conflict`)")


class PositionListView(NoStoreMixin, APIView):
    """Lavozimlar ma'lumotnomasi."""

    allowed_roles = {"GET": None, "POST": (Role.MANAGER,)}

    @extend_schema(
        operation_id="staff_positions_list",
        tags=[TAG],
        parameters=[PositionQuerySerializer],
        description="Faol lavozimlar (boshqaruvchi `includeInactive=true` bilan — hammasi). `employees` — qamrovdagi ishlayotgan xodimlar soni.",
        responses={200: OBJECT, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED},
    )
    def get(self, request: Request) -> Response:
        return Response({"results": services.positions(request)})

    @extend_schema(
        operation_id="staff_positions_create",
        tags=[TAG],
        request=PositionWriteSerializer,
        responses={201: OBJECT, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: MANAGER_ONLY},
    )
    def post(self, request: Request) -> Response:
        position = services.create_position(request, request.data)
        return Response(payloads.position(position), status=status.HTTP_201_CREATED)


class PositionDetailView(NoStoreMixin, APIView):
    allowed_roles = (Role.MANAGER,)

    @extend_schema(
        operation_id="staff_positions_update",
        tags=[TAG],
        request=PositionPatchSerializer,
        description="Nomi, boshqaruv xodimi belgisi, faolligi, tartibi. Lavozim o'chirilmaydi — nofaol qilinadi.",
        responses={200: OBJECT, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: MANAGER_ONLY, 404: NOT_FOUND, 409: CONFLICT},
    )
    def patch(self, request: Request, pk: int) -> Response:
        return Response(payloads.position(services.update_position(request, pk, request.data)))


class DepartmentListView(NoStoreMixin, APIView):
    """Bo'limlar (sektorlar) va ularda tanlanadigan lavozimlar — tashkilot darajasiga qarab."""

    @extend_schema(
        operation_id="staff_departments_list",
        tags=[TAG],
        parameters=[DepartmentQuerySerializer],
        description=(
            "Viloyat (Qoraqalpog'iston, Toshkent sh.) AKM va tuman (shahar) AKM bo'limlari alohida. `orgId` — o'sha tashkilot "
            "darajasi; berilmasa `level`, u ham bo'lmasa — o'z tashkilotingiz darajasi. Sektorda `parentId` bor; "
            "ro'yxat tartibi: bo'lim, so'ng uning sektorlari."
        ),
        responses={200: OBJECT, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request) -> Response:
        return Response(services.departments(request))


class EmployeeListView(NoStoreMixin, APIView):
    """Xodimlar ro'yxati (qamrov bo'yicha) va yangi xodim kiritish."""

    allowed_roles = {"GET": None, "POST": WRITERS}

    @extend_schema(
        operation_id="staff_employees_list",
        tags=[TAG],
        parameters=[EmployeeQuerySerializer],
        description="Sahifalangan ro'yxat. `status` standart — `active` (ishlayotganlar).",
        responses={200: OBJECT, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request) -> Response:
        return Response(services.employees(request))

    @extend_schema(
        operation_id="staff_employees_create",
        tags=[TAG],
        request=EmployeeWriteSerializer,
        description="Kiritilgan ma'lumot darhol amalda (moderatsiya yo'q). «Boshqa» lavozim (`positionName`) umumiy ro'yxatga qo'shiladi.",
        responses={201: OBJECT, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: FORBIDDEN},
    )
    def post(self, request: Request) -> Response:
        employee = services.create_employee(request, request.data)
        return Response(services.fresh_detail(request, employee.pk), status=status.HTTP_201_CREATED)


class EmployeeDetailView(NoStoreMixin, APIView):
    allowed_roles = {"GET": None, "PATCH": WRITERS}

    @extend_schema(
        operation_id="staff_employees_detail",
        tags=[TAG],
        responses={200: OBJECT, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request, pk: int) -> Response:
        return Response(services.employee_detail(request, pk))

    @extend_schema(
        operation_id="staff_employees_update",
        tags=[TAG],
        request=EmployeePatchSerializer,
        description=(
            "Tahrirlash, ishdan bo'shatish (`dismissedAt` + `dismissalReason`) yoki xato bo'shatishni bekor qilish "
            "(`dismissedAt: null`). Xodim o'chirilmaydi."
        ),
        responses={200: OBJECT, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: FORBIDDEN, 404: NOT_FOUND, 409: CONFLICT},
    )
    def patch(self, request: Request, pk: int) -> Response:
        services.update_employee(request, pk, request.data)
        return Response(services.fresh_detail(request, pk))


class EmployeeExportView(NoStoreMixin, APIView):
    @extend_schema(
        operation_id="staff_employees_export",
        tags=[TAG],
        parameters=[EmployeeQuerySerializer],
        description="Ro'yxat filtrlari bo'yicha Excel (sahifalashsiz).",
        responses={
            (200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"): OpenApiResponse(response=OpenApiTypes.BINARY),
            401: NOT_AUTHENTICATED,
            403: ROLE_REQUIRED,
        },
    )
    def get(self, request: Request) -> HttpResponse:
        rows = services.export_rows(request)
        content = export.workbook(rows)
        audit.record("staff.export", request=request, object_type="staff.employee", after={"rows": len(rows)})
        response = HttpResponse(content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = 'attachment; filename="xodimlar.xlsx"'
        return response


class EmployeeDocumentListView(NoStoreMixin, APIView):
    allowed_roles = WRITERS
    parser_classes = [MultiPartParser]

    @extend_schema(
        operation_id="staff_documents_add",
        tags=[TAG],
        request={"multipart/form-data": OpenApiTypes.OBJECT},
        description="Buyruq yoki boshqa hujjat (`file`, `kind?`, `number?`, `issuedAt?`). Istalgan tur — bajariladigan fayldan tashqari.",
        responses={201: OBJECT, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: FORBIDDEN, 404: NOT_FOUND},
    )
    def post(self, request: Request, pk: int) -> Response:
        document = services.add_document(request, pk)
        return Response(payloads.document(document), status=status.HTTP_201_CREATED)


class EmployeeDocumentDetailView(NoStoreMixin, APIView):
    allowed_roles = WRITERS

    @extend_schema(
        operation_id="staff_documents_remove",
        tags=[TAG],
        description="Hujjatni olib tashlaydi (yozuv va fayl saqlanib qoladi).",
        responses={204: None, 401: NOT_AUTHENTICATED, 403: FORBIDDEN, 404: NOT_FOUND},
    )
    def delete(self, request: Request, pk: int, document_id: int) -> Response:
        services.remove_document(request, pk, document_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EmployeeDocumentDownloadView(NoStoreMixin, APIView):
    @extend_schema(
        operation_id="staff_documents_download",
        tags=[TAG],
        responses={
            (200, "application/octet-stream"): OpenApiResponse(response=OpenApiTypes.BINARY, description="Fayl mazmuni"),
            401: NOT_AUTHENTICATED,
            403: ROLE_REQUIRED,
            404: NOT_FOUND,
        },
    )
    def get(self, request: Request, pk: int, document_id: int) -> FileResponse:
        document = services.document_for_download(request, pk, document_id)
        try:
            handle = document.file.open("rb")
        except FileNotFoundError as e:
            raise NotFound() from e
        response = FileResponse(handle, as_attachment=True, filename=document.name, content_type="application/octet-stream")
        response["X-Content-Type-Options"] = "nosniff"
        return response


class StaffStatsView(NoStoreMixin, APIView):
    @extend_schema(
        operation_id="staff_stats",
        tags=[TAG],
        parameters=[StatsQuerySerializer],
        description="KADR bo'limi ko'rsatkichlari (shtat, jins, ma'lumot, yosh, staj, malaka, ko'nikmalar, kadrlar oqimi) va tashkilotlar kesimi.",
        responses={200: OBJECT, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: ROLE_REQUIRED, 404: NOT_FOUND},
    )
    def get(self, request: Request) -> Response:
        return Response(services.stats(request))


class StaffUnitsView(NoStoreMixin, APIView):
    allowed_roles = WRITERS

    @extend_schema(
        operation_id="staff_units_set",
        tags=[TAG],
        request=UnitsWriteSerializer,
        description="Tashkilotning tasdiqlangan shtat birligi.",
        responses={200: OBJECT, 400: VALIDATION_ERROR, 401: NOT_AUTHENTICATED, 403: FORBIDDEN, 404: NOT_FOUND},
    )
    def put(self, request: Request, org_id: int) -> Response:
        return Response(services.set_units(request, org_id, request.data))
