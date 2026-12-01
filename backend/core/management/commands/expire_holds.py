from django.core.management.base import BaseCommand

from core.services import expire_stale_records


class Command(BaseCommand):
    help = "Expire seat holds/quotes and auto-cancel unpaid reservations past their deadline (run from cron)."

    def handle(self, *args, **opts):
        self.stdout.write(self.style.SUCCESS(str(expire_stale_records())))
