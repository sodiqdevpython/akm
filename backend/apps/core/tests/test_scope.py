"""Qamrov — `scope_for(user, role)`: kim qaysi tashkilotlarning ma'lumotini ko'radi.

Spetsifikatsiya: DRF-BACKEND-REJA.md 2.2-bo'lim (qamrov jadvali), 6-bo'lim (2, 3, 22-invariantlar) va prototipdagi
`services/visibility.ts → readScopeFor`:
  • boshqaruvchi, rahbar — hammasi;
  • tuman AKM — faqat o'z tashkiloti;
  • viloyat AKM — o'zi + o'z tumanlari (o'qish), lekin faqat o'zinikini o'zgartiradi;
  • tashkilot `organizations` modulida (3-bosqich) paydo bo'ladi — bu yerda uning shartnomasi (`FakeOrg`) ishlatiladi.
"""

from __future__ import annotations

import pytest
from rest_framework.exceptions import PermissionDenied

from apps.core.models import User
from apps.core.scope import Scope, scope_for

from .utils import FakeOrg, attach_org, create_user

# Namangan viloyati: viloyat AKM (10) va uning tumanlari; Buxoro viloyati: (20) va tumanlari
NAMANGAN = FakeOrg(pk=10, level="region", districts=(11, 12, 13))
KOSONSOY = FakeOrg(pk=11, level="district")
CHUST = 12
BUXORO = FakeOrg(pk=20, level="region", districts=(21, 22))
KOGON = 21
NATIONAL = 1
ALL_ORGS = (NATIONAL, 10, 11, 12, 13, 20, 21, 22)


def akm(login: str, org: FakeOrg | None) -> User:
    user = create_user(login, ["akm"])
    if org is not None:
        attach_org(user, org)  # `User.organization` — haqiqiy FK (3-bosqich); bu yerda shartnoma obyekti biriktiriladi
    return user


# ───────────── boshqaruvchi va rahbar ─────────────


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["manager", "leader"])
def test_manager_and_leader_see_everything(role: str) -> None:
    scope = scope_for(create_user("mk", [role]), role)
    assert isinstance(scope, Scope)
    assert scope.role == role
    assert scope.unrestricted is True
    assert scope.org_id is None
    assert all(scope.can_read_org(o) for o in ALL_ORGS)


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["manager", "leader"])
def test_manager_and_leader_own_no_organization(role: str) -> None:
    # hisobot qiymatlarini faqat AKM o'zgartiradi (2.3-jadval); rahbar hech narsani o'zgartirmaydi (3-invariant)
    scope = scope_for(create_user("mk", [role]), role)
    assert not any(scope.is_own_org(o) for o in ALL_ORGS)


# ───────────── tuman AKM ─────────────


@pytest.mark.django_db
def test_district_akm_sees_only_own_organization() -> None:
    scope = scope_for(akm("kosonsoy", KOSONSOY), "akm")
    assert scope.unrestricted is False
    assert scope.org_id == 11
    assert scope.org_ids == frozenset({11})
    assert scope.can_read_org(11)
    # o'z viloyatidagi boshqa tuman, viloyat AKM, boshqa viloyat, Milliy kutubxona — yo'q (22-invariant)
    for other in (CHUST, 10, 20, KOGON, NATIONAL):
        assert not scope.can_read_org(other), other


@pytest.mark.django_db
def test_district_akm_owns_only_own_organization() -> None:
    scope = scope_for(akm("kosonsoy", KOSONSOY), "akm")
    assert scope.is_own_org(11)
    assert not any(scope.is_own_org(o) for o in ALL_ORGS if o != 11)


# ───────────── viloyat AKM ─────────────


@pytest.mark.django_db
def test_region_akm_sees_itself_and_its_districts() -> None:
    scope = scope_for(akm("namangan", NAMANGAN), "akm")
    assert scope.unrestricted is False
    assert scope.org_id == 10
    assert scope.org_ids == frozenset({10, 11, 12, 13})
    for own in (10, 11, 12, 13):
        assert scope.can_read_org(own)
    # boshqa viloyat va uning tumanlari, Milliy kutubxona — yo'q
    for other in (20, 21, 22, NATIONAL):
        assert not scope.can_read_org(other), other


@pytest.mark.django_db
def test_region_akm_cannot_change_its_districts() -> None:
    """2-invariant: viloyat AKM ham tumanlarnikini o'zgartira olmaydi — faqat o'qiydi."""
    scope = scope_for(akm("namangan", NAMANGAN), "akm")
    assert scope.is_own_org(10)
    assert not any(scope.is_own_org(o) for o in (11, 12, 13, 20, 21))


@pytest.mark.django_db
def test_other_region_is_fully_separate() -> None:
    namangan = scope_for(akm("namangan", NAMANGAN), "akm")
    buxoro = scope_for(akm("buxoro", BUXORO), "akm")
    assert namangan.org_ids.isdisjoint(buxoro.org_ids)


# ───────────── chegaraviy holatlar ─────────────


@pytest.mark.django_db
def test_akm_without_organization_sees_nothing() -> None:
    scope = scope_for(akm("yetim", None), "akm")
    assert scope.unrestricted is False
    assert scope.org_id is None
    assert scope.org_ids == frozenset()
    assert not any(scope.can_read_org(o) or scope.is_own_org(o) for o in ALL_ORGS)
    assert not scope.can_read_org(None) and not scope.is_own_org(None)


@pytest.mark.django_db
def test_role_must_be_one_of_users_roles() -> None:
    user = akm("kosonsoy", KOSONSOY)
    for role in ("manager", "leader"):
        with pytest.raises(PermissionDenied):
            scope_for(user, role)
    with pytest.raises(PermissionDenied):
        scope_for(create_user("rahbar", ["leader"]), "manager")


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["admin", "", None, "AKM"])
def test_unknown_role_is_rejected(role: object) -> None:
    with pytest.raises(PermissionDenied):
        scope_for(create_user("admin", ["akm", "manager", "leader"]), role)  # type: ignore[arg-type]


@pytest.mark.django_db
def test_scope_follows_the_selected_role_not_all_roles() -> None:
    """Ko'p rolli foydalanuvchi: har bir so'rov TANLANGAN rol bilan tekshiriladi."""
    user = create_user("ikki", ["akm", "manager"])
    attach_org(user, KOSONSOY)
    as_akm = scope_for(user, "akm")
    as_manager = scope_for(user, "manager")
    assert as_akm.org_ids == frozenset({11}) and not as_akm.can_read_org(KOGON)
    assert as_manager.unrestricted and as_manager.can_read_org(KOGON)
    assert as_akm.is_own_org(11) and not as_manager.is_own_org(11)


@pytest.mark.django_db
def test_inactive_or_anonymous_user_has_no_scope() -> None:
    from django.contrib.auth.models import AnonymousUser

    user = create_user("ketgan", ["manager"])
    user.is_active = False
    with pytest.raises(PermissionDenied):
        scope_for(user, "manager")
    with pytest.raises(PermissionDenied):
        scope_for(AnonymousUser(), "manager")


# ───────────── queryset filtri (hamma get_queryset() shundan foydalanadi) ─────────────


@pytest.mark.django_db
def test_org_q_filters_querysets_by_scope() -> None:
    # tashkilot jadvali hali yo'q — filtr semantikasi istalgan butun sonli ustunda tekshiriladi (bu yerda pk)
    users = [create_user(f"u{i}") for i in range(4)]
    ids = [u.pk for u in users]

    everything = scope_for(create_user("mk", ["manager"]), "manager")
    assert set(User.objects.filter(everything.org_q("pk")).values_list("pk", flat=True)) >= set(ids)

    region = create_user("viloyat", ["akm"])
    attach_org(region, FakeOrg(pk=ids[0], level="region", districts=(ids[1],)))
    some = scope_for(region, "akm")
    assert set(User.objects.filter(some.org_q("pk")).values_list("pk", flat=True)) == {ids[0], ids[1]}

    nothing = scope_for(akm("yetim", None), "akm")
    assert not User.objects.filter(nothing.org_q("pk")).exists()


@pytest.mark.django_db
def test_scope_is_immutable_and_serializable() -> None:
    scope = scope_for(akm("namangan", NAMANGAN), "akm")
    with pytest.raises(AttributeError):
        scope.org_ids = frozenset({20})  # type: ignore[misc]
    assert scope.as_dict() == {"unrestricted": False, "orgId": 10, "orgIds": [10, 11, 12, 13]}
    manager = scope_for(create_user("mk", ["manager"]), "manager")
    assert manager.as_dict() == {"unrestricted": True, "orgId": None, "orgIds": []}
