"""Kirish, chiqish, joriy foydalanuvchi va rol tanlash: `/api/auth/login|logout|me|role`.

Spetsifikatsiya: DRF-BACKEND-REJA.md 2.1 (ko'p rolli foydalanuvchi rol tanlaydi, har so'rov tanlangan rol bilan),
4.0 (`core` endpointlari), 11.3 (xato matnlari o'zbekcha); prototip: `frontend/docs/backend.md → Autentifikatsiya`.
"""

from __future__ import annotations

import pytest
from django.contrib.sessions.models import Session
from rest_framework.test import APIClient

from apps.core.models import AuditLog, User

from .utils import CSRF_COOKIE, PASSWORD, SESSION_COOKIE, create_user, do_login, logged_in

pytestmark = pytest.mark.django_db

WRONG = {"detail": "Login yoki parol noto'g'ri", "code": "authentication_failed"}


@pytest.fixture
def client() -> APIClient:
    return APIClient()


# ───────────── kirish ─────────────


def test_login_returns_user_role_and_sets_http_only_cookie(client: APIClient) -> None:
    user = create_user("boshqaruvchi", ["manager"], full_name="Aziz Karimov", position="Bosh mutaxassis", phone="+998901234567")
    r = do_login(client, "boshqaruvchi")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["user"] == {
        "id": user.pk,
        "login": "boshqaruvchi",
        "fullName": "Aziz Karimov",
        "position": "Bosh mutaxassis",
        "phone": "+998901234567",
        "roles": ["manager"],
        "orgId": None,
    }
    # bitta rolli foydalanuvchida rol darhol tanlanadi
    assert body["role"] == "manager"
    assert body["scope"] == {"unrestricted": True, "orgId": None, "orgIds": []}
    assert body["expiresAt"] and body["idleExpiresAt"]
    assert PASSWORD not in r.content.decode() and "password" not in r.content.decode().lower()

    cookie = r.cookies[SESSION_COOKIE]
    assert cookie.value
    assert cookie["httponly"] is True
    assert cookie["samesite"] == "Lax"
    assert cookie["path"] == "/"
    assert 0 < int(cookie["max-age"]) <= 8 * 60 * 60
    assert r["Cache-Control"] == "no-store"


def test_login_is_case_insensitive_and_trims_spaces(client: APIClient) -> None:
    create_user("namangan")
    assert do_login(client, "  Namangan ").status_code == 200


@pytest.mark.parametrize("case", ["wrong_password", "unknown_user", "inactive_user", "no_password_set"])
def test_failed_login_gives_the_same_401_for_every_reason(client: APIClient, case: str) -> None:
    """Javob foydalanuvchi mavjudligini oshkor qilmaydi."""
    user = create_user("kosonsoy")
    login, password = "kosonsoy", PASSWORD
    if case == "wrong_password":
        password = "notogri-parol"
    elif case == "unknown_user":
        login = "yoq-foydalanuvchi"
    elif case == "inactive_user":
        user.is_active = False
        user.save()
    else:
        user.set_unusable_password()
        user.save()
    r = do_login(client, login, password)
    assert r.status_code == 401
    assert r.json() == WRONG
    assert SESSION_COOKIE not in r.cookies
    assert client.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "login"),
        ({"login": "kosonsoy"}, "password"),
        ({"password": PASSWORD}, "login"),
        ({"login": "", "password": PASSWORD}, "login"),
        ({"login": "kosonsoy", "password": ""}, "password"),
        ({"login": ["kosonsoy"], "password": PASSWORD}, "login"),
        ({"login": "kosonsoy", "password": {"x": 1}}, "password"),
        ({"login": "k" * 500, "password": PASSWORD}, "login"),
        ({"login": "kosonsoy", "password": "p" * 5000}, "password"),
    ],
)
def test_login_validates_body(client: APIClient, body: dict, field: str) -> None:
    create_user("kosonsoy")
    r = client.post("/api/auth/login", body, format="json")
    assert r.status_code == 400, r.content
    data = r.json()
    assert data["code"] == "validation_error"
    assert field in data["errors"]
    assert data["detail"]


def test_login_rejects_non_json_and_wrong_method(client: APIClient) -> None:
    create_user("kosonsoy")
    r = client.post("/api/auth/login", data="login=kosonsoy&password=x", content_type="application/x-www-form-urlencoded")
    assert r.status_code == 415
    r = client.post("/api/auth/login", data="{buzuq", content_type="application/json")
    assert r.status_code == 400
    r = client.get("/api/auth/login")
    assert r.status_code == 405
    assert r.json()["code"] == "method_not_allowed"
    # oxirida "/" bo'lgan yo'l yo'q (APPEND_SLASH = False)
    assert client.post("/api/auth/login/", {"login": "kosonsoy", "password": PASSWORD}, format="json").status_code == 404


def test_login_updates_last_login_without_bumping_profile_version(client: APIClient) -> None:
    user = create_user("kosonsoy")
    assert user.last_login is None
    assert do_login(client, "kosonsoy").status_code == 200
    user.refresh_from_db()
    assert user.last_login is not None
    # kirish — profil o'zgarishi emas: optimistik qulf versiyasi o'zgarmaydi
    assert user.version == 1


def test_login_as_another_user_closes_previous_session(client: APIClient) -> None:
    create_user("kosonsoy")
    create_user("boshqaruvchi", ["manager"])
    do_login(client, "kosonsoy")
    old_cookie = client.cookies[SESSION_COOKIE].value

    assert do_login(client, "boshqaruvchi").status_code == 200
    assert client.cookies[SESSION_COOKIE].value != old_cookie
    assert client.get("/api/auth/me").json()["user"]["login"] == "boshqaruvchi"

    stale = APIClient()
    stale.cookies[SESSION_COOKIE] = old_cookie
    assert stale.get("/api/auth/me").status_code == 401


def test_session_key_is_rotated_on_login(client: APIClient) -> None:
    """Sessiyani qotirish (session fixation) hujumiga qarshi: kirgandan keyin kalit yangilanadi."""
    create_user("kosonsoy")
    do_login(client, "kosonsoy")
    first = client.cookies[SESSION_COOKIE].value
    do_login(client, "kosonsoy")
    assert client.cookies[SESSION_COOKIE].value != first


# ───────────── me ─────────────


def test_me_requires_login(client: APIClient) -> None:
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert r.json() == {"detail": "Tizimga kirilmagan", "code": "not_authenticated"}


def test_me_returns_current_user(client: APIClient) -> None:
    create_user("rahbar", ["leader"], full_name="Dilnoza Yusupova")
    login_body = do_login(client, "rahbar").json()
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"user", "role", "scope", "expiresAt", "idleExpiresAt"}
    assert body["user"] == login_body["user"]
    assert body["role"] == "leader"
    assert r["Cache-Control"] == "no-store"


def test_garbage_session_cookie_is_just_unauthenticated(client: APIClient) -> None:
    client.cookies[SESSION_COOKIE] = "yaroqsiz-qiymat"
    assert client.get("/api/auth/me").status_code == 401
    # ochiq endpointlar yaroqsiz cookie bilan ham ishlaydi
    assert client.get("/api/health").status_code == 200


def test_deactivated_user_loses_session(client: APIClient) -> None:
    user = create_user("kosonsoy")
    do_login(client, "kosonsoy")
    assert client.get("/api/auth/me").status_code == 200
    user.is_active = False
    user.save()
    assert client.get("/api/auth/me").status_code == 401


def test_password_change_closes_existing_sessions(client: APIClient) -> None:
    user = create_user("kosonsoy")
    do_login(client, "kosonsoy")
    user.set_password("Yangi-parol-2027!")
    user.save()
    assert client.get("/api/auth/me").status_code == 401
    assert do_login(client, "kosonsoy", "Yangi-parol-2027!").status_code == 200


# ───────────── chiqish ─────────────


def test_logout_closes_session_and_clears_cookie(client: APIClient) -> None:
    create_user("kosonsoy")
    do_login(client, "kosonsoy")
    token = client.cookies[SESSION_COOKIE].value
    assert Session.objects.count() == 1

    r = client.post("/api/auth/logout")
    assert r.status_code == 204
    assert r.cookies[SESSION_COOKIE].value == ""  # cookie tozalandi
    assert Session.objects.count() == 0
    assert client.get("/api/auth/me").status_code == 401

    # eski cookie qiymati endi yaroqsiz
    stale = APIClient()
    stale.cookies[SESSION_COOKIE] = token
    assert stale.get("/api/auth/me").status_code == 401


def test_logout_without_session_is_harmless(client: APIClient) -> None:
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/logout").status_code == 405


# ───────────── rol tanlash ─────────────


def test_multi_role_user_must_choose_role(client: APIClient) -> None:
    create_user("admin", ["manager", "leader"])
    body = do_login(client, "admin").json()
    assert body["role"] is None
    assert body["scope"] is None
    assert sorted(body["user"]["roles"]) == ["leader", "manager"]

    # rol tanlanmaguncha rol talab qiladigan amallar yo'q
    r = client.get("/api/audit")
    assert r.status_code == 403
    assert r.json() == {"detail": "Avval rolni tanlang", "code": "role_required"}

    r = client.post("/api/auth/role", {"role": "manager"}, format="json")
    assert r.status_code == 200, r.content
    assert r.json()["role"] == "manager"
    assert r.json()["scope"] == {"unrestricted": True, "orgId": None, "orgIds": []}
    assert client.get("/api/auth/me").json()["role"] == "manager"
    assert client.get("/api/audit").status_code == 200

    # rolni istalgan payt almashtirish mumkin; har so'rov TANLANGAN rol bilan tekshiriladi
    assert client.post("/api/auth/role", {"role": "leader"}, format="json").json()["role"] == "leader"
    assert client.get("/api/audit").status_code == 403


def test_role_must_belong_to_user(client: APIClient) -> None:
    create_user("admin", ["manager", "leader"])
    do_login(client, "admin")
    client.post("/api/auth/role", {"role": "leader"}, format="json")

    r = client.post("/api/auth/role", {"role": "akm"}, format="json")
    assert r.status_code == 403
    assert r.json() == {"detail": "Bu rol sizga berilmagan", "code": "role_not_assigned"}
    assert client.get("/api/auth/me").json()["role"] == "leader"  # tanlov o'zgarmadi

    for bad in ({"role": "superuser"}, {"role": ""}, {"role": None}, {"role": ["manager"]}, {}):
        r = client.post("/api/auth/role", bad, format="json")
        assert r.status_code == 400, bad
        assert r.json()["code"] == "validation_error"
        assert "role" in r.json()["errors"]


def test_single_role_user_cannot_take_another_role(client: APIClient) -> None:
    create_user("kosonsoy", ["akm"])
    do_login(client, "kosonsoy")
    assert client.post("/api/auth/role", {"role": "manager"}, format="json").status_code == 403
    assert client.post("/api/auth/role", {"role": "akm"}, format="json").status_code == 200
    assert client.get("/api/audit").status_code == 403


def test_role_requires_login(client: APIClient) -> None:
    assert client.post("/api/auth/role", {"role": "manager"}, format="json").status_code == 401
    assert client.get("/api/auth/role").status_code in (401, 405)


def test_role_taken_away_mid_session_is_no_longer_usable() -> None:
    client = logged_in("admin", ["manager", "leader"], role="manager")
    assert client.get("/api/audit").status_code == 200
    user = User.objects.get(login="admin")

    # ikkita roldan boshqasi qoldi — tanlangan rol endi yo'q, qayta tanlash kerak
    user.roles = ["akm", "leader"]
    user.save()
    assert client.get("/api/auth/me").json()["role"] is None
    assert client.get("/api/audit").json()["code"] == "role_required"

    # bitta rol qolsa — o'sha rol
    user.roles = ["leader"]
    user.save()
    assert client.get("/api/auth/me").json()["role"] == "leader"
    assert client.get("/api/audit").json()["code"] == "permission_denied"


# ───────────── audit yozuvlari ─────────────


def test_login_logout_and_role_change_are_audited(client: APIClient) -> None:
    user = create_user("admin", ["manager", "leader"])
    do_login(client, "admin", REMOTE_ADDR="10.1.2.3")
    client.post("/api/auth/role", {"role": "manager"}, format="json", REMOTE_ADDR="10.1.2.3")
    client.post("/api/auth/logout", REMOTE_ADDR="10.1.2.3")

    rows = list(AuditLog.objects.order_by("id").values_list("action", "actor_id", "role", "ip"))
    assert rows == [
        ("auth.login", user.pk, "", "10.1.2.3"),
        ("auth.role", user.pk, "manager", "10.1.2.3"),
        ("auth.logout", user.pk, "manager", "10.1.2.3"),
    ]


def test_failed_login_is_audited_without_secrets(client: APIClient) -> None:
    user = create_user("kosonsoy")
    do_login(client, "kosonsoy", "notogri-parol-123", REMOTE_ADDR="10.9.9.9")
    do_login(client, "Parolimni-Loginga-Yozdim", "x", REMOTE_ADDR="10.9.9.9")

    known, unknown = AuditLog.objects.order_by("id")
    assert (known.action, known.actor_id, known.ip) == ("auth.login_failed", None, "10.9.9.9")
    assert (known.object_type, known.object_id) == ("core.user", str(user.pk))
    assert (unknown.action, unknown.actor_id, unknown.object_id) == ("auth.login_failed", None, "")
    dump = str(list(AuditLog.objects.values()))
    # parol ham, noma'lum login matni ham (unga parol yozib yuborilgan bo'lishi mumkin) jurnalga tushmaydi
    assert "notogri-parol-123" not in dump
    assert "parolimni-loginga-yozdim" not in dump.lower()


# ───────────── CSRF ─────────────


def test_unsafe_requests_require_csrf_token() -> None:
    create_user("kosonsoy")
    client = APIClient(enforce_csrf_checks=True)

    # tokensiz kirish — rad etiladi (login CSRF)
    r = do_login(client, "kosonsoy")
    assert r.status_code == 403
    assert r.json()["code"] == "csrf_failed"

    # /me (hatto 401 bo'lsa ham) CSRF cookie beradi — JS uni o'qiy oladi (httpOnly emas)
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert r.cookies[CSRF_COOKIE]["httponly"] == ""
    token = client.cookies[CSRF_COOKIE].value

    assert do_login(client, "kosonsoy", HTTP_X_CSRFTOKEN="notogri" * 8).status_code == 403
    # boshqa saytdan kelgan so'rov — token to'g'ri bo'lsa ham rad etiladi
    assert do_login(client, "kosonsoy", HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN="https://yovuz.example").status_code == 403
    assert do_login(client, "kosonsoy", HTTP_X_CSRFTOKEN=token).status_code == 200

    # kirgandan keyin: o'qish — tokensiz, o'zgartiruvchi so'rov — faqat token bilan
    assert client.get("/api/auth/me").status_code == 200
    r = client.post("/api/auth/logout")
    assert r.status_code == 403
    assert r.json() == {"detail": "CSRF tekshiruvidan o'tmadi. Sahifani yangilab, qayta urinib ko'ring", "code": "csrf_failed"}
    assert client.get("/api/auth/me").status_code == 200  # sessiya joyida

    token = client.cookies[CSRF_COOKIE].value
    assert client.post("/api/auth/role", {"role": "akm"}, format="json", HTTP_X_CSRFTOKEN=token).status_code == 200
    assert client.post("/api/auth/logout", HTTP_X_CSRFTOKEN=token).status_code == 204
