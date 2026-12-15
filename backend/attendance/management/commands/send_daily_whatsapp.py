"""Send daily attendance report via WhatsApp Business Cloud API."""

from datetime import datetime

from django.core.management.base import BaseCommand
from django.utils import timezone

from attendance.services.whatsapp_service import send_daily_reports_to_recipients


class Command(BaseCommand):
    help = "Dispatch daily attendance summary to configured WhatsApp recipients."

    def add_arguments(self, parser):
        parser.add_argument("--date", type=str, default=None, help="Target date YYYY-MM-DD")

    def handle(self, *args, **options):
        target_date = (
            datetime.strptime(options["date"], "%Y-%m-%d").date()
            if options["date"]
            else timezone.localdate()
        )
        logs = send_daily_reports_to_recipients(target_date)
        for log in logs:
            self.stdout.write(
                f"{log.recipient_name} ({log.recipient_phone}): {log.status} {log.error_message}"
            )
