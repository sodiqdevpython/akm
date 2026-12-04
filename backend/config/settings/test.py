"""Testlar (pytest). Alohida baza: TEST_DATABASE_URL (pytest-django o'zi `test_` bazasini yaratadi va o'chiradi).

DATABASE_URL bu yerda ATAYLAB o'qilmaydi — test hech qachon dev yoki production bazasiga tegmasin.
TEST_DATABASE_URL dagi baza nomi oldiga `test_` qo'shiladi (masalan `akm` → `test_akm`); asl bazaga yozilmaydi.
"""

from __future__ import annotations

import atexit
import shutil
import tempfile

from config.env import database_from_url, env

from .base import *  # noqa: F403
from .base import REST_FRAMEWORK

DEBUG = False
SECRET_KEY = "test-only-key"
ALLOWED_HOSTS = ["testserver", "localhost"]
DATABASES = database_from_url(env("TEST_DATABASE_URL"))
ENGINE_API_PUBLIC = True

# so'rovlar cheklovi testlarda o'chirilgan (alohida test uni o'zi yoqadi)
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {"engine": None}}

# yuklangan fayllar — vaqtinchalik papkaga (loyihadagi `media/` ga tegilmaydi)
MEDIA_ROOT = tempfile.mkdtemp(prefix="akm-test-media-")
atexit.register(shutil.rmtree, MEDIA_ROOT, ignore_errors=True)

# argon2 — o'sha algoritm, faqat xarajat parametrlari past (testlar tez ishlashi uchun)
PASSWORD_HASHERS = ["apps.core.tests.hashers.FastArgon2PasswordHasher"]
