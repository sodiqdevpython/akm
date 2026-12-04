"""Dvigatel endpointlari `ENGINE_API_PUBLIC=0` da faqat tizimga HAQIQATAN kirgan foydalanuvchiga ochiq (2-bosqich).

Hisob holatsiz — rol va qamrov talab qilinmaydi: istalgan rolli (hatto hali rol tanlamagan) foydalanuvchi ishlata oladi.
"""

from __future__ import annotations

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.core.tests.utils import SESSION_COOKIE, logged_in

from .test_api import inp, post

pytestmark = pytest.mark.django_db

PATHS = (("get", "meta"), ("post", "validate"), ("post", "validate-set"), ("post", "precheck"), ("post", "kpi"))


@override_settings(ENGINE_API_PUBLIC=False)
def test_anonymous_gets_401_in_uzbek() -> None:
    client = APIClient()
    for method, path in PATHS:
        r = getattr(client, method)(f"/api/engine/{path}")
        assert r.status_code == 401, path
        assert r.json() == {"detail": "Tizimga kirilmagan", "code": "not_authenticated"}
        assert r["WWW-Authenticate"]


@override_settings(ENGINE_API_PUBLIC=False)
@pytest.mark.parametrize("roles", [["akm"], ["manager"], ["leader"], ["manager", "leader"]])
def test_logged_in_user_of_any_role_can_use_engine(roles: list[str]) -> None:
    client = logged_in("foydalanuvchi", roles)
    assert client.get("/api/engine/meta").status_code == 200
    r = post(client, "validate", {"current": inp("J2")})
    assert r.status_code == 200, r.content
    assert r.json()["templateCode"] == "J2"


@override_settings(ENGINE_API_PUBLIC=False)
def test_session_must_be_real() -> None:
    client = APIClient()
    client.cookies[SESSION_COOKIE] = "taxminiy-qiymat"
    assert client.get("/api/engine/meta").status_code == 401

    client = logged_in("kosonsoy")
    assert client.get("/api/engine/meta").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/engine/meta").status_code == 401


def test_public_mode_still_works_without_login() -> None:
    # dev/test standarti: ENGINE_API_PUBLIC=1
    assert APIClient().get("/api/engine/meta").status_code == 200
    assert logged_in("kosonsoy").get("/api/engine/meta").status_code == 200
