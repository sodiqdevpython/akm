from django.core.management.base import BaseCommand

from apps.notifications import services


class Command(BaseCommand):
    help = "Muddat eslatmalarini yuboradi (idempotent: bitta eslatma bir marta)."

    def handle(self, *args: object, **options: object) -> None:
        self.stdout.write(f"Eslatmalar: {services.send_deadline_reminders()} ta")
