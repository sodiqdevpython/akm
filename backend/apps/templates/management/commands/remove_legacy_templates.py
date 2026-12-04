"""Eski jadval shakllarini (J1–J10, IR — `kind != form`) bazadan butunlay o'chiradi.

    python manage.py remove_legacy_templates            # nima o'chishini ko'rsatadi (hech narsa o'chirmaydi)
    python manage.py remove_legacy_templates --yes      # o'chiradi

Loyiha egasining qarori (2026-12-04): tizimda faqat yillik formalar («Модуллар.docx»: BINO, MTB, FOND, KADR, FOYD,
XIZMAT, KOCHMA) qoladi, J1–Jn shakllari umuman bo'lmaydi. Seed (`deploy.sh`) ularni endi yaratmaydi.

Biror e'longa bog'langan shakl o'chirilmaydi (o'tkazib yuboriladi va ko'rsatiladi) — avval o'sha e'lonni admin'da
o'chiring. Model himoyasi (19-invariant) faqat shu buyruqda chetlab o'tiladi (`raw_delete`), har bir o'chirish auditga.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction

from apps.core import audit
from apps.core.admin_base import raw_delete
from apps.templates.models import Template, TemplateKind


class Command(BaseCommand):
    help = "Eski jadval shakllarini (J1–J10, IR) bazadan o'chiradi"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--yes", action="store_true", help="Haqiqatan o'chirish (bo'lmasa faqat ro'yxat)")

    def handle(self, *args: Any, **opts: Any) -> None:
        legacy = list(Template.objects.exclude(kind=TemplateKind.FORM).order_by("code", "number"))
        if not legacy:
            self.stdout.write("O'chiriladigan eski shakl yo'q")
            return
        used = [t for t in legacy if t.campaign_links.exists()]
        free = [t for t in legacy if t not in used]
        if used:
            self.stdout.write(self.style.WARNING("E'longa bog'langan, o'chirilmaydi: " + ", ".join(f"{t.code} v{t.number}" for t in used)))
        self.stdout.write("O'chiriladi: " + (", ".join(f"{t.code} v{t.number} ({t.status})" for t in free) or "—"))
        if not opts["yes"] or not free:
            if free:
                self.stdout.write("Hech narsa o'chirilmadi. O'chirish uchun: --yes")
            return
        with transaction.atomic():
            for t in free:
                audit.record(
                    "template.purge",
                    obj=t,
                    before={"code": t.code, "number": t.number, "status": t.status, "kind": t.kind},
                )
            raw_delete(free)  # type: ignore[arg-type]
        self.stdout.write(self.style.SUCCESS(f"O'chirildi: {len(free)} ta shakl"))
