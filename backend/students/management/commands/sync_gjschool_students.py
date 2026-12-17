"""Management command to probe or sync students read-only from GJ School SQL Server."""

from __future__ import annotations

import json

from django.core.management.base import BaseCommand

from integrations.gjschool_reader import probe_gjschool_connection
from students.services.gjschool_sync_service import sync_students_from_gjschool


class Command(BaseCommand):
    help = "Read-only sync of student master & photos from e-School Solutions (OFFICE2\\GJ / SCHOOL2627)."

    def add_arguments(self, parser):
        parser.add_argument("--probe", action="store_true", help="Only test ODBC connection and show detected tables")
        parser.add_argument("--year", default="2026-27", help="Target academic year name (default: 2026-27)")
        parser.add_argument("--server", default=None, help="Override SQL Server host/instance")
        parser.add_argument("--database", default=None, help="Override SQL database name")
        parser.add_argument("--user", default=None, help="SQL login username")
        parser.add_argument("--password", default=None, help="SQL login password")
        parser.add_argument("--no-photos", action="store_true", help="Skip copying student photos from linkedFiles")

    def handle(self, *args, **options):
        if options["probe"]:
            res = probe_gjschool_connection(
                server=options["server"],
                database=options["database"],
                user=options["user"],
                password=options["password"],
            )
            self.stdout.write(json.dumps(res, indent=2, default=str))
            return

        res = sync_students_from_gjschool(
            academic_year_name=options["year"],
            server=options["server"],
            database=options["database"],
            user=options["user"],
            password=options["password"],
            sync_photos=not bool(options["no_photos"]),
        )
        self.stdout.write(json.dumps(res, indent=2, default=str))
