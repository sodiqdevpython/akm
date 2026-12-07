"""Xodimlar moduli mantiqi (docs/staff-spec.md). View'lar faqat shu funksiyalarni chaqiradi.

Ruxsat qoidalari:
    • o'qish — qamrov bo'yicha (`scope.org_q`, `scope.can_read_org`): boshqaruvchi va rahbar — hammasi, viloyat AKM — o'zi va
      tumanlari, tuman AKM — o'zi. Qamrovdan tashqaridagi xodim — 404;
    • yozish (kiritish, tahrirlash, bo'shatish, hujjat, shtat birligi) — AKM faqat o'z tashkiloti uchun, boshqaruvchi — hammasi
      uchun; rahbar — faqat o'qiydi (view'dagi `allowed_roles`). Moderatsiya yo'q: saqlangani darhol amalda.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Max, Q, QuerySet
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request

from apps.core import audit
from apps.core.exceptions import VersionConflict
from apps.core.models import Role
from apps.core.permissions import current_scope
from apps.core.scope import Scope
from apps.core.uploads import inspect_any
from apps.organizations.models import Organization, OrgStatus

from . import payloads
from .models import (
    Department,
    DepartmentPosition,
    DismissalReason,
    DocumentKind,
    Employee,
    EmployeeDocument,
    Position,
    StaffUnits,
    department_level,
)
from .serializers import (
    DepartmentQuerySerializer,
    DocumentFormSerializer,
    EmployeePatchSerializer,
    EmployeeQuerySerializer,
    EmployeeWriteSerializer,
    PositionPatchSerializer,
    PositionQuerySerializer,
    PositionWriteSerializer,
    StatsQuerySerializer,
    UnitsWriteSerializer,
)

OWN_ONLY = "Faqat o'z tashkilotingiz xodimlarini o'zgartirish mumkin"
DEFAULT_PAGE_SIZE = 50
_SPACES = re.compile(r"\s+")


def today() -> date:
    return timezone.localdate()


def max_document_bytes() -> int:
    return int(getattr(settings, "AKM_STAFF_DOCUMENT_MAX_BYTES", 20 * 1024 * 1024))


def max_document_count() -> int:
    return int(getattr(settings, "AKM_STAFF_DOCUMENT_MAX_COUNT", 30))


def _bad(field: str, message: str) -> serializers.ValidationError:
    return serializers.ValidationError({field: [message]})


def _validated(serializer_class: type[serializers.Serializer], data: Any) -> dict[str, Any]:
    body = serializer_class(data=data)
    body.is_valid(raise_exception=True)
    return dict(body.validated_data)


def _query(serializer_class: type[serializers.Serializer], request: Request) -> dict[str, Any]:
    return _validated(serializer_class, {k: request.query_params.get(k) for k in request.query_params})


def can_write(scope: Scope, org_id: int) -> bool:
    """AKM — faqat o'z tashkiloti; boshqaruvchi — istalgan tashkilot; rahbar — hech qaysi."""
    return scope.is_own_org(org_id) or (scope.role == Role.MANAGER and scope.unrestricted)


# ───────────── lavozimlar ─────────────


def normalize_name(raw: str) -> str:
    return _SPACES.sub(" ", str(raw or "")).strip()


def positions(request: Request) -> list[dict[str, Any]]:
    query = _query(PositionQuerySerializer, request)
    qs = Position.objects.all()
    if not (query.get("includeInactive") and current_scope(request).role == Role.MANAGER):
        qs = qs.filter(is_active=True)
    counts = Counter(
        Employee.objects.filter(current_scope(request).org_q("organization_id"), dismissed_at__isnull=True).values_list(
            "position_id", flat=True
        )
    )
    return [payloads.position(p, counts.get(p.pk, 0)) for p in qs]


def _position_exists(name: str, exclude: int | None = None) -> bool:
    qs = Position.objects.filter(name__iexact=name)
    if exclude is not None:
        qs = qs.exclude(pk=exclude)
    return qs.exists()


@transaction.atomic
def create_position(request: Request, data: Any) -> Position:
    body = _validated(PositionWriteSerializer, data)
    name = normalize_name(body["name"])
    if not name:
        raise _bad("name", "Lavozim nomini kiriting")
    if _position_exists(name):
        raise _bad("name", "Bunday lavozim ro'yxatda bor")
    position = Position(
        name=name,
        is_management=body.get("isManagement", False),
        is_active=body.get("isActive", True),
        position=body.get("order", 100),
        created_by=request.user,
    )
    position.save()
    audit.record("staff.position_create", request=request, obj=position, after=payloads.position(position))
    return position


@transaction.atomic
def update_position(request: Request, pk: int, data: Any) -> Position:
    position = Position.objects.filter(pk=pk).first()
    if position is None:
        raise NotFound()
    body = _validated(PositionPatchSerializer, data)
    before = payloads.position(position)
    changes: dict[str, Any] = {}
    if "name" in body:
        name = normalize_name(body["name"])
        if not name:
            raise _bad("name", "Lavozim nomini kiriting")
        if _position_exists(name, exclude=position.pk):
            raise _bad("name", "Bunday lavozim ro'yxatda bor")
        changes["name"] = name
    if "isManagement" in body:
        changes["is_management"] = body["isManagement"]
    if "isActive" in body:
        changes["is_active"] = body["isActive"]
    if "order" in body:
        changes["position"] = body["order"]
    changed = [field for field, value in changes.items() if getattr(position, field) != value]
    if body["version"] != position.version:
        raise VersionConflict()
    if not changed:
        return position
    for field in changed:
        setattr(position, field, changes[field])
    position.save_versioned(expected_version=body["version"], update_fields=changed)
    after = payloads.position(position)
    audit.record(
        "staff.position_update",
        request=request,
        obj=position,
        before={k: v for k, v in before.items() if after.get(k) != v},
        after={k: v for k, v in after.items() if before.get(k) != v},
    )
    return position


def _resolve_position(
    request: Request, body: dict[str, Any], current: Position | None, department: Department | None = None
) -> Position | None:
    """`positionId` (ro'yxatdan) yoki `positionName` («Boshqa» — yangi nom umumiy ro'yxatga va tanlangan bo'limga
    qo'shiladi). None — o'zgarmaydi."""
    has_id = body.get("positionId") is not None
    name = normalize_name(body.get("positionName") or "")
    if has_id and name:
        raise _bad("positionName", "Lavozim ro'yxatdan tanlanadi yoki «Boshqa» deb yoziladi — ikkalasi birga emas")
    if has_id:
        position = Position.objects.filter(pk=body["positionId"]).first()
        if position is None:
            raise _bad("positionId", "Bunday lavozim yo'q")
        if not position.is_active and position != current:
            raise _bad("positionId", "Bu lavozim ro'yxatdan olib tashlangan — boshqasini tanlang")
        return position
    if name:
        existing = Position.objects.filter(name__iexact=name).first()
        if existing is None:
            try:
                with transaction.atomic():
                    existing = Position.objects.create(name=name, is_management=False, created_by=request.user)
            except IntegrityError:  # parallel so'rov xuddi shu nomni qo'shib ulgurdi
                existing = Position.objects.get(name__iexact=name)
            else:
                audit.record(
                    "staff.position_create", request=request, obj=existing, after={**payloads.position(existing), "source": "other"}
                )
        if department is not None:
            _link(request, department, existing)
        return existing
    return None


# ───────────── bo'limlar ─────────────


def _link(request: Request, department: Department, position: Position) -> None:
    """«Boshqa» deb yozilgan lavozimni bo'lim ro'yxatiga qo'shadi (bor bo'lsa — hech narsa qilmaydi)."""
    order = (DepartmentPosition.objects.filter(department=department).aggregate(last=Max("order"))["last"] or 0) + 1
    _, created = DepartmentPosition.objects.get_or_create(department=department, position=position, defaults={"order": order})
    if created:
        audit.record(
            "staff.department_position_add",
            request=request,
            obj=department,
            after={"departmentId": department.pk, "positionId": position.pk, "positionName": position.name, "source": "other"},
        )


def _tree_order(items: list[Department]) -> list[Department]:
    """Bo'lim, so'ng uning sektorlari (tartib bo'yicha)."""
    key = lambda d: (d.position, d.name.lower())  # noqa: E731
    children: dict[int, list[Department]] = defaultdict(list)
    for d in items:
        if d.parent_id is not None:
            children[d.parent_id].append(d)
    result: list[Department] = []
    for top in sorted((d for d in items if d.parent_id is None), key=key):
        result.append(top)
        result.extend(sorted(children.get(top.pk, []), key=key))
    seen = {d.pk for d in result}
    result.extend(d for d in items if d.pk not in seen)
    return result


def departments(request: Request) -> dict[str, Any]:
    """Tashkilot darajasiga mos bo'limlar va ulardagi lavozimlar: `orgId` berilsa — o'sha tashkilot darajasi, aks holda
    `level`, u ham bo'lmasa — foydalanuvchining o'z tashkiloti darajasi (tashkilotsiz rol — hammasi)."""
    scope = current_scope(request)
    query = _query(DepartmentQuerySerializer, request)
    level = query.get("level")
    org_id = query.get("orgId")
    if org_id is None and level is None:
        org_id = scope.org_id
    if org_id is not None:
        organization = Organization.objects.filter(pk=org_id).first()
        if organization is None or not scope.can_read_org(org_id):
            raise NotFound()
        level = department_level(organization.level)
    qs = Department.objects.filter(is_active=True).exclude(parent__is_active=False).select_related("parent")
    if level:
        qs = qs.filter(level=level)
    items = list(qs)
    by_department: dict[int, list[Position]] = defaultdict(list)
    links = (
        DepartmentPosition.objects.filter(department__in=items, position__is_active=True).select_related("position").order_by("order", "id")
    )
    for link in links:
        by_department[link.department_id].append(link.position)
    counts = Counter(
        Employee.objects.filter(scope.org_q("organization_id"), dismissed_at__isnull=True, department__isnull=False).values_list(
            "department_id", flat=True
        )
    )
    return {
        "level": level,
        "results": [payloads.department(d, by_department.get(d.pk, []), counts.get(d.pk, 0)) for d in _tree_order(items)],
    }


def _resolve_department(body: dict[str, Any], organization: Organization, current: Department | None) -> tuple[bool, Department | None]:
    """(berilganmi, bo'lim). Bo'lim tashkilot darajasiga mos bo'lishi shart (viloyat va tuman AKM ro'yxatlari alohida)."""
    if "departmentId" not in body:
        return False, current
    if body["departmentId"] is None:
        return True, None
    department = Department.objects.select_related("parent").filter(pk=body["departmentId"]).first()
    if department is None:
        raise _bad("departmentId", "Bunday bo'lim yo'q")
    if department.level != department_level(organization.level):
        raise _bad("departmentId", "Bu bo'lim tashkilot darajasiga mos emas (viloyat va tuman AKM bo'limlari alohida)")
    inactive = not department.is_active or (department.parent is not None and not department.parent.is_active)
    if inactive and department != current:
        raise _bad("departmentId", "Bu bo'lim ro'yxatdan olib tashlangan — boshqasini tanlang")
    return True, department


def _check_pair(department: Department | None, position: Position) -> None:
    if department is None:
        return
    if not DepartmentPosition.objects.filter(department=department, position=position).exists():
        raise _bad(
            "positionId",
            f"«{position.name}» lavozimi «{department.name}» bo'limida yo'q — ro'yxatdan tanlang yoki «Boshqa» deb yozing",
        )


# ───────────── xodimlar: o'qish ─────────────


def visible(scope: Scope) -> QuerySet[Employee]:
    return Employee.objects.filter(scope.org_q("organization_id")).select_related(
        "position", "department", "department__parent", "organization", "organization__region"
    )


def readable(scope: Scope, pk: int) -> Employee:
    employee = visible(scope).filter(pk=pk).first()
    if employee is None:
        raise NotFound()
    return employee


def writable(request: Request, pk: int) -> Employee:
    """Tekshiruv tartibi: qamrov (404) → egalik (403)."""
    scope = current_scope(request)
    employee = readable(scope, pk)
    if not can_write(scope, employee.organization_id):
        raise PermissionDenied(OWN_ONLY)
    return employee


def _org_filter(scope: Scope, query: dict[str, Any]) -> Q:
    q = Q()
    if query.get("orgId") is not None:
        if not scope.can_read_org(query["orgId"]):
            raise NotFound()
        q &= Q(organization_id=query["orgId"])
    if query.get("regionId") is not None:
        q &= Q(organization__region_id=query["regionId"])
    return q


def _filtered(request: Request) -> tuple[QuerySet[Employee], dict[str, Any]]:
    scope = current_scope(request)
    query = _query(EmployeeQuerySerializer, request)
    qs = visible(scope).filter(_org_filter(scope, query))
    status = query.get("status") or "active"
    now = today()
    if status == "active":
        qs = qs.filter(Q(dismissed_at__isnull=True) | Q(dismissed_at__gt=now))
    elif status == "dismissed":
        qs = qs.filter(dismissed_at__lte=now)
    if query.get("positionId") is not None:
        qs = qs.filter(position_id=query["positionId"])
    if query.get("departmentId") is not None:
        qs = qs.filter(department_id=query["departmentId"])
    if query.get("management") is not None:
        qs = qs.filter(position__is_management=query["management"])
    text = normalize_name(query.get("q") or "")
    if text:
        qs = qs.filter(full_name__icontains=text)
    qs = qs.order_by("organization__region__position", "organization__level", "organization__name", "full_name", "id")
    return qs, query


def employees(request: Request) -> dict[str, Any]:
    qs, query = _filtered(request)
    now = today()
    total = qs.count()
    size = query.get("pageSize") or DEFAULT_PAGE_SIZE
    page = query.get("page") or 1
    rows = list(qs[(page - 1) * size : page * size])
    docs = _document_counts([e.pk for e in rows])
    return {
        "results": [payloads.employee(e, now, docs.get(e.pk, 0)) for e in rows],
        "count": total,
        "page": page,
        "pageSize": size,
    }


EXPORT_LIMIT = 50_000


def export_rows(request: Request) -> list[dict[str, Any]]:
    """Excel uchun — ro'yxat filtrlari bilan, sahifalashsiz (`page` / `pageSize` e'tiborga olinmaydi)."""
    qs, _ = _filtered(request)
    now = today()
    rows = list(qs[:EXPORT_LIMIT])
    docs = _document_counts([e.pk for e in rows])
    return [{**payloads.employee(e, now, docs.get(e.pk, 0)), "regionName": e.organization.region.short_name} for e in rows]


def _document_counts(ids: list[int]) -> Counter[int]:
    return Counter(EmployeeDocument.objects.filter(employee_id__in=ids, removed_at__isnull=True).values_list("employee_id", flat=True))


def employee_detail(request: Request, pk: int) -> dict[str, Any]:
    scope = current_scope(request)
    employee = readable(scope, pk)
    return _detail(employee, scope)


def _detail(employee: Employee, scope: Scope) -> dict[str, Any]:
    docs = list(employee.documents.filter(removed_at__isnull=True).order_by("id"))
    return {
        **payloads.employee(employee, today(), len(docs)),
        "documents": [payloads.document(d) for d in docs],
        "canEdit": can_write(scope, employee.organization_id),
    }


def fresh_detail(request: Request, pk: int) -> dict[str, Any]:
    scope = current_scope(request)
    return _detail(readable(scope, pk), scope)


# ───────────── xodimlar: yozish ─────────────

#: JSON kaliti → model maydoni (oddiy maydonlar)
SIMPLE = {
    "fullName": "full_name",
    "birthDate": "birth_date",
    "gender": "gender",
    "education": "education",
    "rate": "rate",
    "hiredAt": "hired_at",
    "priorExperienceYears": "prior_experience_years",
    "phone": "phone",
    "note": "note",
    "dismissedAt": "dismissed_at",
    "dismissalReason": "dismissal_reason",
    "dismissalNote": "dismissal_note",
}
TRAINING = {
    "lastCourseAt": "last_course_at",
    "seminars": "attended_seminars",
    "webinars": "attended_webinars",
    "certificates": "has_certificates",
}
SKILLS = {
    "librarySystems": "skill_library_systems",
    "excel": "skill_excel",
    "eResources": "skill_e_resources",
    "socialMedia": "skill_social_media",
}


def _apply(employee: Employee, body: dict[str, Any]) -> None:
    for key, field in SIMPLE.items():
        if key in body:
            value = body[key]
            if key in ("fullName", "phone", "note", "dismissalNote"):
                value = normalize_name(value) if key in ("fullName", "phone") else str(value or "").strip()
            if key == "dismissalReason":
                value = value or ""
            setattr(employee, field, value)
    for group, mapping in (("training", TRAINING), ("skills", SKILLS)):
        if group in body:
            for key, field in mapping.items():
                setattr(employee, field, body[group][key])


def _check(employee: Employee) -> None:
    """Natijaviy holat tekshiruvi (saqlashdan oldin)."""
    now = today()
    errors: dict[str, list[str]] = {}
    if not employee.full_name:
        errors["fullName"] = ["F.I.Sh. ni kiriting"]
    if employee.birth_date and not (date(1930, 1, 1) <= employee.birth_date <= date(now.year - 14, now.month, min(now.day, 28))):
        errors["birthDate"] = ["Tug'ilgan sana noto'g'ri (xodim kamida 14 yoshda bo'lishi kerak)"]
    if employee.hired_at:
        if employee.hired_at > now:
            errors["hiredAt"] = ["Ishga qabul qilingan sana kelajakda bo'lishi mumkin emas"]
        elif employee.birth_date and employee.hired_at <= employee.birth_date:
            errors["hiredAt"] = ["Ishga qabul qilingan sana tug'ilgan sanadan keyin bo'lishi kerak"]
    if employee.last_course_at and employee.last_course_at > now:
        errors["training"] = ["Malaka oshirish sanasi kelajakda bo'lishi mumkin emas"]
    if employee.dismissed_at is None:
        employee.dismissal_reason = ""
        employee.dismissal_note = ""
    else:
        if employee.dismissed_at > now:
            errors["dismissedAt"] = ["Bo'shatilgan sana kelajakda bo'lishi mumkin emas"]
        elif employee.hired_at and employee.dismissed_at < employee.hired_at:
            errors["dismissedAt"] = ["Bo'shatilgan sana ishga qabul qilingan sanadan oldin bo'lishi mumkin emas"]
        if not employee.dismissal_reason:
            errors["dismissalReason"] = ["Ishdan bo'shatish sababini tanlang"]
        elif employee.dismissal_reason not in DismissalReason.values:
            errors["dismissalReason"] = ["Noma'lum sabab"]
    if errors:
        raise serializers.ValidationError(errors)


@transaction.atomic
def create_employee(request: Request, data: Any) -> Employee:
    scope = current_scope(request)
    body = _validated(EmployeeWriteSerializer, data)
    org_id = body.get("orgId")
    if org_id is None:
        if scope.org_id is None:
            raise _bad("orgId", "Tashkilotni tanlang")
        org_id = scope.org_id
    organization = Organization.objects.filter(pk=org_id).first()
    if organization is None or not scope.can_read_org(org_id):
        raise _bad("orgId", "Bunday tashkilot yo'q")
    if not can_write(scope, org_id):
        raise PermissionDenied(OWN_ONLY)
    if organization.status != OrgStatus.ACTIVE:
        raise _bad("orgId", "Arxivdagi tashkilotga xodim qo'shib bo'lmaydi")

    _, department = _resolve_department(body, organization, None)
    position = _resolve_position(request, body, None, department)
    if position is None:
        raise _bad("positionId", "Lavozimni tanlang yoki «Boshqa» deb nomini yozing")
    _check_pair(department, position)
    employee = Employee(
        organization=organization, department=department, position=position, created_by=request.user, updated_by=request.user
    )
    _apply(employee, body)
    _check(employee)
    employee.save()
    audit.record("staff.employee_create", request=request, obj=employee, after=payloads.employee(employee, today(), 0))
    return employee


@transaction.atomic
def update_employee(request: Request, pk: int, data: Any) -> Employee:
    employee = writable(request, pk)
    body = _validated(EmployeePatchSerializer, data)
    if "orgId" in body:
        raise _bad("orgId", "Xodimning tashkiloti o'zgartirilmaydi — yangi tashkilotda yangi yozuv kiritiladi")
    if body["version"] != employee.version:
        raise VersionConflict()
    before = payloads.employee(employee, today(), 0)
    department_given, department = _resolve_department(body, employee.organization, employee.department)
    position = _resolve_position(request, body, employee.position, department)
    department_changed = department_given and department != employee.department
    if department_changed or (position is not None and position != employee.position):
        _check_pair(department, position or employee.position)
    employee.department = department
    if position is not None:
        employee.position = position
    _apply(employee, body)
    _check(employee)
    after = payloads.employee(employee, today(), 0)
    changed_keys = [k for k in after if after[k] != before.get(k)]
    if not changed_keys:
        return employee
    fields = [f.name for f in Employee._meta.concrete_fields if f.name not in ("id", "created_at", "updated_at", "version", "created_by")]
    employee.updated_by = request.user
    employee.save_versioned(expected_version=body["version"], update_fields=fields)
    action = "staff.employee_update"
    if before["dismissedAt"] is None and after["dismissedAt"] is not None:
        action = "staff.employee_dismiss"
    elif before["dismissedAt"] is not None and after["dismissedAt"] is None:
        action = "staff.employee_restore"
    audit.record(
        action,
        request=request,
        obj=employee,
        before={k: before.get(k) for k in changed_keys},
        after={k: after[k] for k in changed_keys},
    )
    return employee


# ───────────── hujjatlar ─────────────

DOCUMENT_FORM_KEYS = ("file", "kind", "number", "issuedAt")


@transaction.atomic
def add_document(request: Request, pk: int) -> EmployeeDocument:
    employee = writable(request, pk)
    unknown = [key for key in request.data if key not in DOCUMENT_FORM_KEYS]
    if unknown:
        raise serializers.ValidationError({str(key): ["Noma'lum maydon"] for key in unknown})
    upload = request.FILES.get("file")
    if upload is None:
        raise _bad("file", "Fayl yuborilmagan")
    meta = _validated(DocumentFormSerializer, {k: request.data.get(k) for k in ("kind", "number", "issuedAt") if k in request.data})
    name, mime = inspect_any(upload, max_bytes=max_document_bytes())
    limit = max_document_count()
    if EmployeeDocument.objects.filter(employee=employee, removed_at__isnull=True).count() >= limit:
        raise _bad("file", f"Bitta xodimga ko'pi bilan {limit} ta hujjat biriktiriladi")
    document = EmployeeDocument(
        employee=employee,
        kind=meta.get("kind") or DocumentKind.HIRE_ORDER,
        number=str(meta.get("number") or "").strip(),
        issued_at=meta.get("issuedAt"),
        name=name,
        size=upload.size,
        mime=mime,
        uploaded_by=request.user,
    )
    document.file.save(name, upload, save=False)  # diskdagi nom — tasodifiy (`document_path`)
    document.save()
    audit.record("staff.document_add", request=request, obj=employee, after=payloads.document(document))
    return document


def document_for_download(request: Request, pk: int, document_id: int) -> EmployeeDocument:
    employee = readable(current_scope(request), pk)
    document = EmployeeDocument.objects.filter(employee=employee, pk=document_id, removed_at__isnull=True).first()
    if document is None:
        raise NotFound()
    return document


@transaction.atomic
def remove_document(request: Request, pk: int, document_id: int) -> None:
    employee = writable(request, pk)
    document = EmployeeDocument.objects.filter(employee=employee, pk=document_id, removed_at__isnull=True).first()
    if document is None:
        raise NotFound()
    document.removed_at = timezone.now()
    document.removed_by = request.user
    document.save(update_fields=["removed_at", "removed_by"])
    audit.record("staff.document_remove", request=request, obj=employee, before={"documentId": document.pk, "name": document.name})


# ───────────── shtat birligi ─────────────


@transaction.atomic
def set_units(request: Request, org_id: int, data: Any) -> dict[str, Any]:
    scope = current_scope(request)
    if not scope.can_read_org(org_id) or not Organization.objects.filter(pk=org_id).exists():
        raise NotFound()
    if not can_write(scope, org_id):
        raise PermissionDenied("Faqat o'z tashkilotingiz shtat birligini o'zgartirish mumkin")
    body = _validated(UnitsWriteSerializer, data)
    units = StaffUnits.objects.select_for_update().filter(organization_id=org_id).first()
    before = None if units is None else _num(units.approved)
    if units is None:
        units = StaffUnits(organization_id=org_id, approved=body["approvedUnits"], updated_by=request.user)
    else:
        units.approved = body["approvedUnits"]
        units.updated_by = request.user
    if before != _num(body["approvedUnits"]):
        units.save()
        audit.record(
            "staff.units_update",
            request=request,
            obj=units,
            before={"approvedUnits": before},
            after={"approvedUnits": _num(units.approved)},
        )
    return {"orgId": org_id, "approvedUnits": _num(units.approved)}


def _num(value: Decimal | None) -> float | None:
    if value is None:
        return None
    number = float(value)
    return int(number) if number.is_integer() else number


# ───────────── statistika (KADR bo'limi) ─────────────


@dataclass
class _Window:
    start: date
    end: date


def _active_on(employee: Employee, day: date) -> bool:
    return employee.hired_at <= day and (employee.dismissed_at is None or employee.dismissed_at > day)


def stats(request: Request) -> dict[str, Any]:
    scope = current_scope(request)
    query = _query(StatsQuerySerializer, request)
    now = today()
    window = _Window(query.get("dateFrom") or date(now.year, 1, 1), query.get("dateTo") or now)
    if window.end < window.start:
        raise _bad("dateTo", "Davr oxiri boshidan oldin bo'lishi mumkin emas")

    org_q = _org_filter(scope, query)
    everyone = list(visible(scope).filter(org_q))
    active = [e for e in everyone if _active_on(e, now)]

    orgs = Organization.objects.filter(scope.org_q("id"), status=OrgStatus.ACTIVE).select_related("region")
    if query.get("orgId") is not None:
        orgs = Organization.objects.filter(pk=query["orgId"]).select_related("region")
    if query.get("regionId") is not None:
        orgs = orgs.filter(region_id=query["regionId"])
    orgs = orgs.order_by("region__position", "level", "name")
    org_list = list(orgs)
    units = dict(StaffUnits.objects.filter(organization_id__in=[o.pk for o in org_list]).values_list("organization_id", "approved"))

    def summary(people: list[Employee], all_people: list[Employee], unit_values: list[Decimal]) -> dict[str, Any]:
        rate_sum = sum((e.rate for e in people), Decimal(0))
        approved = sum(unit_values, Decimal(0)) if unit_values else None
        hired = [e for e in all_people if window.start <= e.hired_at <= window.end]
        dismissed = [e for e in all_people if e.dismissed_at is not None and window.start <= e.dismissed_at <= window.end]
        start_count = sum(1 for e in all_people if _active_on(e, window.start))
        end_count = sum(1 for e in all_people if _active_on(e, window.end))
        average = (start_count + end_count) / 2
        return {
            "approvedUnits": _num(approved),
            "activeCount": len(people),
            "occupiedUnits": _num(rate_sum),
            "vacancy": _num(approved - rate_sum) if approved is not None else None,
            "hired": len(hired),
            "dismissed": len(dismissed),
            "turnoverRate": round(len(dismissed) / average * 100, 1) if average else None,
        }

    by_org_people: dict[int, list[Employee]] = defaultdict(list)
    for e in everyone:
        by_org_people[e.organization_id].append(e)
    last_change = dict(
        Employee.objects.filter(organization_id__in=[o.pk for o in org_list])
        .values("organization_id")
        .annotate(last=Max("updated_at"))
        .values_list("organization_id", "last")
    )
    by_org = []
    for org in org_list:
        people = by_org_people.get(org.pk, [])
        row = summary([e for e in people if _active_on(e, now)], people, [units[org.pk]] if org.pk in units else [])
        changed = last_change.get(org.pk)
        by_org.append(
            {
                "orgId": org.pk,
                "name": org.name,
                "shortName": org.short_name,
                "level": org.level,
                "regionId": org.region_id,
                "regionName": org.region.short_name,
                **row,
                "lastUpdatedAt": timezone.localtime(changed).isoformat() if changed else None,
            }
        )

    unit_values = [units[o.pk] for o in org_list if o.pk in units]
    reasons = Counter(e.dismissal_reason for e in everyone if e.dismissed_at is not None and window.start <= e.dismissed_at <= window.end)
    positions_count = Counter((e.position_id, e.position.name, e.position.is_management) for e in active)
    departments_count = Counter((e.department_id, e.department.path if e.department else None) for e in active)
    return {
        "dateFrom": window.start.isoformat(),
        "dateTo": window.end.isoformat(),
        "asOf": now.isoformat(),
        "summary": {
            **summary(active, everyone, unit_values),
            "orgsWithUnits": len(unit_values),
            "orgsTotal": len(org_list),
            "orgsWithEmployees": sum(1 for o in org_list if by_org_people.get(o.pk)),
        },
        "gender": dict(Counter(e.gender for e in active)),
        "education": dict(Counter(e.education for e in active)),
        "age": _buckets([payloads.age(e.birth_date, now) for e in active], AGE_BUCKETS),
        "experience": _buckets([payloads.experience(e, now) for e in active], EXPERIENCE_BUCKETS),
        "averageExperience": round(sum(payloads.experience(e, now) for e in active) / len(active), 1) if active else None,
        "training": {
            "courseRecent": sum(1 for e in active if payloads.course_recent(e, now)),
            "courseOverdue": sum(1 for e in active if not payloads.course_recent(e, now)),
            "seminars": sum(1 for e in active if e.attended_seminars),
            "webinars": sum(1 for e in active if e.attended_webinars),
            "certificates": sum(1 for e in active if e.has_certificates),
        },
        "skills": {
            "librarySystems": sum(1 for e in active if e.skill_library_systems),
            "excel": sum(1 for e in active if e.skill_excel),
            "eResources": sum(1 for e in active if e.skill_e_resources),
            "socialMedia": sum(1 for e in active if e.skill_social_media),
        },
        "dismissalReasons": {reason: reasons.get(reason, 0) for reason in DismissalReason.values},
        "management": sum(1 for e in active if e.position.is_management),
        "positions": [
            {"positionId": pid, "name": name, "isManagement": mgmt, "count": count}
            for (pid, name, mgmt), count in sorted(positions_count.items(), key=lambda item: (not item[0][2], -item[1], item[0][1]))
        ],
        "departments": [
            {"departmentId": did, "name": name, "count": count}
            for (did, name), count in sorted(departments_count.items(), key=lambda item: (item[0][0] is None, -item[1], item[0][1] or ""))
        ],
        "byOrg": by_org,
    }


#: (kalit, quyi chegara — shu jumladan, yuqori chegara — shu jumladan emas)
AGE_BUCKETS = (("under18", 0, 18), ("18-30", 18, 31), ("31-50", 31, 51), ("51-59", 51, 60), ("60+", 60, 1000))
EXPERIENCE_BUCKETS = (("lt1", 0, 1), ("1-5", 1, 5), ("5-10", 5, 10), ("10+", 10, 1000))


def _buckets(values: list[float], buckets: tuple[tuple[str, float, float], ...]) -> dict[str, int]:
    result = {key: 0 for key, _, _ in buckets}
    for value in values:
        for key, low, high in buckets:
            if low <= value < high:
                result[key] += 1
                break
    return result
