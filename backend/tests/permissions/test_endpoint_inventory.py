"""Ruxsatlar matritsasining boshlanishi: har bir endpoint ro'yxatda bo'lishi va kimga ochiqligi aniq bo'lishi shart.

Reja 8-bo'lim, 3-qoida: «Yangi endpoint qo'shilsa, u matritsaga kirmaguncha test yiqilishi kerak». Yangi modul URL
qo'shganda shu fayldagi `INVENTORY` ga yoziladi (yo'l → usul → kimga ochiq); to'liq matritsa (endpoint × 4 foydalanuvchi
turi × o'ziniki / tumanniki / boshqa viloyatniki) 10-bosqichda shu papkada kengaytiriladi. Modul darajasidagi qamrov
testlari — modulning o'zida (masalan `apps/organizations/tests/`).
"""

from __future__ import annotations

import re

import pytest
from django.test import override_settings
from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.test import APIClient

from apps.core.tests.utils import logged_in

PUBLIC = "public"  # tizimga kirmasdan ochiq
ENGINE = "engine"  # ENGINE_API_PUBLIC=0 da — tizimga kirgan istalgan foydalanuvchi (rol shart emas)
AUTHENTICATED = "authenticated"  # tizimga kirgan istalgan foydalanuvchi
MANAGER = ("manager",)  # faqat shu rol(lar) tanlangan bo'lsa
ANY_ROLE = ("akm", "manager", "leader")  # rol tanlagan istalgan foydalanuvchi (qamrov — endpoint ichida)
AKM_OR_MANAGER = ("akm", "manager")
AKM = ("akm",)
MANAGER_OR_LEADER = ("manager", "leader")

#: yo'l → {usul: kimga ochiq}
INVENTORY: dict[str, dict[str, object]] = {
    "": {"get": PUBLIC},
    "api/health": {"get": PUBLIC},
    "api/schema": {"get": PUBLIC},
    "api/docs": {"get": PUBLIC},
    "api/auth/login": {"post": PUBLIC},
    "api/auth/logout": {"post": PUBLIC},
    "api/auth/me": {"get": AUTHENTICATED},
    "api/auth/role": {"post": AUTHENTICATED},
    "api/audit": {"get": MANAGER},
    "api/engine/meta": {"get": ENGINE},
    "api/engine/validate": {"post": ENGINE},
    "api/engine/validate-set": {"post": ENGINE},
    "api/engine/precheck": {"post": ENGINE},
    "api/engine/kpi": {"post": ENGINE},
    # 3-bosqich: organizations
    "api/regions": {"get": ANY_ROLE},
    "api/organizations": {"get": ANY_ROLE, "post": MANAGER},
    "api/organizations/<int:pk>": {"get": ANY_ROLE, "patch": AKM_OR_MANAGER},
    "api/organizations/<int:pk>/archive": {"post": MANAGER},
    "api/organizations/<int:pk>/activate": {"post": MANAGER},
    "api/organizations/<int:pk>/move": {"post": MANAGER},
    "api/organizations/<int:pk>/photos/<int:photo_id>/file": {"get": ANY_ROLE},
    "api/organizations/<int:pk>/building": {"get": ANY_ROLE, "patch": AKM_OR_MANAGER},  # AKM — faqat o'ziniki, tasdiqlab
    "api/organizations/<int:pk>/confirm": {"post": AKM},
    "api/organizations/profile-requests": {"get": ANY_ROLE},
    "api/organizations/profile-requests/<int:pk>/decision": {"post": MANAGER},
    # 4-bosqich: templates
    "api/templates": {"get": ANY_ROLE, "post": MANAGER},
    "api/templates/<int:pk>": {"get": ANY_ROLE, "patch": MANAGER, "delete": MANAGER},
    "api/templates/<int:pk>/publish": {"post": MANAGER},
    "api/templates/<int:pk>/new-version": {"post": MANAGER},
    "api/templates/<int:pk>/duplicate": {"post": MANAGER},
    "api/templates/<int:pk>/archive": {"post": MANAGER},
    "api/templates/<int:pk>/precheck": {"get": MANAGER},
    # 5-bosqich: campaigns va global ball sozlamalari
    "api/campaigns": {"get": ANY_ROLE, "post": MANAGER},
    "api/campaigns/<int:pk>": {"get": ANY_ROLE, "patch": MANAGER, "delete": MANAGER},
    "api/campaigns/<int:pk>/publish": {"post": MANAGER},
    "api/campaigns/<int:pk>/extend": {"post": MANAGER},
    "api/campaigns/<int:pk>/close-preview": {"get": MANAGER},
    "api/campaigns/<int:pk>/close": {"post": MANAGER},
    "api/campaigns/<int:pk>/remind": {"post": MANAGER},
    "api/campaigns/<int:pk>/monitoring": {"get": ANY_ROLE},
    "api/settings/scoring": {"get": ANY_ROLE, "put": MANAGER},
    "api/settings/system": {"get": ANY_ROLE},
    # 6-bosqich: submissions (yozish — faqat AKM, o'z tashkiloti; egalik va qamrov — endpoint ichida)
    "api/submissions": {"get": ANY_ROLE},
    "api/submissions/submit": {"post": AKM},
    "api/submissions/dump": {"get": ANY_ROLE},
    "api/submissions/org-result": {"get": ANY_ROLE},
    "api/submissions/<int:pk>": {"get": ANY_ROLE},
    "api/submissions/<int:pk>/values": {"patch": AKM},
    "api/submissions/<int:pk>/prefill-source": {"get": AKM},  # oldingi hisobotdan to'ldirish (faqat o'qish)
    "api/submissions/<int:pk>/validate": {"post": ANY_ROLE},
    "api/submissions/<int:pk>/comments": {"post": AKM},
    "api/submissions/<int:pk>/comments/<int:comment_id>/resolve": {"post": AKM_OR_MANAGER},
    "api/submissions/<int:pk>/attachments": {"post": AKM},
    "api/submissions/<int:pk>/attachments/<int:attachment_id>": {"delete": AKM},
    "api/submissions/<int:pk>/attachments/<int:attachment_id>/download": {"get": ANY_ROLE},
    # xodimlar (docs/staff-spec.md): o'qish — qamrov bo'yicha; yozish — AKM o'ziniki, boshqaruvchi hammasi
    "api/staff/positions": {"get": ANY_ROLE, "post": MANAGER},
    "api/staff/positions/<int:pk>": {"patch": MANAGER},
    "api/staff/departments": {"get": ANY_ROLE},
    "api/staff/employees": {"get": ANY_ROLE, "post": AKM_OR_MANAGER},
    "api/staff/employees/export": {"get": ANY_ROLE},
    "api/staff/employees/<int:pk>": {"get": ANY_ROLE, "patch": AKM_OR_MANAGER},
    "api/staff/employees/<int:pk>/documents": {"post": AKM_OR_MANAGER},
    "api/staff/employees/<int:pk>/documents/<int:document_id>": {"delete": AKM_OR_MANAGER},
    "api/staff/employees/<int:pk>/documents/<int:document_id>/download": {"get": ANY_ROLE},
    "api/staff/stats": {"get": ANY_ROLE},
    "api/staff/units/<int:org_id>": {"put": AKM_OR_MANAGER},
    "api/submissions/<int:pk>/justifications": {"post": AKM},
    "api/submissions/<int:pk>/versions/<int:number>": {"get": ANY_ROLE},
    # 7-bosqich: review
    "api/review/queue": {"get": MANAGER},
    "api/review/bulk-accept": {"post": MANAGER},
    "api/submissions/<int:pk>/review/start": {"post": MANAGER},
    "api/submissions/<int:pk>/review/comment": {"post": MANAGER},
    "api/submissions/<int:pk>/review/accept": {"post": MANAGER},
    "api/submissions/<int:pk>/review/return": {"post": MANAGER},
    "api/submissions/<int:pk>/review/justifications/<int:justification_id>": {"post": MANAGER},
    # 8-bosqich: notifications
    "api/notifications": {"get": ANY_ROLE},
    "api/notifications/unread-count": {"get": ANY_ROLE},
    "api/notifications/read-all": {"post": ANY_ROLE},
    "api/notifications/<int:pk>/read": {"post": ANY_ROLE},
    # hudud va AKM pasportlari (docs/passport-spec.md)
    "api/passports/regions": {"get": MANAGER_OR_LEADER},
    "api/passports/regions/<int:pk>": {"get": ANY_ROLE, "patch": MANAGER},  # AKM — faqat o'z viloyati, aks holda 404
    "api/passports/districts/<int:pk>": {"get": ANY_ROLE, "patch": MANAGER},
    "api/passports/organizations/<int:pk>": {"get": ANY_ROLE, "patch": AKM_OR_MANAGER},
    # 9-bosqich: analytics
    "api/analytics/campaigns/<int:pk>/results": {"get": MANAGER_OR_LEADER},
    "api/analytics/campaigns/<int:pk>/aggregate": {"get": ANY_ROLE},
    "api/analytics/campaigns/<int:pk>/kpi": {"get": ANY_ROLE},
    "api/analytics/campaigns/<int:pk>/export": {"get": ANY_ROLE},
}
ENDPOINTS = [(path, method, access) for path, methods in INVENTORY.items() for method, access in methods.items()]
PROTECTED = [(path, method) for path, method, access in ENDPOINTS if access != PUBLIC]
ROLE_BOUND = [(path, method, access) for path, method, access in ENDPOINTS if isinstance(access, tuple)]

HTTP_METHODS = ("get", "post", "put", "patch", "delete")


def sample(path: str) -> str:
    """Yo'ldagi parametrlar o'rniga mavjud bo'lmagan id (ruxsat tekshiruvi obyekt qidirilishidan oldin o'tadi)."""
    return "/" + re.sub(r"<int:\w+>", "999999999", path)


#: Django admin (`/admin/`) — API emas: o'z kirish sahifasi va ruxsati bor (faqat boshqaruvchi — `User.is_staff`),
#: yo'llari "/" bilan tugaydi. Ruxsati alohida tekshiriladi (tests/permissions/test_admin.py).
NON_API_PREFIXES = ("admin/",)


def route_views(resolver: URLResolver | None = None, prefix: str = "") -> dict[str, object]:
    routes: dict[str, object] = {}
    for entry in (resolver or get_resolver()).url_patterns:
        route = prefix + str(entry.pattern)
        if route.startswith(NON_API_PREFIXES):
            continue
        if isinstance(entry, URLResolver):
            routes.update(route_views(entry, route))
        elif isinstance(entry, URLPattern):
            routes[route] = entry.callback
    return routes


def all_routes() -> set[str]:
    return set(route_views())


def test_every_endpoint_is_in_the_inventory() -> None:
    routes = all_routes()
    assert routes - set(INVENTORY) == set(), "Yangi endpoint ruxsatlar ro'yxatiga (INVENTORY) qo'shilmagan"
    assert set(INVENTORY) - routes == set(), "Ro'yxatda bor, lekin endi mavjud bo'lmagan endpoint"


def test_every_http_method_is_in_the_inventory() -> None:
    """Mavjud yo'lga yangi usul (masalan DELETE) qo'shilsa ham ro'yxatga kirmaguncha yiqiladi."""
    for route, callback in route_views().items():
        view = getattr(callback, "view_class", None) or getattr(callback, "cls", None)
        assert view is not None, route
        implemented = {m for m in HTTP_METHODS if callable(getattr(view, m, None))}
        assert implemented == set(INVENTORY[route]), (route, implemented)


def test_no_route_ends_with_slash() -> None:
    assert [r for r in all_routes() if r.endswith("/")] == []


@override_settings(ENGINE_API_PUBLIC=False)
@pytest.mark.parametrize(("path", "method"), PROTECTED)
def test_protected_endpoint_rejects_anonymous_with_401(path: str, method: str) -> None:
    r = getattr(APIClient(), method)(sample(path))
    assert r.status_code == 401, (path, r.status_code)
    assert r.json()["code"] == "not_authenticated"


@override_settings(ENGINE_API_PUBLIC=False)
@pytest.mark.django_db
@pytest.mark.parametrize(("path", "method"), [(p, m) for p, m, a in ENDPOINTS if a == PUBLIC])
def test_public_endpoint_does_not_ask_for_login(path: str, method: str) -> None:
    r = getattr(APIClient(), method)(sample(path))
    assert r.status_code not in (401, 403), (path, r.status_code)


@pytest.mark.django_db
@pytest.mark.parametrize(("path", "method", "allowed"), ROLE_BOUND)
@pytest.mark.parametrize("role", ["akm", "manager", "leader"])
def test_role_bound_endpoint_follows_selected_role(path: str, method: str, allowed: tuple[str, ...], role: str) -> None:
    r = getattr(logged_in("kimdir", [role]), method)(sample(path))
    if role in allowed:
        assert r.status_code not in (401, 403), (role, path, r.status_code)
    else:
        assert r.status_code == 403, (role, path, r.status_code)
        assert r.json() == {"detail": "Bu amal uchun ruxsat yo'q", "code": "permission_denied"}


@pytest.mark.django_db
@pytest.mark.parametrize(("path", "method", "allowed"), ROLE_BOUND)
def test_role_bound_endpoint_requires_a_selected_role(path: str, method: str, allowed: tuple[str, ...]) -> None:
    # barcha rollari bor, lekin hali hech birini tanlamagan foydalanuvchi
    r = getattr(logged_in("hammasi", ["akm", "manager", "leader"]), method)(sample(path))
    assert r.status_code == 403
    assert r.json()["code"] == "role_required"
