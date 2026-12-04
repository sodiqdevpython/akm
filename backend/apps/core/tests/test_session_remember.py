"""«Meni eslab qol»: `remember: true` bilan kirilsa sessiya 7 kun (AKM_SESSION_REMEMBER_SECONDS) — faoliyatsizlik
30 daqiqasi ham, 8 soatlik mutlaq muddat ham qo'llanmaydi. Belgilanmasa — odatdagi 8 soat / 30 daqiqa."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import time_machine
from rest_framework.test import APIClient

from .utils import PASSWORD, SESSION_COOKIE, create_user

pytestmark = pytest.mark.django_db

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=ZoneInfo("Asia/Tashkent"))
DAY = timedelta(days=1)


@pytest.fixture
def client() -> APIClient:
    create_user("kosonsoy")
    return APIClient()


def login(client: APIClient, remember: bool | None) -> dict:
    body: dict = {"login": "kosonsoy", "password": PASSWORD}
    if remember is not None:
        body["remember"] = remember
    r = client.post("/api/auth/login", body, format="json")
    assert r.status_code == 200, r.content
    return r.json()


def test_remember_sessiyani_7_kunga_uzaytiradi(client: APIClient) -> None:
    with time_machine.travel(T0, tick=False) as t:
        body = login(client, True)
        assert datetime.fromisoformat(body["expiresAt"]) == T0 + 7 * DAY
        assert datetime.fromisoformat(body["idleExpiresAt"]) == T0 + 7 * DAY
        cookie = client.cookies[SESSION_COOKIE]
        assert int(cookie["max-age"]) > 6 * 24 * 60 * 60
        # brauzer yopilib, ertasi kuni qaytildi — 30 daqiqa ham, 8 soat ham o'tgan
        t.shift(DAY + timedelta(hours=3))
        assert client.get("/api/auth/me").status_code == 200
        t.shift(5 * DAY)
        assert client.get("/api/auth/me").status_code == 200


def test_remember_ham_7_kundan_keyin_tugaydi(client: APIClient) -> None:
    with time_machine.travel(T0, tick=False) as t:
        login(client, True)
        for _ in range(6):
            t.shift(DAY)
            assert client.get("/api/auth/me").status_code == 200
        t.shift(DAY + timedelta(minutes=1))
        assert client.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize("remember", [False, None], ids=["false", "berilmagan"])
def test_remember_siz_odatdagi_muddat(client: APIClient, remember: bool | None) -> None:
    with time_machine.travel(T0, tick=False) as t:
        body = login(client, remember)
        assert datetime.fromisoformat(body["expiresAt"]) == T0 + timedelta(hours=8)
        assert datetime.fromisoformat(body["idleExpiresAt"]) == T0 + timedelta(minutes=30)
        t.shift(timedelta(minutes=31))
        assert client.get("/api/auth/me").status_code == 401


def test_qayta_kirish_remember_ni_bekor_qiladi(client: APIClient) -> None:
    with time_machine.travel(T0, tick=False) as t:
        login(client, True)
        body = login(client, False)
        assert datetime.fromisoformat(body["expiresAt"]) == T0 + timedelta(hours=8)
        t.shift(timedelta(minutes=31))
        assert client.get("/api/auth/me").status_code == 401
