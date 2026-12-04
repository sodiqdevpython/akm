"""Qamrov — kim qaysi tashkilotlarning ma'lumotini ko'radi. YAGONA joy: `scope_for(user, role)`.

Reja 2.2-bo'lim (prototipda — `services/visibility.ts → readScopeFor`):

    | Rol                          | Hisobotlari ko'rinadigan tashkilotlar      | O'zgartira oladigani |
    |------------------------------|--------------------------------------------|----------------------|
    | boshqaruvchi (`manager`)     | hammasi                                    | — (AKM qiymatlarini) |
    | rahbar (`leader`)            | hammasi                                    | hech narsa           |
    | viloyat AKM (`akm`, region)  | o'zi + o'z tumanlari (faqat o'qish)        | faqat o'ziniki       |
    | tuman AKM (`akm`, district)  | faqat o'zi                                 | faqat o'ziniki       |

Qoida: har bir `get_queryset()` qamrovni shu yerdan oladi (`scope.org_q(...)`), har bir yozuvchi amal egalikni
`scope.is_own_org(...)` bilan tekshiradi. View ichida `request.user.roles` yoki tashkilotni qo'lda solishtirish
taqiqlangan — bittasi esdan chiqsa, ma'lumot sizib chiqadi.

Tashkilot shartnomasi. `scope_for` foydalanuvchi tashkilotini `user.organization` dan (FK →
`organizations.Organization`) o'qiydi va undan faqat shularni kutadi:
    • `pk`;
    • `level` — 'national' | 'region' | 'district';
    • `district_ids()` — shu (viloyat) tashkilotga bevosita bo'ysunuvchi tuman (shahar) AKMlari id'lari.
Bu modul `organizations` ni import qilmaydi — bog'liqlik bir tomonlama (`organizations` → `core`).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol

from django.db.models import Q

from .exceptions import RoleNotAssigned
from .models import Role

REGION_LEVEL = "region"


class ScopeOrganization(Protocol):
    """`scope_for` tashkilotdan kutadigan narsa (3-bosqichda — `organizations.Organization`)."""

    pk: Any
    level: str

    def district_ids(self) -> Iterable[Any]: ...


@dataclass(frozen=True)
class Scope:
    """Bitta so'rovning qamrovi: tanlangan rol va ko'rinadigan tashkilotlar."""

    role: str
    #: AKM foydalanuvchining o'z tashkiloti (boshqaruvchi va rahbarda — None)
    org_id: Any | None
    #: hisobotlari (qiymatlar, izohlar, fayllar) ko'rinadigan tashkilotlar; None — cheklovsiz
    org_ids: frozenset[Any] | None

    @property
    def unrestricted(self) -> bool:
        return self.org_ids is None

    def can_read_org(self, org_id: Any) -> bool:
        """Shu tashkilotning hisobot ma'lumotlarini ko'rish mumkinmi."""
        if org_id is None:
            return False
        return self.org_ids is None or org_id in self.org_ids

    def is_own_org(self, org_id: Any) -> bool:
        """«O'ziniki»: faqat AKM va faqat o'z tashkiloti. Viloyat AKM uchun tumanlari ham «o'ziniki» EMAS."""
        return self.role == Role.AKM and org_id is not None and org_id == self.org_id

    def org_q(self, field: str = "organization_id") -> Q:
        """Queryset filtri: `Model.objects.filter(scope.org_q("organization_id"))`."""
        if self.org_ids is None:
            return Q()
        return Q(**{f"{field}__in": sorted(self.org_ids)})

    def as_dict(self) -> dict[str, Any]:
        """API javobi uchun (`/api/auth/me` → `scope`)."""
        return {
            "unrestricted": self.unrestricted,
            "orgId": self.org_id,
            "orgIds": sorted(self.org_ids) if self.org_ids is not None else [],
        }


def scope_for(user: Any, role: str) -> Scope:
    """Foydalanuvchining TANLANGAN rol bo'yicha qamrovi.

    Rol foydalanuvchiga berilmagan (yoki foydalanuvchi faol emas / tizimga kirmagan) bo'lsa — `RoleNotAssigned` (403).
    Tashkilotsiz AKM hech narsani ko'rmaydi (bo'sh qamrov) — xato sozlash ma'lumotni ochib yubormaydi."""
    roles = getattr(user, "roles", None) or []
    if not getattr(user, "is_active", False) or not isinstance(role, str) or role not in Role.values or role not in roles:
        raise RoleNotAssigned()

    if role in (Role.MANAGER, Role.LEADER):
        return Scope(role=role, org_id=None, org_ids=None)

    org: ScopeOrganization | None = getattr(user, "organization", None)
    if org is None:
        return Scope(role=role, org_id=None, org_ids=frozenset())
    org_ids = {org.pk}
    if org.level == REGION_LEVEL:
        org_ids.update(org.district_ids())
    return Scope(role=role, org_id=org.pk, org_ids=frozenset(org_ids))
