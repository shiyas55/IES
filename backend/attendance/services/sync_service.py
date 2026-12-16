"""Idempotent synchronization service for SmartOffice.mdb and Excel reports."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from django.db import transaction
from django.utils import timezone

from attendance.models import (
    AttendancePolicy,
    AttendanceRecord,
    Department,
    Device,
    Employee,
    Holiday,
    LeaveRecord,
    RawPunchLog,
    Shift,
    SyncLog,
)
from attendance.services.cloud_sync_service import enqueue_all_unsynced, enqueue_entities
from attendance.services.rules_engine import (
    apply_policy_to_record,
    build_raw_punch_map,
    is_weekly_off_date,
)
from integrations.essl_device import fetch_from_essl_device
from integrations.excel_importer import parse_detailed_attendance_excel
from integrations.smartoffice_reader import (
    probe_smartoffice_status,
    read_smartoffice_snapshot,
)

logger = logging.getLogger(__name__)


def _parse_iso_dt(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return timezone.make_aware(value) if timezone.is_naive(value) else value
    text = str(value).strip()
    try:
        dt = datetime.fromisoformat(text)
        return timezone.make_aware(dt) if timezone.is_naive(dt) else dt
    except ValueError:
        return None


def _parse_iso_date(value: Any) -> date | None:
    dt = _parse_iso_dt(value)
    return dt.date() if dt else None


def _int_val(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def process_raw_punches_to_records(
    affected_dates: list[date] | set[date] | None = None,
    employee_ids: list[int] | set[int] | None = None,
    policy: AttendancePolicy | None = None,
) -> dict:
    """Evaluate RawPunchLog events into AttendanceRecord using the deterministic rules engine."""
    policy = policy or AttendancePolicy.get_solo()
    target_dates = sorted({d for d in (affected_dates or [timezone.localdate()])})
    if not target_dates:
        return {"created": 0, "updated": 0, "touched_ids": []}

    holiday_dates = set(Holiday.objects.values_list("holiday_date", flat=True))
    leave_map = {
        (lr.employee_id, lr.leave_date): lr
        for lr in LeaveRecord.objects.filter(
            status=LeaveRecord.STATUS_APPROVED,
            leave_date__in=target_dates,
        )
    }
    emp_qs = Employee.objects.select_related("department").filter(is_active=True)
    if employee_ids:
        # Still create/update records for active employees on target dates if specific emp_ids given
        pass
    active_emps = list(emp_qs)
    punch_map = build_raw_punch_map(
        start_date=min(target_dates),
        end_date=max(target_dates),
        include_objects=True,
    )

    created = 0
    updated = 0
    touched_ids: list[int] = []
    now_ts = timezone.now()

    for target_d in target_dates:
        is_hol_day = target_d in holiday_dates
        is_wo_day = is_weekly_off_date(target_d, policy)
        for emp in active_emps:
            raw_objs = punch_map.get((emp.id, target_d), [])
            approved_leave = leave_map.get((emp.id, target_d))
            existing = AttendanceRecord.objects.filter(
                employee=emp, attendance_date=target_d
            ).first()

            if existing:
                if existing.is_admin_overridden:
                    continue
                if raw_objs:
                    apply_policy_to_record(
                        existing,
                        policy,
                        holiday_dates=holiday_dates,
                        approved_leave=approved_leave,
                        raw_times=raw_objs,
                    )
                    existing.last_synced_at = now_ts
                    existing.sync_version = (existing.sync_version or 1) + 1
                    existing.save()
                    updated += 1
                    touched_ids.append(existing.id)
                continue

            # Create AttendanceRecord when no record exists yet for this date
            base_status = AttendanceRecord.STATUS_ABSENT
            det = "Absent"
            if is_hol_day:
                base_status = AttendanceRecord.STATUS_HOLIDAY
                det = "Holiday"
            elif approved_leave is not None:
                base_status = AttendanceRecord.STATUS_LEAVE
                det = f"On Leave ({approved_leave.leave_type})"
            elif is_wo_day and not raw_objs:
                base_status = AttendanceRecord.STATUS_WEEKLY_OFF
                det = "Weekly Off"

            rec = AttendanceRecord(
                employee=emp,
                attendance_date=target_d,
                department=emp.department,
                shift_code="ESSL" if raw_objs else "LIVE",
                scheduled_in=policy.school_start_time,
                scheduled_out=policy.school_end_time,
                actual_in="00:00",
                actual_out="00:00",
                status_code=base_status,
                source_status_code="",
                detailed_status=det,
                is_on_leave=approved_leave is not None,
                leave_type=approved_leave.leave_type if approved_leave else "",
                is_holiday=is_hol_day,
                is_weekly_off=is_wo_day,
                source_type=AttendanceRecord.SOURCE_ESSL_DIRECT,
                last_synced_at=now_ts,
            )
            if raw_objs:
                apply_policy_to_record(
                    rec,
                    policy,
                    holiday_dates=holiday_dates,
                    approved_leave=approved_leave,
                    raw_times=raw_objs,
                )
            else:
                apply_policy_to_record(
                    rec,
                    policy,
                    holiday_dates=holiday_dates,
                    approved_leave=approved_leave,
                    raw_times=None,
                )
            rec.save()
            created += 1
            touched_ids.append(rec.id)

    enqueue_entities("ATTENDANCE_RECORD", touched_ids)
    return {"created": created, "updated": updated, "touched_ids": touched_ids}


def sync_from_essl_direct(full_history: bool = False) -> SyncLog:
    """Fetch punches directly from eSSL device over TCP/IP, compute attendance, and enqueue cloud sync."""
    policy = AttendancePolicy.get_solo()
    sync_log = SyncLog.objects.create(
        source=AttendanceRecord.SOURCE_ESSL_DIRECT,
        mode=SyncLog.MODE_LIVE_DB,
        status=SyncLog.STATUS_SUCCESS,
    )
    try:
        res = fetch_from_essl_device(full_history=full_history)
        affected_dates = set(res.get("affected_dates") or [])
        affected_dates.add(timezone.localdate())
        proc = process_raw_punches_to_records(
            affected_dates=affected_dates,
            employee_ids=res.get("affected_employee_ids") or None,
            policy=policy,
        )
        # Queue devices, un-synced raw punches, and device health
        enqueue_entities("DEVICE", list(Device.objects.values_list("id", flat=True)))
        enqueue_entities(
            "RAW_PUNCH",
            list(RawPunchLog.objects.exclude(sync_status="SYNCED").values_list("id", flat=True)[:2000]),
        )

        sync_log.records_fetched = res.get("incremental_candidates", 0)
        sync_log.raw_punches_imported = res.get("inserted_count", 0)
        sync_log.records_created = proc["created"]
        sync_log.records_updated = proc["updated"]
        sync_log.details_json = {
            "serial_number": res.get("serial_number"),
            "device_total_logs": res.get("device_total_logs"),
            "clock_drift_seconds": res.get("clock_drift_seconds"),
            "unmapped_user_codes": res.get("unmapped_user_codes", []),
            "affected_dates": [str(d) for d in sorted(affected_dates)],
        }
        sync_log.finished_at = timezone.now()
        sync_log.save()
        return sync_log
    except Exception as exc:
        logger.warning("Direct eSSL sync failed: %s", exc)
        sync_log.status = SyncLog.STATUS_FAILED
        sync_log.error_message = str(exc)[:1000]
        sync_log.finished_at = timezone.now()
        sync_log.save()
        return sync_log


def sync_from_smartoffice(
    mdb_path: str | None = None,
    since_date: date | None = None,
    full_history: bool = False,
) -> SyncLog:
    """Read SmartOffice.mdb safely via snapshot and upsert into Django SQLite DB."""
    policy = AttendancePolicy.get_solo()
    target_mdb = mdb_path or policy.smartoffice_mdb_path
    sync_log = SyncLog.objects.create(
        source=AttendanceRecord.SOURCE_SMARTOFFICE,
        mode=SyncLog.MODE_LIVE_DB,
        status=SyncLog.STATUS_SUCCESS,
    )

    try:
        probe = probe_smartoffice_status(target_mdb)
        if not probe["reachable"]:
            sync_log.mode = SyncLog.MODE_IMPORT
            sync_log.status = SyncLog.STATUS_FAILED
            sync_log.error_message = probe.get("error") or "SmartOffice.mdb not reachable."
            sync_log.finished_at = timezone.now()
            sync_log.save()
            return sync_log

        if not full_history and since_date is None:
            latest_rec = AttendanceRecord.objects.order_by("-attendance_date").first()
            if latest_rec:
                # Re-scan a 7-day rolling window so late SmartOffice recalculations are picked up.
                since_date = latest_rec.attendance_date - timedelta(days=7)

        snap = read_smartoffice_snapshot(
            mdb_path=target_mdb,
            since_date=since_date,
            include_raw_punches=True,
        )

        with transaction.atomic():
            dept_by_source_id: dict[int, Department] = {}
            for row in snap.departments:
                src_id = _int_val(row.get("DepartmentId"))
                name = (row.get("DepartmentFName") or row.get("DepartmentSName") or f"Dept-{src_id}").strip()
                dept, _ = Department.objects.update_or_create(
                    source_id=src_id,
                    defaults={
                        "name": name,
                        "short_name": (row.get("DepartmentSName") or name)[:50],
                        "description": (row.get("Description") or "")[:255],
                        "is_active": _int_val(row.get("RecordStatus"), 1) == 1,
                    },
                )
                dept_by_source_id[src_id] = dept

            shift_by_source_id: dict[int, Shift] = {}
            for row in snap.shifts:
                src_id = _int_val(row.get("ShiftId"))
                code = (row.get("ShiftCode") or f"S{src_id}").strip()
                shift, _ = Shift.objects.update_or_create(
                    code=code,
                    defaults={
                        "source_id": src_id,
                        "name": (row.get("ShiftName") or code)[:100],
                        "begin_time": (row.get("BeginTime") or "00:00")[:16],
                        "end_time": (row.get("EndTime") or "00:00")[:16],
                        "duration_minutes": _int_val(row.get("ShiftDuration"), 0),
                        "grace_minutes": _int_val(row.get("GraceTime"), 0),
                        "is_active": _int_val(row.get("RecordStatus"), 1) == 1,
                    },
                )
                shift_by_source_id[src_id] = shift

            device_by_source_id: dict[int, Device] = {}
            for row in snap.devices:
                src_id = _int_val(row.get("DeviceId"))
                ip_addr = (row.get("IpAddress") or "").strip().strip("'")
                dev, _ = Device.objects.update_or_create(
                    source_id=src_id,
                    defaults={
                        "name": (row.get("DeviceFName") or f"Device-{src_id}")[:150],
                        "short_name": (row.get("DeviceSName") or "")[:100],
                        "serial_number": (row.get("SerialNumber") or "")[:100],
                        "ip_address": ip_addr[:64],
                        "connection_type": (row.get("ConnectionType") or "")[:64],
                        "device_direction": (row.get("DeviceDirection") or "")[:64],
                        "is_real_time": bool(row.get("IsRealTime")),
                        "is_virtual": src_id <= 5 and not (row.get("SerialNumber") or "").isdigit(),
                        "last_log_download_at": _parse_iso_dt(row.get("LastLogDownloadDate")),
                        "user_count": _int_val(row.get("UserCount"), 0),
                        "fp_count": _int_val(row.get("FPCount"), 0),
                        "att_logs_count": _int_val(row.get("AttLogsCount"), 0),
                    },
                )
                device_by_source_id[src_id] = dev

            emp_by_source_id: dict[int, Employee] = {}
            emp_by_device_code: dict[str, Employee] = {}
            default_dept = dept_by_source_id.get(1) or Department.objects.first()
            if default_dept is None:
                default_dept = Department.objects.create(name="Teaching", short_name="Teaching")

            # Process inactive/deleted records first so recycled numeric codes are freed before active rows.
            ordered_emp_rows = sorted(
                snap.employees,
                key=lambda r: (1 if _int_val(r.get("RecordStatus"), 0) == 1 else 0, _int_val(r.get("EmployeeId"))),
            )
            changed_emp_ids: list[int] = []

            for row in ordered_emp_rows:
                src_emp_id = _int_val(row.get("EmployeeId"))
                rec_status = _int_val(row.get("RecordStatus"), 0)
                emp_code = str(row.get("EmployeeCode") or src_emp_id).strip()
                dev_code = str(row.get("EmployeeCodeInDevice") or emp_code).strip()
                dept = dept_by_source_id.get(_int_val(row.get("DepartmentId"))) or default_dept
                doj_val = _parse_iso_date(row.get("DOJ"))
                if doj_val and doj_val.year <= 1900:
                    doj_val = None

                emp = Employee.objects.filter(source_employee_id=src_emp_id).first()
                if emp is None:
                    emp = Employee.objects.filter(employee_code=emp_code, source_employee_id__isnull=True).first()
                if emp is None and rec_status == 1:
                    emp = Employee.objects.filter(employee_code=emp_code).first()

                target_code = emp_code[:50]
                conflict_qs = Employee.objects.filter(employee_code=target_code)
                if emp is not None:
                    conflict_qs = conflict_qs.exclude(pk=emp.pk)
                if conflict_qs.exists():
                    target_code = f"{emp_code}_id{src_emp_id}"[:50]

                defaults_emp = {
                    "source_employee_id": src_emp_id,
                    "employee_code": target_code,
                    "device_code": dev_code[:50],
                    "full_name": (row.get("EmployeeName") or emp_code).strip()[:150],
                    "department": dept,
                    "designation": (row.get("Designation") or "").strip()[:100],
                    "employment_type": (row.get("EmployementType") or "").strip()[:100],
                    "gender": (row.get("Gender") or "").strip()[:32],
                    "date_of_joining": doj_val,
                    "status": (row.get("Status") or "Working").strip()[:50],
                    "is_active": rec_status == 1,
                }
                if emp is not None:
                    dirty = any(
                        getattr(emp, k) != v
                        for k, v in defaults_emp.items()
                        if k != "department"
                    ) or emp.department_id != dept.id
                    if dirty:
                        for k, v in defaults_emp.items():
                            setattr(emp, k, v)
                        emp.save()
                        changed_emp_ids.append(emp.id)
                else:
                    emp = Employee.objects.create(**defaults_emp)
                    changed_emp_ids.append(emp.id)

                emp_by_source_id[src_emp_id] = emp
                if rec_status == 1 and dev_code:
                    emp_by_device_code[dev_code] = emp

            # Holidays from SmartOffice
            for hrow in snap.holidays:
                h_date = _parse_iso_date(hrow.get("HolidayDate"))
                if h_date and _int_val(hrow.get("RecordStatus"), 1) == 1:
                    Holiday.objects.update_or_create(
                        holiday_date=h_date,
                        defaults={
                            "name": (hrow.get("HolidayName") or "Holiday")[:150],
                            "holiday_type": (hrow.get("HolidayType") or "Holiday")[:64],
                            "description": (hrow.get("Description") or "")[:255],
                        },
                    )

            # Idempotent raw punch upsert FIRST so last-punch resolution sees all raw punches
            raw_inserted = 0
            existing_keys = set(
                RawPunchLog.objects.values_list("user_code", "punch_time", "device_id")
            )
            new_punches: list[RawPunchLog] = []
            for prow in snap.device_logs:
                user_code = str(prow.get("UserId") or "").strip()
                punch_dt = _parse_iso_dt(prow.get("LogDate"))
                if not user_code or punch_dt is None:
                    continue
                dev = device_by_source_id.get(_int_val(prow.get("DeviceId")))
                dev_pk = dev.id if dev else None
                key = (user_code, punch_dt, dev_pk)
                if key in existing_keys:
                    continue
                existing_keys.add(key)
                new_punches.append(
                    RawPunchLog(
                        source_table=(prow.get("SourceTable") or "")[:64],
                        source_log_id=_int_val(prow.get("DeviceLogId")),
                        device=dev,
                        employee=emp_by_device_code.get(user_code),
                        user_code=user_code,
                        punch_time=punch_dt,
                        direction=(prow.get("Direction") or "in")[:32],
                        verification_mode=str(prow.get("VerificationMode") or "")[:32],
                        download_time=_parse_iso_dt(prow.get("DownloadDate")),
                    )
                )
            if new_punches:
                RawPunchLog.objects.bulk_create(new_punches, ignore_conflicts=True)
                raw_inserted = len(new_punches)

            punch_map = build_raw_punch_map(start_date=since_date)
            holiday_dates = set(Holiday.objects.values_list("holiday_date", flat=True))
            leave_map = {
                (lr.employee_id, lr.leave_date): lr
                for lr in LeaveRecord.objects.filter(status=LeaveRecord.STATUS_APPROVED)
            }

            created_count = 0
            updated_count = 0
            failed_count = 0
            covered_pairs: set[tuple[int, date]] = set()

            for arow in snap.attendance_logs:
                src_emp_id = _int_val(arow.get("EmployeeId"))
                emp = emp_by_source_id.get(src_emp_id)
                att_date = _parse_iso_date(arow.get("AttendanceDate"))
                if emp is None or att_date is None:
                    failed_count += 1
                    continue
                covered_pairs.add((emp.id, att_date))

                shift = shift_by_source_id.get(_int_val(arow.get("ShiftId")))
                in_time = (arow.get("InTime") or "00:00").strip()
                out_time = (arow.get("OutTime") or "00:00").strip()
                is_se = "(SE)" in out_time.upper()
                src_status = (arow.get("StatusCode") or "A").strip()

                existing = AttendanceRecord.objects.filter(
                    employee=emp, attendance_date=att_date
                ).first()

                defaults_data = {
                    "department": emp.department,
                    "shift": shift,
                    "shift_code": shift.code if shift else "NA",
                    "scheduled_in": shift.begin_time if shift else "00:00",
                    "scheduled_out": shift.end_time if shift else "00:00",
                    "actual_in": in_time,
                    "actual_out": out_time,
                    "is_system_entry_out": is_se,
                    "work_duration_minutes": _int_val(arow.get("Duration"), 0),
                    "overtime_minutes": _int_val(arow.get("OverTime"), 0),
                    "total_duration_minutes": _int_val(arow.get("TotalDuration"), 0),
                    "late_by_minutes": _int_val(arow.get("LateBy"), 0),
                    "early_by_minutes": _int_val(arow.get("EarlyBy"), 0),
                    "source_status_code": src_status,
                    "detailed_status": (arow.get("DetailedStatus") or "")[:150],
                    "punch_records": (arow.get("PunchRecords") or "").strip(),
                    "missed_in_punch": bool(arow.get("MissedInPunch")),
                    "missed_out_punch": bool(arow.get("MissedOutPunch")) or is_se,
                    "is_on_leave": bool(arow.get("IsOnLeave")),
                    "leave_type": (arow.get("LeaveType") or "")[:50],
                    "is_holiday": _int_val(arow.get("Holiday"), 0) == 1,
                    "is_weekly_off": _int_val(arow.get("WeeklyOff"), 0) == 1 or src_status == "WO",
                    "source_type": AttendanceRecord.SOURCE_SMARTOFFICE,
                    "source_attendance_log_id": _int_val(arow.get("AttendanceLogId")),
                    "last_synced_at": timezone.now(),
                }

                raw_times = punch_map.get((emp.id, att_date))
                if existing:
                    if not existing.is_admin_overridden:
                        for k, v in defaults_data.items():
                            setattr(existing, k, v)
                        apply_policy_to_record(
                            existing,
                            policy,
                            holiday_dates=holiday_dates,
                            approved_leave=leave_map.get((emp.id, att_date)),
                            raw_times=raw_times,
                        )
                        existing.save()
                        updated_count += 1
                else:
                    rec = AttendanceRecord(
                        employee=emp,
                        attendance_date=att_date,
                        status_code=src_status,
                        **defaults_data,
                    )
                    apply_policy_to_record(
                        rec,
                        policy,
                        holiday_dates=holiday_dates,
                        approved_leave=leave_map.get((emp.id, att_date)),
                        raw_times=raw_times,
                    )
                    rec.save()
                    created_count += 1

            # Synthesize daily records for dates with raw device punches where SmartOffice AttendanceLogs has not yet generated rows (e.g., today)
            raw_dates = sorted({d for (_, d) in punch_map.keys()})
            active_employees = list(
                Employee.objects.filter(is_active=True).select_related("department")
            )
            min_pair_mins = max(1, int(getattr(policy, "min_punch_pair_minutes", 30) or 30))
            for raw_d in raw_dates:
                is_wo_day = is_weekly_off_date(raw_d, policy)
                is_hol_day = raw_d in holiday_dates
                for emp in active_employees:
                    if (emp.id, raw_d) in covered_pairs:
                        continue
                    raw_times = punch_map.get((emp.id, raw_d), [])
                    local_times = sorted(timezone.localtime(t) for t in raw_times)
                    approved_leave = leave_map.get((emp.id, raw_d))

                    if not local_times:
                        if is_hol_day:
                            calc_status = AttendanceRecord.STATUS_HOLIDAY
                            det = "Holiday"
                        elif approved_leave is not None:
                            calc_status = AttendanceRecord.STATUS_LEAVE
                            det = f"On Leave ({approved_leave.leave_type})"
                        elif is_wo_day:
                            calc_status = AttendanceRecord.STATUS_WEEKLY_OFF
                            det = "On WeeklyOff"
                        else:
                            calc_status = AttendanceRecord.STATUS_ABSENT
                            det = "Did not come (Live Raw Sync)"

                        existing = AttendanceRecord.objects.filter(
                            employee=emp, attendance_date=raw_d
                        ).first()
                        if not existing:
                            rec = AttendanceRecord(
                                employee=emp,
                                attendance_date=raw_d,
                                department=emp.department,
                                shift_code="LIVE",
                                scheduled_in=policy.school_start_time,
                                scheduled_out=policy.school_end_time,
                                actual_in="00:00",
                                actual_out="00:00",
                                status_code=calc_status,
                                source_status_code=calc_status,
                                detailed_status=det,
                                is_on_leave=approved_leave is not None,
                                leave_type=approved_leave.leave_type if approved_leave else "",
                                is_holiday=is_hol_day,
                                is_weekly_off=is_wo_day,
                                source_type=AttendanceRecord.SOURCE_SMARTOFFICE,
                                last_synced_at=timezone.now(),
                            )
                            rec.save()
                            created_count += 1
                    else:
                        raw_obj_list = list(
                            RawPunchLog.objects.select_related("device")
                            .filter(employee=emp, punch_time__date=raw_d)
                            .order_by("punch_time")
                        )
                        existing = AttendanceRecord.objects.filter(
                            employee=emp, attendance_date=raw_d
                        ).first()
                        if existing:
                            if not existing.is_admin_overridden:
                                apply_policy_to_record(
                                    existing,
                                    policy,
                                    holiday_dates=holiday_dates,
                                    approved_leave=approved_leave,
                                    raw_times=raw_obj_list or local_times,
                                )
                                existing.last_synced_at = timezone.now()
                                existing.save()
                                updated_count += 1
                        else:
                            rec = AttendanceRecord(
                                employee=emp,
                                attendance_date=raw_d,
                                department=emp.department,
                                shift_code="LIVE",
                                scheduled_in=policy.school_start_time,
                                scheduled_out=policy.school_end_time,
                                actual_in="00:00",
                                actual_out="00:00",
                                status_code=AttendanceRecord.STATUS_PRESENT,
                                source_type=AttendanceRecord.SOURCE_SMARTOFFICE,
                                is_holiday=is_hol_day,
                                is_weekly_off=is_wo_day,
                                is_on_leave=approved_leave is not None,
                                leave_type=approved_leave.leave_type if approved_leave else "",
                                last_synced_at=timezone.now(),
                            )
                            apply_policy_to_record(
                                rec,
                                policy,
                                holiday_dates=holiday_dates,
                                approved_leave=approved_leave,
                                raw_times=raw_obj_list or local_times,
                            )
                            rec.save()
                            created_count += 1

        sync_log.records_fetched = len(snap.attendance_logs)
        sync_log.records_created = created_count
        sync_log.records_updated = updated_count
        sync_log.raw_punches_imported = raw_inserted
        sync_log.failed_count = failed_count
        sync_log.status = SyncLog.STATUS_PARTIAL if failed_count else SyncLog.STATUS_SUCCESS
        if changed_emp_ids:
            enqueue_entities("EMPLOYEE", changed_emp_ids)
        if raw_inserted or created_count or updated_count:
            enqueue_all_unsynced(limit_per_type=2000)
        sync_log.details_json = {
            "mdb_size_bytes": snap.mdb_size_bytes,
            "mdb_modified_at": snap.mdb_modified_at,
            "ldb_active": snap.ldb_active,
            "device_log_tables": snap.device_log_tables,
            "since_date": since_date.isoformat() if since_date else None,
        }
        sync_log.finished_at = timezone.now()
        sync_log.save()
        return sync_log

    except Exception as exc:
        logger.exception("SmartOffice sync failed")
        sync_log.status = SyncLog.STATUS_FAILED
        sync_log.error_message = str(exc)
        sync_log.finished_at = timezone.now()
        sync_log.save()
        return sync_log


def import_from_excel(file_path: str | Path) -> SyncLog:
    """Import an exported Smart Office DailyAttendance_DetailedReport (.xls / .xlsx) idempotently."""
    policy = AttendancePolicy.get_solo()
    sync_log = SyncLog.objects.create(
        source=AttendanceRecord.SOURCE_EXCEL,
        mode=SyncLog.MODE_IMPORT,
        status=SyncLog.STATUS_SUCCESS,
    )

    try:
        parsed = parse_detailed_attendance_excel(file_path)
        holiday_dates = set(Holiday.objects.values_list("holiday_date", flat=True))
        leave_map = {
            (lr.employee_id, lr.leave_date): lr
            for lr in LeaveRecord.objects.filter(status=LeaveRecord.STATUS_APPROVED)
        }

        created_count = 0
        updated_count = 0

        with transaction.atomic():
            dept_cache: dict[str, Department] = {d.name.lower(): d for d in Department.objects.all()}
            shift_cache: dict[str, Shift] = {s.code.upper(): s for s in Shift.objects.all()}

            for row in parsed.records:
                dept_key = row.department_name.strip().lower()
                dept = dept_cache.get(dept_key)
                if dept is None:
                    dept = Department.objects.create(
                        name=row.department_name.strip(),
                        short_name=row.department_name.strip()[:50],
                    )
                    dept_cache[dept_key] = dept

                emp, _ = Employee.objects.get_or_create(
                    employee_code=row.employee_code,
                    defaults={
                        "device_code": row.employee_code,
                        "full_name": row.employee_name,
                        "department": dept,
                        "status": "Working",
                        "is_active": True,
                    },
                )
                if emp.full_name != row.employee_name or emp.department_id != dept.id:
                    emp.full_name = row.employee_name
                    emp.department = dept
                    emp.save(update_fields=["full_name", "department", "updated_at"])

                shift = shift_cache.get(row.shift_code.upper())
                if shift is None and row.shift_code:
                    shift, _ = Shift.objects.get_or_create(
                        code=row.shift_code.upper(),
                        defaults={
                            "name": row.shift_code.upper(),
                            "begin_time": row.scheduled_in,
                            "end_time": row.scheduled_out,
                        },
                    )
                    shift_cache[row.shift_code.upper()] = shift

                existing = AttendanceRecord.objects.filter(
                    employee=emp, attendance_date=row.attendance_date
                ).first()

                defaults_data = {
                    "department": dept,
                    "shift": shift,
                    "shift_code": row.shift_code,
                    "scheduled_in": row.scheduled_in,
                    "scheduled_out": row.scheduled_out,
                    "actual_in": row.actual_in,
                    "actual_out": row.actual_out,
                    "is_system_entry_out": row.is_system_entry_out,
                    "work_duration_minutes": row.work_duration_minutes,
                    "overtime_minutes": row.overtime_minutes,
                    "total_duration_minutes": row.total_duration_minutes,
                    "late_by_minutes": row.late_by_minutes,
                    "early_by_minutes": row.early_going_minutes,
                    "source_status_code": row.status_code,
                    "punch_records": row.punch_records,
                    "missed_out_punch": row.is_system_entry_out,
                    "is_weekly_off": row.status_code in ("WO", "WOP", "½P(WO)"),
                    "source_type": AttendanceRecord.SOURCE_EXCEL,
                    "last_synced_at": timezone.now(),
                }

                if existing:
                    if not existing.is_admin_overridden:
                        for k, v in defaults_data.items():
                            setattr(existing, k, v)
                        apply_policy_to_record(
                            existing,
                            policy,
                            holiday_dates=holiday_dates,
                            approved_leave=leave_map.get((emp.id, row.attendance_date)),
                        )
                        existing.save()
                        updated_count += 1
                else:
                    rec = AttendanceRecord(
                        employee=emp,
                        attendance_date=row.attendance_date,
                        status_code=row.status_code,
                        **defaults_data,
                    )
                    apply_policy_to_record(
                        rec,
                        policy,
                        holiday_dates=holiday_dates,
                        approved_leave=leave_map.get((emp.id, row.attendance_date)),
                    )
                    rec.save()
                    created_count += 1

        sync_log.records_fetched = len(parsed.records)
        sync_log.records_created = created_count
        sync_log.records_updated = updated_count
        sync_log.details_json = {
            "file_name": parsed.file_name,
            "date_range": parsed.date_range_text,
            "dates_found": [d.isoformat() for d in parsed.dates_found],
            "departments": parsed.departments_found,
            "warnings": parsed.warnings,
        }
        sync_log.finished_at = timezone.now()
        sync_log.save()
        return sync_log

    except Exception as exc:
        logger.exception("Excel import failed")
        sync_log.status = SyncLog.STATUS_FAILED
        sync_log.error_message = str(exc)
        sync_log.finished_at = timezone.now()
        sync_log.save()
        return sync_log
