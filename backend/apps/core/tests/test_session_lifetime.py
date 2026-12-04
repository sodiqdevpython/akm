"""Sessiya muddati: mutlaq 8 soat, faoliyatsizlik 30 daqiqa (server vaqti bilan).

Spetsifikatsiya: DRF-BACKEND-REJA.md 4.0 («sessiya 8 soat, faoliyatsizlik 30 daqiqa»), 9-bo'lim («Sessiya muddati —
server»); prototip `lib/server/auth.ts`: har faol so'rov faoliyatsizlik hisoblagichini yangilaydi, fon so'rovi
(`X-AKM-Background: 1`, polling) yangilamaydi.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.contrib.sessions.models import Session
from django.test import override_settings
from rest_framework.test import APIClient

from .utils import SESSION_COOKIE, create_user, do_login

pytestmark = pytest.mark.django_db

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=ZoneInfo("Asia/Tashkent"))
MIN = timedelta(minutes=1)
EXPIRED = {"detail": "Sessiya muddati tugadi. Qaytadan kiring", "code": "session_expired"}


@pytest.fixture
def client() -> APIClient:
    create_user("kosonsoy")
    return APIClient()


def me(client: APIClient, **extra: str) -> int:
    return client.get("/api/auth/me", **extra).status_code


def test_idle_timeout_is_30_minutes(client: APIClient) -> None:
    with time_machine.travel(T0, tick=False) as t:
        assert do_login(client, "kosonsoy").status_code == 200
        t.shift(29 * MIN)
        assert me(client) == 200
        # 31 daqiqa jim turildi
        t.shift(31 * MIN)
        r = client.get("/api/auth/me")
        assert r.status_code == 401
        assert r.json() == EXPIRED
        assert r.cookies[SESSION_COOKIE].value == ""  # cookie tozalanadi
        assert Session.objects.count() == 0


def test_activity_extends_idle_timer(client: APIClient) -> None:
    with time_machine.travel(T0, tick=False) as t:
        do_login(client, "kosonsoy")
        for _ in range(6):  # 2,5 soat davomida har 25 daqiqada faol
            t.shift(25 * MIN)
            assert me(client) == 200
        t.shift(31 * MIN)
        assert me(client) == 401


def test_absolute_lifetime_is_8_hours_even_when_active(client: APIClient) -> None:
    with time_machine.travel(T0, tick=False) as t:
        do_login(client, "kosonsoy")
        for _ in range(23):  # 7 soat 40 daqiqa
            t.shift(20 * MIN)
            assert me(client) == 200
        t.shift(19 * MIN)  # 7:59
        assert me(client) == 200
        t.shift(2 * MIN)  # 8:01
        r = client.get("/api/auth/me")
        assert r.status_code == 401
        assert r.json()["code"] in ("session_expired", "not_authenticated")
        # yangidan kirish mumkin
        assert do_login(client, "kosonsoy").status_code == 200
        assert me(client) == 200


def test_expiry_times_are_reported(client: APIClient) -> None:
    with time_machine.travel(T0, tick=False) as t:
        body = do_login(client, "kosonsoy").json()
        assert datetime.fromisoformat(body["expiresAt"]) == T0 + timedelta(hours=8)
        assert datetime.fromisoformat(body["idleExpiresAt"]) == T0 + 30 * MIN

        t.shift(20 * MIN)
        body = client.get("/api/auth/me").json()
        assert datetime.fromisoformat(body["expiresAt"]) == T0 + timedelta(hours=8)  # mutlaq muddat surilmaydi
        assert datetime.fromisoformat(body["idleExpiresAt"]) == T0 + 50 * MIN

        # oxirgi yarim soatda faoliyatsizlik chegarasi mutlaq muddatdan oshmaydi
        for _ in range(22):
            t.shift(20 * MIN)
            assert me(client) == 200
        t.shift(15 * MIN)  # 7:55
        body = client.get("/api/auth/me").json()
        assert datetime.fromisoformat(body["idleExpiresAt"]) == T0 + timedelta(hours=8)


def test_background_polling_does_not_keep_session_alive(client: APIClient) -> None:
    with time_machine.travel(T0, tick=False) as t:
        do_login(client, "kosonsoy")
        for _ in range(3):  # fon so'rovlari: 10, 20, 30-daqiqa (masalan bildirishnomalarni so'rash)
            t.shift(10 * MIN)
            assert me(client, HTTP_X_AKM_BACKGROUND="1") == 200
        t.shift(1 * MIN)  # 31-daqiqa: foydalanuvchining o'zi 31 daqiqadan beri faol emas
        assert me(client) == 401


def test_expired_session_does_not_break_public_endpoints(client: APIClient) -> None:
    with time_machine.travel(T0, tick=False) as t:
        do_login(client, "kosonsoy")
        t.shift(45 * MIN)
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/engine/meta").status_code == 200


def test_expired_session_cannot_be_used_for_protected_endpoints(client: APIClient) -> None:
    with override_settings(ENGINE_API_PUBLIC=False), time_machine.travel(T0, tick=False) as t:
        do_login(client, "kosonsoy")
        assert client.get("/api/engine/meta").status_code == 200
        t.shift(31 * MIN)
        assert client.get("/api/engine/meta").status_code == 401
        assert client.post("/api/auth/role", {"role": "akm"}, format="json").status_code == 401


def test_stolen_cookie_cannot_be_revived_after_expiry(client: APIClient) -> None:
    with time_machine.travel(T0, tick=False) as t:
        do_login(client, "kosonsoy")
        stolen = client.cookies[SESSION_COOKIE].value
        t.shift(timedelta(hours=9))
        thief = APIClient()
        thief.cookies[SESSION_COOKIE] = stolen
        assert me(thief) == 401
        t.shift(-timedelta(hours=8, minutes=59))  # soat orqaga surilsa ham sessiya tiklanmaydi
        assert me(thief) == 401
