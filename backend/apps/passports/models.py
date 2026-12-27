"""Pasport — hudud (viloyat, tuman) yoki AKM bo'yicha qo'lda kiritilgan qiymatlar (docs/passport-spec.md).

Avtomatik qiymatlar saqlanmaydi: ular har safar hisobot, bino ma'lumotlari va «Xodimlar» modulidan olinadi (`auto.py`).
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel
from apps.organizations.models import District, Organization, Region


class Passport(BaseModel):
    region = models.OneToOneField(Region, verbose_name="viloyat", null=True, blank=True, on_delete=models.PROTECT, related_name="passport")
    district = models.OneToOneField(
        District, verbose_name="tuman (shahar)", null=True, blank=True, on_delete=models.PROTECT, related_name="passport"
    )
    organization = models.OneToOneField(
        Organization, verbose_name="AKM", null=True, blank=True, on_delete=models.PROTECT, related_name="passport"
    )
    values = models.JSONField("qo'lda kiritilgan qiymatlar", default=dict, blank=True, help_text="{maydon kaliti: son yoki true/false}")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="o'zgartirgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        verbose_name = "pasport"
        verbose_name_plural = "pasportlar"
        constraints = [
            models.CheckConstraint(
                condition=Q(region__isnull=False, district__isnull=True, organization__isnull=True)
                | Q(region__isnull=True, district__isnull=False, organization__isnull=True)
                | Q(region__isnull=True, district__isnull=True, organization__isnull=False),
                name="passport_single_target",
            )
        ]

    def __str__(self) -> str:
        return f"Pasport: {self.organization or self.district or self.region}"
