"""Yuborilgan (published), lekin ochilish sanasi kelajakda qolgan hisobot yuborishlarni darhol ochadi.

    python manage.py open_published_campaigns          # nima o'zgarishini ko'rsatadi
    python manage.py open_published_campaigns --yes    # opens_at = published_at

Loyiha egasi qarori (2026-12-04): hisobot yuborilgan paytdan darhol ochiq. Yangi yuborishlarda buni
`transitions.publish` o'zi ta'minlaydi; bu buyruq avvalgi (rejalashtirilgan) yuborishlar uchun. Idempotent.
`opens_at` muzlatilgan maydon — faqat shu yerda `raw_save` bilan, har biri auditga.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction
from django.utils import timezone

from apps.campaigns.models import Campaign, CampaignStatus
from apps.core import audit
from apps.core.admin_base import raw_save


class Command(BaseCommand):
    help = "Rejalashtirilgan (ochilish sanasi kelajakda) yuborishlarni darhol ochadi"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--yes", action="store_true", help="Haqiqatan o'zgartirish (bo'lmasa faqat ro'yxat)")

    def handle(self, *args: Any, **opts: Any) -> None:
        now = timezone.now()
        rows = list(Campaign.objects.filter(status=CampaignStatus.PUBLISHED, opens_at__gt=now).order_by("pk"))
        if not rows:
            self.stdout.write("Rejalashtirilgan yuborish yo'q")
            return
        for c in rows:
            self.stdout.write(f"#{c.pk} {c.title}: {c.opens_at:%d.%m.%Y %H:%M} → {(c.published_at or now):%d.%m.%Y %H:%M}")
        if not opts["yes"]:
            self.stdout.write("Hech narsa o'zgarmadi. O'zgartirish uchun: --yes")
            return
        with transaction.atomic():
            for c in rows:
                before = c.opens_at.isoformat()
                c.opens_at = min(c.published_at or now, now)
                raw_save(c)
                audit.record(
                    "campaign.open_now",
                    obj=c,
                    before={"opens_at": before},
                    after={"opens_at": c.opens_at.isoformat()},
                )
        self.stdout.write(self.style.SUCCESS(f"Ochildi: {len(rows)} ta"))
