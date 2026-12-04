"""Kirish urinishlari cheklovi — foydalanuvchi (login) va IP bo'yicha.

Qoida (prototipdagi kabi): oxirgi 10 daqiqada bitta login uchun 8 ta, bitta IP'dan 20 ta xato urinishdan keyin
kirish to'siladi (429, `Retry-After`) — parol to'g'ri bo'lsa ham. Muvaffaqiyatli kirish login hisoblagichini
noldan boshlaydi (IP hisoblagichini emas). To'silgan paytdagi urinishlar hisobga qo'shilmaydi.

Hisob PostgreSQL'da (`LoginAttempt`) — barcha gunicorn jarayonlari uchun umumiy, qayta ishga tushganda yo'qolmaydi.
Login bor-yo'qligidan qat'i nazar bir xil hisoblanadi (cheklov foydalanuvchi mavjudligini oshkor qilmaydi).
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import QuerySet
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import LoginAttempt, normalize_login


def login_hash(login: str) -> str:
    return salted_hmac("akm.core.login-attempt", normalize_login(login), algorithm="sha256").hexdigest()


def _wait(attempts: QuerySet[LoginAttempt], limit: int, now: datetime, window: timedelta) -> float:
    """Chegara to'lgan bo'lsa — eng eski hisobdagi urinish oynadan chiqquncha qolgan soniyalar, aks holda 0."""
    recent = list(attempts.order_by("-created_at").values_list("created_at", flat=True)[:limit])
    if len(recent) < limit:
        return 0
    return (recent[-1] + window - now).total_seconds()


def blocked_seconds(login: str, ip: str | None) -> int:
    """Kirish hozir to'silganmi: qolgan soniyalar (0 — to'silmagan)."""
    now = timezone.now()
    window = timedelta(seconds=settings.AKM_LOGIN_FAILURE_WINDOW_SECONDS)
    since = now - window

    # login bo'yicha: oxirgi muvaffaqiyatli kirishdan keyingi xatolar
    user_since = since
    last_login = get_user_model().objects.filter(login=normalize_login(login)).values_list("last_login", flat=True).first()
    if last_login is not None and last_login > user_since:
        user_since = last_login
    by_login = LoginAttempt.objects.filter(login_hash=login_hash(login), created_at__gt=user_since)
    wait = _wait(by_login, settings.AKM_LOGIN_MAX_FAILURES_PER_USER, now, window)

    if ip:
        by_ip = LoginAttempt.objects.filter(ip=ip, created_at__gt=since)
        wait = max(wait, _wait(by_ip, settings.AKM_LOGIN_MAX_FAILURES_PER_IP, now, window))
    return max(0, math.ceil(wait))


def record_failure(login: str, ip: str | None) -> None:
    LoginAttempt.objects.create(login_hash=login_hash(login), ip=ip)
