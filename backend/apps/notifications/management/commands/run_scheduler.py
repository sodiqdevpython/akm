import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.notifications import services

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Rejali ishlar sikli (Celery/cron o‘rniga): har 15 daqiqada muddat eslatmalari."

    def add_arguments(self, parser):  # type: ignore[no-untyped-def]
        parser.add_argument("--interval", type=int, default=900, help="Soniyalarda (standart 900)")

    def handle(self, *args: object, **options: object) -> None:
        interval = int(options["interval"])  # type: ignore[call-overload]
        while True:
            try:
                close_old_connections()
                logger.info("send_deadline_reminders: %s ta", services.send_deadline_reminders())
            except Exception:  # bitta xato siklni to‘xtatmasin
                logger.exception("rejali ish xato berdi")
            time.sleep(interval)
