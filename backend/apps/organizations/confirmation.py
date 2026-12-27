"""AKM o'z ma'lumotini o'zi to'ldiradi va to'g'riligini tasdiqlaydi (docs/passport-spec.md 4.1).

Tasdiq pasport, «Bino va jihozlar» va profilga birga tegishli. Har tasdiq auditda qoladi (`organization.confirm`)."""

from __future__ import annotations

from typing import Any

from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request

from apps.core import audit
from apps.core.scope import Scope

from .models import DataConfirmation, Organization
from .payloads import iso


def authorize(scope: Scope, org_id: int) -> None:
    """Tashkilot ma'lumotini kim o'zgartira oladi: boshqaruvchi — hammasini, AKM — faqat o'zinikini."""
    if scope.unrestricted or scope.is_own_org(org_id):
        return
    raise PermissionDenied() if scope.can_read_org(org_id) else NotFound()


def require(scope: Scope, org_id: int, confirmed: Any) -> None:
    """AKM tasdiqlamasdan saqlay olmaydi."""
    if scope.is_own_org(org_id) and confirmed is not True:
        raise serializers.ValidationError({"confirmed": ["Ma'lumotlar to'g'riligini tasdiqlang"]})


def confirm(request: Request, org_id: int) -> None:
    org = Organization.objects.filter(pk=org_id).first()
    if org is None:
        raise NotFound()
    now = timezone.now()
    DataConfirmation.objects.update_or_create(
        organization=org, defaults={"confirmed_by": request.user, "confirmed_at": now, "is_current": True}
    )
    audit.record("organization.confirm", request=request, obj=org, after={"confirmedAt": iso(now)})


def invalidate(org_id: int) -> None:
    """Ma'lumotni AKMning o'zi emas, boshqa kishi (yoki import) o'zgartirdi — tasdiq eskirdi."""
    for record in DataConfirmation.objects.filter(organization_id=org_id, is_current=True):
        record.is_current = False
        record.save(update_fields=["is_current"])


def after_edit(request: Request, scope: Scope, org_id: int, changed: bool) -> None:
    """Saqlashdan keyin, shu tranzaksiyada: AKM — tasdiqlandi, boshqaruvchi o'zgartirgan bo'lsa — tasdiq eskirdi."""
    if scope.is_own_org(org_id):
        confirm(request, org_id)
    elif changed:
        invalidate(org_id)


def payload(org_id: int) -> dict[str, Any] | None:
    record = DataConfirmation.objects.select_related("confirmed_by").filter(organization_id=org_id).first()
    if record is None:
        return None
    return {
        "confirmedAt": iso(record.confirmed_at),
        "confirmedBy": record.confirmed_by.full_name or record.confirmed_by.login,
        "current": record.is_current,
    }
