"""Xodimlar moduli: JSON javoblari (camelCase)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from django.utils import timezone

from .models import Department, Employee, EmployeeDocument, Position

#: «3 yildan ortiq vaqt davomida malaka oshirish kursini tugatmagan» chegarasi
COURSE_YEARS = 3


def _num(value: Decimal | float | int | None) -> float | int | None:
    if value is None:
        return None
    number = float(value)
    return int(number) if number.is_integer() else number


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def age(birth: date, today: date) -> int:
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def experience(employee: Employee, today: date) -> float:
    """Umumiy ish staji (yil): oldingi staj + shu tashkilotdagi (bo'shatilgan bo'lsa — bo'shatilgan sanagacha)."""
    end = employee.dismissed_at or today
    here = max((end - employee.hired_at).days, 0) / 365.25 if employee.hired_at else 0.0
    return round(float(employee.prior_experience_years or 0) + here, 1)


def course_recent(employee: Employee, today: date) -> bool:
    last = employee.last_course_at
    if last is None:
        return False
    try:
        border = today.replace(year=today.year - COURSE_YEARS)
    except ValueError:  # 29-fevral
        border = today.replace(year=today.year - COURSE_YEARS, day=28)
    return last >= border


def position(p: Position, employees: int | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": p.pk,
        "name": p.name,
        "isManagement": p.is_management,
        "isActive": p.is_active,
        "order": p.position,
        "version": p.version,
    }
    if employees is not None:
        data["employees"] = employees
    return data


def department(d: Department, positions: list[Position], employees: int | None = None) -> dict[str, Any]:
    """Bo'lim (sektor bo'lsa — `parentId`) va unda tanlanadigan lavozimlar (bo'limdagi tartib bilan)."""
    data: dict[str, Any] = {
        "id": d.pk,
        "name": d.name,
        "path": d.path,
        "level": d.level,
        "parentId": d.parent_id,
        "order": d.position,
        "isActive": d.is_active,
        "positions": [{"id": p.pk, "name": p.name, "isManagement": p.is_management} for p in positions],
    }
    if employees is not None:
        data["employees"] = employees
    return data


def employee(e: Employee, today: date, documents: int, has_objective: bool = False) -> dict[str, Any]:
    dismissed = e.dismissed_at is not None and e.dismissed_at <= today
    return {
        "id": e.pk,
        "orgId": e.organization_id,
        "orgName": e.organization.short_name if e.organization_id else None,
        "regionId": e.organization.region_id if e.organization_id else None,
        "fullName": e.full_name,
        "birthDate": _iso(e.birth_date),
        "age": age(e.birth_date, today) if e.birth_date else None,
        "gender": e.gender,
        "departmentId": e.department_id,
        "departmentName": e.department.path if e.department_id and e.department else None,
        "positionId": e.position_id,
        "positionName": e.position.name if e.position_id else None,
        "isManagement": bool(e.position_id and e.position.is_management),
        "education": e.education,
        "rate": _num(e.rate),
        "hiredAt": _iso(e.hired_at),
        "priorExperienceYears": _num(e.prior_experience_years),
        "experienceYears": experience(e, today) if e.hired_at else None,
        "phone": e.phone,
        "training": {
            "lastCourseAt": _iso(e.last_course_at),
            "seminars": e.attended_seminars,
            "webinars": e.attended_webinars,
            "certificates": e.has_certificates,
            "courseRecent": course_recent(e, today),
        },
        "skills": {
            "librarySystems": e.skill_library_systems,
            "excel": e.skill_excel,
            "eResources": e.skill_e_resources,
            "socialMedia": e.skill_social_media,
        },
        "note": e.note,
        "status": "dismissed" if dismissed else "active",
        "dismissedAt": _iso(e.dismissed_at),
        "dismissalReason": e.dismissal_reason or None,
        "dismissalNote": e.dismissal_note,
        "documentCount": documents,
        "hasObjective": has_objective,
        "version": e.version,
        "createdAt": timezone.localtime(e.created_at).isoformat() if e.created_at else None,
        "updatedAt": timezone.localtime(e.updated_at).isoformat() if e.updated_at else None,
    }


def document(d: EmployeeDocument) -> dict[str, Any]:
    return {
        "id": d.pk,
        "employeeId": d.employee_id,
        "kind": d.kind,
        "number": d.number,
        "issuedAt": _iso(d.issued_at),
        "name": d.name,
        "size": d.size,
        "mime": d.mime,
        "uploadedAt": timezone.localtime(d.created_at).isoformat() if d.created_at else None,
    }
