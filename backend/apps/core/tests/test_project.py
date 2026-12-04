"""Loyiha darajasidagi tekshiruvlar: OpenAPI shartnomasi, migratsiyalar, foydalanuvchi yaratish buyrug'i."""

from __future__ import annotations

import io

import pytest
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from apps.core.models import AuditLog, User

from .utils import SESSION_COOKIE, do_login

# ───────────── OpenAPI ─────────────


def test_openapi_schema_describes_auth_and_audit_endpoints() -> None:
    r = APIClient().get("/api/schema", HTTP_ACCEPT="application/json")
    assert r.status_code == 200
    schema = r.json()
    paths = schema["paths"]
    assert {"post"} == set(paths["/api/auth/login"])
    assert {"post"} == set(paths["/api/auth/logout"])
    assert {"get"} == set(paths["/api/auth/me"])
    assert {"post"} == set(paths["/api/auth/role"])
    assert {"get"} == set(paths["/api/audit"])

    login = paths["/api/auth/login"]["post"]
    assert {"200", "400", "401", "429"} <= set(login["responses"])
    body = schema["components"]["schemas"][login["requestBody"]["content"]["application/json"]["schema"]["$ref"].split("/")[-1]]
    assert set(body["required"]) == {"login", "password"}
    assert {p["name"] for p in paths["/api/audit"]["get"]["parameters"]} >= {
        "limit",
        "before",
        "action",
        "actorId",
        "objectType",
        "objectId",
    }

    # sessiya cookie'si — xavfsizlik sxemasi sifatida
    schemes = schema["components"]["securitySchemes"]
    assert {"type": "apiKey", "in": "cookie", "name": SESSION_COOKIE} in schemes.values()
    assert paths["/api/audit"]["get"]["security"]
    # 1-bosqich endpointlari joyida
    assert "/api/engine/validate" in paths and "/api/health" in paths


def test_openapi_schema_has_no_generation_warnings() -> None:
    from drf_spectacular.drainage import GENERATOR_STATS
    from drf_spectacular.generators import SchemaGenerator

    GENERATOR_STATS.reset()
    SchemaGenerator().get_schema(request=None, public=True)
    assert not GENERATOR_STATS, list(GENERATOR_STATS._warn_cache) + list(GENERATOR_STATS._error_cache)


def test_swagger_ui_reads_csrf_token_from_cookie() -> None:
    """Kirishda CSRF tokeni yangilanadi — Swagger UI uni sahifadagi eski nusxadan emas, har safar cookie'dan olishi kerak."""
    client = APIClient()
    assert client.get("/api/docs").status_code == 200
    script = client.get("/api/docs?script=").content.decode()
    assert "requestInterceptor" in script and "akm_csrftoken=" in script


# ───────────── migratsiyalar ─────────────


@pytest.mark.django_db
def test_models_and_migrations_are_in_sync() -> None:
    """Model o'zgarib, migratsiya unutilsa — yiqiladi (CI'dagi `makemigrations --check` bilan bir xil)."""
    call_command("makemigrations", "--check", "--dry-run", verbosity=0)


def test_first_migration_creates_custom_user_before_anything_else() -> None:
    from django.db.migrations.loader import MigrationLoader

    loader = MigrationLoader(None, ignore_no_migrations=True)
    initial = loader.get_migration("core", "0001_initial")
    created = [op.name for op in initial.operations if op.__class__.__name__ == "CreateModel"]
    assert "User" in created
    # ma'lumot o'chiradigan yoki xom SQL amallari yo'q (bunday migratsiyaga alohida tasdiq kerak)
    for (app, _name), migration in loader.disk_migrations.items():
        if app != "core":
            continue
        for op in migration.operations:
            assert op.__class__.__name__ not in ("RemoveField", "DeleteModel", "RunSQL"), (migration, op)


# ───────────── manage.py createuser ─────────────


@pytest.mark.django_db
def test_createuser_command(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AKM_USER_PASSWORD", "Juda-Kuchli-Parol-2026")
    out = io.StringIO()
    call_command(
        "createuser",
        "Boshqaruvchi",
        full_name="Aziz Karimov",
        roles="manager,leader",
        position="Bosh mutaxassis",
        phone="+998901234567",
        noinput=True,
        stdout=out,
    )
    user = User.objects.get(login="boshqaruvchi")
    assert (user.full_name, user.position, user.phone, sorted(user.roles)) == (
        "Aziz Karimov",
        "Bosh mutaxassis",
        "+998901234567",
        ["leader", "manager"],
    )
    assert user.password.startswith("argon2")
    assert "Juda-Kuchli-Parol-2026" not in out.getvalue()
    assert do_login(APIClient(), "boshqaruvchi", "Juda-Kuchli-Parol-2026").status_code == 200

    # foydalanuvchi yaratish — o'zgartiruvchi amal: audit jurnaliga yoziladi (parolsiz)
    entry = AuditLog.objects.get(action="user.create")
    assert (entry.object_type, entry.object_id, entry.actor_id) == ("core.user", str(user.pk), None)
    assert entry.after["login"] == "boshqaruvchi" and sorted(entry.after["roles"]) == ["leader", "manager"]
    assert "Juda-Kuchli-Parol-2026" not in str(entry.after) and "argon2" not in str(entry.after)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("password", "kwargs", "fragment"),
    [
        ("Juda-Kuchli-Parol-2026", {"roles": "admin"}, "rol"),
        ("Juda-Kuchli-Parol-2026", {"roles": ""}, "rol"),
        ("123", {"roles": "akm"}, "parol"),
        (None, {"roles": "akm"}, "AKM_USER_PASSWORD"),
    ],
)
def test_createuser_rejects_bad_input(monkeypatch: pytest.MonkeyPatch, password: str | None, kwargs: dict, fragment: str) -> None:
    if password is None:
        monkeypatch.delenv("AKM_USER_PASSWORD", raising=False)
    else:
        monkeypatch.setenv("AKM_USER_PASSWORD", password)
    with pytest.raises(CommandError) as e:
        call_command("createuser", "kosonsoy", full_name="Kosonsoy tuman AKM", noinput=True, **kwargs)
    assert fragment.lower() in str(e.value).lower()
    assert not User.objects.exists() and not AuditLog.objects.exists()


@pytest.mark.django_db
def test_createuser_refuses_duplicate_login(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AKM_USER_PASSWORD", "Juda-Kuchli-Parol-2026")
    call_command("createuser", "kosonsoy", full_name="Kosonsoy tuman AKM", roles="akm", noinput=True, stdout=io.StringIO())
    with pytest.raises(CommandError) as e:
        call_command("createuser", "KOSONSOY", full_name="Boshqa", roles="akm", noinput=True)
    assert "mavjud" in str(e.value)
    assert User.objects.count() == 1
