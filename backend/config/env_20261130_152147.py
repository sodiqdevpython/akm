"""Muhit o'zgaruvchilari bilan ishlash (qo'shimcha kutubxonasiz)."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured

_TRUE = {"1", "true", "yes", "on", "ha"}


def load_env_file(path: Path) -> None:
    """`.env` faylini o'qiydi (KEY=VALUE). Allaqachon o'rnatilgan o'zgaruvchilar ustidan yozilmaydi."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


def env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def env_required(name: str) -> str:
    v = env(name)
    if v is None:
        raise ImproperlyConfigured(f"{name} muhit o'zgaruvchisi berilmagan")
    return v


def env_bool(name: str, default: bool = False) -> bool:
    v = env(name)
    return default if v is None else v.strip().lower() in _TRUE


def env_list(name: str, default: list[str] | None = None) -> list[str]:
    v = env(name)
    if v is None:
        return list(default or [])
    return [x.strip() for x in v.split(",") if x.strip()]


def database_from_url(url: str | None) -> dict:
    """`postgres://user:pass@host:5432/db?sslmode=require` → Django DATABASES.

    Faqat PostgreSQL: loyihada boshqa saqlash joyi yo'q (na SQLite, na kesh, na navbat).
    URL berilmasa bo'sh dict qaytadi — 1-bosqichda (engine) baza umuman ishlatilmaydi."""
    if not url:
        return {}
    parts = urlsplit(url)
    if parts.scheme not in ("postgres", "postgresql"):
        raise ImproperlyConfigured("DATABASE_URL faqat PostgreSQL bo'lishi mumkin (postgres://…)")
    name = unquote(parts.path.lstrip("/"))
    if not name:
        raise ImproperlyConfigured("DATABASE_URL da baza nomi yo'q")
    return {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": name,
            "USER": unquote(parts.username or ""),
            "PASSWORD": unquote(parts.password or ""),
            "HOST": parts.hostname or "",
            "PORT": str(parts.port or ""),
            "OPTIONS": dict(parse_qsl(parts.query)),
            "CONN_MAX_AGE": 60,
            "CONN_HEALTH_CHECKS": True,
        }
    }
