"""Tashkilotlar ustidagi amallar. Har biri bitta tranzaksiyada bajariladi va audit jurnaliga yoziladi.

  • `update_profile` — boshqaruvchi: darhol saqlaydi; AKM (o'z tashkiloti): moderatsiya so'rovi yaratadi;
  • `decide` — moderatsiya qarori (tasdiqlansa o'zgarishlar profilga yoziladi);
  • `create`, `set_status` (arxivlash / faollashtirish), `move` (boshqa hududga ko'chirish) — reestr amallari.

Kim nimaga haqli ekani: rol — view'dagi `allowed_roles`, tashkilot — `Scope` (`apps/core/scope.py`).
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import PurePosixPath
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request

from apps.core import audit
from apps.core.exceptions import StateConflict, VersionConflict
from apps.core.scope import Scope

from . import confirmation, profile
from .models import (
    TYPES_BY_LEVEL,
    MobilePoint,
    Organization,
    OrganizationPhoto,
    OrgLevel,
    OrgStatus,
    ProfileChangeRequest,
    Region,
    RequestStatus,
)
from .serializers import OrganizationPatchSerializer


class RegistryFieldDenied(PermissionDenied):
    """AKM reestr maydonini (nomi, qisqa nomi, turi) o'zgartirmoqchi bo'ldi — bu faqat boshqaruvchiga."""

    default_detail = "Tashkilot nomi, qisqa nomi va turini faqat boshqaruvchi o'zgartiradi. AKM faqat profil maydonlarini o'zgartira oladi"
    default_code = "permission_denied"


def locked(model: type[Any], pk: int) -> Any:
    """Yozuvni tranzaksiya oxirigacha qulflab o'qiydi (holat o'tishlari ketma-ket bajarilsin). Yo'q bo'lsa — 404."""
    obj = model._default_manager.select_for_update().filter(pk=pk).first()
    if obj is None:
        raise NotFound()
    return obj


def check_type(level: str, type_: str) -> None:
    if type_ not in TYPES_BY_LEVEL[level]:
        allowed = ", ".join(f"«{t}»" for t in TYPES_BY_LEVEL[level])
        raise serializers.ValidationError({"type": [f"Bu darajadagi tashkilot turi: {allowed}"]})


def region_organization(region_id: int) -> Organization | None:
    """Hududning faol viloyat AKMi (har hududda ko'pi bilan bitta — baza cheklovi)."""
    return Organization.objects.filter(region_id=region_id, level=OrgLevel.REGION, status=OrgStatus.ACTIVE).first()


# ───────────── profil ─────────────


def validate_patch(org: Organization, data: Any) -> tuple[int, dict[str, Any]]:
    """So'rov tanasini tekshiradi. Qaytaradi: (mijoz o'qigan versiya, yo'l → kanonik qiymat)."""
    context = {
        "photo_ids": set(OrganizationPhoto.objects.filter(organization=org, removed_at__isnull=True).values_list("pk", flat=True)),
        "mobile_point_ids": set(MobilePoint.objects.filter(organization=org, removed_at__isnull=True).values_list("pk", flat=True)),
    }
    serializer = OrganizationPatchSerializer(data=data, context=context)
    serializer.is_valid(raise_exception=True)
    validated = dict(serializer.validated_data)
    version = validated.pop("version")
    wanted = profile.flatten_input(validated)
    if "type" in wanted:
        check_type(org.level, wanted["type"])
    return version, wanted


def _revalidate(org: Organization, wanted: Mapping[str, Any]) -> dict[str, Any]:
    """Saqlangan moderatsiya so'rovini qo'llashdan oldin bugungi qoidalar bilan qayta tekshiradi.

    So'rov yaratilganda tekshirilgan, lekin u kutib turgan vaqtda qoidalar o'zgargan bo'lishi mumkin. Suratlar va
    punktlar id'lari tekshirilmaydi: bu orada olib tashlangan element yangidan qo'shiladi (`profile.sync_items`)."""
    serializer = OrganizationPatchSerializer(data={"version": org.version, **profile.unflatten(wanted)})
    if not serializer.is_valid():
        raise StateConflict("So'rovdagi qiymatlar amaldagi qoidalarga to'g'ri kelmaydi — uni rad eting, tashkilot qaytadan yuboradi")
    validated = dict(serializer.validated_data)
    validated.pop("version")
    return profile.flatten_input(validated)


def _save_changes(org: Organization, changes: Mapping[str, tuple[Any, Any]], *, expected_version: int | None) -> None:
    values = {path: new for path, (_old, new) in changes.items()}
    fields = profile.apply(org, values)
    if expected_version is None:
        # yozuv qulflangan (select_for_update); faqat ro'yxatlar (suratlar, punktlar) o'zgargan bo'lsa ham versiya oshadi
        org.save(update_fields=fields or {"updated_at"})
    else:
        org.save_versioned(expected_version=expected_version, update_fields=fields)
    profile.sync_items(org, values, timezone.now())


@transaction.atomic
def update_profile(request: Request, scope: Scope, org_id: int, data: Any) -> tuple[Organization, ProfileChangeRequest | None]:
    """`PATCH /api/organizations/<id>`. Qaytaradi: (tashkilot, AKM uchun — kutilayotgan moderatsiya so'rovi)."""
    org = Organization.objects.filter(pk=org_id).first()
    if org is None:
        raise NotFound()
    own = scope.is_own_org(org.pk)
    if not own and not scope.unrestricted:
        raise PermissionDenied()  # boshqa tashkilot (viloyat AKM uchun o'z tumani ham): faqat o'qish

    version, wanted = validate_patch(org, data)
    if own and any(path in profile.REGISTRY_PATHS for path in wanted):
        raise RegistryFieldDenied()

    if own:
        # so'rov ketma-ketligi: tashkilot yozuvi qulflanadi — bir vaqtda kelgan ikki so'rov ikkita «kutilayotgan» yaratmasin
        org = locked(Organization, org.pk)
        if org.version != version:
            raise VersionConflict()
        return org, _request_changes(request, org, wanted)

    changes = profile.diff(profile.flatten(org), wanted)
    if org.version != version:
        raise VersionConflict()
    if changes:
        _save_changes(org, changes, expected_version=version)
        audit.record(
            "organization.update",
            request=request,
            obj=org,
            before={path: old for path, (old, _new) in changes.items()},
            after={path: new for path, (_old, new) in changes.items()},
        )
        confirmation.invalidate(org.pk)
    return org, None


def _request_changes(request: Request, org: Organization, wanted: Mapping[str, Any]) -> ProfileChangeRequest | None:
    """AKM o'zgarishi → moderatsiya so'rovi. Bitta tashkilotda bitta kutilayotgan so'rov: avvalgisi bo'lsa, uning
    maydonlari yangisiga qo'shiladi (bir xil maydon uchun — keyingi qiymat), eskisi bekor qilinadi."""
    pending = ProfileChangeRequest.objects.select_for_update().filter(organization=org, status=RequestStatus.PENDING).first()
    desired: dict[str, Any] = {change["field"]: change["to"] for change in pending.changes} if pending else {}
    desired.update(wanted)
    changes = [{"field": path, "from": old, "to": new} for path, (old, new) in profile.diff(profile.flatten(org), desired).items()]

    if pending is not None:
        if {c["field"]: c["to"] for c in pending.changes} == {c["field"]: c["to"] for c in changes}:
            return pending  # aynan shu so'rov allaqachon kutilmoqda
        pending.status = RequestStatus.CANCELLED
        pending.save(update_fields=["status"])
        audit.record(
            "profile_request.cancel",
            request=request,
            obj=pending,
            before={"status": RequestStatus.PENDING},
            after={"status": RequestStatus.CANCELLED, "orgId": org.pk},
        )
    if not changes:
        return None
    created = ProfileChangeRequest.objects.create(organization=org, requested_by=request.user, changes=changes)
    audit.record(
        "profile_request.create",
        request=request,
        obj=created,
        after={"orgId": org.pk, "status": created.status, "changes": {c["field"]: c["to"] for c in changes}},
    )
    # 8-bosqich (notifications): boshqaruvchilarga `moderation_request` bildirishnomasi — shu tranzaksiyada.
    return created


# ───────────── moderatsiya qarori ─────────────


@transaction.atomic
def decide(request: Request, request_id: int, decision: str, note: str) -> ProfileChangeRequest:
    """Kutilayotgan so'rovni tasdiqlaydi (o'zgarishlar profilga yoziladi) yoki rad etadi. Qaror bir marta beriladi."""
    org_id = ProfileChangeRequest.objects.filter(pk=request_id).values_list("organization_id", flat=True).first()
    if org_id is None:
        raise NotFound()
    # qulflash tartibi hamma joyda bir xil: avval tashkilot, keyin so'rov (`update_profile` bilan o'zaro tiqilib qolmasin)
    org: Organization = locked(Organization, org_id)
    item: ProfileChangeRequest = locked(ProfileChangeRequest, request_id)
    if item.status != RequestStatus.PENDING:
        raise StateConflict(
            "So'rov bekor qilingan: tashkilot yangi so'rov yuborgan yoki o'zgarishni qaytarib olgan"
            if item.status == RequestStatus.CANCELLED
            else "Bu so'rov bo'yicha qaror allaqachon berilgan"
        )

    if decision == RequestStatus.APPROVED:
        wanted = _revalidate(org, {change["field"]: change["to"] for change in item.changes})
        changes = profile.diff(profile.flatten(org), wanted)
        if changes:
            _save_changes(org, changes, expected_version=None)
            audit.record(
                "organization.update_moderated",
                request=request,
                obj=org,
                before={path: old for path, (old, _new) in changes.items()},
                after={path: new for path, (_old, new) in changes.items()},
            )

    item.status = decision
    item.decided_by = request.user
    item.decided_at = timezone.now()
    item.note = note
    item.save(update_fields=["status", "decided_by", "decided_at", "note"])
    audit.record(
        "profile_request.approve" if decision == RequestStatus.APPROVED else "profile_request.reject",
        request=request,
        obj=item,
        before={"status": RequestStatus.PENDING},
        after={"status": item.status, "note": note, "orgId": org.pk},
    )
    _notify_decision(item)
    return item


def _notify_decision(item: ProfileChangeRequest) -> None:
    """Qaror haqida tashkilot AKMiga `profile_approved` bildirishnomasi — qaror bilan bitta tranzaksiyada."""
    from apps.notifications.services import notify

    approved = item.status == "approved"
    notify(
        role="akm",
        org_id=item.organization_id,
        kind="profile_approved",
        title="Profil o'zgarishi tasdiqlandi" if approved else "Profil o'zgarishi rad etildi",
        body=item.note or "",
        href="/akm/profile",
    )


# ───────────── reestr: yaratish, arxivlash, ko'chirish ─────────────


@transaction.atomic
def create(request: Request, data: Mapping[str, Any]) -> Organization:
    level, type_, region_id = data["level"], data["type"], data["regionId"]
    if level == OrgLevel.NATIONAL:
        raise serializers.ValidationError({"level": ["Milliy kutubxona bitta — yangisini yaratib bo'lmaydi"]})
    check_type(level, type_)
    region = Region.objects.filter(pk=region_id).first()
    if region is None:
        raise serializers.ValidationError({"regionId": ["Bunday hudud yo'q"]})

    region_org = region_organization(region.pk)
    if level == OrgLevel.REGION:
        if region_org is not None:
            raise serializers.ValidationError({"regionId": [f"Bu hududda faol viloyat AKM allaqachon bor: {region_org.short_name}"]})
        parent = Organization.objects.filter(level=OrgLevel.NATIONAL).first()
        if parent is None:
            raise StateConflict("Avval Milliy kutubxona kiritilishi kerak (manage.py seed_organizations)")
    else:
        if region_org is None:
            raise serializers.ValidationError({"regionId": ["Bu hududda faol viloyat AKM yo'q — avval uni yarating"]})
        parent = region_org
    if data.get("parentId") is not None and data["parentId"] != parent.pk:
        raise serializers.ValidationError({"parentId": [f"Yuqori tashkilot hudud bo'yicha aniqlanadi: {parent.short_name}"]})

    org = Organization.objects.create(
        name=data["name"],
        short_name=data["shortName"],
        type=type_,
        level=level,
        parent=parent,
        region=region,
        full_name=data["name"],
        address_region=region.name,
    )
    audit.record(
        "organization.create",
        request=request,
        obj=org,
        after={
            "name": org.name,
            "shortName": org.short_name,
            "type": org.type,
            "level": org.level,
            "regionId": region.pk,
            "parentId": parent.pk,
        },
    )
    return org


@transaction.atomic
def set_status(request: Request, org_id: int, status: str) -> Organization:
    """Arxivlash yoki qayta faollashtirish. Tashkilot hech qachon o'chirilmaydi (23-invariant)."""
    org: Organization = locked(Organization, org_id)
    if org.status == status:
        return org  # allaqachon shu holatda — o'zgarish ham, audit yozuvi ham yo'q

    if status == OrgStatus.ARCHIVED:
        if org.level == OrgLevel.NATIONAL:
            raise StateConflict("Milliy kutubxonani arxivlab bo'lmaydi")
        active_children = Organization.objects.filter(parent=org, status=OrgStatus.ACTIVE).count()
        if active_children:
            raise StateConflict(
                f"Bu tashkilotga bo'ysunuvchi {active_children} ta faol tashkilot bor — avval ularni arxivlang yoki ko'chiring"
            )
    else:
        if org.parent is not None and org.parent.status != OrgStatus.ACTIVE:
            raise StateConflict(f"Yuqori tashkilot arxivda: {org.parent.short_name}. Avval uni faollashtiring yoki tashkilotni ko'chiring")
        if org.level == OrgLevel.REGION and region_organization(org.region_id) is not None:
            raise StateConflict("Bu hududda boshqa faol viloyat AKM bor")

    previous = org.status
    org.status = status
    org.save(update_fields=["status"])
    audit.record(
        "organization.archive" if status == OrgStatus.ARCHIVED else "organization.activate",
        request=request,
        obj=org,
        before={"status": previous},
        after={"status": status},
    )
    return org


@transaction.atomic
def move(request: Request, org_id: int, region_id: int) -> Organization:
    """Tuman (shahar) AKMni boshqa hududga ko'chiradi: hudud va yuqori tashkilot (o'sha hududning viloyat AKMi) o'zgaradi.

    Boshqa hech narsaga tegilmaydi. Eski hisobotlar o'z joyida qolishi uchun hisobot yaratilgan paytdagi hududini
    o'zida saqlaydi (6-bosqich, `submissions`) — bu yerda o'tmish qayta yozilmaydi."""
    org: Organization = locked(Organization, org_id)
    if org.level != OrgLevel.DISTRICT:
        raise StateConflict("Faqat tuman (shahar) AKM boshqa hududga ko'chiriladi")
    region = Region.objects.filter(pk=region_id).first()
    if region is None:
        raise serializers.ValidationError({"regionId": ["Bunday hudud yo'q"]})
    if region.pk == org.region_id:
        raise serializers.ValidationError({"regionId": ["Tashkilot allaqachon shu hududda"]})
    parent = region_organization(region.pk)
    if parent is None:
        raise serializers.ValidationError({"regionId": ["Bu hududda faol viloyat AKM yo'q"]})

    before = {"regionId": org.region_id, "parentId": org.parent_id}
    org.region = region
    org.parent = parent
    org.save(update_fields=["region", "parent"])
    audit.record("organization.move", request=request, obj=org, before=before, after={"regionId": region.pk, "parentId": parent.pk})
    return org


# ───────────── suratlar ─────────────

PHOTO_MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def photo_url(photo: OrganizationPhoto) -> str:
    """Serverdagi surat havolasi (profilda `url`)."""
    return f"/api/organizations/{photo.organization_id}/photos/{photo.pk}/file"


def photo_mime(name: str) -> str:
    return PHOTO_MIME.get(PurePosixPath(name).suffix.lower(), "application/octet-stream")


def photo_for_download(scope: Scope, org_id: int, photo_id: int) -> OrganizationPhoto:
    """Qamrovdan tashqarida (profil suratlari yashiriladi), olib tashlangan yoki fayli yo'q surat — 404."""
    if not scope.can_read_org(org_id):
        raise NotFound()
    photo = OrganizationPhoto.objects.filter(pk=photo_id, organization_id=org_id, removed_at__isnull=True).exclude(file="").first()
    if photo is None:
        raise NotFound()
    return photo
