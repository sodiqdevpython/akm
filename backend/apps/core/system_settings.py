"""Tizim sozlamalari — o'qishning YAGONA joyi (`SystemSettings`, bitta yozuv). Keshlanmaydi: admin'da belgi
o'zgarsa, keyingi so'rovdan boshlab amal qiladi.

Hozircha bitta sozlama — `validation_enabled` («Jadval tekshiruvi yoqilgan»). O'chirilganda hisobot tekshiruvi
(dvigatel qoidalari) serverda ishlamaydi: `apps/submissions/evaluation.py` topilmasiz natija qaytaradi; frontend
`GET /api/settings/system` orqali bilib, brauzerdagi jonli tekshiruvni ham to'xtatadi.
"""

from __future__ import annotations

from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import SystemSettings


def row() -> SystemSettings:
    """Yagona yozuv; yo'q bo'lsa standart qiymatlar bilan (tekshiruv yoqilgan) yaratadi."""
    found = SystemSettings.objects.filter(pk=SystemSettings.SINGLETON_PK).first()
    if found is None:
        try:
            with transaction.atomic():
                SystemSettings.objects.create(pk=SystemSettings.SINGLETON_PK)
        except IntegrityError:
            pass  # bir vaqtda boshqa so'rov yaratib ulgurgan
        found = SystemSettings.objects.get(pk=SystemSettings.SINGLETON_PK)
    return found


def validation_enabled() -> bool:
    """Jadval tekshiruvi yoqilganmi (standart — ha)."""
    value = SystemSettings.objects.filter(pk=SystemSettings.SINGLETON_PK).values_list("validation_enabled", flat=True).first()
    return True if value is None else bool(value)


def payload() -> dict[str, Any]:
    r = row()
    return {"validationEnabled": r.validation_enabled, "updatedAt": timezone.localtime(r.updated_at).isoformat()}
