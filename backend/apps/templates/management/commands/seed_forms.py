"""«Модуллар.docx» (2026-11-30) asosidagi yillik formalarni bazaga kiritadi: BINO, MTB, FOND, KADR, FOYD, XIZMAT, KOCHMA.

    python manage.py seed_forms                       # fixtures/forms.json (scripts/build_forms.py yaratadi)

Idempotent: shu kodli shakl bazada bo'lsa — o'tkazib yuboriladi (mavjud versiyaga tegilmaydi; o'zgartirish — konstruktorda
yangi versiya yoki admin). Yangi formalar e'lon qilingan holatda (`published`) yaratiladi — boshqaruvchi ularni hisobot
e'loniga darhol qo'sha oladi. E'lon oldi tekshiruvidan o'tmagan forma kiritilmaydi.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.utils import timezone

from apps.core import audit
from apps.templates import services
from apps.templates.management.commands.seed_templates import fields_from
from apps.templates.models import Template, TemplateStatus
from engine import template_precheck
from engine.precheck import precheck_errors

DEFAULT = Path(settings.BASE_DIR) / "fixtures" / "forms.json"


class Command(BaseCommand):
    help = "Yillik formalarni («Модуллар.docx») kiritadi. Idempotent."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--file", default=None, help=f"Formalar fayli (standart: {DEFAULT})")

    def handle(self, *args: Any, **options: Any) -> None:
        path = Path(options["file"]) if options["file"] else DEFAULT
        if not path.exists():
            raise CommandError(f"Fayl topilmadi: {path}")
        forms = json.loads(path.read_text(encoding="utf-8"))["forms"]
        check_settings = services.default_settings()

        created: list[str] = []
        skipped: list[str] = []
        with transaction.atomic():
            for raw in forms:
                code = raw["code"]
                item = {
                    **raw,
                    "version": 1,
                    "status": TemplateStatus.PUBLISHED,
                    "appliesTo": ["region", "district"],
                    "scoring": {"maxScore": 100, "weight": 10},
                }
                errors = precheck_errors(template_precheck({**item, "id": code, "familyId": code}, settings=check_settings))
                if errors:
                    raise CommandError(f"{code}: e'lon oldi tekshiruvidan o'tmadi — {errors[0]['message']}")
                services.lock_code(code)
                if Template.objects.filter(code=code).exists():
                    skipped.append(code)
                    continue
                fields = fields_from(item)
                fields["published_at"] = timezone.now()
                t = Template.objects.create(**fields)
                audit.record("template.seed", obj=t, after=services.identity(t))
                created.append(code)

        self.stdout.write(f"Yaratildi: {len(created)} — {', '.join(created) or '—'}")
        if skipped:
            self.stdout.write(f"O'tkazib yuborildi (bazada bor): {', '.join(skipped)}")
