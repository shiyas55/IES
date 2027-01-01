"""Durable SyncQueueItem outbox & bidirectional Supabase synchronization service."""

from __future__ import annotations

import hashlib
import json
import logging
import socket
import urllib.request
from datetime import date, datetime, timedelta
from typing import Iterable

from django.conf import settings
from django.db import connections, transaction
from django.utils import timezone

from attendance.models import (
    AttendanceCorrection,
    AttendancePolicy,
    AttendanceRecord,
    AttendanceRuleVersion,
    Department,
    Device,
    DeviceHealth,
    Employee,
    Holiday,
    IgnoredPunchLog,
    LeaveRecord,
    RawPunchLog,
    ServiceHeartbeat,
    Shift,
    SyncLog,
    SyncQueueItem,
)

logger = logging.getLogger(__name__)

ENTITY_ORDER = {
    "DEPARTMENT": 10,
    "SHIFT": 20,
    "DEVICE": 30,
    "EMPLOYEE": 40,
    "ATTENDANCE_RULE_VERSION": 50,
    "ATTENDANCE_POLICY": 60,
    "HOLIDAY": 70,
    "LEAVE_RECORD": 80,
    "RAW_PUNCH": 90,
    "IGNORED_PUNCH": 100,
    "ATTENDANCE_RECORD": 110,
    "ATTENDANCE_CORRECTION": 120,
    "DEVICE_HEALTH": 130,
    "SERVICE_HEARTBEAT": 140,
}


def is_supabase_target_available() -> bool:
    """Return True when local SQLite is primary and a separate `supabase` DB alias exists."""
    default_engine = connections.databases.get("default", {}).get("ENGINE", "")
    if "postgresql" in default_engine:
        # Cloud app running directly against Supabase Postgres
        return False
    return "supabase" in connections.databases


def check_internet_connectivity(timeout: float = 3.0) -> dict:
    """Check network connectivity without blocking long."""
    host = "1.1.1.1"
    url = getattr(settings, "SUPABASE_URL", "") or "https://supabase.com"
    try:
        hostname = url.replace("https://", "").replace("http://", "").split("/")[0]
        if hostname:
            host = hostname
    except Exception:
        pass
    try:
        sock = socket.create_connection((host, 443), timeout=timeout)
        sock.close()
        return {"connected": True, "host": host}
    except Exception as exc:
        return {"connected": False, "host": host, "error": str(exc)}


def test_local_db_connection() -> dict:
    try:
        with connections["default"].cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        return {"ok": True, "engine": connections.databases["default"]["ENGINE"]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def test_supabase_connection() -> dict:
    alias = "supabase" if "supabase" in connections.databases else "default"
    engine = connections.databases.get(alias, {}).get("ENGINE", "")
    if "postgresql" not in engine:
        return {"ok": False, "configured": False, "error": "SUPABASE_DB_URL is not configured."}
    try:
        with connections[alias].cursor() as cur:
            cur.execute("SELECT 1, current_database()")
            row = cur.fetchone()
        return {
            "ok": True,
            "configured": True,
            "alias": alias,
            "database": row[1] if row else "postgres",
        }
    except Exception as exc:
        return {"ok": False, "configured": True, "alias": alias, "error": str(exc)}


def _compute_hash(payload: dict) -> str:
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:32]


def enqueue_entities(
    entity_type: str,
    pks: Iterable[int | str],
    operation: str = "UPSERT",
) -> int:
    """Enqueue unique entities into SyncQueueItem when Supabase sync is enabled."""
    if not is_supabase_target_available():
        return 0
    pk_strs = [str(p) for p in dict.fromkeys(pks) if p is not None and str(p) != ""]
    if not pk_strs:
        return 0

    existing_pending = set(
        SyncQueueItem.objects.filter(
            entity_type=entity_type,
            entity_pk__in=pk_strs,
            status__in=[SyncQueueItem.STATUS_PENDING, SyncQueueItem.STATUS_FAILED],
        ).values_list("entity_pk", flat=True)
    )
    now = timezone.now()
    to_create = [
        SyncQueueItem(
            entity_type=entity_type,
            entity_pk=pk_s,
            operation=operation,
            status=SyncQueueItem.STATUS_PENDING,
            next_retry_at=now,
        )
        for pk_s in pk_strs
        if pk_s not in existing_pending
    ]
    if to_create:
        SyncQueueItem.objects.bulk_create(to_create, batch_size=500)
    return len(to_create)


def enqueue_all_unsynced(limit_per_type: int = 10000) -> dict[str, int]:
    """Queue any local rows missing in Supabase or needing upsert."""
    if not is_supabase_target_available():
        return {}
    counts: dict[str, int] = {}
    pairs = [
        ("DEPARTMENT", Department.objects.values_list("id", flat=True)),
        ("SHIFT", Shift.objects.values_list("id", flat=True)),
        ("DEVICE", Device.objects.values_list("id", flat=True)),
        ("EMPLOYEE", Employee.objects.values_list("id", flat=True)),
        ("ATTENDANCE_RULE_VERSION", AttendanceRuleVersion.objects.values_list("id", flat=True)),
        ("ATTENDANCE_POLICY", AttendancePolicy.objects.values_list("id", flat=True)),
        ("HOLIDAY", Holiday.objects.values_list("id", flat=True)),
        ("LEAVE_RECORD", LeaveRecord.objects.values_list("id", flat=True)),
        (
            "RAW_PUNCH",
            RawPunchLog.objects.exclude(sync_status="SYNCED")
            .order_by("id")
            .values_list("id", flat=True)[:limit_per_type],
        ),
        (
            "ATTENDANCE_RECORD",
            AttendanceRecord.objects.filter(cloud_synced_at__isnull=True)
            .order_by("id")
            .values_list("id", flat=True)[:limit_per_type],
        ),
        ("DEVICE_HEALTH", DeviceHealth.objects.values_list("id", flat=True)),
        ("SERVICE_HEARTBEAT", ServiceHeartbeat.objects.values_list("id", flat=True)),
    ]
    for etype, qs in pairs:
        added = enqueue_entities(etype, list(qs))
        if added:
            counts[etype] = added
    return counts


class _SupabaseFKMapper:
    """Lazily resolves natural keys to Supabase primary keys."""

    def __init__(self, alias: str = "supabase"):
        self.alias = alias
        self._depts: dict[str, int] | None = None
        self._shifts: dict[str, int] | None = None
        self._devices: dict[tuple[int | None, str, str], int] | None = None
        self._device_by_local_id: dict[int, int] = {}
        self._emps: dict[str, int] | None = None
        self._emp_by_local_id: dict[int, int] = {}
        self._rule_versions: dict[tuple[int, str], int] | None = None

    def dept_map(self) -> dict[str, int]:
        if self._depts is None:
            self._depts = {
                name.lower(): pk
                for pk, name in Department.objects.using(self.alias).values_list("id", "name")
            }
        return self._depts

    def shift_map(self) -> dict[str, int]:
        if self._shifts is None:
            self._shifts = {
                code: pk
                for pk, code in Shift.objects.using(self.alias).values_list("id", "code")
            }
        return self._shifts

    def emp_map(self) -> dict[str, int]:
        if self._emps is None:
            self._emps = {
                code: pk
                for pk, code in Employee.objects.using(self.alias).values_list("id", "employee_code")
            }
        return self._emps

    def resolve_device_id(self, local_dev: Device | None) -> int | None:
        if local_dev is None:
            return None
        if local_dev.id in self._device_by_local_id:
            return self._device_by_local_id[local_dev.id]
        remote = None
        if local_dev.source_id is not None:
            remote = Device.objects.using(self.alias).filter(source_id=local_dev.source_id).first()
        if remote is None and local_dev.serial_number:
            remote = Device.objects.using(self.alias).filter(serial_number=local_dev.serial_number).first()
        if remote is None:
            remote = Device.objects.using(self.alias).filter(name=local_dev.name).first()
        if remote is not None:
            self._device_by_local_id[local_dev.id] = remote.id
            return remote.id
        return None

    def resolve_emp_id(self, local_emp: Employee | None) -> int | None:
        if local_emp is None:
            return None
        if local_emp.id in self._emp_by_local_id:
            return self._emp_by_local_id[local_emp.id]
        rid = self.emp_map().get(local_emp.employee_code)
        if rid is not None:
            self._emp_by_local_id[local_emp.id] = rid
        return rid


def _upsert_batch_for_type(
    entity_type: str,
    pks: list[str],
    mapper: _SupabaseFKMapper,
    alias: str = "supabase",
) -> None:
    """Idempotent batch upsert of one entity_type into Supabase Postgres."""
    int_pks = []
    for p in pks:
        try:
            int_pks.append(int(p))
        except ValueError:
            pass
    if not int_pks:
        return

    now = timezone.now()

    if entity_type == "DEPARTMENT":
        items = list(Department.objects.filter(id__in=int_pks))
        for d in items:
            Department.objects.using(alias).update_or_create(
                name=d.name,
                defaults={
                    "source_id": d.source_id,
                    "short_name": d.short_name,
                    "description": d.description,
                    "rule_overrides_json": d.rule_overrides_json,
                    "is_active": d.is_active,
                },
            )
        mapper._depts = None
        return

    if entity_type == "SHIFT":
        for s in Shift.objects.filter(id__in=int_pks):
            Shift.objects.using(alias).update_or_create(
                code=s.code,
                defaults={
                    "source_id": s.source_id,
                    "name": s.name,
                    "begin_time": s.begin_time,
                    "end_time": s.end_time,
                    "duration_minutes": s.duration_minutes,
                    "grace_minutes": s.grace_minutes,
                    "is_active": s.is_active,
                },
            )
        mapper._shifts = None
        return

    if entity_type == "DEVICE":
        for dev in Device.objects.filter(id__in=int_pks):
            lookup = {"source_id": dev.source_id} if dev.source_id is not None else {"name": dev.name}
            Device.objects.using(alias).update_or_create(
                **lookup,
                defaults={
                    "name": dev.name,
                    "short_name": dev.short_name,
                    "serial_number": dev.serial_number,
                    "ip_address": dev.ip_address,
                    "connection_type": dev.connection_type,
                    "device_direction": dev.device_direction,
                    "is_real_time": dev.is_real_time,
                    "is_virtual": dev.is_virtual,
                    "last_log_download_at": dev.last_log_download_at,
                    "user_count": dev.user_count,
                    "fp_count": dev.fp_count,
                    "att_logs_count": dev.att_logs_count,
                },
            )
        mapper._device_by_local_id.clear()
        return

    if entity_type == "EMPLOYEE":
        dmap = mapper.dept_map()
        emp_list = sorted(
            Employee.objects.select_related("department").filter(id__in=int_pks),
            key=lambda e: (1 if e.is_active else 0, e.id),
        )
        for emp in emp_list:
            dept_id = dmap.get(emp.department.name.lower())
            if dept_id is None:
                remote_dept, _ = Department.objects.using(alias).get_or_create(
                    name=emp.department.name,
                    defaults={"short_name": emp.department.short_name, "is_active": True},
                )
                dept_id = remote_dept.id
                dmap[emp.department.name.lower()] = dept_id
            remote_emp = None
            if emp.source_employee_id is not None:
                remote_emp = Employee.objects.using(alias).filter(
                    source_employee_id=emp.source_employee_id
                ).first()
            if remote_emp is None:
                remote_emp = Employee.objects.using(alias).filter(
                    employee_code=emp.employee_code
                ).first()
            vals = {
                "employee_code": emp.employee_code,
                "source_employee_id": emp.source_employee_id,
                "device_code": emp.device_code,
                "full_name": emp.full_name,
                "department_id": dept_id,
                "designation": emp.designation,
                "employment_type": emp.employment_type,
                "gender": emp.gender,
                "date_of_joining": emp.date_of_joining,
                "status": emp.status,
                "is_active": emp.is_active,
                "phone_number": emp.phone_number,
                "email": emp.email,
                "rule_overrides_json": emp.rule_overrides_json,
            }
            if remote_emp is not None:
                for k, v in vals.items():
                    setattr(remote_emp, k, v)
                remote_emp.save(using=alias)
            else:
                Employee.objects.using(alias).create(**vals)
        mapper._emps = None
        mapper._emp_by_local_id.clear()
        return

    if entity_type == "ATTENDANCE_RULE_VERSION":
        dmap = mapper.dept_map()
        emap = mapper.emp_map()
        for rv in AttendanceRuleVersion.objects.select_related("department", "employee").filter(id__in=int_pks):
            r_dept_id = dmap.get(rv.department.name.lower()) if rv.department else None
            r_emp_id = emap.get(rv.employee.employee_code) if rv.employee else None
            AttendanceRuleVersion.objects.using(alias).update_or_create(
                version_number=rv.version_number,
                name=rv.name,
                defaults={
                    "description": rv.description,
                    "department_id": r_dept_id,
                    "employee_id": r_emp_id,
                    "effective_from": rv.effective_from,
                    "effective_to": rv.effective_to,
                    "is_active": rv.is_active,
                    "rules_json": rv.rules_json,
                },
            )
        return

    if entity_type == "ATTENDANCE_POLICY":
        for p in AttendancePolicy.objects.filter(id__in=int_pks):
            AttendancePolicy.objects.using(alias).update_or_create(
                pk=1,
                defaults={
                    "school_name": p.school_name,
                    "school_start_time": p.school_start_time,
                    "school_end_time": p.school_end_time,
                    "working_hours_minutes": p.working_hours_minutes,
                    "grace_late_minutes": p.grace_late_minutes,
                    "grace_early_minutes": p.grace_early_minutes,
                    "half_day_threshold_minutes": p.half_day_threshold_minutes,
                    "absent_threshold_minutes": p.absent_threshold_minutes,
                    "weekly_off_days": p.weekly_off_days,
                    "use_smartoffice_status_as_truth": p.use_smartoffice_status_as_truth,
                    "min_punch_pair_minutes": p.min_punch_pair_minutes,
                    "sync_interval_minutes": p.sync_interval_minutes,
                    "morning_sync_interval_minutes": p.morning_sync_interval_minutes,
                    "afternoon_sync_interval_minutes": p.afternoon_sync_interval_minutes,
                    "timezone_name": p.timezone_name,
                    "earliest_normal_checkout_time": p.earliest_normal_checkout_time,
                    "afternoon_session_start": p.afternoon_session_start,
                    "duplicate_protection_minutes": p.duplicate_protection_minutes,
                    "checkin_debounce_minutes": p.checkin_debounce_minutes,
                    "checkout_debounce_minutes": p.checkout_debounce_minutes,
                    "checkout_policy": p.checkout_policy,
                    "half_day_policy": p.half_day_policy,
                    "auto_checkout_enabled": p.auto_checkout_enabled,
                    "auto_checkout_time": p.auto_checkout_time,
                    "essl_device_ip": p.essl_device_ip,
                    "essl_device_port": p.essl_device_port,
                    "essl_device_serial": p.essl_device_serial,
                    "essl_direct_enabled": p.essl_direct_enabled,
                    "device_fetch_mode": p.device_fetch_mode,
                    "device_fetch_interval_seconds": p.device_fetch_interval_seconds,
                    "supabase_sync_interval_seconds": p.supabase_sync_interval_seconds,
                    "sync_batch_size": p.sync_batch_size,
                    "max_sync_retries": p.max_sync_retries,
                    "report_color_mode": p.report_color_mode,
                    "config_version": p.config_version,
                    "cloud_synced_at": now,
                },
            )
            AttendancePolicy.objects.filter(pk=p.pk).update(cloud_synced_at=now)
        return

    if entity_type == "HOLIDAY":
        for h in Holiday.objects.filter(id__in=int_pks):
            Holiday.objects.using(alias).update_or_create(
                holiday_date=h.holiday_date,
                defaults={
                    "name": h.name,
                    "holiday_type": h.holiday_type,
                    "description": h.description,
                },
            )
        return

    if entity_type == "LEAVE_RECORD":
        for lr in LeaveRecord.objects.select_related("employee").filter(id__in=int_pks):
            remp_id = mapper.resolve_emp_id(lr.employee)
            if remp_id is None:
                continue
            LeaveRecord.objects.using(alias).update_or_create(
                employee_id=remp_id,
                leave_date=lr.leave_date,
                defaults={
                    "leave_type": lr.leave_type,
                    "duration_days": lr.duration_days,
                    "reason": lr.reason,
                    "status": lr.status,
                },
            )
        return

    if entity_type == "RAW_PUNCH":
        punches = list(RawPunchLog.objects.select_related("device", "employee").filter(id__in=int_pks))
        rows = []
        for rp in punches:
            rdev_id = mapper.resolve_device_id(rp.device)
            remp_id = mapper.resolve_emp_id(rp.employee)
            rows.append(
                RawPunchLog(
                    source_table=rp.source_table,
                    source_log_id=rp.source_log_id,
                    device_id=rdev_id,
                    employee_id=remp_id,
                    user_code=rp.user_code,
                    punch_time=rp.punch_time,
                    direction=rp.direction,
                    verification_mode=rp.verification_mode,
                    download_time=rp.download_time,
                    event_uid=rp.event_uid,
                    source_device_serial=rp.source_device_serial,
                    device_status=rp.device_status,
                    punch_state=rp.punch_state,
                    is_ignored=rp.is_ignored,
                    ignore_reason=rp.ignore_reason,
                    sync_status="SYNCED",
                    synced_at=now,
                )
            )
        if rows:
            # Handle null device uniqueness safely alongside unique constraint
            RawPunchLog.objects.using(alias).bulk_create(
                rows,
                update_conflicts=True,
                unique_fields=["user_code", "punch_time", "device"],
                update_fields=[
                    "employee_id",
                    "event_uid",
                    "source_device_serial",
                    "device_status",
                    "punch_state",
                    "is_ignored",
                    "ignore_reason",
                    "sync_status",
                    "synced_at",
                ],
                batch_size=300,
            )
            RawPunchLog.objects.filter(id__in=[p.id for p in punches]).update(
                sync_status="SYNCED", synced_at=now
            )
        return

    if entity_type == "ATTENDANCE_RECORD":
        recs = list(
            AttendanceRecord.objects.select_related("employee", "department", "shift").filter(
                id__in=int_pks
            )
        )
        dmap = mapper.dept_map()
        smap = mapper.shift_map()
        remote_rows: list[AttendanceRecord] = []
        synced_local_ids: list[int] = []
        for rec in recs:
            remp_id = mapper.resolve_emp_id(rec.employee)
            rdept_id = dmap.get(rec.department.name.lower())
            if remp_id is None or rdept_id is None:
                continue
            rshift_id = smap.get(rec.shift.code) if rec.shift else None
            synced_local_ids.append(rec.id)
            remote_rows.append(
                AttendanceRecord(
                    employee_id=remp_id,
                    attendance_date=rec.attendance_date,
                    department_id=rdept_id,
                    shift_id=rshift_id,
                    shift_code=rec.shift_code,
                    scheduled_in=rec.scheduled_in,
                    scheduled_out=rec.scheduled_out,
                    actual_in=rec.actual_in,
                    actual_out=rec.actual_out,
                    is_system_entry_out=rec.is_system_entry_out,
                    work_duration_minutes=rec.work_duration_minutes,
                    overtime_minutes=rec.overtime_minutes,
                    total_duration_minutes=rec.total_duration_minutes,
                    late_by_minutes=rec.late_by_minutes,
                    early_by_minutes=rec.early_by_minutes,
                    school_late_minutes=rec.school_late_minutes,
                    school_early_minutes=rec.school_early_minutes,
                    status_code=rec.status_code,
                    source_status_code=rec.source_status_code,
                    detailed_status=rec.detailed_status,
                    punch_records=rec.punch_records,
                    missed_in_punch=rec.missed_in_punch,
                    missed_out_punch=rec.missed_out_punch,
                    is_on_leave=rec.is_on_leave,
                    leave_type=rec.leave_type,
                    is_holiday=rec.is_holiday,
                    is_weekly_off=rec.is_weekly_off,
                    is_late=rec.is_late,
                    is_early_departure=rec.is_early_departure,
                    is_admin_overridden=rec.is_admin_overridden,
                    override_reason=rec.override_reason,
                    overridden_at=rec.overridden_at,
                    source_type=rec.source_type,
                    source_attendance_log_id=rec.source_attendance_log_id,
                    last_synced_at=rec.last_synced_at,
                    punctuality_status=rec.punctuality_status,
                    checkout_source=rec.checkout_source,
                    verified_checkout=rec.verified_checkout,
                    auto_checkout_at=rec.auto_checkout_at,
                    auto_checkout_reason=rec.auto_checkout_reason,
                    verified_work_minutes=rec.verified_work_minutes,
                    estimated_work_minutes=rec.estimated_work_minutes,
                    is_half_day=rec.is_half_day,
                    half_day_reason=rec.half_day_reason,
                    ambiguous_punch=rec.ambiguous_punch,
                    review_note=rec.review_note,
                    last_calculated_at=rec.last_calculated_at,
                    cloud_synced_at=now,
                    sync_version=rec.sync_version,
                )
            )
        if remote_rows:
            AttendanceRecord.objects.using(alias).bulk_create(
                remote_rows,
                update_conflicts=True,
                unique_fields=["employee", "attendance_date"],
                update_fields=[
                    "department_id",
                    "shift_id",
                    "shift_code",
                    "scheduled_in",
                    "scheduled_out",
                    "actual_in",
                    "actual_out",
                    "is_system_entry_out",
                    "work_duration_minutes",
                    "overtime_minutes",
                    "total_duration_minutes",
                    "late_by_minutes",
                    "early_by_minutes",
                    "school_late_minutes",
                    "school_early_minutes",
                    "status_code",
                    "source_status_code",
                    "detailed_status",
                    "punch_records",
                    "missed_in_punch",
                    "missed_out_punch",
                    "is_on_leave",
                    "leave_type",
                    "is_holiday",
                    "is_weekly_off",
                    "is_late",
                    "is_early_departure",
                    "is_admin_overridden",
                    "override_reason",
                    "overridden_at",
                    "source_type",
                    "last_synced_at",
                    "punctuality_status",
                    "checkout_source",
                    "verified_checkout",
                    "auto_checkout_at",
                    "auto_checkout_reason",
                    "verified_work_minutes",
                    "estimated_work_minutes",
                    "is_half_day",
                    "half_day_reason",
                    "ambiguous_punch",
                    "review_note",
                    "last_calculated_at",
                    "cloud_synced_at",
                    "sync_version",
                ],
                batch_size=300,
            )
            AttendanceRecord.objects.filter(id__in=synced_local_ids).update(cloud_synced_at=now)
        return

    if entity_type == "DEVICE_HEALTH":
        for dh in DeviceHealth.objects.select_related("device").filter(id__in=int_pks):
            rdev_id = mapper.resolve_device_id(dh.device)
            if rdev_id is None:
                continue
            DeviceHealth.objects.using(alias).update_or_create(
                device_id=rdev_id,
                defaults={
                    "is_reachable": dh.is_reachable,
                    "last_ping_at": dh.last_ping_at,
                    "last_successful_fetch_at": dh.last_successful_fetch_at,
                    "last_fetched_punch_time": dh.last_fetched_punch_time,
                    "device_clock_time": dh.device_clock_time,
                    "clock_drift_seconds": dh.clock_drift_seconds,
                    "firmware_version": dh.firmware_version,
                    "device_log_count": dh.device_log_count,
                    "device_user_count": dh.device_user_count,
                    "unmapped_user_codes_json": dh.unmapped_user_codes_json,
                    "consecutive_failures": dh.consecutive_failures,
                    "last_error": dh.last_error,
                },
            )
        return

    if entity_type == "SERVICE_HEARTBEAT":
        for hb in ServiceHeartbeat.objects.filter(id__in=int_pks):
            ServiceHeartbeat.objects.using(alias).update_or_create(
                service_name=hb.service_name,
                defaults={
                    "host_name": hb.host_name,
                    "pid": hb.pid,
                    "status": hb.status,
                    "fetch_mode": hb.fetch_mode,
                    "last_heartbeat_at": hb.last_heartbeat_at,
                    "last_device_fetch_at": hb.last_device_fetch_at,
                    "last_cloud_sync_at": hb.last_cloud_sync_at,
                    "last_auto_checkout_date": hb.last_auto_checkout_date,
                    "pending_queue_count": hb.pending_queue_count,
                    "failed_queue_count": hb.failed_queue_count,
                    "last_error": hb.last_error,
                    "meta_json": hb.meta_json,
                },
            )
        return


def process_sync_queue(
    batch_size: int | None = None,
    max_items: int = 2000,
    alias: str = "supabase",
) -> dict:
    """Process due SyncQueueItem entries in FK-safe dependency batches."""
    if not is_supabase_target_available():
        return {"ok": True, "skipped": True, "reason": "Direct Supabase target not active", "synced": 0, "failed": 0}

    policy = AttendancePolicy.get_solo()
    effective_batch = int(batch_size or getattr(policy, "sync_batch_size", 200) or 200)
    max_retries = int(getattr(policy, "max_sync_retries", 5) or 5)
    now = timezone.now()

    due_items = list(
        SyncQueueItem.objects.filter(
            status__in=[SyncQueueItem.STATUS_PENDING, SyncQueueItem.STATUS_FAILED],
            next_retry_at__lte=now,
        ).order_by("id")[:max_items]
    )
    if not due_items:
        return {"ok": True, "synced": 0, "failed": 0, "pending": SyncQueueItem.objects.filter(status__in=[SyncQueueItem.STATUS_PENDING, SyncQueueItem.STATUS_FAILED]).count()}

    due_items.sort(key=lambda item: (ENTITY_ORDER.get(item.entity_type, 999), item.id))

    # Group into homogeneous chunks of `effective_batch`
    mapper = _SupabaseFKMapper(alias=alias)
    synced_count = 0
    failed_count = 0
    last_error = ""

    # Group by entity_type preserving priority order
    groups: list[tuple[str, list[SyncQueueItem]]] = []
    cur_type = None
    cur_list: list[SyncQueueItem] = []
    for item in due_items:
        if item.entity_type != cur_type or len(cur_list) >= effective_batch:
            if cur_list:
                groups.append((cur_type, cur_list))
            cur_type = item.entity_type
            cur_list = [item]
        else:
            cur_list.append(item)
    if cur_list:
        groups.append((cur_type, cur_list))

    for etype, batch_items in groups:
        pks = [item.entity_pk for item in batch_items]
        item_ids = [item.id for item in batch_items]
        try:
            with transaction.atomic(using=alias):
                _upsert_batch_for_type(etype, pks, mapper=mapper, alias=alias)
            # Only mark SYNCED after confirmed cloud transaction commit!
            SyncQueueItem.objects.filter(id__in=item_ids).update(
                status=SyncQueueItem.STATUS_SYNCED,
                synced_at=timezone.now(),
                last_error="",
            )
            synced_count += len(batch_items)
        except Exception as exc:
            err_msg = str(exc)[:500]
            last_error = err_msg
            logger.warning("Supabase batch sync failed for %s (%s items): %s", etype, len(batch_items), err_msg)
            for qitem in batch_items:
                retries = (qitem.retry_count or 0) + 1
                backoff_secs = min(900, 10 * (2 ** min(retries, 7)))
                qitem.retry_count = retries
                qitem.last_error = err_msg
                qitem.next_retry_at = timezone.now() + timedelta(seconds=backoff_secs)
                qitem.status = (
                    SyncQueueItem.STATUS_DEAD_LETTER
                    if retries >= max_retries
                    else SyncQueueItem.STATUS_FAILED
                )
                qitem.save(update_fields=["retry_count", "last_error", "next_retry_at", "status", "updated_at"])
            failed_count += len(batch_items)

    return {
        "ok": failed_count == 0,
        "synced": synced_count,
        "failed": failed_count,
        "last_error": last_error,
        "pending": SyncQueueItem.objects.filter(
            status__in=[SyncQueueItem.STATUS_PENDING, SyncQueueItem.STATUS_FAILED]
        ).count(),
    }


def pull_cloud_changes(alias: str = "supabase") -> dict:
    """Pull versioned policy changes & cloud-admin manual overrides without causing sync loops."""
    if not is_supabase_target_available():
        return {"pulled_policy": False, "pulled_overrides": 0}

    pulled_policy = False
    pulled_overrides = 0
    local_policy = AttendancePolicy.get_solo()

    try:
        remote_policy = AttendancePolicy.objects.using(alias).filter(pk=1).first()
        if remote_policy and (remote_policy.config_version or 1) > (local_policy.config_version or 1):
            for field in [
                "school_name",
                "school_start_time",
                "school_end_time",
                "working_hours_minutes",
                "grace_late_minutes",
                "grace_early_minutes",
                "half_day_threshold_minutes",
                "absent_threshold_minutes",
                "weekly_off_days",
                "use_smartoffice_status_as_truth",
                "min_punch_pair_minutes",
                "earliest_normal_checkout_time",
                "afternoon_session_start",
                "duplicate_protection_minutes",
                "checkin_debounce_minutes",
                "checkout_debounce_minutes",
                "checkout_policy",
                "half_day_policy",
                "auto_checkout_enabled",
                "auto_checkout_time",
                "device_fetch_mode",
                "device_fetch_interval_seconds",
                "supabase_sync_interval_seconds",
                "sync_batch_size",
                "max_sync_retries",
                "report_color_mode",
                "config_version",
            ]:
                setattr(local_policy, field, getattr(remote_policy, field))
            local_policy.cloud_synced_at = timezone.now()
            local_policy.save()
            pulled_policy = True

        # Pull cloud-overridden records newer than local overrides
        remote_overrides = AttendanceRecord.objects.using(alias).select_related("employee").filter(
            is_admin_overridden=True
        )
        for rrec in remote_overrides:
            local_rec = AttendanceRecord.objects.filter(
                employee__employee_code=rrec.employee.employee_code,
                attendance_date=rrec.attendance_date,
            ).first()
            if not local_rec:
                continue
            remote_ts = rrec.overridden_at
            local_ts = local_rec.overridden_at
            if remote_ts and (not local_ts or remote_ts > local_ts) and rrec.sync_version > local_rec.sync_version:
                before = {"status_code": local_rec.status_code, "actual_in": local_rec.actual_in, "actual_out": local_rec.actual_out}
                for f in [
                    "actual_in",
                    "actual_out",
                    "status_code",
                    "detailed_status",
                    "punctuality_status",
                    "checkout_source",
                    "verified_checkout",
                    "is_half_day",
                    "is_late",
                    "is_early_departure",
                    "is_admin_overridden",
                    "override_reason",
                    "overridden_at",
                    "sync_version",
                ]:
                    setattr(local_rec, f, getattr(rrec, f))
                local_rec.cloud_synced_at = timezone.now()
                local_rec.save()
                AttendanceCorrection.objects.create(
                    attendance_record=local_rec,
                    correction_type=AttendanceCorrection.TYPE_CLOUD_SYNC,
                    before_json=before,
                    after_json={"status_code": local_rec.status_code, "actual_in": local_rec.actual_in, "actual_out": local_rec.actual_out},
                    reason=local_rec.override_reason or "Cloud manual correction",
                    source="CLOUD",
                    actor_username="cloud_admin",
                )
                pulled_overrides += 1
    except Exception as exc:
        logger.warning("pull_cloud_changes skipped: %s", exc)
        return {"pulled_policy": pulled_policy, "pulled_overrides": pulled_overrides, "error": str(exc)}

    return {"pulled_policy": pulled_policy, "pulled_overrides": pulled_overrides}


def retry_failed_queue_items() -> int:
    now = timezone.now()
    return SyncQueueItem.objects.filter(
        status__in=[SyncQueueItem.STATUS_FAILED, SyncQueueItem.STATUS_DEAD_LETTER]
    ).update(status=SyncQueueItem.STATUS_PENDING, next_retry_at=now, retry_count=0)


def reconcile_with_supabase(
    start_date: date | None = None,
    end_date: date | None = None,
    queue_missing: bool = True,
    alias: str = "supabase",
) -> dict:
    """Compare local SQLite counts & record keys against Supabase and enqueue missing records."""
    if not is_supabase_target_available():
        return {"ok": False, "error": "Local database is already pointing to Supabase or SUPABASE_DB_URL missing."}

    local_emp_count = Employee.objects.count()
    remote_emp_count = Employee.objects.using(alias).count()

    att_local_qs = AttendanceRecord.objects.all()
    att_remote_qs = AttendanceRecord.objects.using(alias).all()
    punch_local_qs = RawPunchLog.objects.all()
    punch_remote_qs = RawPunchLog.objects.using(alias).all()

    if start_date:
        att_local_qs = att_local_qs.filter(attendance_date__gte=start_date)
        att_remote_qs = att_remote_qs.filter(attendance_date__gte=start_date)
        punch_local_qs = punch_local_qs.filter(punch_time__date__gte=start_date)
        punch_remote_qs = punch_remote_qs.filter(punch_time__date__gte=start_date)
    if end_date:
        att_local_qs = att_local_qs.filter(attendance_date__lte=end_date)
        att_remote_qs = att_remote_qs.filter(attendance_date__lte=end_date)
        punch_local_qs = punch_local_qs.filter(punch_time__date__lte=end_date)
        punch_remote_qs = punch_remote_qs.filter(punch_time__date__lte=end_date)

    local_att_keys = {
        (code, d): pk
        for pk, code, d in att_local_qs.values_list("id", "employee__employee_code", "attendance_date")
    }
    remote_att_keys = set(
        att_remote_qs.values_list("employee__employee_code", "attendance_date")
    )
    missing_att_keys = [k for k in local_att_keys if k not in remote_att_keys]
    missing_att_pks = [local_att_keys[k] for k in missing_att_keys]

    local_punch_keys = {
        (uc, timezone.localtime(pt)): pk
        for pk, uc, pt in punch_local_qs.values_list("id", "user_code", "punch_time")
    }
    remote_punch_keys = {
        (uc, timezone.localtime(pt))
        for uc, pt in punch_remote_qs.values_list("user_code", "punch_time")
    }
    missing_punch_pks = [
        pk for key, pk in local_punch_keys.items() if key not in remote_punch_keys
    ]

    queued_att = 0
    queued_punches = 0
    if queue_missing:
        if Employee.objects.count() != Employee.objects.using(alias).count():
            enqueue_entities("DEPARTMENT", Department.objects.values_list("id", flat=True))
            enqueue_entities("EMPLOYEE", Employee.objects.values_list("id", flat=True))
        enqueue_entities("DEVICE", Device.objects.values_list("id", flat=True))
        queued_punches = enqueue_entities("RAW_PUNCH", missing_punch_pks)
        queued_att = enqueue_entities("ATTENDANCE_RECORD", missing_att_pks)

    return {
        "ok": True,
        "local_employees": local_emp_count,
        "supabase_employees": remote_emp_count,
        "local_attendance": len(local_att_keys),
        "supabase_attendance": len(remote_att_keys),
        "missing_attendance_in_supabase": len(missing_att_pks),
        "local_raw_punches": len(local_punch_keys),
        "supabase_raw_punches": len(remote_punch_keys),
        "missing_raw_punches_in_supabase": len(missing_punch_pks),
        "queued_attendance": queued_att,
        "queued_raw_punches": queued_punches,
    }


def sync_user_account_to_supabase(user, role: str) -> dict:
    """Mirror a local Django User + UserProfile directly to Supabase Postgres when configured."""
    if not is_supabase_target_available():
        return {"ok": True, "skipped": True}
    from django.contrib.auth import get_user_model
    from attendance.models import UserProfile

    UserModel = get_user_model()
    alias = "supabase"
    try:
        with transaction.atomic(using=alias):
            remote_user, created = UserModel.objects.using(alias).get_or_create(
                username=user.username,
                defaults={
                    "email": user.email or "",
                    "password": user.password,
                    "is_active": user.is_active,
                    "is_staff": user.is_staff,
                    "is_superuser": user.is_superuser,
                    "first_name": user.first_name or "",
                    "last_name": user.last_name or "",
                },
            )
            if not created:
                remote_user.email = user.email or ""
                remote_user.first_name = user.first_name or ""
                remote_user.password = user.password
                remote_user.is_active = user.is_active
                remote_user.is_staff = user.is_staff
                remote_user.is_superuser = user.is_superuser
                remote_user.save(
                    using=alias,
                    update_fields=["email", "first_name", "password", "is_active", "is_staff", "is_superuser"],
                )
            local_phone = ""
            try:
                local_phone = (user.profile.phone_number or "").strip()
            except Exception:
                local_phone = ""
            UserProfile.objects.using(alias).update_or_create(
                user=remote_user,
                defaults={"role": role, "phone_number": local_phone},
            )
            # Also sync TEACHER class/division assignments cleanly
            from students.models import AcademicYear, Division, SchoolClass

            local_divs = list(
                Division.objects.filter(class_teacher=user).select_related("school_class")
            )
            Division.objects.using(alias).filter(class_teacher=remote_user).update(
                class_teacher=None
            )
            for ld in local_divs:
                rc, _ = SchoolClass.objects.using(alias).get_or_create(
                    name=ld.school_class.name,
                    defaults={
                        "code": ld.school_class.code,
                        "display_order": ld.school_class.display_order,
                        "is_active": ld.school_class.is_active,
                    },
                )
                rdiv, _ = Division.objects.using(alias).get_or_create(
                    school_class=rc,
                    name=ld.name,
                    defaults={"is_active": ld.is_active},
                )
                rdiv.class_teacher = remote_user
                rdiv.save(using=alias, update_fields=["class_teacher"])
        return {"ok": True, "username": user.username, "role": role}
    except Exception as exc:
        logger.warning("Failed to mirror user '%s' to Supabase: %s", user.username, exc)
        return {"ok": False, "error": str(exc)}


def sync_students_bidirectional(alias: str = "supabase") -> dict:
    """Two-way last-writer-wins sync for AcademicYear, SchoolClass, Division, Student & Guardian mobile."""
    if not is_supabase_target_available():
        return {"ok": True, "skipped": True, "pulled": 0, "pushed": 0, "synced_students": 0}

    from students.models import (
        AcademicYear,
        Division,
        SchoolClass,
        Student,
        StudentAdditionalDetail,
        StudentEnrollment,
        StudentGuardian,
        StudentTransport,
    )

    pulled = 0
    pushed = 0
    try:
        # 1) Sync AcademicYear, SchoolClass, Division two-way by natural name keys
        local_years = {ay.name: ay for ay in AcademicYear.objects.all()}
        remote_years = {ay.name: ay for ay in AcademicYear.objects.using(alias).all()}
        for name, lay in local_years.items():
            if name not in remote_years:
                remote_years[name] = AcademicYear.objects.using(alias).create(
                    name=lay.name,
                    start_date=lay.start_date,
                    end_date=lay.end_date,
                    is_current=lay.is_current,
                    is_active=lay.is_active,
                )
        for name, ray in remote_years.items():
            if name not in local_years:
                local_years[name] = AcademicYear.objects.create(
                    name=ray.name,
                    start_date=ray.start_date,
                    end_date=ray.end_date,
                    is_current=ray.is_current,
                    is_active=ray.is_active,
                )

        local_cls = {c.name: c for c in SchoolClass.objects.all()}
        remote_cls = {c.name: c for c in SchoolClass.objects.using(alias).all()}
        for name, lc in local_cls.items():
            if name not in remote_cls:
                remote_cls[name] = SchoolClass.objects.using(alias).create(
                    name=lc.name, code=lc.code, display_order=lc.display_order, is_active=lc.is_active
                )
        for name, rc in remote_cls.items():
            if name not in local_cls:
                local_cls[name] = SchoolClass.objects.create(
                    name=rc.name, code=rc.code, display_order=rc.display_order, is_active=rc.is_active
                )

        local_divs = {(d.school_class.name, d.name): d for d in Division.objects.select_related("school_class").all()}
        remote_divs = {
            (d.school_class.name, d.name): d
            for d in Division.objects.using(alias).select_related("school_class").all()
        }
        for key, ld in local_divs.items():
            if key not in remote_divs and key[0] in remote_cls:
                remote_divs[key] = Division.objects.using(alias).create(
                    school_class=remote_cls[key[0]],
                    name=ld.name,
                    is_active=ld.is_active,
                )
        for key, rd in remote_divs.items():
            if key not in local_divs and key[0] in local_cls:
                local_divs[key] = Division.objects.create(
                    school_class=local_cls[key[0]],
                    name=rd.name,
                    is_active=rd.is_active,
                )

        # 2) Sync Student records two-way by admission_number (Last-Writer-Wins by updated_at)
        local_students = {
            s.admission_number: s
            for s in Student.objects.select_related("current_class", "division", "academic_year", "guardian").all()
        }
        remote_students = {
            s.admission_number: s
            for s in Student.objects.using(alias)
            .select_related("current_class", "division", "academic_year", "guardian")
            .all()
        }

        all_adms = sorted(set(local_students.keys()) | set(remote_students.keys()))
        for adm in all_adms:
            ls = local_students.get(adm)
            rs = remote_students.get(adm)

            if ls is None and rs is not None:
                l_cls = local_cls.get(rs.current_class.name) if rs.current_class else None
                l_div = (
                    local_divs.get((rs.current_class.name, rs.division.name))
                    if (rs.current_class and rs.division)
                    else None
                )
                l_yr = local_years.get(rs.academic_year.name) if rs.academic_year else None
                rg = getattr(rs, "guardian", None)
                ls = Student.objects.create(
                    admission_number=rs.admission_number,
                    full_name=rs.full_name,
                    gender=rs.gender or "",
                    current_class=l_cls,
                    division=l_div,
                    roll_number=rs.roll_number or "",
                    academic_year=l_yr,
                    whatsapp_number=rs.whatsapp_number or "",
                    whatsapp_consent=bool(rs.whatsapp_consent),
                    status=rs.status,
                )
                StudentGuardian.objects.create(
                    student=ls,
                    fathers_name=rg.fathers_name if rg else "",
                    guardian_mobile_no=(rg.primary_mobile() if rg else "") or rs.whatsapp_number or "",
                )
                StudentAdditionalDetail.objects.create(student=ls)
                StudentTransport.objects.create(student=ls)
                if l_yr:
                    StudentEnrollment.objects.create(
                        student=ls,
                        academic_year=l_yr,
                        school_class=l_cls,
                        division=l_div,
                        roll_number=ls.roll_number,
                        status=StudentEnrollment.STATUS_ENROLLED,
                        is_current=True,
                    )
                if rs.updated_at:
                    Student.objects.filter(pk=ls.pk).update(updated_at=rs.updated_at)
                pulled += 1
                continue

            if rs is None and ls is not None:
                r_cls = remote_cls.get(ls.current_class.name) if ls.current_class else None
                r_div = (
                    remote_divs.get((ls.current_class.name, ls.division.name))
                    if (ls.current_class and ls.division)
                    else None
                )
                r_yr = remote_years.get(ls.academic_year.name) if ls.academic_year else None
                lg = getattr(ls, "guardian", None)
                rs = Student.objects.using(alias).create(
                    admission_number=ls.admission_number,
                    full_name=ls.full_name,
                    gender=ls.gender or "",
                    current_class=r_cls,
                    division=r_div,
                    roll_number=ls.roll_number or "",
                    academic_year=r_yr,
                    whatsapp_number=ls.whatsapp_number or "",
                    whatsapp_consent=bool(ls.whatsapp_consent),
                    status=ls.status,
                )
                StudentGuardian.objects.using(alias).create(
                    student=rs,
                    fathers_name=lg.fathers_name if lg else "",
                    guardian_mobile_no=(lg.primary_mobile() if lg else "") or ls.whatsapp_number or "",
                )
                if ls.updated_at:
                    Student.objects.using(alias).filter(pk=rs.pk).update(updated_at=ls.updated_at)
                pushed += 1
                continue

            # Present in both: check if core fields differ and resolve by updated_at
            l_cls_name = ls.current_class.name if ls.current_class else ""
            r_cls_name = rs.current_class.name if rs.current_class else ""
            l_div_name = ls.division.name if ls.division else ""
            r_div_name = rs.division.name if rs.division else ""
            l_yr_name = ls.academic_year.name if ls.academic_year else ""
            r_yr_name = rs.academic_year.name if rs.academic_year else ""
            lg = getattr(ls, "guardian", None)
            rg = getattr(rs, "guardian", None)
            l_mob = (lg.guardian_mobile_no if lg else "") or ""
            r_mob = (rg.guardian_mobile_no if rg else "") or ""

            differs = (
                ls.full_name != rs.full_name
                or l_cls_name != r_cls_name
                or l_div_name != r_div_name
                or (ls.roll_number or "") != (rs.roll_number or "")
                or l_yr_name != r_yr_name
                or ls.status != rs.status
                or (ls.whatsapp_number or "") != (rs.whatsapp_number or "")
                or bool(ls.whatsapp_consent) != bool(rs.whatsapp_consent)
                or (ls.gender or "") != (rs.gender or "")
                or l_mob != r_mob
            )
            if not differs:
                continue

            l_ts = ls.updated_at
            r_ts = rs.updated_at
            if r_ts and (not l_ts or r_ts > l_ts):
                l_cls_obj = local_cls.get(r_cls_name) if r_cls_name else None
                l_div_obj = local_divs.get((r_cls_name, r_div_name)) if (r_cls_name and r_div_name) else None
                l_yr_obj = local_years.get(r_yr_name) if r_yr_name else None
                ls.full_name = rs.full_name
                ls.gender = rs.gender or ""
                ls.current_class = l_cls_obj
                ls.division = l_div_obj
                ls.roll_number = rs.roll_number or ""
                ls.academic_year = l_yr_obj
                ls.whatsapp_number = rs.whatsapp_number or ""
                ls.whatsapp_consent = bool(rs.whatsapp_consent)
                ls.status = rs.status
                ls.save(
                    update_fields=[
                        "full_name",
                        "gender",
                        "current_class",
                        "division",
                        "roll_number",
                        "academic_year",
                        "whatsapp_number",
                        "whatsapp_consent",
                        "status",
                        "updated_at",
                    ]
                )
                Student.objects.filter(pk=ls.pk).update(updated_at=r_ts)
                if rg:
                    lg_obj, _ = StudentGuardian.objects.get_or_create(student=ls)
                    lg_obj.fathers_name = rg.fathers_name or lg_obj.fathers_name
                    lg_obj.guardian_mobile_no = rg.guardian_mobile_no or ls.whatsapp_number or lg_obj.guardian_mobile_no
                    lg_obj.save()
                pulled += 1
            else:
                r_cls_obj = remote_cls.get(l_cls_name) if l_cls_name else None
                r_div_obj = remote_divs.get((l_cls_name, l_div_name)) if (l_cls_name and l_div_name) else None
                r_yr_obj = remote_years.get(l_yr_name) if l_yr_name else None
                rs.full_name = ls.full_name
                rs.gender = ls.gender or ""
                rs.current_class = r_cls_obj
                rs.division = r_div_obj
                rs.roll_number = ls.roll_number or ""
                rs.academic_year = r_yr_obj
                rs.whatsapp_number = ls.whatsapp_number or ""
                rs.whatsapp_consent = bool(ls.whatsapp_consent)
                rs.status = ls.status
                rs.save(
                    using=alias,
                    update_fields=[
                        "full_name",
                        "gender",
                        "current_class",
                        "division",
                        "roll_number",
                        "academic_year",
                        "whatsapp_number",
                        "whatsapp_consent",
                        "status",
                        "updated_at",
                    ],
                )
                if l_ts:
                    Student.objects.using(alias).filter(pk=rs.pk).update(updated_at=l_ts)
                if lg:
                    rg_obj, _ = StudentGuardian.objects.using(alias).get_or_create(student=rs)
                    rg_obj.fathers_name = lg.fathers_name or rg_obj.fathers_name
                    rg_obj.guardian_mobile_no = lg.guardian_mobile_no or ls.whatsapp_number or rg_obj.guardian_mobile_no
                    rg_obj.save(using=alias)
                pushed += 1

        return {
            "ok": True,
            "pulled": pulled,
            "pushed": pushed,
            "synced_students": pulled + pushed,
            "mode": "BIDIRECTIONAL_500MB_SAFE",
        }
    except Exception as exc:
        logger.warning("Bidirectional student cloud sync failed: %s", exc)
        return {"ok": False, "pulled": pulled, "pushed": pushed, "error": str(exc)}


def sync_lightweight_students_to_supabase() -> dict:
    """Backward-compatible wrapper performing bidirectional lightweight student sync with Supabase."""
    return sync_students_bidirectional(alias="supabase")


def sync_student_attendance_bidirectional(days_back: int = 7, alias: str = "supabase") -> dict:
    """Two-way last-writer-wins live sync of StudentAttendance between local SQLite and Supabase."""
    if not is_supabase_target_available():
        return {"ok": True, "skipped": True, "pulled": 0, "pushed": 0}

    from students.models import Division, SchoolClass, Student, StudentAttendance

    cutoff = timezone.localdate() - timedelta(days=max(1, int(days_back or 7)))
    pulled = 0
    pushed = 0
    stu_sync = {"pulled": 0, "pushed": 0}
    try:
        # 0) Ensure newly added/updated students & classes exist on both sides before syncing attendance
        stu_sync = sync_students_bidirectional(alias=alias)

        local_students_by_adm = {
            s.admission_number: s
            for s in Student.objects.select_related("current_class", "division").all()
        }
        local_cls_by_name = {c.name: c for c in SchoolClass.objects.all()}
        local_div_by_key = {
            (d.school_class.name, d.name): d
            for d in Division.objects.select_related("school_class").all()
        }

        # 1) Pull newer cloud marks (including ABSENT <-> PRESENT updates from teachers on web/Vercel)
        remote_qs = (
            StudentAttendance.objects.using(alias)
            .select_related("student", "school_class", "division")
            .filter(attendance_date__gte=cutoff)
        )
        remote_rows = list(remote_qs)
        local_att_map = {
            (r.student.admission_number, r.attendance_date): r
            for r in StudentAttendance.objects.select_related("student").filter(attendance_date__gte=cutoff)
        }

        for rrec in remote_rows:
            adm = rrec.student.admission_number if rrec.student else ""
            lstu = local_students_by_adm.get(adm)
            if not lstu:
                continue
            lrec = local_att_map.get((adm, rrec.attendance_date))
            r_ts = rrec.updated_at
            l_ts = lrec.updated_at if lrec else None
            if lrec is None or (r_ts and (not l_ts or r_ts > l_ts)):
                l_cls = local_cls_by_name.get(rrec.school_class.name) if rrec.school_class else lstu.current_class
                l_div = (
                    local_div_by_key.get((rrec.school_class.name, rrec.division.name))
                    if (rrec.school_class and rrec.division)
                    else lstu.division
                )
                if lrec is None:
                    lrec = StudentAttendance.objects.create(
                        student=lstu,
                        attendance_date=rrec.attendance_date,
                        school_class=l_cls,
                        division=l_div,
                        status=rrec.status,
                        remarks=rrec.remarks or "",
                        marked_by_username=rrec.marked_by_username or "",
                        whatsapp_queued=bool(rrec.whatsapp_queued),
                    )
                else:
                    lrec.school_class = l_cls
                    lrec.division = l_div
                    lrec.status = rrec.status
                    lrec.remarks = rrec.remarks or ""
                    lrec.marked_by_username = rrec.marked_by_username or ""
                    lrec.whatsapp_queued = bool(lrec.whatsapp_queued or rrec.whatsapp_queued)
                    lrec.save(
                        update_fields=[
                            "school_class",
                            "division",
                            "status",
                            "remarks",
                            "marked_by_username",
                            "whatsapp_queued",
                            "updated_at",
                        ]
                    )
                if r_ts:
                    StudentAttendance.objects.filter(pk=lrec.pk).update(updated_at=r_ts)
                    lrec.updated_at = r_ts
                local_att_map[(adm, rrec.attendance_date)] = lrec
                pulled += 1

        # 2) Push newer local marks up to Supabase
        remote_students_by_adm = {s.admission_number: s for s in Student.objects.using(alias).all()}
        missing_students = [
            adm for (adm, _dt) in local_att_map.keys() if adm and adm not in remote_students_by_adm
        ]
        if missing_students:
            sync_lightweight_students_to_supabase()
            remote_students_by_adm = {s.admission_number: s for s in Student.objects.using(alias).all()}

        remote_cls_by_name = {c.name: c for c in SchoolClass.objects.using(alias).all()}
        remote_div_by_key = {
            (d.school_class.name, d.name): d
            for d in Division.objects.using(alias).select_related("school_class").all()
        }
        remote_att_map = {
            (r.student.admission_number, r.attendance_date): r
            for r in StudentAttendance.objects.using(alias)
            .select_related("student")
            .filter(attendance_date__gte=cutoff)
        }

        for (adm, att_date), lrec in local_att_map.items():
            rstu = remote_students_by_adm.get(adm)
            if not rstu:
                continue
            rrec = remote_att_map.get((adm, att_date))
            l_ts = lrec.updated_at
            r_ts = rrec.updated_at if rrec else None
            needs_push = (
                rrec is None
                or (l_ts and (not r_ts or l_ts > r_ts))
                or (bool(lrec.whatsapp_queued) and not bool(rrec.whatsapp_queued))
            )
            if not needs_push:
                continue
            r_cls = remote_cls_by_name.get(lrec.school_class.name) if lrec.school_class else rstu.current_class
            r_div = (
                remote_div_by_key.get((lrec.school_class.name, lrec.division.name))
                if (lrec.school_class and lrec.division)
                else rstu.division
            )
            if rrec is None:
                rrec = StudentAttendance.objects.using(alias).create(
                    student=rstu,
                    attendance_date=att_date,
                    school_class=r_cls,
                    division=r_div,
                    status=lrec.status,
                    remarks=lrec.remarks or "",
                    marked_by_username=lrec.marked_by_username or "",
                    whatsapp_queued=bool(lrec.whatsapp_queued),
                )
            else:
                rrec.school_class = r_cls
                rrec.division = r_div
                rrec.status = lrec.status
                rrec.remarks = lrec.remarks or ""
                rrec.marked_by_username = lrec.marked_by_username or ""
                rrec.whatsapp_queued = bool(lrec.whatsapp_queued or rrec.whatsapp_queued)
                rrec.save(
                    using=alias,
                    update_fields=[
                        "school_class",
                        "division",
                        "status",
                        "remarks",
                        "marked_by_username",
                        "whatsapp_queued",
                        "updated_at",
                    ],
                )
            if l_ts:
                StudentAttendance.objects.using(alias).filter(pk=rrec.pk).update(updated_at=l_ts)
            pushed += 1

        return {
            "ok": True,
            "pulled": pulled,
            "pushed": pushed,
            "students_pulled": stu_sync.get("pulled", 0),
            "students_pushed": stu_sync.get("pushed", 0),
        }
    except Exception as exc:
        logger.warning("Student attendance cloud sync error: %s", exc)
        return {"ok": False, "pulled": pulled, "pushed": pushed, "error": str(exc)}


def get_supabase_storage_status() -> dict:
    """Measure Supabase PostgreSQL database size vs 500 MB free-tier storage limit."""
    alias = "supabase" if "supabase" in connections.databases else "default"
    engine = connections.databases.get(alias, {}).get("ENGINE", "")
    if "postgresql" not in engine:
        return {
            "ok": True,
            "configured": False,
            "limit_mb": 500.0,
            "used_mb": 0.0,
            "percent_used": 0.0,
            "message": "Local database mode (full 41-column data stored locally).",
        }
    try:
        with connections[alias].cursor() as cur:
            cur.execute("SELECT pg_database_size(current_database())")
            total_bytes = int(cur.fetchone()[0] or 0)
            cur.execute(
                """
                SELECT relname, pg_total_relation_size(relid)
                FROM pg_catalog.pg_statio_user_tables
                ORDER BY pg_total_relation_size(relid) DESC
                LIMIT 10
                """
            )
            top_tables = [
                {"table": row[0], "mb": round(int(row[1] or 0) / (1024 * 1024), 3)}
                for row in cur.fetchall()
            ]
        used_mb = round(total_bytes / (1024 * 1024), 2)
        return {
            "ok": True,
            "configured": True,
            "limit_mb": 500.0,
            "used_mb": used_mb,
            "percent_used": round((used_mb / 500.0) * 100.0, 2),
            "top_tables": top_tables,
        }
    except Exception as exc:
        return {"ok": False, "configured": True, "limit_mb": 500.0, "error": str(exc)}


def delete_user_account_from_supabase(username: str) -> dict:
    """Remove a deleted user account from Supabase Postgres when configured."""
    if not is_supabase_target_available():
        return {"ok": True, "skipped": True}
    from django.contrib.auth import get_user_model

    UserModel = get_user_model()
    try:
        UserModel.objects.using("supabase").filter(username=username, is_superuser=False).delete()
        return {"ok": True}
    except Exception as exc:
        logger.warning("Failed to delete user '%s' from Supabase: %s", username, exc)
        return {"ok": False, "error": str(exc)}
