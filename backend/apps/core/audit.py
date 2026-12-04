"""Audit jurnaliga yozish — YAGONA yordamchi funksiya: `record()`.

Har bir o'zgartiruvchi amal (holat o'tishi, saqlash, sozlama o'zgarishi, kirish/chiqish) shu orqali yoziladi:

    from apps.core import audit
    audit.record("campaign.extend", request=request, obj=campaign, before={...}, after={...})

Yozuv chaqiruvchining tranzaksiyasida yaratiladi: amal bekor bo'lsa, audit yozuvi ham bo'lmaydi.
Jurnalga faqat yoziladi (24-invariant) — `AuditLog` ni to'g'ridan-to'g'ri yaratish, o'zgartirish yoki o'chirish kerak emas.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.serializers.json import DjangoJSONEncoder
from django.db import models

from .models import AuditLog, Role
from .net import client_ip
from .sessions import current_role

#: kalit nomida shu so'zlar bo'lsa, qiymat jurnalga yozilmaydi
_SECRET_MARKERS = ("password", "parol", "token", "secret")
_HIDDEN = "***"


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _HIDDEN if any(m in str(k).lower() for m in _SECRET_MARKERS) else _scrub(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


def _clean(value: Any) -> Any:
    """JSON'ga keltiradi (sana, Decimal, kortej …) va maxfiy qiymatlarni yashiradi."""
    if value is None:
        return None
    return _scrub(json.loads(json.dumps(value, cls=DjangoJSONEncoder)))


def record(
    action: str,
    *,
    request: Any = None,
    actor: Any = None,
    role: str | None = None,
    obj: models.Model | None = None,
    object_type: str | None = None,
    object_id: Any = None,
    before: Any = None,
    after: Any = None,
    ip: str | None = None,
) -> AuditLog:
    """Audit yozuvini yaratadi.

    action       — «modul.amal»: `auth.login`, `submission.accept`, `campaign.extend` …
    request      — berilsa, kim / qaysi rol / IP shundan olinadi (alohida berilgan qiymat ustun turadi);
    actor, role  — so'rovsiz holatlar uchun (rejali ish, buyruq satri: actor yo'q);
    obj          — o'zgargan model obyekti (`object_type` = `app.model`, `object_id` = pk) yoki ularni alohida bering;
    before/after — oldingi va keyingi qiymat (faqat o'zgargan maydonlar); parol/token kabi maydonlar yashiriladi.
    """
    if not isinstance(action, str) or not action.strip():
        raise ValueError("audit.record: amal nomi bo'sh")
    if request is not None:
        user = getattr(request, "user", None)
        if actor is None and user is not None and getattr(user, "is_authenticated", False):
            actor = user
        if role is None:
            role = current_role(request)
        if ip is None:
            ip = client_ip(request)
    role = role or ""
    if role and role not in Role.values:
        raise ValueError(f"audit.record: noma'lum rol {role!r}")
    if obj is not None:
        object_type = object_type or obj._meta.label_lower
        if object_id is None:
            object_id = obj.pk
    return AuditLog.objects.create(
        actor=actor,
        role=role,
        action=action.strip(),
        object_type=object_type or "",
        object_id="" if object_id is None else str(object_id),
        before=_clean(before),
        after=_clean(after),
        ip=ip,
    )
