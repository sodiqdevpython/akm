"""Hududlar va tashkilotlar reestrini JSON fayldan kiritadi: Milliy kutubxona + viloyat AKMlari + tuman (shahar) AKMlari.

    python manage.py seed_organizations                      # fixtures/organizations.json
    python manage.py seed_organizations --file real.json     # boshqa fayl (real ro'yxat kelganda)
    python manage.py seed_organizations --update             # mavjudlarining reestr maydonlarini fayldan yangilash

Idempotent: tashkilot `code` bo'yicha taniladi — bor bo'lsa qayta yaratilmaydi. Standart holatda mavjud yozuvlarga
tegilmaydi (ilova orqali kiritilgan o'zgarishlar saqlanadi); `--update` faqat reestr maydonlarini (nomi, qisqa nomi,
turi, hududi, yuqori tashkiloti; hududning nomi, aholisi, xaritadagi o'rni) fayldagiga keltiradi — profil va holatga
(arxiv) tegmaydi. Hech narsa o'chirilmaydi: faylda yo'q tashkilotlar haqida faqat ogohlantiriladi.

Fayl formati — README.md → «Tashkilotlar seed'i». DIQQAT: `fixtures/organizations.json` hozircha prototipdan olingan
TO'QIMA ro'yxat (reja 14-bo'lim, 5-savol).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import IntegrityError, transaction

from apps.core import audit
from apps.organizations.models import TYPES_BY_LEVEL, Organization, OrgLevel, Region

DEFAULT_FILE = Path(settings.BASE_DIR) / "fixtures" / "organizations.json"


class FixtureError(Exception):
    pass


def _text(item: Any, key: str, where: str, *, required: bool = True) -> str:
    value = item.get(key) if isinstance(item, dict) else None
    if value is None and not required:
        return ""
    if not isinstance(value, str) or not value.strip():
        raise FixtureError(f"{where}: «{key}» matn bo'lishi kerak")
    return value.strip()


def _number(item: dict[str, Any], key: str, where: str) -> int | None:
    value = item.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise FixtureError(f"{where}: «{key}» manfiy bo'lmagan butun son yoki null bo'lishi kerak")
    return value


def _organization(item: Any, level: str, region_code: str, parent_code: str | None, where: str, address_region: str) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise FixtureError(f"{where}: obyekt bo'lishi kerak")
    type_ = _text(item, "type", where)
    if type_ not in TYPES_BY_LEVEL[level]:
        raise FixtureError(f"{where}: «{type_}» turi «{level}» darajasiga mos emas")
    name = _text(item, "name", where)
    return {
        "code": _text(item, "code", where),
        "level": level,
        "region": region_code,
        "parent": parent_code,
        "registry": {"name": name, "short_name": _text(item, "shortName", where), "type": type_},
        # profilning boshlang'ich qiymatlari — faqat yaratilganda yoziladi
        "profile": {
            "full_name": _text(item, "fullName", where, required=False) or name,
            "address_region": address_region,
            "address_district": _text(item, "district", where, required=False),
            "population": _number(item, "population", where),
        },
    }


def parse(data: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Faylni tekshiradi va (hududlar, tashkilotlar) ro'yxatini qaytaradi; tashkilotlar — yuqoridan pastga tartibda."""
    if not isinstance(data, dict):
        raise FixtureError("Fayl ildizi obyekt bo'lishi kerak")
    raw_regions = data.get("regions")
    if not isinstance(raw_regions, list) or not raw_regions:
        raise FixtureError("«regions» bo'sh bo'lmagan ro'yxat bo'lishi kerak")

    regions: list[dict[str, Any]] = []
    organizations: list[dict[str, Any]] = []
    for position, item in enumerate(raw_regions):
        where = f"regions[{position}]"
        if not isinstance(item, dict):
            raise FixtureError(f"{where}: obyekt bo'lishi kerak")
        code = _text(item, "code", where)
        tile = item.get("tile") or {}
        if not isinstance(tile, dict):
            raise FixtureError(f"{where}: «tile» obyekt bo'lishi kerak")
        name = _text(item, "name", where)
        regions.append(
            {
                "code": code,
                "fields": {
                    "name": name,
                    "short_name": _text(item, "shortName", where),
                    "population": _number(item, "population", where),
                    "tile_x": _number(tile, "x", f"{where}.tile"),
                    "tile_y": _number(tile, "y", f"{where}.tile"),
                    "position": position,
                },
            }
        )
        districts = item.get("districts") or []
        if not isinstance(districts, list):
            raise FixtureError(f"{where}: «districts» ro'yxat bo'lishi kerak")
        region_org = item.get("organization")
        if region_org is None:
            if districts:
                raise FixtureError(f"{where}: tumanlar bor, lekin viloyat AKM («organization») ko'rsatilmagan")
            continue
        parsed = _organization(region_org, str(OrgLevel.REGION), code, None, f"{where}.organization", name)
        organizations.append(parsed)
        for i, district in enumerate(districts):
            organizations.append(_organization(district, str(OrgLevel.DISTRICT), code, parsed["code"], f"{where}.districts[{i}]", name))

    region_names = {r["code"]: r["fields"]["name"] for r in regions}
    if len(region_names) != len(regions):
        raise FixtureError("Hudud kodlari takrorlangan")
    national = data.get("national")
    national_region = _text(national, "region", "national")
    if national_region not in region_names:
        raise FixtureError(f"national: «{national_region}» kodli hudud yo'q")
    root = _organization(national, str(OrgLevel.NATIONAL), national_region, None, "national", region_names[national_region])
    for org in organizations:
        if org["level"] == OrgLevel.REGION:
            org["parent"] = root["code"]
    organizations.insert(0, root)

    codes = [org["code"] for org in organizations]
    duplicates = sorted({code for code in codes if codes.count(code) > 1})
    if duplicates:
        raise FixtureError(f"Tashkilot kodlari takrorlangan: {', '.join(duplicates)}")
    return regions, organizations


class Command(BaseCommand):
    help = "Hududlar va tashkilotlarni JSON fayldan kiritadi (idempotent; hech narsa o'chirilmaydi)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--file", default=str(DEFAULT_FILE), help="JSON fayl (standart: fixtures/organizations.json)")
        parser.add_argument("--update", action="store_true", help="Mavjud yozuvlarning reestr maydonlarini fayldagiga keltirish")

    def handle(self, *args: Any, **options: Any) -> None:
        path = Path(options["file"])
        if not path.is_file():
            raise CommandError(f"Fayl topilmadi: {path}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            regions, organizations = parse(data)
        except (json.JSONDecodeError, FixtureError) as e:
            raise CommandError(f"Fayl yaroqsiz ({path.name}): {e}") from None

        warning = (data.get("_meta") or {}).get("warning")
        if warning:
            self.stdout.write(self.style.WARNING(str(warning)))

        try:
            with transaction.atomic():
                stats, missing = self._apply(regions, organizations, update=options["update"])
                changed = any(stats[kind][what] for kind in stats for what in ("created", "updated"))
                if changed:
                    audit.record("organization.seed", object_type="organizations.organization", after={"source": path.name, **stats})
        except IntegrityError as e:
            # masalan: bir hududda ikkita faol viloyat AKM yoki ikkinchi Milliy kutubxona — hech narsa yozilmadi
            raise CommandError(f"Fayl bazadagi reestr qoidalariga zid, hech narsa yozilmadi: {e}") from None

        for kind, label in (("regions", "Hududlar"), ("organizations", "Tashkilotlar")):
            s = stats[kind]
            self.stdout.write(f"{label}: yaratildi {s['created']}, yangilandi {s['updated']}, o'zgarmadi {s['unchanged']}")
        if missing:
            self.stdout.write(self.style.WARNING(f"Faylda yo'q, bazada bor (tegilmadi): {', '.join(missing)}"))
        self.stdout.write(self.style.SUCCESS("Tayyor" if changed else "O'zgarish yo'q"))

    def _apply(
        self, regions: list[dict[str, Any]], organizations: list[dict[str, Any]], *, update: bool
    ) -> tuple[dict[str, dict[str, int]], list[str]]:
        stats = {kind: {"created": 0, "updated": 0, "unchanged": 0} for kind in ("regions", "organizations")}

        region_by_code = {r.code: r for r in Region.objects.all()}
        for item in regions:
            region = region_by_code.get(item["code"])
            if region is None:
                region_by_code[item["code"]] = Region.objects.create(code=item["code"], **item["fields"])
                stats["regions"]["created"] += 1
            else:
                stats["regions"][self._sync(region, item["fields"], update)] += 1

        org_by_code = {o.code: o for o in Organization.objects.exclude(code__isnull=True)}
        for item in organizations:
            tree = {"region_id": region_by_code[item["region"]].pk, "parent_id": org_by_code[item["parent"]].pk if item["parent"] else None}
            org = org_by_code.get(item["code"])
            if org is None:
                org_by_code[item["code"]] = Organization.objects.create(
                    code=item["code"], level=item["level"], **item["registry"], **tree, **item["profile"]
                )
                stats["organizations"]["created"] += 1
                continue
            if org.level != item["level"]:
                raise CommandError(f"{item['code']}: bazadagi daraja ({org.level}) fayldagidan ({item['level']}) farq qiladi")
            stats["organizations"][self._sync(org, {**item["registry"], **tree}, update)] += 1

        known = {item["code"] for item in organizations}
        return stats, sorted(code for code in org_by_code if code not in known)

    @staticmethod
    def _sync(obj: Any, fields: dict[str, Any], update: bool) -> str:
        changed = [name for name, value in fields.items() if getattr(obj, name) != value]
        if not changed or not update:
            return "unchanged"
        for name in changed:
            setattr(obj, name, fields[name])
        obj.save(update_fields=changed)
        return "updated"
