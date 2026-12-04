"""Testlar uchun umumiy yordamchilar (foydalanuvchi yaratish, kirish, soxta tashkilot)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from rest_framework.test import APIClient

PASSWORD = "Kutubxona-2026-parol"

SESSION_COOKIE = "akm_sessionid"
CSRF_COOKIE = "akm_csrftoken"


@dataclass
class FakeOrg:
    """`scope_for` kutadigan tashkilot shartnomasi: `pk`, `level`, `district_ids()`.

    3-bosqichdan (`organizations`) haqiqiy `Organization` modeli shu shartnomani bajaradi va `User.organization`
    FK orqali bog'lanadi; `core` testlari qamrov mantig'ini bazasiz, shu obyekt bilan tekshiradi (`attach_org`)."""

    pk: int
    level: str  # 'national' | 'region' | 'district'
    districts: tuple[int, ...] = ()

    def district_ids(self) -> tuple[int, ...]:
        return self.districts


def attach_org(user: Any, org: Any) -> None:
    """Foydalanuvchiga tashkilotni (shartnomani bajaradigan istalgan obyektni) bazasiz biriktiradi.

    3-bosqichdan `User.organization` — haqiqiy FK: Django unga faqat `Organization` nusxasini o'zlashtirishga ruxsat
    beradi. `scope_for` esa faqat shartnomaga (`pk`, `level`, `district_ids()`) tayanadi — soxta tashkilot bog'lanish
    keshiga qo'yiladi, `user.organization` uni qaytaradi. Haqiqiy model bilan testlar — `apps/organizations/tests/`."""
    type(user)._meta.get_field("organization").set_cached_value(user, org)


def create_user(login: str, roles: tuple[str, ...] | list[str] = ("akm",), password: str = PASSWORD, **extra: Any):
    from django.contrib.auth import get_user_model

    extra.setdefault("full_name", f"{login.title()} Foydalanuvchi")
    return get_user_model().objects.create_user(login=login, password=password, roles=list(roles), **extra)


def do_login(client: APIClient, login: str, password: str = PASSWORD, **extra: Any):
    return client.post("/api/auth/login", {"login": login, "password": password}, format="json", **extra)


def logged_in(login: str, roles: tuple[str, ...] | list[str] = ("akm",), role: str | None = None) -> APIClient:
    """Yangi foydalanuvchi yaratadi va uning nomidan kirgan mijozni qaytaradi (`role` — ko'p rollilar uchun tanlov)."""
    create_user(login, roles)
    client = APIClient()
    r = do_login(client, login)
    assert r.status_code == 200, r.content
    if role is not None:
        r = client.post("/api/auth/role", {"role": role}, format="json")
        assert r.status_code == 200, r.content
    return client
