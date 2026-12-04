"""Foydalanuvchi yaratish (foydalanuvchilarni boshqarish API'si paydo bo'lguncha — yagona yo'l).

    python manage.py createuser boshqaruvchi --full-name "Aziz Karimov" --roles manager
    python manage.py createuser admin --full-name "…" --roles manager,leader --position "…" --phone "+998…"
    python manage.py createuser kosonsoy --full-name "…" --roles akm --org d-nm-01      # AKM — tashkiloti bilan

Parol terminalda so'raladi (ekranda ko'rinmaydi). Skriptlar uchun: `--noinput` va `AKM_USER_PASSWORD` muhit o'zgaruvchisi.
"""

from __future__ import annotations

import getpass
import os
from typing import Any

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.core import audit
from apps.core.models import Role, normalize_login, normalize_roles

PASSWORD_ENV = "AKM_USER_PASSWORD"


class Command(BaseCommand):
    help = "Yangi foydalanuvchi yaratadi (rollar: akm, manager, leader)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("login")
        parser.add_argument("--full-name", required=True, help="F.I.Sh.")
        parser.add_argument("--roles", required=True, help=f"Vergul bilan: {', '.join(Role.values)}")
        parser.add_argument("--position", default="", help="Lavozim")
        parser.add_argument("--phone", default="", help="Telefon")
        parser.add_argument("--org", default="", help="AKM foydalanuvchining tashkiloti: kodi (masalan d-nm-01) yoki id'si")
        parser.add_argument("--noinput", action="store_true", help=f"Parolni so'ramaydi — {PASSWORD_ENV} dan oladi")

    def handle(self, *args: Any, **options: Any) -> None:
        User = get_user_model()
        login = normalize_login(options["login"])
        try:
            roles = normalize_roles(r.strip() for r in (options["roles"] or "").split(",") if r.strip())
        except ValueError as e:
            raise CommandError(str(e)) from None
        if not roles:
            raise CommandError(f"Kamida bitta rol kerak: {', '.join(Role.values)}")
        if User.objects.filter(login=login).exists():
            raise CommandError(f"«{login}» loginli foydalanuvchi allaqachon mavjud")

        organization = self._organization((options.get("org") or "").strip())
        if Role.AKM in roles and organization is None:
            self.stderr.write(self.style.WARNING("Diqqat: AKM foydalanuvchi tashkilotsiz yaratilmoqda (--org) — u hech narsani ko'rmaydi"))

        user = User(
            login=login,
            full_name=options["full_name"].strip(),
            position=options["position"].strip(),
            phone=options["phone"].strip(),
            roles=roles,
            organization=organization,
        )
        password = self._password(options["noinput"])
        try:
            validate_password(password, user)
            user.set_password(password)
            user.full_clean()
        except ValidationError as e:
            raise CommandError("Foydalanuvchi yaratilmadi (login yoki parol talabga javob bermaydi): " + "; ".join(e.messages)) from None

        with transaction.atomic():
            user.save()
            audit.record(
                "user.create",
                obj=user,
                after={
                    "login": user.login,
                    "fullName": user.full_name,
                    "position": user.position,
                    "phone": user.phone,
                    "roles": user.roles,
                    "orgId": user.organization_id,
                },
            )
        where = f", {organization}" if organization else ""
        self.stdout.write(self.style.SUCCESS(f"Foydalanuvchi yaratildi: {user.login} ({', '.join(roles)}{where})"))

    @staticmethod
    def _organization(ref: str) -> Any:
        """`--org`: tashkilot kodi yoki id'si. `core` modellar darajasida `organizations` ga bog'liq emas — model nomi bilan olinadi."""
        if not ref:
            return None
        Organization = django_apps.get_model("organizations", "Organization")
        found = Organization.objects.filter(code=ref).first()
        if found is None and ref.isdigit():
            found = Organization.objects.filter(pk=int(ref)).first()
        if found is None:
            raise CommandError(f"«{ref}» kodli yoki id'li tashkilot topilmadi (ro'yxat: GET /api/organizations)")
        return found

    def _password(self, noinput: bool) -> str:
        if noinput:
            password = os.environ.get(PASSWORD_ENV)
            if not password:
                raise CommandError(f"--noinput uchun {PASSWORD_ENV} muhit o'zgaruvchisi kerak")
            return password
        password = getpass.getpass("Parol: ")
        if password != getpass.getpass("Parol (takror): "):
            raise CommandError("Parollar mos kelmadi")
        if not password:
            # parol siyosati o'chirilgan bo'lsa ham (AKM_PASSWORD_VALIDATION=0) — bo'sh parol bilan foydalanuvchi yaratilmaydi
            raise CommandError("Parol bo'sh bo'lishi mumkin emas")
        return password
