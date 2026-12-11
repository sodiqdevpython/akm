"""API javoblarini yig'ish: tashkilot (qamrov bo'yicha to'liq yoki qisqartirilgan), tarix, hudud, moderatsiya so'rovi.

Qisqartirish qoidasi (reja 2.2, 22-invariant): qamrovdan tashqaridagi tashkilot — faqat nomi, darajasi, hududi;
direktor, telefonlar, manzil, suratlar, tarix chiqarilmaydi (`profile.redact`).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from django.db.models import Case, IntegerField, Prefetch, QuerySet, Value, When
from django.utils import timezone

from apps.core.models import AuditLog
from apps.core.scope import Scope

from . import profile
from .models import MobilePoint, Organization, OrganizationPhoto, OrgLevel, ProfileChangeRequest, Region

ORG_OBJECT_TYPE = "organizations.organization"

HISTORY_LIMIT = 100
#: tashkilot tarixida ko'rinadigan audit amallari → izoh
HISTORY_NOTES: dict[str, str | None] = {
    "organization.create": None,
    "organization.update": None,
    "organization.update_moderated": "Moderatsiya orqali tasdiqlandi",
    "organization.archive": "Arxivlandi",
    "organization.activate": "Qayta faollashtirildi",
    "organization.move": "Boshqa hududga ko'chirildi",
    "organization.import": "Savolnomadan import",
}


def iso(value: datetime | None) -> str | None:
    """Vaqt — Toshkent vaqti bilan ISO ko'rinishida (boshqa endpointlardagi kabi)."""
    return timezone.localtime(value).isoformat() if value else None


def organizations() -> QuerySet[Organization]:
    """Javob uchun tashkilotlar: profil ro'yxatlari (suratlar, punktlar) oldindan yuklangan."""
    return Organization.objects.prefetch_related(
        Prefetch(
            "photos", queryset=OrganizationPhoto.objects.filter(removed_at__isnull=True).order_by("position", "id"), to_attr="active_photos"
        ),
        Prefetch(
            "mobile_points",
            queryset=MobilePoint.objects.filter(removed_at__isnull=True).order_by("position", "id"),
            to_attr="active_mobile_points",
        ),
    )


def ordered(queryset: QuerySet[Organization]) -> QuerySet[Organization]:
    """Milliy kutubxona → hududlar tartibida: viloyat AKM, keyin uning tumanlari (nomi bo'yicha)."""
    national_first = Case(When(level=OrgLevel.NATIONAL, then=Value(0)), default=Value(1), output_field=IntegerField())
    region_first = Case(When(level=OrgLevel.DISTRICT, then=Value(1)), default=Value(0), output_field=IntegerField())
    return queryset.order_by(national_first, "region__position", "region_id", region_first, "name", "id")


def organization(org: Organization, scope: Scope) -> dict[str, Any]:
    restricted = not scope.can_read_org(org.pk)
    flat = profile.flatten(org)
    if restricted:
        flat = profile.redact(flat)
    return {
        "id": org.pk,
        "code": org.code,
        "level": org.level,
        "parentId": org.parent_id,
        "name": org.name,
        "shortName": org.short_name,
        "type": org.type,
        "regionId": org.region_id,
        "status": org.status,
        "version": org.version,
        "updatedAt": iso(org.updated_at),
        "restricted": restricted,
        "profile": profile.nest(flat),
    }


def card(org: Organization, scope: Scope) -> dict[str, Any]:
    payload = organization(org, scope)
    payload["history"] = [] if payload["restricted"] else history(org)
    return payload


def history(org: Organization) -> list[dict[str, Any]]:
    """O'zgarishlar tarixi (yangisi birinchi) — audit jurnalidan: har bir o'zgargan maydon alohida qator."""
    entries = (
        AuditLog.objects.filter(object_type=ORG_OBJECT_TYPE, object_id=str(org.pk), action__in=list(HISTORY_NOTES))
        .select_related("actor")
        .order_by("-id")[:HISTORY_LIMIT]
    )
    rows: list[dict[str, Any]] = []
    for entry in entries:
        common = {"at": iso(entry.created_at), "by": entry.actor.full_name if entry.actor else "Tizim", "note": HISTORY_NOTES[entry.action]}
        before, after = entry.before or {}, entry.after or {}
        if entry.action == "organization.create":
            rows.append({"id": str(entry.pk), **common, "field": "created", "from": None, "to": after.get("name")})
            continue
        for field in sorted(after, key=profile.rank):
            rows.append({"id": f"{entry.pk}:{field}", **common, "field": field, "from": before.get(field), "to": after[field]})
    return rows


def region(item: Region) -> dict[str, Any]:
    has_tile = item.tile_x is not None and item.tile_y is not None
    return {
        "id": item.pk,
        "code": item.code,
        "name": item.name,
        "shortName": item.short_name,
        "population": item.population,
        "tile": {"x": item.tile_x, "y": item.tile_y} if has_tile else None,
    }


def _person(user: Any) -> dict[str, Any] | None:
    return {"id": user.pk, "fullName": user.full_name} if user is not None else None


def profile_request(item: ProfileChangeRequest) -> dict[str, Any]:
    return {
        "id": item.pk,
        "orgId": item.organization_id,
        "status": item.status,
        "changes": item.changes,
        "requestedBy": _person(item.requested_by),
        "requestedAt": iso(item.created_at),
        "decidedBy": _person(item.decided_by),
        "decidedAt": iso(item.decided_at),
        "note": item.note,
        "version": item.version,
    }
