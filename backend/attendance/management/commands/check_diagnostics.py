"""End-to-end diagnostic check for local DB, eSSL hardware, Supabase, and background worker."""

from __future__ import annotations

import json

from django.core.management.base import BaseCommand
from django.utils import timezone

from attendance.models import (
    AttendancePolicy,
    AttendanceRecord,
    Employee,
    RawPunchLog,
    ServiceHeartbeat,
    SyncQueueItem,
)
from attendance.services.cloud_sync_service import (
    check_internet_connectivity,
    reconcile_with_supabase,
    test_local_db_connection,
    test_supabase_connection,
)
from integrations.essl_device import test_essl_connection
from integrations.smartoffice_reader import probe_smartoffice_status


class Command(BaseCommand):
    help = "Run non-destructive diagnostics on hardware, local DB, Supabase, and background service."

    def add_arguments(self, parser):
        parser.add_argument("--reconcile", action="store_true", help="Include local-vs-Supabase count reconciliation")

    def handle(self, *args, **options):
        policy = AttendancePolicy.get_solo()
        hb = ServiceHeartbeat.objects.filter(service_name="sync_worker").first()
        worker_alive = bool(
            hb and (timezone.now() - hb.last_heartbeat_at).total_seconds() <= 120 and hb.status != ServiceHeartbeat.STATUS_STOPPED
        )
        payload = {
            "timestamp": timezone.localtime().isoformat(),
            "local_db": test_local_db_connection(),
            "internet": check_internet_connectivity(),
            "supabase": test_supabase_connection(),
            "essl_device": test_essl_connection(include_counts=False),
            "smartoffice_mdb": probe_smartoffice_status(policy.smartoffice_mdb_path),
            "worker": {
                "alive": worker_alive,
                "status": hb.status if hb else "NEVER_STARTED",
                "pid": hb.pid if hb else 0,
                "last_heartbeat": hb.last_heartbeat_at.isoformat() if hb else None,
            },
            "counts": {
                "employees": Employee.objects.filter(is_active=True).count(),
                "raw_punches": RawPunchLog.objects.count(),
                "attendance_records": AttendanceRecord.objects.count(),
                "queue_pending": SyncQueueItem.objects.filter(status=SyncQueueItem.STATUS_PENDING).count(),
                "queue_failed": SyncQueueItem.objects.filter(
                    status__in=[SyncQueueItem.STATUS_FAILED, SyncQueueItem.STATUS_DEAD_LETTER]
                ).count(),
                "queue_synced": SyncQueueItem.objects.filter(status=SyncQueueItem.STATUS_SYNCED).count(),
            },
        }
        if options.get("reconcile"):
            payload["reconciliation"] = reconcile_with_supabase(queue_missing=False)

        self.stdout.write(json.dumps(payload, indent=2, default=str))
