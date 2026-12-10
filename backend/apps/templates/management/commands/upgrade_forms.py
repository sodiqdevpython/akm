"""E'lon qilingan yillik formalarga keyin qo'shilgan qatorlarni bazadagi amaldagi versiyaga yetkazadi (docs/templates-spec.md 7.1).

    python manage.py upgrade_forms                    # fixtures/forms.json (scripts/build_forms.py yaratadi)

`seed_forms` bazada bor formaga tegmaydi. Shu sababli loyiha egasi so'ragan yangi qator avval `build_forms.py` ga yoziladi,
so'ng shu yerdagi `PATCHES` ga qo'shiladi. Amaldagi versiyada qator yo'q bo'lsa — yangi versiya yaratiladi, qator qo'shiladi
va e'lon qilinadi (eski versiya arxivga; e'lon qilingan e'lonlar o'z versiyasida qoladi). Idempotent.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.core import audit
from apps.core.exceptions import StateConflict
from apps.templates import transitions
from apps.templates.models import Template, TemplateStatus

DEFAULT = Path(settings.BASE_DIR) / "fixtures" / "forms.json"

#: (forma kodi, qator kodi) — fixture'dan olinib amaldagi versiyaga qo'shiladi
PATCHES: list[tuple[str, str]] = [
    ("FOND", "2.3"),  # loyiha egasi, 2026-12-09: «Sotib olingan»dan keyin «Majburiy nusxa» (faqat soni)
]

#: buyruq so'rovsiz ishlaydi — audit yozuvida `actor` bo'sh (seed kabi)
NO_REQUEST: Any = None


def _find(
    rows: list[dict[str, Any]], code: str, parent: dict[str, Any] | None = None
) -> tuple[dict[str, Any], dict[str, Any] | None] | None:
    """(qator, ota-qator) — daraxt bo'ylab qidiradi."""
    for node in rows:
        if node.get("code") == code:
            return node, parent
        found = _find(node.get("children") or [], code, node)
        if found is not None:
            return found
    return None


def _belongs(cell: str, code: str) -> bool:
    """`2.3/soni` yoki `2.3.1/soni` — shu qator yoki uning ichidagi qatorlar katagi."""
    row_code = cell.split("/", 1)[0]
    return row_code == code or row_code.startswith(f"{code}.")


class Command(BaseCommand):
    help = "E'lon qilingan yillik formalarga yangi qatorlarni qo'shadi (yangi versiya sifatida). Idempotent."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--file", default=None, help=f"Formalar fayli (standart: {DEFAULT})")

    def handle(self, *args: Any, **options: Any) -> None:
        path = Path(options["file"]) if options["file"] else DEFAULT
        if not path.exists():
            raise CommandError(f"Fayl topilmadi: {path}")
        fixture = {form["code"]: form for form in json.loads(path.read_text(encoding="utf-8"))["forms"]}

        wanted: dict[str, list[str]] = {}
        for code, row_code in PATCHES:
            wanted.setdefault(code, []).append(row_code)

        for code, row_codes in wanted.items():
            try:
                with transaction.atomic():
                    message = self._upgrade(code, row_codes, fixture)
            except StateConflict as e:
                raise CommandError(f"{code}: {e.detail}") from e
            self.stdout.write(f"{code}: {message}")

    def _upgrade(self, code: str, row_codes: list[str], fixture: dict[str, dict[str, Any]]) -> str:
        source = fixture.get(code)
        if source is None:
            raise CommandError(f"{code}: fixture'da yo'q")
        current = Template.objects.select_for_update().filter(code=code, status=TemplateStatus.PUBLISHED).first()
        if current is None:
            return "e'lon qilingan versiya yo'q — o'tkazib yuborildi"
        missing = [rc for rc in row_codes if _find(current.rows, rc) is None]
        if not missing:
            return f"v{current.number} da hammasi bor ({', '.join(row_codes)})"
        if Template.objects.filter(family=current.family, status=TemplateStatus.DRAFT).exists():
            return f"qoralama bor (konstruktorda ishlanmoqda) — tegilmadi; kerakli qatorlar: {', '.join(missing)}"

        rows = copy.deepcopy(current.rows)
        disabled = list(current.disabled_cells or [])
        for row_code in missing:
            found = _find(source["rows"], row_code)
            if found is None:
                raise CommandError(f"{code}: fixture'da {row_code} qatori yo'q")
            node, parent = found
            siblings_in_source = (parent or {}).get("children") if parent else source["rows"]
            assert siblings_in_source is not None
            index = next(i for i, x in enumerate(siblings_in_source) if x.get("code") == row_code)
            previous = siblings_in_source[index - 1].get("code") if index > 0 else None

            if parent is None:
                target = rows
            else:
                located = _find(rows, parent["code"])
                if located is None:
                    return f"ota-qator {parent['code']} topilmadi — tegilmadi"
                target = located[0].setdefault("children", [])
            position = next((i + 1 for i, x in enumerate(target) if x.get("code") == previous), 0 if previous is None else len(target))
            target.insert(position, copy.deepcopy(node))
            disabled.extend(cell for cell in source.get("disabledCells") or [] if _belongs(cell, row_code) and cell not in disabled)

        draft, _ = transitions.new_version(NO_REQUEST, current.pk)
        draft.rows = rows
        draft.disabled_cells = disabled
        draft.save(update_fields=["rows", "disabled_cells"])
        audit.record("template.upgrade", obj=draft, before={"version": current.number}, after={"addedRows": missing})
        published = transitions.publish(NO_REQUEST, draft.pk)
        return f"v{current.number} -> v{published.number}: qo'shildi {', '.join(missing)}"
