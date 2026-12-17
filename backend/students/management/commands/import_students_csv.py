"""Management command to import the IES student CSV file directly from CLI."""

from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from students.services.csv_import_service import commit_students_csv_import


class Command(BaseCommand):
    help = "Import students from the 41-column IES student CSV file."

    def add_arguments(self, parser):
        parser.add_argument("csv_path", type=str, help="Path to student CSV file")
        parser.add_argument("--year", type=str, default="2026-27", help="Academic year label (default: 2026-27)")
        parser.add_argument("--no-update", action="store_true", help="Skip updating existing admission numbers")

    def handle(self, *args, **options):
        path = Path(options["csv_path"])
        if not path.exists():
            raise CommandError(f"CSV file not found: {path}")
        res = commit_students_csv_import(
            path.read_bytes(),
            path.name,
            academic_year_name=options["year"],
            update_existing=not options["no_update"],
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {path.name}: total={res['total_rows']}, created={res['created_count']}, "
                f"updated={res['updated_count']}, skipped={res['skipped_count']}, errors={res['error_count']}"
            )
        )
