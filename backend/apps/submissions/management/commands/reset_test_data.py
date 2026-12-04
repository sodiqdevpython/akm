"""Sinov ma'lumotlarini tozalash: barcha e'lonlar, hisobotlar va bildirishnomalar (docs/admin-spec.md, 5-bo'lim).

    python manage.py reset_test_data --yes-i-have-a-backup            # nimalar o'chishini ko'rsatadi, «TOZALASH» so'raydi
    python manage.py reset_test_data --yes-i-have-a-backup --noinput  # tasdiqsiz (skriptlar uchun)

Pilotdan OLDIN sinov e'lonlarini olib tashlash uchun. Qoladi: foydalanuvchilar, tashkilotlar, hududlar, shakllar, ball va
tizim sozlamalari, AUDIT JURNALI, moderatsiya so'rovlari, diskdagi yuklangan fayllar. Avval zaxira oling
(Windows: deploy\\windows\\reset-test-data.ps1 o'zi oladi; Linux: deploy/scripts/backup.sh).

Hisobotlar va ularning tarixi model darajasida o'chirishdan himoyalangan (`NeverDeleted`, `HistoryImmutable`) — bu himoya
faqat shu buyruqda, to'g'ridan-to'g'ri SQL bilan chetlab o'tiladi. Hammasi bitta tranzaksiyada; oxirida audit yozuvi.
"""

from __future__ import annotations

from typing import Any

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection, transaction

from apps.core import audit

CONFIRM_WORD = "TOZALASH"

#: o'chirish tartibi — avval bolalar (FK PROTECT), keyin otalar
MODELS = (
    ("submissions.Justification", "asoslashlar"),
    ("submissions.Attachment", "fayl yozuvlari"),
    ("submissions.CellComment", "katak izohlari"),
    ("submissions.SubmissionEvent", "holat tarixi"),
    ("submissions.SubmissionVersion", "yuborish nusxalari"),
    ("submissions.Submission", "hisobotlar"),
    ("campaigns.DeadlineExtension", "muddat uzaytirishlari"),
    ("campaigns.CampaignTemplate", "e'lon shakllari"),
    ("campaigns.CampaignAudience", "e'lon qamrovlari"),
    ("campaigns.Campaign", "e'lonlar"),
    ("notifications.NotificationRead", "«o'qildi» belgilari"),
    ("notifications.Notification", "bildirishnomalar"),
)


def _tables() -> list[tuple[str, str]]:
    """O'chirish tartibidagi jadvallar. Ko'p-ko'pga bog'lanish jadvallari (masalan e'lon qamrovidagi tashkilotlar va hududlar)
    o'z modelidan OLDIN — aks holda FK cheklovi butun tozalashni to'xtatadi."""
    out: list[tuple[str, str]] = []
    for label, title in MODELS:
        model = apps.get_model(label)
        for field in model._meta.many_to_many:
            through = field.remote_field.through  # type: ignore[union-attr]
            out.append((through._meta.db_table, f"{title}: {field.verbose_name}"))
        out.append((model._meta.db_table, title))
    return out


def _count(table: str) -> int:
    with connection.cursor() as cursor:
        cursor.execute(f'SELECT count(*) FROM "{table}"')  # nosec — jadval nomi modeldan, foydalanuvchidan emas
        return int(cursor.fetchone()[0])


class Command(BaseCommand):
    help = "Sinov ma'lumotlarini tozalaydi: barcha e'lonlar, hisobotlar, bildirishnomalar (audit jurnali qoladi)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--yes-i-have-a-backup", action="store_true", help="Zaxira olinganini tasdiqlash (majburiy)")
        parser.add_argument("--noinput", action="store_true", help=f"«{CONFIRM_WORD}» deb so'ramaydi")

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["yes_i_have_a_backup"]:
            raise CommandError(
                "Avval zaxira oling (Windows: backup.ps1, Linux: scripts/backup.sh) va buyruqni --yes-i-have-a-backup bilan bering"
            )
        tables = _tables()
        counts = {table: _count(table) for table, _ in tables}
        self.stdout.write("O'chiriladi:")
        for table, title in tables:
            self.stdout.write(f"  {title:24} {counts[table]:>8}  ({table})")
        self.stdout.write("Qoladi: foydalanuvchilar, tashkilotlar, shakllar, sozlamalar, audit jurnali, diskdagi fayllar.")
        if not sum(counts.values()):
            self.stdout.write("Tozalanadigan narsa yo'q.")
            return
        if not options["noinput"]:
            answer = input(f"Davom etish uchun {CONFIRM_WORD} deb yozing: ").strip()
            if answer != CONFIRM_WORD:
                raise CommandError("Bekor qilindi — hech narsa o'chirilmadi")

        deleted: dict[str, int] = {}
        with transaction.atomic():
            with connection.cursor() as cursor:
                for table, _ in tables:
                    cursor.execute(f'DELETE FROM "{table}"')  # nosec — jadval nomi modeldan
                    deleted[table] = cursor.rowcount
            audit.record("system.reset_test_data", object_type="system", before=deleted)

        self.stdout.write(self.style.SUCCESS("Tozalandi:"))
        for table, title in tables:
            self.stdout.write(f"  {title:24} {deleted[table]:>8}")
