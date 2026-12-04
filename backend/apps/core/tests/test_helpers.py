"""Keyingi modullar tayanadigan yordamchilar: joriy rol/qamrov, mijoz IP'si, sessiyasiz ochilgan kirish."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.test import RequestFactory
from rest_framework.test import APIClient

from apps.core.exceptions import RoleRequired, csrf_failure
from apps.core.models import User
from apps.core.net import client_ip
from apps.core.permissions import current_scope
from apps.core.sessions import current_role

from .utils import FakeOrg, attach_org, create_user, logged_in

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=ZoneInfo("Asia/Tashkent"))


def request_of(client: APIClient, user: User):
    request = RequestFactory().get("/api/whatever")
    request.user = user
    request.session = client.session
    return request


# ───────────── joriy rol va qamrov ─────────────


@pytest.mark.django_db
def test_current_scope_uses_selected_role() -> None:
    client = logged_in("namangan", ["akm", "leader"], role="akm")
    user = User.objects.get(login="namangan")
    attach_org(user, FakeOrg(pk=10, level="region", districts=(11, 12)))
    request = request_of(client, user)
    assert current_role(request) == "akm"
    assert current_scope(request).org_ids == frozenset({10, 11, 12})

    client.post("/api/auth/role", {"role": "leader"}, format="json")
    assert current_scope(request_of(client, user)).unrestricted is True


@pytest.mark.django_db
def test_current_scope_requires_selected_role() -> None:
    client = logged_in("admin", ["manager", "leader"])
    request = request_of(client, User.objects.get(login="admin"))
    assert current_role(request) is None
    with pytest.raises(RoleRequired):
        current_scope(request)


def test_anonymous_request_has_no_role() -> None:
    from django.contrib.auth.models import AnonymousUser

    request = RequestFactory().get("/")
    request.user = AnonymousUser()
    request.session = {}
    assert current_role(request) is None


# ───────────── sessiya kirish endpointidan tashqarida ochilganda (masalan testdagi force_login) ─────────────


@pytest.mark.django_db
def test_force_login_session_works_and_still_expires() -> None:
    """Keyingi modullar testlari `client.force_login(user)` ishlata oladi; muddat qoidalari baribir amal qiladi."""
    user = create_user("kosonsoy")
    client = APIClient()
    with time_machine.travel(T0, tick=False) as t:
        client.force_login(user)
        r = client.get("/api/auth/me")
        assert r.status_code == 200
        assert r.json()["role"] == "akm"
        assert datetime.fromisoformat(r.json()["expiresAt"]) == T0 + timedelta(hours=8)
        t.shift(timedelta(minutes=31))
        assert client.get("/api/auth/me").status_code == 401


# ───────────── mijoz IP manzili ─────────────


@pytest.mark.parametrize(
    ("remote", "expected"),
    [("203.0.113.7", "203.0.113.7"), ("2001:DB8::1", "2001:db8::1"), ("", None), ("unix-socket", None)],
)
def test_client_ip_is_normalized_or_none(remote: str, expected: str | None) -> None:
    request = RequestFactory().get("/", REMOTE_ADDR=remote, HTTP_X_FORWARDED_FOR="10.0.0.1")
    assert client_ip(request) == expected


# ───────────── boshqa ─────────────


@pytest.mark.django_db
def test_createsuperuser_creates_a_manager() -> None:
    user = User.objects.create_superuser(login="bosh", password="Juda-Kuchli-Parol-2026", full_name="Bosh boshqaruvchi")
    assert user.roles == ["manager"]


def test_csrf_failure_view_uses_common_error_format() -> None:
    import json

    response = csrf_failure(RequestFactory().post("/x"), reason="CSRF token missing.")
    assert response.status_code == 403
    assert json.loads(response.content)["code"] == "csrf_failed"
