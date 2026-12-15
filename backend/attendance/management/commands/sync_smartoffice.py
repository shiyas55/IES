"""Sync attendance and device punches read-only from SmartOffice.mdb."""

from datetime import datetime

from django.core.management.base import BaseCommand

from attendance.services.sync_service import sync_from_smartoffice


class Command(BaseCommand):
    help = "Synchronize employees, attendance logs, and raw punches from SmartOffice.mdb (read-only)."

    def add_arguments(self, parser):
        parser.add_argument("--full-history", action="store_true", help="Sync all historical dates")
        parser.add_argument("--since", type=str, default=None, help="Sync from YYYY-MM-DD")

    def handle(self, *args, **options):
        since_date = None
        if options["since"]:
            since_date = datetime.strptime(options["since"], "%Y-%m-%d").date()

        log = sync_from_smartoffice(since_date=since_date, full_history=options["full_history"])
        self.stdout.write(
            f"Sync #{log.id} [{log.status}] mode={log.mode} fetched={log.records_fetched} "
            f"created={log.records_created} updated={log.records_updated} "
            f"raw_punches={log.raw_punches_imported} failed={log.failed_count}"
        )
        if log.error_message:
            self.stderr.write(self.style.ERROR(log.error_message))
