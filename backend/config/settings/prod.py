"""Production (Linux: gunicorn + Docker; Windows Server: waitress — serve_waitress.py). Maxfiy qiymatlar muhit o'zgaruvchilaridan — standart qiymat yo'q."""

from __future__ import annotations

from config.env import database_from_url, env, env_bool, env_list, env_required

from .base import *  # noqa: F403
from .base import REST_FRAMEWORK

DEBUG = False
SECRET_KEY = env_required("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")
if not ALLOWED_HOSTS:
    raise RuntimeError("DJANGO_ALLOWED_HOSTS berilmagan")
# konteyner ichidagi so'rovlar: healthcheck (127.0.0.1) va Docker tarmog'idagi `backend` nomi (frontendning /drf proksisi)
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "127.0.0.1", "localhost", "backend"]

DATABASES = database_from_url(env_required("DATABASE_URL"))

# Teskari proksi (Caddy / nginx) orqasida. AKM_HTTPS=1 (standart) — sayt HTTPS'da: cookie'lar faqat HTTPS orqali,
# HSTS. AKM_HTTPS=0 — faqat ichki tarmoqda, domen va sertifikatsiz (http://IP) sinov uchun: aks holda brauzer
# `Secure` cookie'ni HTTP orqali yubormaydi va tizimga kirib bo'lmaydi.
HTTPS = env_bool("AKM_HTTPS", True)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# HTTP → HTTPS yo'naltirishni proksi qiladi (Caddy); Django'da ham yoqish mumkin
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", False)
SECURE_HSTS_SECONDS = 31_536_000 if HTTPS else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = HTTPS
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SECURE = HTTPS
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")
if not CSRF_TRUSTED_ORIGINS:
    raise RuntimeError("CSRF_TRUSTED_ORIGINS berilmagan (masalan https://akm.example.uz)")

# Django admin CSS/JS: `manage.py collectstatic` shu papkaga yig'adi (Docker: `akm_static` volume), Caddy `/static/` dan beradi
STATIC_ROOT = env("STATIC_ROOT") or "/app/staticfiles"

# gunicorn nginx orqasida turadi: mijoz IP'si X-Forwarded-For'ning oxirgi yozuvidan olinadi (kirish cheklovi va audit).
# Oldinda yana proksi bo'lsa (masalan Next.js) — NUM_PROXIES=2.
REST_FRAMEWORK = {**REST_FRAMEWORK, "NUM_PROXIES": int(env("NUM_PROXIES", "1") or 1)}

# Dvigatel endpointlari standart holatda yopiq (faqat tizimga kirganlarga) — base.py dagi izohga qarang.
ENGINE_API_PUBLIC = env_bool("ENGINE_API_PUBLIC", False)
