"""Bino savolnomalaridan import manifesti (docs/org-import-spec.md 2.1). Bazaga YOZMAYDI.

    python manage.py extract_buildings "<papka>" --region an --out "<papka>"

Natija: `<out>/manifest.json` va `<out>/images/*`. Manifestni ko'rib (suratlar turi, `skip`, moslangan tashkilot)
so'ng `import_buildings <out>` bilan bazaga yoziladi. `.doc` fayllar o'qilmaydi — avval `.docx` ga o'giring.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.organizations import building_docs as docs
from apps.organizations.models import Organization, OrgLevel, OrgType, Region

#: tashkilot nomidagi joy qismi: «Asaka tuman …», «Andijon shahar …»
_PLACE = re.compile(r"^(?P<place>.+?)\s+(tuman|shahar|viloyati)\b", re.IGNORECASE)


def org_place(org: Organization) -> str:
    m = _PLACE.match(org.name)
    return m.group("place") if m else org.name.split()[0]


def next_code(region: Region, taken: set[str]) -> str:
    n = 1
    while f"d-{region.code}-{n:02d}" in taken:
        n += 1
    code = f"d-{region.code}-{n:02d}"
    taken.add(code)
    return code


class Command(BaseCommand):
    help = "Bino savolnomalaridan (docx) import manifestini tayyorlaydi. Bazaga yozmaydi."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("folder", help="Savolnomalar papkasi (ichki papkalari ham o'qiladi)")
        parser.add_argument("--region", required=True, help="Hudud kodi (an, bu, ts …)")
        parser.add_argument("--out", required=True, help="Manifest va rasmlar yoziladigan papka")

    def handle(self, *args: Any, **options: Any) -> None:
        folder, out = Path(options["folder"]), Path(options["out"])
        region = Region.objects.filter(code=options["region"]).first()
        if region is None:
            raise CommandError(f"Hudud topilmadi: {options['region']}")
        files = sorted(p for p in folder.rglob("*.docx") if not p.name.startswith("~$"))
        if not files:
            raise CommandError(f"{folder} da .docx yo'q")
        skipped_doc = sorted(p.name for p in folder.rglob("*.doc"))
        (out / "images").mkdir(parents=True, exist_ok=True)

        orgs = list(Organization.objects.filter(region=region).order_by("id"))
        taken = set(Organization.objects.exclude(code=None).values_list("code", flat=True))
        entries: list[dict[str, Any]] = []
        self.planned: dict[tuple[str, str], dict[str, Any]] = {}  # bir yugurishda bir joy ikki marta yaratilmaydi
        self.seen: dict[str, list[str]] = {}  # tashkilot kodi → shu yugurishdagi fayllar
        for path in files:
            entries.append(self._entry(path, region, orgs, taken, out))
        self._several_buildings(entries)

        manifest = {"region": region.code, "source": str(folder), "organizations": entries}
        (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        for e in entries:
            target = e["org"] or (f"YANGI {e['create']['code']} ({e['create']['name']})" if e["create"] else "ANIQLANMADI")
            photos = len([p for p in e["photos"] if not p.get("skip")])
            cells = sum(len(cols) for rows in e.get("form", {}).values() for cols in rows.values())
            self.stdout.write(f"{e['source']} -> {target}; profil: {len(e['profile'])} maydon; «Bino»: {cells} katak; suratlar: {photos}")
            for note in e["notes"]:
                self.stdout.write(f"    ! {note}")
        if skipped_doc:
            self.stdout.write(f"O'qilmadi (.doc — avval .docx ga o'giring): {', '.join(skipped_doc)}")
        self.stdout.write(f"Manifest: {out / 'manifest.json'}")

    @staticmethod
    def _several_buildings(entries: list[dict[str, Any]]) -> None:
        """Bir tashkilotga bir nechta fayl (bino): profil faqat asosiy binodan — nomida «2 бино», «иккинчи», «Filial»
        yo'q yagona fayldan. Asosiysi aniq bo'lmasa — hammasi qoladi va izoh yoziladi (keyingisi ustiga yozadi)."""
        groups: dict[str, list[dict[str, Any]]] = {}
        for e in entries:
            if code := e["org"] or (e["create"] or {}).get("code"):
                groups.setdefault(code, []).append(e)
        for group in (g for g in groups.values() if len(g) > 1):
            main = [e for e in group if not docs.secondary_building(Path(e["source"]))]
            names = ", ".join(e["source"] for e in group)
            for e in group:
                if len(main) == 1 and e is not main[0]:
                    if e["profile"] or any(e.get("form", {}).values()):
                        e["profile"] = {}
                        e["form"] = {}
                        e["notes"].append(
                            f"qo'shimcha bino — profil va «Bino» shakli asosiy binodan ({main[0]['source']}), bundan suratlar va savolnoma"
                        )
                elif len(main) != 1:
                    e["notes"].append(f"bir tashkilotga {len(group)} ta fayl ({names}) — asosiysi aniqlanmadi, profilni tekshiring")
            if len(main) != 1:  # har maydonni (katakni) faqat oxirgi fayl yozadi — qayta import hech narsani o'zgartirmaydi
                for i, e in enumerate(group):
                    later = {path for other in group[i + 1 :] for path in other["profile"]}
                    e["profile"] = {path: value for path, value in e["profile"].items() if path not in later}
                    for code, rows in (e.get("form") or {}).items():
                        taken_cells = {
                            (r, c) for other in group[i + 1 :] for r, cols in other.get("form", {}).get(code, {}).items() for c in cols
                        }
                        kept = {r: {c: v for c, v in cols.items() if (r, c) not in taken_cells} for r, cols in rows.items()}
                        e["form"][code] = {r: cols for r, cols in kept.items() if cols}

    def _entry(self, path: Path, region: Region, orgs: list[Organization], taken: set[str], out: Path) -> dict[str, Any]:
        q = docs.read(path)
        notes: list[str] = []
        org: Organization | None = None
        create: dict[str, Any] | None = None
        districts = [o for o in orgs if o.level == OrgLevel.DISTRICT]
        known = {docs.skeleton(org_place(o)): org_place(o) for o in districts}
        who = docs.identify(q, known)
        if who.kind == "region":
            org = next((o for o in orgs if o.level == OrgLevel.REGION and o.status == "active"), None)
            if org is None:
                notes.append("hududda faol viloyat AKM yo'q — avval uni yarating")
        elif who.kind is None and not who.known:
            notes.append("tashkilot aniqlanmadi — manifestda `org` ni qo'lda ko'rsating (aks holda import o'tkazib yuboradi)")
        else:
            same = [o for o in districts if docs.skeleton(org_place(o)) == docs.skeleton(who.place)]
            if who.kind is None:  # «X ТАКМ», «X АКМ» — turi yozilmagan: tuman AKM afzal
                found = [o for o in same if o.type == OrgType.DISTRICT] or same
            else:
                wanted_type = OrgType.CITY if who.kind == "city" else OrgType.DISTRICT
                found = [o for o in same if o.type == wanted_type]  # «Andijon tuman» ≠ «Andijon shahar»
                if not found and same:
                    notes.append(f"nomi mos, turi boshqa: {', '.join(f'{o.code or o.pk} ({o.type})' for o in same)} — yangisi yaratiladi")
            if len(found) > 1:
                notes.append(f"bir nechta mos tashkilot: {', '.join(o.code or str(o.pk) for o in found)} — birinchisi olindi")
            org = found[0] if found else None
            planned_key = (docs.skeleton(who.place), who.kind or "district")
            if org is None and planned_key in self.planned:
                create = dict(self.planned[planned_key])
            elif org is None:
                word, short = ("shahar", "SHAKM") if who.kind == "city" else ("tuman", "TAKM")
                create = self.planned[planned_key] = {
                    "code": next_code(region, taken),
                    "name": f"{who.place} {word} axborot-kutubxona markazi",
                    "shortName": f"{who.place} {short}",
                    "type": str(OrgType.CITY if who.kind == "city" else OrgType.DISTRICT),
                }

        values = docs.profile_values(q, who) if (org is not None or create is not None) else {}
        if values:
            values["profile.address.region"] = region.name
            if who.kind == "region":
                district = q.value("Туман", "Кадастр")
                if district:
                    values["profile.address.district"] = re.sub(r"shahar$", "shahri", docs.latin(district), flags=re.IGNORECASE)
            else:
                kind = "city" if (org is not None and org.type == OrgType.CITY) or who.kind == "city" else "district"
                values["profile.address.district"] = docs.district_label(org_place(org) if org is not None else who.place, kind)

        key = (org.code if org is not None else None) or (create["code"] if create else re.sub(r"\W+", "-", path.stem)[:40])
        earlier = self.seen.setdefault(key, [])
        earlier.append(path.name)
        prefix = key if len(earlier) == 1 else f"{key}-f{len(earlier)}"  # rasm nomlari fayllar orasida to'qnashmaydi
        if q.broken_images:
            notes.append(f"{q.broken_images} ta rasm havolasi buzilgan (faylda yo'q) — olinmadi")
        photos: list[dict[str, Any]] = []
        for n, image in enumerate(q.images, start=1):
            ext = docs.image_extension(image.data)
            if ext is None:
                notes.append(f"{n}-rasm JPEG/PNG emas — olinmadi")
                continue
            name = f"images/{prefix}-{n}{ext}"
            (out / name).write_bytes(image.data)
            kind_guess = "exterior" if image.building else "interior"
            photos.append({"file": name, "kind": kind_guess, "row": image.row, "skip": False})
        identified = org is not None or create is not None
        return {
            "source": path.name,
            "org": org.code if org is not None else None,
            "create": create,
            "profile": values,
            "form": {"BINO": docs.bino_values(q)} if identified else {},
            "questionnaire": docs.questionnaire_sections(q) if identified else [],
            "photos": photos,
            "notes": notes,
        }
