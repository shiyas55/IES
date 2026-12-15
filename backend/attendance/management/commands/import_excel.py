"""Import a Smart Office DailyAttendance_DetailedReport (.xls/.xlsx) file."""

from django.core.management.base import BaseCommand

from attendance.services.sync_service import import_from_excel


class Command(BaseCommand):
    help = "Import attendance records from a Smart Office DailyAttendance_DetailedReport file."

    def add_arguments(self, parser):
        parser.add_argument("file_path", type=str, help="Path to .xls or .xlsx file")

    def handle(self, *args, **options):
        log = import_from_excel(options["file_path"])
        self.stdout.write(
            f"Excel Import #{log.id} [{log.status}] fetched={log.records_fetched} "
            f"created={log.records_created} updated={log.records_updated}"
        )
        if log.error_message:
            self.stderr.write(self.style.ERROR(log.error_message))
