"""Hisobot shakllarini seed faylidan bazaga kiritadi.

    python manage.py seed_templates                       # fixtures/report-templates.json
    python manage.py seed_templates --file boshqa.json    # boshqa seed fayli

Manba — `engine.seed.seed_templates()`: 10 ta e'lon qilingan shakl (J1–J7, J9, J10, IR) va namunada yo'q J8 uchun
bo'sh qoralama (konstruktorda yig'iladi).

Idempotent: shu kodli shakl (istalgan holatda) bazada bo'lsa — o'tkazib yuboriladi. Mavjud yozuvlarga tegilmaydi:
e'lon qilingan versiya o'zgarmaydi (19-invariant), shakl o'zgarsa — konstruktorda yangi versiya yaratiladi.

Bitta istisno — HECH QACHON TO'LDIRILMAGAN bo'sh qoralama (ustun va qatorlari yo'q, avvalgi seed yaratgan J7 kabi): seed'da
shu kod endi tayyor shakl bo'lsa, qoralama shu tuzilma bilan to'ldiriladi va e'lon qilinadi (`transitions.publish` —
e'lon oldi tekshiruvi va audit bilan). Konstruktorda biror narsa kiritilgan qoralamaga tegilmaydi.
Seed'dagi vaznlardan global ball sozlamalarida YO'Qlari qo'shiladi (bor vaznlar o'zgarmaydi).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.utils import timezone

from apps.core import audit
from apps.templates import scoring_settings, services, transitions
from apps.templates.models import Template, TemplateStatus
from engine.seed import SEED_PATH, load_seed, seed_templates

#: seed'dagi tayyor shakl bilan almashtirilishi mumkin bo'lgan qoralama maydonlari
FILL_FIELDS = (
    "title",
    "description",
    "kind",
    "periodicity",
    "unit",
    "applies_to",
    "columns",
    "rows",
    "rules",
    "disabled_cells",
    "scoring",
    "sections",
    "note",
)


def fields_from(t: dict[str, Any]) -> dict[str, Any]:
    """Dvigatel dict'i (`ReportTemplate`) → model maydonlari."""
    return {
        "code": t["code"],
        "title": t["title"],
        "description": t.get("description") or "",
        "kind": t["kind"],
        "periodicity": t["periodicity"],
        "number": t.get("version") or 1,
        "status": t["status"],
        "unit": t.get("unit") or "",
        "applies_to": list(t.get("appliesTo") or []),
        "columns": t.get("columns") or [],
        "rows": t.get("rows") or [],
        "rules": t.get("rules") or [],
        "disabled_cells": t.get("disabledCells") or [],
        "scoring": t.get("scoring") or {"maxScore": 100, "weight": 10},
        "auto_rule_overrides": t.get("autoRuleOverrides") or {},
        "sections": t.get("sections"),
        "note": t.get("note") or "",
    }


class Command(BaseCommand):
    help = "Hisobot shakllarini (J1–J10, IR) seed faylidan kiritadi. Idempotent."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--file", default=None, help=f"Seed fayli (standart: {SEED_PATH})")

    def handle(self, *args: Any, **options: Any) -> None:
        path = Path(options["file"]) if options["file"] else SEED_PATH
        if not path.exists():
            raise CommandError(f"Seed fayli topilmadi: {path}")
        try:
            seed = load_seed(path)
            templates = seed_templates(seed)
        except (KeyError, TypeError, ValueError) as e:
            raise CommandError(f"Seed faylini o'qib bo'lmadi ({path}): {e}") from e

        created: list[str] = []
        filled: list[str] = []
        skipped: list[str] = []
        with transaction.atomic():
            for item in templates:
                code = item["code"]
                services.lock_code(code)
                existing = list(Template.objects.filter(code=code))
                if existing:
                    draft = self._empty_draft(existing)
                    if draft is not None and item["status"] == TemplateStatus.PUBLISHED:
                        self._fill_and_publish(draft, item)
                        filled.append(code)
                    else:
                        skipped.append(code)
                    continue
                fields = fields_from(item)
                if fields["status"] == TemplateStatus.PUBLISHED:
                    fields["published_at"] = timezone.now()
                t = Template.objects.create(**fields)
                audit.record("template.seed", obj=t, after=services.identity(t))
                created.append(f"{code} ({t.status})")
            weights = scoring_settings.add_missing_weights(dict(seed["scoring"].get("templateWeights") or {}))

        self.stdout.write(f"Yaratildi: {len(created)} — {', '.join(created) or '—'}")
        if filled:
            self.stdout.write(f"Bo'sh qoralama to'ldirilib e'lon qilindi: {', '.join(filled)}")
        if weights:
            self.stdout.write("Ball sozlamalariga vazn qo'shildi: " + ", ".join(f"{k} = {v}" for k, v in weights.items()))
        if skipped:
            self.stdout.write(f"O'tkazib yuborildi (bazada bor): {len(skipped)} — {', '.join(skipped)}")

    @staticmethod
    def _empty_draft(existing: list[Template]) -> Template | None:
        """Kodda yagona yozuv — hech qachon to'ldirilmagan bo'sh qoralama bo'lsa, o'shani qaytaradi."""
        if len(existing) != 1:
            return None
        t = existing[0]
        if t.status != TemplateStatus.DRAFT or t.columns or t.rows or t.rules:
            return None
        return t

    @staticmethod
    def _fill_and_publish(draft: Template, item: dict[str, Any]) -> None:
        fields = fields_from(item)
        before = services.identity(draft)
        for name in FILL_FIELDS:
            setattr(draft, name, fields[name])
        draft.save(update_fields=list(FILL_FIELDS))
        audit.record("template.seed_fill", obj=draft, before=before, after=services.identity(draft))
        transitions.publish(None, draft.pk)  # type: ignore[arg-type]  # seed buyrug'ida so'rov yo'q (audit — tizim nomidan)
