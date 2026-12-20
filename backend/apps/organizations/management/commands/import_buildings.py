"""Bino savolnomalari manifestini bazaga yozadi (docs/org-import-spec.md 2.2). Idempotent.

    python manage.py import_buildings "<papka>" [--dry-run]

`<papka>` — `extract_buildings --out` natijasi (`manifest.json` + `images/`). Hammasi bitta tranzaksiyada.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
from typing import Any

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.core import audit
from apps.core.models import AuditLog
from apps.organizations import building, profile, services
from apps.organizations import building_docs as docs
from apps.organizations.models import Organization, OrganizationPhoto, OrgLevel, PhotoKind, Region
from apps.organizations.payloads import ORG_OBJECT_TYPE
from apps.organizations.serializers import OrganizationPatchSerializer

#: profildagi suratlar chegarasi (frontend muharriri ham 10 ta)
MAX_PHOTOS = 10
#: foydalanuvchi o'zgartirgan maydonlar shu audit yozuvlaridan aniqlanadi — ularga import tegmaydi
USER_ACTIONS = ("organization.update", "organization.update_moderated")
#: import yoza oladigan profil yo'llari (3-bo'lim)
IMPORTED_PATHS = (
    "profile.fullName",
    "profile.address.region",
    "profile.address.district",
    "profile.address.street",
    "profile.foundedYear",
    "profile.building.areaM2",
    "profile.building.seats",
    "profile.building.wifi",
)


class DryRun(Exception):
    """`--dry-run`: tranzaksiyani orqaga qaytarish uchun."""


def user_touched(org: Organization) -> set[str]:
    paths: set[str] = set()
    for after in AuditLog.objects.filter(object_type=ORG_OBJECT_TYPE, object_id=str(org.pk), action__in=USER_ACTIONS).values_list(
        "after", flat=True
    ):
        paths.update((after or {}).keys())
    return paths


def valid(org: Organization, path: str, value: Any) -> tuple[bool, Any]:
    """Qiymatni profil serializeri bilan tekshiradi. Qaytaradi: (yaroqlimi, kanonik qiymat)."""
    serializer = OrganizationPatchSerializer(data={"version": org.version, **profile.unflatten({path: value})})
    if not serializer.is_valid():
        return False, None
    validated = dict(serializer.validated_data)
    validated.pop("version")
    return True, profile.flatten_input(validated)[path]


def photo_hash(photo: OrganizationPhoto) -> str:
    return PurePosixPath(photo.file.name).stem if photo.file else ""


class Command(BaseCommand):
    help = "Bino savolnomalari manifestini (extract_buildings) bazaga yozadi. Idempotent."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("folder", help="manifest.json va images/ joylashgan papka")
        parser.add_argument("--dry-run", action="store_true", help="Faqat reja: hech narsa yozilmaydi")

    def handle(self, *args: Any, **options: Any) -> None:
        folder = Path(options["folder"])
        manifest_path = folder / "manifest.json"
        if not manifest_path.exists():
            raise CommandError(f"Topilmadi: {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        region = Region.objects.filter(code=manifest["region"]).first()
        if region is None:
            raise CommandError(f"Hudud topilmadi: {manifest['region']}")
        self.dry_run = bool(options["dry_run"])
        self.folder = folder
        try:
            with transaction.atomic():
                for entry in manifest["organizations"]:
                    self._entry(region, entry)
                if self.dry_run:
                    raise DryRun()
        except DryRun:
            self.stdout.write("--dry-run: hech narsa yozilmadi")

    # ───────────── bitta fayl ─────────────

    def _entry(self, region: Region, entry: dict[str, Any]) -> None:
        org = self._organization(region, entry)
        if org is None:
            return
        org = Organization.objects.select_for_update().get(pk=org.pk)
        before = profile.flatten(org)
        skipped: list[str] = []

        touched = user_touched(org)
        wanted: dict[str, Any] = {}
        for path, raw in entry.get("profile", {}).items():
            if path not in IMPORTED_PATHS:
                skipped.append(f"{path} (import qilinmaydi)")
                continue
            if path in touched:
                skipped.append(f"{path} (foydalanuvchi o'zgartirgan)")
                continue
            ok, value = valid(org, path, raw)
            if not ok:
                skipped.append(f"{path}={raw!r} (yaroqsiz)")
                continue
            wanted[path] = value
        changes = profile.diff(before, wanted)
        if changes and not self.dry_run:
            fields = profile.apply(org, {path: new for path, (_old, new) in changes.items()})
            org.save(update_fields=fields)

        added = self._photos(org, entry.get("photos", []), skipped)
        form_notes = self._building(org, entry, skipped)

        org = Organization.objects.get(pk=org.pk)
        after = profile.flatten(org)
        changed = profile.diff(before, after) if not self.dry_run else changes
        if changed and not self.dry_run:
            audit.record(
                "organization.import",
                obj=org,
                before={path: old for path, (old, _new) in changed.items()},
                after={**{path: new for path, (_old, new) in changed.items()}, "source": entry.get("source", "")},
            )
        fields_note = ", ".join(path.removeprefix("profile.") for path in changes) or "o'zgarish yo'q"
        self.stdout.write(f"{org.code or org.pk} {org.short_name}: {fields_note}; +{added} surat{form_notes}")
        for note in skipped:
            self.stdout.write(f"    - tashlab ketildi: {note}")

    def _building(self, org: Organization, entry: dict[str, Any], skipped: list[str]) -> str:
        """«Bino» shakli qiymatlari va savolnoma jadvali (docs/org-building-spec.md 2-bo'lim). Qaytaradi: qisqa izoh."""
        notes: list[str] = []
        source = entry.get("source", "")
        write = not self.dry_run
        for code, values in (entry.get("form") or {}).items():
            if not building.is_linked(code):
                skipped.append(f"form.{code} (bog'langan shakl emas)")
                continue
            changed = building.apply_import(org, code, values, source, write=write)
            if changed is None:
                skipped.append(f"form.{code} (qabul qilingan hisobot yoki boshqaruvchi kiritgan ma'lumot bor)")
            elif changed:
                notes.append(f"{code}: {', '.join(changed)}")
        sections = entry.get("questionnaire") or []
        if sections:
            saved = building.save_questionnaire(org, source, sections, write=write)
            if saved is None:
                skipped.append("savolnoma (boshqaruvchi tahrirlagan)")
            elif saved:
                notes.append("savolnoma")
        return f"; {'; '.join(notes)}" if notes else ""

    def _organization(self, region: Region, entry: dict[str, Any]) -> Organization | None:
        create = entry.get("create")
        code = entry.get("org") or (create or {}).get("code")
        org = Organization.objects.filter(code=code).first() if code else None
        if org is not None:
            if org.region_id != region.pk:
                raise CommandError(f"{entry['source']}: {code} boshqa hududda")
            return org
        if not create:
            self.stdout.write(f"{entry['source']}: tashkilot ko'rsatilmagan — o'tkazib yuborildi")
            return None
        if self.dry_run:
            self.stdout.write(f"{create['code']} {create['shortName']}: YARATILADI")
            return None
        org = services.create(
            None,
            {
                "level": OrgLevel.DISTRICT,
                "type": create["type"],
                "regionId": region.pk,
                "name": create["name"],
                "shortName": create["shortName"],
            },
        )
        org.code = create["code"]
        org.save(update_fields=["code"])
        self.stdout.write(f"{org.code} {org.short_name}: yaratildi")
        return org

    def _photos(self, org: Organization, items: list[dict[str, Any]], skipped: list[str]) -> int:
        all_photos = list(OrganizationPhoto.objects.filter(organization=org))
        known = {photo_hash(p) for p in all_photos} - {""}  # olib tashlanganlari ham: foydalanuvchi olib tashlagan rasm qaytmaydi
        active = [p for p in all_photos if p.removed_at is None]
        has_main = any(p.is_main for p in active)
        position = max((p.position for p in active), default=-1) + 1
        added = 0
        for item in items:
            if item.get("skip"):
                continue
            path = self.folder / item["file"]
            data = path.read_bytes()
            ext = docs.image_extension(data)
            if ext is None:
                skipped.append(f"{item['file']} (JPEG/PNG emas)")
                continue
            if item.get("kind") not in PhotoKind.values:
                skipped.append(f"{item['file']} (noma'lum tur {item.get('kind')!r})")
                continue
            digest = hashlib.sha256(data).hexdigest()
            if digest in known:
                continue
            if len(active) + added >= MAX_PHOTOS:
                skipped.append(f"{item['file']} (suratlar {MAX_PHOTOS} tadan oshadi)")
                continue
            known.add(digest)
            is_main = not has_main and item["kind"] == PhotoKind.EXTERIOR
            has_main = has_main or is_main
            added += 1
            if self.dry_run:
                continue
            photo = OrganizationPhoto(
                organization=org,
                url="",
                caption=str(item.get("caption") or "")[:200],
                kind=item["kind"],
                is_main=is_main,
                position=position,
            )
            photo.file.save(f"{digest}{ext}", ContentFile(data), save=True)
            photo.url = services.photo_url(photo)
            photo.save(update_fields=["url"])
            position += 1
        return added
