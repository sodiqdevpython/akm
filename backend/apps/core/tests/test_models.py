"""`core` modellari: abstrakt BaseModel (created_at, updated_at, version), maxsus User, sozlamalar.

Spetsifikatsiya: DRF-BACKEND-REJA.md 1-bo'lim (optimistik qulf → 409), 4.0 (`core`), 13 (OneID uchun joy)."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from apps.core.exceptions import VersionConflict, exception_handler
from apps.core.models import BaseModel, Role, User

from .utils import PASSWORD, create_user

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=ZoneInfo("Asia/Tashkent"))


# ───────────── sozlamalar ─────────────


def test_custom_user_model_is_configured() -> None:
    assert settings.AUTH_USER_MODEL == "core.User"
    assert get_user_model() is User
    assert User.USERNAME_FIELD == "login"
    for app in ("django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions"):
        assert app in settings.INSTALLED_APPS


def test_only_postgres_no_cache_or_queue_services() -> None:
    assert settings.DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql"
    assert settings.SESSION_ENGINE == "django.contrib.sessions.backends.db"
    joined = " ".join(settings.INSTALLED_APPS).lower() + str(getattr(settings, "CACHES", {})).lower()
    assert "redis" not in joined and "celery" not in joined


def test_passwords_are_hashed_with_argon2_in_base_settings() -> None:
    from config.settings import base

    assert base.PASSWORD_HASHERS[0] == "django.contrib.auth.hashers.Argon2PasswordHasher"
    assert base.AUTH_PASSWORD_VALIDATORS, "parol siyosati bo'lishi kerak"


def test_session_cookie_settings() -> None:
    assert settings.SESSION_COOKIE_NAME == "akm_sessionid"
    assert settings.SESSION_COOKIE_HTTPONLY is True
    assert settings.SESSION_COOKIE_SAMESITE == "Lax"
    assert settings.SESSION_COOKIE_AGE == 8 * 60 * 60
    assert settings.CSRF_COOKIE_NAME == "akm_csrftoken"


def test_roles_are_exactly_three() -> None:
    assert set(Role.values) == {"akm", "manager", "leader"}


# ───────────── User ─────────────


@pytest.mark.django_db
def test_create_user_hashes_password_with_argon2() -> None:
    u = create_user("boshqaruvchi", ["manager"], full_name="Aziz Karimov", position="Bosh mutaxassis", phone="+998901234567")
    u.refresh_from_db()
    assert u.password.startswith("argon2")
    assert PASSWORD not in u.password
    assert u.check_password(PASSWORD) and not u.check_password("boshqa")
    assert (u.full_name, u.position, u.phone, u.roles) == ("Aziz Karimov", "Bosh mutaxassis", "+998901234567", ["manager"])
    assert u.is_active is True
    assert str(u)  # o'qiladigan ko'rinish


@pytest.mark.django_db
def test_user_without_password_cannot_log_in_with_any_password() -> None:
    u = User.objects.create_user(login="parolsiz", password=None, full_name="Parolsiz", roles=["akm"])
    assert not u.has_usable_password()
    assert not u.check_password("")


@pytest.mark.django_db
def test_login_is_normalized_and_unique_case_insensitively() -> None:
    u = create_user("  Namangan ")
    assert u.login == "namangan"
    assert User.objects.get_by_natural_key("NAMANGAN").pk == u.pk
    with pytest.raises(IntegrityError), transaction.atomic():
        create_user("NAMANGAN")


@pytest.mark.django_db
def test_database_rejects_non_lowercase_login() -> None:
    u = create_user("kosonsoy")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=u.pk).update(login="Kosonsoy")


@pytest.mark.django_db
@pytest.mark.parametrize("roles", [["admin"], ["akm", "root"], [""]])
def test_unknown_role_is_rejected(roles: list[str]) -> None:
    with pytest.raises(ValueError):
        create_user("xato", roles)


@pytest.mark.django_db
def test_database_rejects_unknown_role() -> None:
    u = create_user("kosonsoy")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=u.pk).update(roles=["akm", "superadmin"])


@pytest.mark.django_db
def test_user_can_have_several_roles_without_duplicates() -> None:
    u = create_user("admin", ["leader", "manager", "leader"])
    u.refresh_from_db()
    assert sorted(u.roles) == ["leader", "manager"]
    assert u.has_role("manager") and u.has_role("leader") and not u.has_role("akm")


@pytest.mark.django_db
def test_external_id_is_optional_but_unique() -> None:
    a = create_user("birinchi")
    b = create_user("ikkinchi", external_id="")
    assert a.external_id is None and b.external_id is None  # bo'sh qiymatlar to'qnashmaydi
    a.external_id = "oneid-12345"
    a.save()
    with pytest.raises(IntegrityError), transaction.atomic():
        create_user("uchinchi", external_id="oneid-12345")


@pytest.mark.django_db
def test_user_does_not_require_an_organization_yet() -> None:
    # tashkilot FK 3-bosqichda (organizations) qo'shiladi — ungacha foydalanuvchi tashkilotsiz yaratiladi
    u = create_user("rahbar", ["leader"])
    assert getattr(u, "organization", None) is None


# ───────────── BaseModel: created_at / updated_at / version ─────────────


def test_user_inherits_base_model() -> None:
    assert issubclass(User, BaseModel)
    assert BaseModel._meta.abstract
    assert {"created_at", "updated_at", "version"} <= {f.name for f in User._meta.get_fields()}


@pytest.mark.django_db
def test_version_and_timestamps_change_on_every_save() -> None:
    with time_machine.travel(T0, tick=False) as t:
        u = create_user("kosonsoy")
        assert u.version == 1
        assert u.created_at == u.updated_at == T0

        t.shift(timedelta(minutes=5))
        u.position = "Direktor"
        u.save()
        u.refresh_from_db()
        assert u.version == 2
        assert u.created_at == T0
        assert u.updated_at == T0 + timedelta(minutes=5)

        # update_fields bilan saqlash ham versiyani oshiradi (aks holda o'zgarish boshqalarga bilinmay qoladi)
        t.shift(timedelta(minutes=5))
        u.phone = "+998711234567"
        u.save(update_fields=["phone"])
        u.refresh_from_db()
        assert (u.version, u.phone, u.updated_at) == (3, "+998711234567", T0 + timedelta(minutes=10))


@pytest.mark.django_db
def test_optimistic_lock_second_writer_gets_conflict_and_nothing_is_lost() -> None:
    """Invariant 26: bir vaqtda ikkita saqlash bo'lsa, birortasining ma'lumoti jim yo'qolib ketmaydi (409)."""
    create_user("kosonsoy", position="Eski")
    first = User.objects.get(login="kosonsoy")
    second = User.objects.get(login="kosonsoy")

    first.position = "Birinchi yozgan"
    first.save_versioned(expected_version=1, update_fields=["position"])
    assert first.version == 2

    second.position = "Ikkinchi yozgan"
    with pytest.raises(VersionConflict):
        second.save_versioned(expected_version=1, update_fields=["position"])

    fresh = User.objects.get(login="kosonsoy")
    assert (fresh.position, fresh.version) == ("Birinchi yozgan", 2)

    # yangi versiya bilan qayta urinish o'tadi
    second.save_versioned(expected_version=2, update_fields=["position"])
    fresh.refresh_from_db()
    assert (fresh.position, fresh.version) == ("Ikkinchi yozgan", 3)


def test_version_conflict_is_reported_as_409_in_uzbek() -> None:
    response = exception_handler(VersionConflict(), {})
    assert response is not None
    assert response.status_code == 409
    assert response.data["code"] == "conflict"
    assert "o'zgartirilgan" in response.data["detail"]
