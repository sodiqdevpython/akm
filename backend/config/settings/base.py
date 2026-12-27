"""Umumiy sozlamalar (dev, test va prod shu fayldan meros oladi).

Asosiy qarorlar (frontend/docs/DRF-BACKEND-REJA.md, 1-bo'lim):
  • yagona saqlash joyi — PostgreSQL; kesh va navbat (Redis, Celery) yo'q;
  • vaqt: USE_TZ=True, TIME_ZONE='Asia/Tashkent' (kechikish Toshkent kalendar kunlarida hisoblanadi);
  • javob va xato matnlari o'zbek tilida (lotin).
"""

from __future__ import annotations

from pathlib import Path

from config.env import database_from_url, env, env_bool, env_list, load_env_file

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_env_file(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", "")
DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.admin",  # /admin/ — faqat tizim sozlamalari (apps/core/admin.py), faqat boshqaruvchi
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "apps.core",
    "apps.organizations",
    "apps.templates",
    "apps.campaigns",
    "apps.submissions",
    "apps.review",
    "apps.notifications",
    "apps.analytics",
    "apps.staff",
    "apps.passports",
    "apps.engine_api",
]

# Maxsus foydalanuvchi modeli — birinchi migratsiyadan oldin o'rnatilgan (keyin o'zgartirib bo'lmaydi).
AUTH_USER_MODEL = "core.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.core.sessions.SessionLifetimeMiddleware",  # 8 soat mutlaq / 30 daqiqa faoliyatsizlik
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,  # drf-spectacular Swagger UI sahifasi uchun
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",  # Django admin uchun
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

DATABASES = database_from_url(env("DATABASE_URL"))

# Django admin'ning CSS/JS fayllari. Dev'da `runserver` o'zi beradi; prod'da `manage.py collectstatic` + nginx (STATIC_ROOT).
STATIC_URL = "static/"
STATIC_ROOT = env("STATIC_ROOT") or str(BASE_DIR / "staticfiles")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

# ───────────── kirish (login + parol) ─────────────
# E-IMZO, SMS va OneID hozircha yo'q; autentifikatsiya alohida qatlam (apps/core/authentication.py), keyin qo'shish oson.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
        "OPTIONS": {"user_attributes": ("login", "full_name")},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
# AKM_PASSWORD_VALIDATION=0 — parol siyosati (uzunlik, keng tarqalgan / faqat raqamli parol) VAQTINCHA o'chiriladi
# (loyiha egasining so'rovi, 2026-11-23). Bo'sh parol baribir qabul qilinmaydi (`createuser`). Standart — yoqilgan.
if not env_bool("AKM_PASSWORD_VALIDATION", True):
    AUTH_PASSWORD_VALIDATORS = []

# Sessiya — PostgreSQL'da (kesh yo'q). Mutlaq muddat 8 soat: cookie va bazadagi yozuv kirish paytidan hisoblanadi va
# surilmaydi. Faoliyatsizlik 30 daqiqa: har faol so'rov yangilaydi (bazaga ko'pi bilan daqiqada bir marta yoziladi);
# `X-AKM-Background: 1` sarlavhali fon so'rovlari (polling) yangilamaydi.
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_NAME = "akm_sessionid"
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_SAVE_EVERY_REQUEST = False
AKM_SESSION_IDLE_SECONDS = 30 * 60
AKM_SESSION_TOUCH_SECONDS = 60
# «Meni eslab qol» belgilangan kirish: mutlaq muddat va faoliyatsizlik chegarasi shu (standart 7 kun) — brauzer yopilib,
# ertasi kuni qaytilsa ham sessiya tirik. Belgilanmagan kirish — yuqoridagi 8 soat / 30 daqiqa qoidasi.
AKM_SESSION_REMEMBER_SECONDS = int(env("AKM_SESSION_REMEMBER_SECONDS") or 7 * 24 * 60 * 60)

# CSRF: o'zgartiruvchi so'rovlarda `X-CSRFToken` sarlavhasi = `akm_csrftoken` cookie qiymati (GET /api/auth/me beradi).
CSRF_COOKIE_NAME = "akm_csrftoken"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")
CSRF_FAILURE_VIEW = "apps.core.exceptions.csrf_failure"

# Kirish urinishlari cheklovi (PostgreSQL'da hisoblanadi — barcha gunicorn jarayonlari uchun umumiy).
AKM_LOGIN_FAILURE_WINDOW_SECONDS = 10 * 60
AKM_LOGIN_MAX_FAILURES_PER_USER = 8
AKM_LOGIN_MAX_FAILURES_PER_IP = 20

# API yo'llari oxirida "/" yo'q (rejadagi kabi: /api/auth/login). Next.js proksisi ham oxirgi "/" ni olib tashlaydi.
APPEND_SLASH = False

# Bitta so'rov hajmi: 9 ta shakl (shablon + qiymatlar) ~0,5 MB. Fayllar bu yerdan o'tmaydi.
DATA_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024

# Yuklangan fayllar (hisobot biriktirmalari): Docker'da `/app/media` — `akm_media` volume (zaxiralanadi). Bazada faqat
# havola turadi. MEDIA_URL ATAYLAB yo'q: fayllar faqat qamrov tekshiruvidan o'tadigan endpoint orqali beriladi
# (`/api/submissions/<id>/attachments/<id>/download`) — statik yo'l bilan tarqatilmaydi (22-invariant).
MEDIA_ROOT = env("MEDIA_ROOT") or str(BASE_DIR / "media")
AKM_ATTACHMENT_MAX_BYTES = int(env("AKM_ATTACHMENT_MAX_BYTES", str(10 * 1024 * 1024)) or 0)
AKM_ATTACHMENT_MAX_COUNT = 30

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.core.authentication.SessionAuthentication"],
    # Standart holatda yopiq: tizimga kirgan va rol tanlagan foydalanuvchi. Ochiq endpoint buni o'zi aniq yozadi.
    "DEFAULT_PERMISSION_CLASSES": ["apps.core.permissions.HasRole"],
    # Mijoz IP manzili: oldimizdagi ishonchli proksilar soni (0 — X-Forwarded-For'ga ishonilmaydi; prod: nginx = 1).
    "NUM_PROXIES": int(env("NUM_PROXIES", "0") or 0),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_RATES": {"engine": env("ENGINE_THROTTLE_RATE", "300/min")},
    "EXCEPTION_HANDLER": "apps.core.exceptions.exception_handler",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "AKM MONITORING API",
    "DESCRIPTION": (
        "O'zbekiston Milliy kutubxonasi — AKM hisobotlarini yig'ish, tekshirish va baholash tizimi.\n\n"
        "**Kirish:** `POST /api/auth/login` (login + parol) → httpOnly sessiya cookie'si (8 soat, faoliyatsizlik "
        "30 daqiqa). O'zgartiruvchi so'rovlarda `X-CSRFToken` sarlavhasi kerak (`akm_csrftoken` cookie qiymati). "
        "Xatolar: `{detail, code, errors?}`.\n\n"
        "**Dvigatel** (`/api/engine/*`) — holatsiz, bazaga yozmaydi. "
        "Natija frontenddagi TS dvigatel bilan aynan bir xil (golden testlar)."
    ),
    "VERSION": "0.9.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": "/api",
    # bir xil nomli maydonlar (status, type, kind …) har xil ro'yxatlarga ega — nomlar aniq beriladi
    "ENUM_NAME_OVERRIDES": {
        "RoleEnum": "apps.core.models.Role",
        "OrgLevelEnum": "apps.organizations.models.OrgLevel",
        "OrgTypeEnum": "apps.organizations.models.OrgType",
        "OrgStatusEnum": "apps.organizations.models.OrgStatus",
        "PhotoKindEnum": "apps.organizations.models.PhotoKind",
        "MobilePointKindEnum": "apps.organizations.models.MobilePointKind",
        "ProfileRequestStatusEnum": "apps.organizations.models.RequestStatus",
        "TemplateStatusEnum": "apps.templates.models.TemplateStatus",
        "TemplateKindEnum": "apps.templates.models.TemplateKind",
        "PeriodicityEnum": "apps.templates.models.Periodicity",
        "CampaignStatusEnum": "apps.campaigns.models.CampaignStatus",
        "SubmissionStatusEnum": "apps.submissions.models.SubmissionStatus",
        "CommentKindEnum": "apps.submissions.models.CommentKind",
        "JustificationStatusEnum": "apps.submissions.models.JustificationStatus",
    },
    # Swagger UI (/api/docs): CSRF tokeni har so'rovda cookie'dan o'qiladi. Standart holatda sahifa yuklangan paytdagi
    # token ishlatiladi, u esa kirishda yangilanadi — «Try it out» orqali kirgandan keyingi so'rovlar 403 bo'lib qolardi.
    "SWAGGER_UI_SETTINGS": """{
      deepLinking: true,
      requestInterceptor: (request) => {
        const token = document.cookie.match(/(?:^|; )CSRF_COOKIE_NAME=([^;]+)/);
        if (token && !["GET", "HEAD", undefined].includes(request.method)) request.headers["X-CSRFToken"] = token[1];
        return request;
      },
    }""".replace("CSRF_COOKIE_NAME", CSRF_COOKIE_NAME),
}

# Dvigatel endpointlari (holatsiz hisob) kimga ochiq:
#   True  — hammaga (dev/test; frontend bilan ulash uchun);
#   False — faqat tizimga kirgan foydalanuvchilarga (prod).
ENGINE_API_PUBLIC = env_bool("ENGINE_API_PUBLIC", False)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
}
