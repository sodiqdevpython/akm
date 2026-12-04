"""Kirish urinishlari cheklovi — foydalanuvchi va IP bo'yicha.

Spetsifikatsiya: DRF-BACKEND-REJA.md 4.0 («kirish urinishlari cheklanadi (foydalanuvchi va IP bo'yicha)»);
prototip (`frontend/docs/backend.md → Autentifikatsiya`): foydalanuvchi bo'yicha 8, IP bo'yicha 20 xato / 10 daqiqa
→ 429; muvaffaqiyatli kirish foydalanuvchi hisoblagichini tozalaydi. Hisob PostgreSQL'da (Redis yo'q) — barcha
gunicorn jarayonlari uchun umumiy.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.test import override_settings
from rest_framework.test import APIClient

from apps.core.models import LoginAttempt

from .utils import PASSWORD, create_user, do_login

pytestmark = pytest.mark.django_db

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=ZoneInfo("Asia/Tashkent"))
MIN = timedelta(minutes=1)
BAD = "notogri-parol"


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def fail(client: APIClient, login: str, times: int, **extra: str) -> None:
    for i in range(times):
        r = do_login(client, login, BAD, **extra)
        assert r.status_code == 401, f"{i + 1}-urinish: {r.status_code}"


def test_user_is_blocked_after_8_failures(client: APIClient) -> None:
    create_user("kosonsoy")
    create_user("namangan")
    with time_machine.travel(T0, tick=False) as t:
        fail(client, "kosonsoy", 8)

        # 9-urinish — parol TO'G'RI bo'lsa ham rad etiladi
        r = do_login(client, "kosonsoy")
        assert r.status_code == 429
        body = r.json()
        assert body["code"] == "throttled"
        assert body["detail"].startswith("Urinishlar juda ko'p")
        assert 0 < int(r["Retry-After"]) <= 600
        assert client.get("/api/auth/me").status_code == 401

        # login katta-kichik harf yoki bo'sh joy bilan aylanib o'tilmaydi
        assert do_login(client, " KOSONSOY ").status_code == 429

        # shu IP'dagi boshqa foydalanuvchi bemalol kiradi (IP chegarasi hali to'lmagan)
        assert do_login(APIClient(), "namangan").status_code == 200

        # 10 daqiqadan keyin cheklov ochiladi
        t.shift(9 * MIN)
        assert do_login(client, "kosonsoy").status_code == 429
        t.shift(2 * MIN)
        assert do_login(client, "kosonsoy").status_code == 200


def test_retry_after_counts_down(client: APIClient) -> None:
    create_user("kosonsoy")
    with time_machine.travel(T0, tick=False) as t:
        fail(client, "kosonsoy", 8)
        first = int(do_login(client, "kosonsoy")["Retry-After"])
        t.shift(4 * MIN)
        later = int(do_login(client, "kosonsoy")["Retry-After"])
        assert first == 600
        assert later == 360


def test_blocked_attempts_do_not_extend_the_block(client: APIClient) -> None:
    create_user("kosonsoy")
    with time_machine.travel(T0, tick=False) as t:
        fail(client, "kosonsoy", 8)
        for _ in range(4):  # bloklangan paytdagi urinishlar (2, 4, 6, 8-daqiqa) hisobga qo'shilmaydi
            t.shift(2 * MIN)
            assert do_login(client, "kosonsoy", BAD).status_code == 429
        t.shift(1 * MIN)  # 9-daqiqa
        assert do_login(client, "kosonsoy", BAD).status_code == 429
        t.shift(2 * MIN)  # birinchi xatodan 11 daqiqa o'tdi — blok uzaymagan
        assert do_login(client, "kosonsoy").status_code == 200


def test_unknown_login_is_throttled_the_same_way(client: APIClient) -> None:
    """Cheklov foydalanuvchi mavjudligini oshkor qilmaydi."""
    with time_machine.travel(T0, tick=False):
        fail(client, "yoq-odam", 8)
        assert do_login(client, "yoq-odam", BAD).status_code == 429


def test_successful_login_resets_user_counter(client: APIClient) -> None:
    create_user("kosonsoy")
    with time_machine.travel(T0, tick=False) as t:
        fail(client, "kosonsoy", 7)
        t.shift(1 * MIN)
        assert do_login(client, "kosonsoy").status_code == 200
        t.shift(1 * MIN)
        fail(client, "kosonsoy", 7)  # hisob noldan boshlandi
        assert do_login(client, "kosonsoy").status_code == 200


def test_ip_is_blocked_after_20_failures_across_logins(client: APIClient) -> None:
    create_user("kosonsoy")
    with time_machine.travel(T0, tick=False) as t:
        for i in range(20):  # har xil loginlar — foydalanuvchi chegarasiga yetmaydi
            assert do_login(client, f"taxmin-{i}", BAD, REMOTE_ADDR="203.0.113.7").status_code == 401

        r = do_login(client, "kosonsoy", REMOTE_ADDR="203.0.113.7")
        assert r.status_code == 429
        assert r.json()["code"] == "throttled"

        # boshqa IP'dan o'sha foydalanuvchi kira oladi
        assert do_login(APIClient(), "kosonsoy", REMOTE_ADDR="198.51.100.20").status_code == 200

        t.shift(11 * MIN)
        assert do_login(client, "kosonsoy", REMOTE_ADDR="203.0.113.7").status_code == 200


def test_successful_login_does_not_reset_ip_counter(client: APIClient) -> None:
    create_user("kosonsoy")
    with time_machine.travel(T0, tick=False):
        for i in range(19):
            do_login(client, f"taxmin-{i}", BAD, REMOTE_ADDR="203.0.113.7")
        assert do_login(client, "kosonsoy", REMOTE_ADDR="203.0.113.7").status_code == 200
        assert do_login(client, "taxmin-x", BAD, REMOTE_ADDR="203.0.113.7").status_code == 401  # 20-xato
        assert do_login(client, "kosonsoy", REMOTE_ADDR="203.0.113.7").status_code == 429


def test_forwarded_header_cannot_be_used_to_dodge_ip_limit(client: APIClient) -> None:
    """Proksi sozlanmagan bo'lsa (NUM_PROXIES=0) X-Forwarded-For'ga ishonilmaydi — mijoz uni o'zi yozishi mumkin."""
    with time_machine.travel(T0, tick=False):
        for i in range(20):
            r = do_login(client, f"taxmin-{i}", BAD, REMOTE_ADDR="203.0.113.7", HTTP_X_FORWARDED_FOR=f"10.0.0.{i}")
            assert r.status_code == 401
        assert do_login(client, "yana", BAD, REMOTE_ADDR="203.0.113.7", HTTP_X_FORWARDED_FOR="10.0.9.9").status_code == 429


def test_behind_trusted_proxy_client_ip_comes_from_forwarded_header(client: APIClient, settings) -> None:
    with override_settings(REST_FRAMEWORK={**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}), time_machine.travel(T0, tick=False):
        # nginx (REMOTE_ADDR) orqasidagi ikki xil mijoz; mijoz o'zi qo'shgan soxta manzil (chapdagi) hisobga olinmaydi
        for i in range(20):
            xff = f"1.2.3.{i}, 203.0.113.7"
            assert do_login(client, f"taxmin-{i}", BAD, REMOTE_ADDR="172.18.0.2", HTTP_X_FORWARDED_FOR=xff).status_code == 401
        assert do_login(client, "x", BAD, REMOTE_ADDR="172.18.0.2", HTTP_X_FORWARDED_FOR="9.9.9.9, 203.0.113.7").status_code == 429
        assert do_login(client, "x", BAD, REMOTE_ADDR="172.18.0.2", HTTP_X_FORWARDED_FOR="198.51.100.20").status_code == 401


def test_failures_are_stored_in_postgres_without_plain_login(client: APIClient) -> None:
    create_user("kosonsoy")
    do_login(client, "Parol-Yozib-Yuborildi", BAD, REMOTE_ADDR="203.0.113.7")
    do_login(client, "kosonsoy", BAD, REMOTE_ADDR="203.0.113.7")
    assert LoginAttempt.objects.count() == 2
    assert set(LoginAttempt.objects.values_list("ip", flat=True)) == {"203.0.113.7"}
    dump = str(list(LoginAttempt.objects.values())).lower()
    assert "parol-yozib-yuborildi" not in dump and BAD not in dump
    # muvaffaqiyatli kirish va noto'g'ri so'rov (400) xato urinish hisoblanmaydi
    do_login(client, "kosonsoy", PASSWORD)
    client.post("/api/auth/login", {"login": "kosonsoy"}, format="json")
    assert LoginAttempt.objects.count() == 2
