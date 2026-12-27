"""Siglasi bor har bir faol AKM uchun foydalanuvchi: login — sigla (docs/passport-spec.md 5.2).

    python manage.py create_sigla_users --out akm-loginlar.csv [--dry-run]

Tasodifiy parollar FAQAT shu yangi faylga yoziladi (ekranga ham, auditga ham chiqmaydi) — faylni AKMlarga tarqatgandan keyin
o'chiring. Logini allaqachon bor AKMga tegilmaydi. Mavjud fayl ustidan yozilmaydi.
"""

from __future__ import annotations

import csv
import os
import secrets
from pathlib import Path
from typing import Any

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.core import audit
from apps.core.models import Role, normalize_login
from apps.organizations.models import Organization, OrgStatus

#: o'xshash belgilarsiz (0/O, 1/l/I) — parol qog'ozdan ko'chirib yoziladi
ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PASSWORD_LENGTH = 12


def new_password(user: Any) -> str:
    password = "".join(secrets.choice(ALPHABET) for _ in range(PASSWORD_LENGTH))
    validate_password(password, user)
    return password


class Command(BaseCommand):
    help = "Siglasi bor AKMlar uchun foydalanuvchi yaratadi (login — sigla); parollar yangi CSV faylga yoziladi."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--out", help="Yangi CSV fayl (sigla, AKM, hudud, parol)")
        parser.add_argument("--dry-run", action="store_true", help="Faqat reja: hech narsa yozilmaydi")

    def handle(self, *args: Any, **options: Any) -> None:
        User = get_user_model()
        orgs = list(
            Organization.objects.filter(status=OrgStatus.ACTIVE, sigla__isnull=False)
            .select_related("region")
            .order_by("region__position", "sigla")
        )
        taken = {u.login: u for u in User.objects.filter(login__in=[normalize_login(o.sigla or "") for o in orgs])}
        foreign = [o.sigla for o in orgs if (u := taken.get(normalize_login(o.sigla or ""))) is not None and u.organization_id != o.pk]
        if foreign:
            raise CommandError("Bu loginlar boshqa foydalanuvchida, hech kim yaratilmadi: " + ", ".join(map(str, foreign)))
        todo = [o for o in orgs if normalize_login(o.sigla or "") not in taken]
        without = Organization.objects.filter(status=OrgStatus.ACTIVE, sigla__isnull=True).exclude(level="national").count()
        self.stdout.write(f"Yaratiladi: {len(todo)}, allaqachon bor: {len(orgs) - len(todo)}, siglasi yo'q AKM: {without}")
        if options["dry_run"] or not todo:
            return
        if not options["out"]:
            raise CommandError("--out kerak: parollar shu yangi faylga yoziladi")

        path = Path(options["out"])
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            raise CommandError(f"{path} allaqachon bor — boshqa nom bering") from None
        except OSError as e:
            raise CommandError(f"Fayl ochilmadi: {e}") from None
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8-sig", newline="") as stream, transaction.atomic():
                writer = csv.writer(stream, delimiter=";")
                writer.writerow(["Login (sigla)", "AKM", "Hudud", "Parol"])
                for org in todo:
                    user = User(login=org.sigla or "", full_name=org.short_name, roles=[str(Role.AKM)], organization=org)
                    password = new_password(user)
                    user.set_password(password)
                    user.save()
                    audit.record(
                        "user.create",
                        obj=user,
                        after={"login": user.login, "fullName": user.full_name, "roles": user.roles, "orgId": org.pk},
                    )
                    writer.writerow([org.sigla, org.name, org.region.name, password])
        except BaseException:
            path.unlink(missing_ok=True)  # foydalanuvchilar yaratilmadi — ularning parollari ham kerak emas
            raise
        self.stdout.write(self.style.SUCCESS(f"{len(todo)} ta foydalanuvchi yaratildi. Parollar: {path}"))
