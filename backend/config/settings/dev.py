"""Lokal ishlab chiqish: `python manage.py runserver` (DJANGO_SETTINGS_MODULE standart qiymati shu).

Baza: `docker compose up -d db` va `.env` da DATABASE_URL (lokal konteyner, port 5433).
Production DATABASE_URL bu muhitda HECH QACHON bo'lmasligi kerak.
"""

from __future__ import annotations

from config.env import env, env_bool, env_list

from .base import *  # noqa: F403

DEBUG = True
SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key-not-for-production")  # type: ignore[assignment]
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1", "[::1]"])
ENGINE_API_PUBLIC = env_bool("ENGINE_API_PUBLIC", True)
# Frontend (Next.js, :3000) /drf/* so'rovlarini shu serverga proksilaydi — brauzer Origin'i frontendniki bo'ladi.
CSRF_TRUSTED_ORIGINS = env_list(
    "CSRF_TRUSTED_ORIGINS",
    ["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3001", "http://127.0.0.1:3001"],
)
