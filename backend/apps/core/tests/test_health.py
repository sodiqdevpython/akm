from __future__ import annotations

import pytest
from django.test import Client, override_settings

import engine
from config.env import database_from_url, load_env_file


@pytest.mark.django_db
def test_health_reports_service_and_engine() -> None:
    r = Client().get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["service"] == "akm-backend"
    assert body["engine"] == {"version": engine.__version__, "ruleTypes": 21, "public": True}
    # 2-bosqichdan boshlab baza (PostgreSQL) ulangan
    assert body["database"] == "ok"
    assert body["time"].endswith("+05:00")  # Asia/Tashkent


def test_health_reports_missing_database_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    # DATABASE_URL berilmagan muhit (1-bosqichdagi holat): xizmat ishlaydi, baza «sozlanmagan» deb ko'rsatiladi
    from django.conf import settings

    monkeypatch.setattr(settings, "DATABASES", {})
    assert Client().get("/api/health").json()["database"] == "not_configured"


@override_settings(ENGINE_API_PUBLIC=False)
def test_health_shows_when_engine_api_is_closed() -> None:
    assert Client().get("/api/health").json()["engine"]["public"] is False


def test_database_url_must_be_postgres() -> None:
    import pytest
    from django.core.exceptions import ImproperlyConfigured

    assert database_from_url(None) == {}
    db = database_from_url("postgres://akm:p%40ss@db:5432/akm?sslmode=require")["default"]
    assert (db["ENGINE"], db["NAME"], db["USER"], db["PASSWORD"], db["HOST"], db["PORT"]) == (
        "django.db.backends.postgresql",
        "akm",
        "akm",
        "p@ss",
        "db",
        "5432",
    )
    assert db["OPTIONS"] == {"sslmode": "require"}
    with pytest.raises(ImproperlyConfigured):
        database_from_url("sqlite:///db.sqlite3")
    with pytest.raises(ImproperlyConfigured):
        database_from_url("postgres://akm@db:5432/")


def test_env_file_does_not_override_existing_variables(tmp_path, monkeypatch) -> None:
    import os

    f = tmp_path / ".env"
    f.write_text("# izoh\nAKM_TEST_A=fayldan\nAKM_TEST_B='qo''shtirnoq'\nbuzuq qator\n", encoding="utf-8")
    monkeypatch.setenv("AKM_TEST_A", "muhitdan")
    monkeypatch.delenv("AKM_TEST_B", raising=False)
    load_env_file(f)
    assert os.environ["AKM_TEST_A"] == "muhitdan"
    assert os.environ["AKM_TEST_B"] == "qo''shtirnoq"
    monkeypatch.delenv("AKM_TEST_B", raising=False)
