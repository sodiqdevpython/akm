"""AKM siglasi, manzili, koordinatasi va xarita havolasini bazaga yozadi (docs/passport-spec.md 5.1). Idempotent.

    python manage.py import_org_directory "<fayl.json>" [--dry-run]

Fayl: `{"d-sa-16": {"sigla": "XAA", "address": "…", "latitude": 39.9, "longitude": 66.2, "mapUrl": "https://…"}, …}`.
Mavjud manzil va koordinataga tegmaydi (faqat bo'shini to'ldiradi); bitta xato bo'lsa — hech narsa yozilmaydi.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.core import audit
from apps.organizations.models import Organization

KEYS = {"name", "sigla", "address", "latitude", "longitude", "mapUrl"}
#: O'zbekiston chegaralari (kenglik, uzunlik)
LAT, LNG = (37.0, 45.7), (55.9, 73.2)


class DryRun(Exception):
    """`--dry-run`: tranzaksiyani orqaga qaytarish uchun."""


def check(code: str, item: Any) -> str | None:
    """Yozuvdagi xato (bo'lmasa — `None`)."""
    if not isinstance(item, dict) or set(item) - KEYS:
        return f"{code}: noma'lum kalit yoki noto'g'ri ko'rinish"
    lat, lng = item.get("latitude"), item.get("longitude")
    if (lat is None) != (lng is None):
        return f"{code}: koordinata to'liq emas"
    if lat is not None and lng is not None and not (LAT[0] <= lat <= LAT[1] and LNG[0] <= lng <= LNG[1]):
        return f"{code}: koordinata O'zbekistondan tashqarida ({lat}, {lng})"
    if item.get("mapUrl") and not str(item["mapUrl"]).startswith(("https://", "http://")):
        return f"{code}: xarita havolasi http(s) emas"
    return None


class Command(BaseCommand):
    help = "AKM siglasi, manzili, koordinatasi va xarita havolasini bazaga yozadi. Idempotent."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("file")
        parser.add_argument("--dry-run", action="store_true", help="Faqat reja: hech narsa yozilmaydi")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            data = json.loads(Path(options["file"]).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise CommandError(f"Fayl o'qilmadi: {e}") from None
        orgs = {o.code: o for o in Organization.objects.filter(code__in=list(data))}
        errors = [error for code, item in data.items() if (error := check(code, item))]
        errors += [f"{code}: bazada yo'q" for code in data if code not in orgs]
        siglas = [str(item["sigla"]) for item in data.values() if isinstance(item, dict) and item.get("sigla")]
        errors += [f"{s}: sigla bir necha marta uchraydi" for s in sorted({s for s in siglas if siglas.count(s) > 1})]
        if errors:
            raise CommandError("Hech narsa yozilmadi:\n  " + "\n  ".join(errors))

        counts = dict.fromkeys(("sigla", "manzil", "koordinata", "havola"), 0)
        try:
            with transaction.atomic():
                # avval eskisini bo'shatish: siglalar o'rin almashsa ham unikal cheklov buzilmasin
                for code, item in data.items():
                    org = orgs[code]
                    if item.get("sigla") and org.sigla and org.sigla != item["sigla"]:
                        Organization.objects.filter(pk=org.pk).update(sigla=None)
                for code, item in data.items():
                    self._apply(orgs[code], item, counts)
                if options["dry_run"]:
                    raise DryRun
        except DryRun:
            self.stdout.write("--dry-run: hech narsa yozilmadi")
        except ValidationError as e:
            raise CommandError("Hech narsa yozilmadi: " + "; ".join(e.messages)) from None
        self.stdout.write(self.style.SUCCESS(", ".join(f"{k}: {v}" for k, v in counts.items())))

    def _apply(self, org: Organization, item: dict[str, Any], counts: dict[str, int]) -> None:
        before: dict[str, Any] = {}
        after: dict[str, Any] = {}
        fields: set[str] = set()

        def put(path: str, old: Any, new: Any, name: str, *attrs: str) -> None:
            before[path], after[path] = old, new
            fields.update(attrs)
            counts[name] += 1

        sigla, address = item.get("sigla"), str(item.get("address") or "")[:300]
        if sigla and org.sigla != sigla:
            put("sigla", org.sigla, sigla, "sigla", "sigla")
            org.sigla = sigla
            org.clean_fields(exclude=[f.name for f in org._meta.fields if f.name != "sigla"])
        if address and not org.address_street:
            put("profile.address.street", "", address, "manzil", "address_street")
            org.address_street = address
        elif address and org.address_street != address:
            self.stdout.write(f"  {org.short_name}: manzil o'zgartirilmadi (bazada «{org.address_street}», faylda «{address}»)")
        if item.get("latitude") is not None and org.latitude is None and org.longitude is None:
            location = {"lat": item["latitude"], "lng": item["longitude"]}
            put("profile.location", None, location, "koordinata", "latitude", "longitude")
            org.latitude, org.longitude = item["latitude"], item["longitude"]
        # havola faqat fayldagi koordinata amalda bo'lsa (qo'lda ko'chirilgan nuqtaga eski havola qo'yilmaydi)
        same_place = item.get("latitude") is None or (org.latitude, org.longitude) == (item["latitude"], item["longitude"])
        if item.get("mapUrl") and not org.map_url and same_place:
            put("mapUrl", None, item["mapUrl"], "havola", "map_url")
            org.map_url = item["mapUrl"]
        if fields:
            org.save(update_fields=fields)
            audit.record("organization.import", obj=org, before=before, after=after)
