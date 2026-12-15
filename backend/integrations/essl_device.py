"""Direct read-only TCP/IP integration with eSSL / ZKTeco biometric terminals."""

from __future__ import annotations

import logging
import time
from datetime import date, datetime, timedelta
from typing import Callable, Iterable

from django.conf import settings
from django.utils import timezone

from attendance.models import (
    AttendancePolicy,
    Device,
    DeviceHealth,
    Employee,
    RawPunchLog,
)

logger = logging.getLogger(__name__)


def _get_zk_class():
    from zk import ZK

    return ZK


def _to_aware_local(dt_val: datetime) -> datetime:
    tz = timezone.get_current_timezone()
    if timezone.is_naive(dt_val):
        return timezone.make_aware(dt_val, tz)
    return timezone.localtime(dt_val, tz)


def _normalize_user_code(value: object) -> str:
    return str(value or "").strip()


def make_event_uid(serial_or_ip: str, user_code: str, punch_dt: datetime) -> str:
    local_dt = _to_aware_local(punch_dt)
    prefix = (serial_or_ip or "ESSL").strip()
    return f"{prefix}:{user_code}:{local_dt.strftime('%Y-%m-%dT%H:%M:%S')}"


def _resolve_device_target(
    ip: str | None = None,
    port: int | None = None,
    expected_serial: str | None = None,
    device_obj: Device | None = None,
) -> tuple[str, int, str, Device | None]:
    policy = AttendancePolicy.get_solo()
    target_ip = (
        (ip or "").strip()
        or (device_obj.ip_address.strip() if device_obj and device_obj.ip_address else "")
        or policy.essl_device_ip
        or getattr(settings, "ESSL_DEVICE_IP", "192.168.1.22")
    )
    target_port = int(port or policy.essl_device_port or getattr(settings, "ESSL_DEVICE_PORT", 4370))
    target_serial = (
        (expected_serial or "").strip()
        or (device_obj.serial_number.strip() if device_obj and device_obj.serial_number else "")
        or policy.essl_device_serial
        or getattr(settings, "ESSL_DEVICE_SERIAL", "")
    )
    if device_obj is None:
        device_obj = (
            Device.objects.filter(ip_address=target_ip).first()
            or Device.objects.filter(serial_number=target_serial).first()
        )
    return target_ip, target_port, target_serial, device_obj


def _map_employee_lookup() -> dict[str, Employee]:
    lookup: dict[str, Employee] = {}
    for emp in Employee.objects.select_related("department").all():
        code = (emp.employee_code or "").strip()
        dev_code = (emp.device_code or "").strip()
        if code:
            lookup[code] = emp
        if dev_code and dev_code not in lookup:
            lookup[dev_code] = emp
    return lookup


def test_essl_connection(
    ip: str | None = None,
    port: int | None = None,
    timeout: int = 8,
    expected_serial: str | None = None,
    include_counts: bool = True,
) -> dict:
    """Safely probe an eSSL device over TCP without mutating device state."""
    target_ip, target_port, target_serial, device_obj = _resolve_device_target(
        ip=ip, port=port, expected_serial=expected_serial
    )
    ZK = _get_zk_class()
    conn = None
    zk = ZK(target_ip, port=target_port, timeout=timeout, password=0, force_udp=False, ommit_ping=True)
    now_local = timezone.localtime()
    try:
        conn = zk.connect()
        serial = str(conn.get_serialnumber() or "").strip()
        firmware = str(conn.get_firmware_version() or "").strip()
        device_name = str(conn.get_device_name() or "").strip()
        raw_dev_time = conn.get_time()
        dev_time_aware = _to_aware_local(raw_dev_time) if raw_dev_time else None
        drift_seconds = (
            int(round((dev_time_aware - now_local).total_seconds()))
            if dev_time_aware
            else 0
        )

        user_count = 0
        log_count = 0
        if include_counts:
            users = conn.get_users() or []
            user_count = len(users)
            logs = conn.get_attendance() or []
            log_count = len(logs)

        serial_matches = (not target_serial) or (not serial) or (serial == target_serial)

        if device_obj:
            health, _ = DeviceHealth.objects.get_or_create(device=device_obj)
            health.is_reachable = True
            health.last_ping_at = now_local
            health.device_clock_time = dev_time_aware
            health.clock_drift_seconds = drift_seconds
            health.firmware_version = firmware
            if include_counts:
                health.device_user_count = user_count
                health.device_log_count = log_count
            health.consecutive_failures = 0
            health.last_error = ""
            health.save()

        return {
            "ok": True,
            "ip_address": target_ip,
            "port": target_port,
            "device_name": device_name,
            "serial_number": serial,
            "expected_serial": target_serial,
            "serial_matches": serial_matches,
            "firmware_version": firmware,
            "device_clock": dev_time_aware.isoformat() if dev_time_aware else None,
            "clock_drift_seconds": drift_seconds,
            "user_count": user_count,
            "log_count": log_count,
        }
    except Exception as exc:
        if device_obj:
            health, _ = DeviceHealth.objects.get_or_create(device=device_obj)
            health.is_reachable = False
            health.last_ping_at = now_local
            health.consecutive_failures = (health.consecutive_failures or 0) + 1
            health.last_error = str(exc)[:500]
            health.save()
        return {
            "ok": False,
            "ip_address": target_ip,
            "port": target_port,
            "serial_number": "",
            "expected_serial": target_serial,
            "serial_matches": False,
            "error": str(exc),
        }
    finally:
        if conn is not None:
            try:
                conn.disconnect()
            except Exception:
                pass


def fetch_from_essl_device(
    ip: str | None = None,
    port: int | None = None,
    expected_serial: str | None = None,
    device_obj: Device | None = None,
    since_dt: datetime | None = None,
    full_history: bool = False,
    max_retries: int = 3,
    retry_delay_base: float = 0.5,
    timeout: int = 10,
    zk_factory: Callable | None = None,
) -> dict:
    """
    Connect to eSSL device (read-only), fetch punches incrementally, store RawPunchLog
    idempotently, update DeviceHealth, and return affected dates & unmapped IDs.
    Never calls clear_data() or downloads fingerprint templates.
    """
    target_ip, target_port, target_serial, device_obj = _resolve_device_target(
        ip=ip, port=port, expected_serial=expected_serial, device_obj=device_obj
    )
    zk_cls = zk_factory or _get_zk_class()
    now_local = timezone.localtime()
    last_exc: Exception | None = None
    conn = None

    for attempt in range(max(1, max_retries)):
        try:
            zk = zk_cls(
                target_ip,
                port=target_port,
                timeout=timeout,
                password=0,
                force_udp=False,
                ommit_ping=True,
            )
            conn = zk.connect()
            break
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "eSSL connection attempt %s/%s failed (%s:%s): %s",
                attempt + 1,
                max_retries,
                target_ip,
                target_port,
                exc,
            )
            if attempt + 1 < max_retries and retry_delay_base > 0:
                time.sleep(retry_delay_base * (2**attempt))

    if conn is None:
        if device_obj:
            health, _ = DeviceHealth.objects.get_or_create(device=device_obj)
            health.is_reachable = False
            health.last_ping_at = now_local
            health.consecutive_failures = (health.consecutive_failures or 0) + 1
            health.last_error = str(last_exc or "Connection failed")[:500]
            health.save()
        raise ConnectionError(f"Unable to reach eSSL device at {target_ip}:{target_port}: {last_exc}")

    try:
        serial = str(conn.get_serialnumber() or "").strip()
        firmware = str(conn.get_firmware_version() or "").strip()
        device_name = str(conn.get_device_name() or "eSSL Biometric Terminal").strip()
        raw_dev_time = conn.get_time()
        dev_time_aware = _to_aware_local(raw_dev_time) if raw_dev_time else None
        drift_seconds = (
            int(round((dev_time_aware - now_local).total_seconds()))
            if dev_time_aware
            else 0
        )

        if target_serial and serial and serial != target_serial:
            logger.warning(
                "eSSL serial mismatch at %s:%s: expected=%s got=%s",
                target_ip,
                target_port,
                target_serial,
                serial,
            )

        if device_obj is None:
            device_obj, _ = Device.objects.get_or_create(
                ip_address=target_ip,
                defaults={
                    "name": device_name or f"eSSL ({target_ip})",
                    "serial_number": serial or target_serial,
                    "connection_type": "Tcp/IP",
                    "is_real_time": True,
                },
            )
        else:
            changed = False
            if serial and device_obj.serial_number != serial:
                device_obj.serial_number = serial
                changed = True
            if device_obj.ip_address != target_ip:
                device_obj.ip_address = target_ip
                changed = True
            if changed:
                device_obj.save(update_fields=["serial_number", "ip_address", "updated_at"])

        health, _ = DeviceHealth.objects.get_or_create(device=device_obj)
        users = conn.get_users() or []
        logs = conn.get_attendance() or []

        cutoff_dt: datetime | None = since_dt
        if cutoff_dt is None and not full_history:
            if health.last_fetched_punch_time:
                cutoff_dt = health.last_fetched_punch_time - timedelta(minutes=10)
            else:
                # Check last RawPunchLog from this device before full backfill
                latest_punch = (
                    RawPunchLog.objects.filter(device=device_obj)
                    .order_by("-punch_time")
                    .values_list("punch_time", flat=True)
                    .first()
                )
                if latest_punch:
                    cutoff_dt = latest_punch - timedelta(hours=24)

        emp_lookup = _map_employee_lookup()
        candidate_events: list[dict] = []
        unmapped_codes: set[str] = set()
        latest_punch_seen: datetime | None = health.last_fetched_punch_time

        for item in logs:
            user_code = _normalize_user_code(getattr(item, "user_id", None))
            ts = getattr(item, "timestamp", None)
            if not user_code or ts is None:
                continue
            punch_dt = _to_aware_local(ts)
            if latest_punch_seen is None or punch_dt > latest_punch_seen:
                latest_punch_seen = punch_dt
            if cutoff_dt and punch_dt < cutoff_dt:
                continue

            emp = emp_lookup.get(user_code)
            if emp is None:
                unmapped_codes.add(user_code)

            punch_val = getattr(item, "punch", 0)
            status_val = getattr(item, "status", 0)
            event_uid = make_event_uid(serial or target_ip, user_code, punch_dt)
            candidate_events.append(
                {
                    "user_code": user_code,
                    "punch_time": punch_dt,
                    "employee": emp,
                    "device_status": int(status_val) if status_val is not None else 0,
                    "punch_state": str(punch_val if punch_val is not None else 0),
                    "event_uid": event_uid,
                }
            )

        # Compare against existing RawPunchLog to insert idempotently
        existing_pairs: set[tuple[str, datetime]] = set()
        if candidate_events:
            min_dt = min(ev["punch_time"] for ev in candidate_events)
            max_dt = max(ev["punch_time"] for ev in candidate_events)
            for uc, pt in RawPunchLog.objects.filter(
                device=device_obj,
                punch_time__gte=min_dt,
                punch_time__lte=max_dt,
            ).values_list("user_code", "punch_time"):
                existing_pairs.add((uc, _to_aware_local(pt)))

        to_create: list[RawPunchLog] = []
        affected_dates: set[date] = set()
        affected_employee_ids: set[int] = set()
        seen_batch: set[tuple[str, datetime]] = set()

        for ev in candidate_events:
            pair = (ev["user_code"], ev["punch_time"])
            if pair in existing_pairs or pair in seen_batch:
                continue
            seen_batch.add(pair)
            affected_dates.add(ev["punch_time"].date())
            if ev["employee"] is not None:
                affected_employee_ids.add(ev["employee"].id)
            to_create.append(
                RawPunchLog(
                    source_table="ESSL_TCP",
                    device=device_obj,
                    employee=ev["employee"],
                    user_code=ev["user_code"],
                    punch_time=ev["punch_time"],
                    direction="in",
                    verification_mode=f"ESSL:{ev['device_status']}",
                    download_time=now_local,
                    event_uid=ev["event_uid"],
                    source_device_serial=serial or target_serial,
                    device_status=ev["device_status"],
                    punch_state=ev["punch_state"],
                    sync_status="PENDING",
                )
            )

        inserted_count = 0
        if to_create:
            created = RawPunchLog.objects.bulk_create(to_create, ignore_conflicts=True, batch_size=500)
            inserted_count = len(created)

        device_obj.user_count = len(users)
        device_obj.att_logs_count = len(logs)
        device_obj.last_log_download_at = now_local
        device_obj.save(update_fields=["user_count", "att_logs_count", "last_log_download_at", "updated_at"])

        health.is_reachable = True
        health.last_ping_at = now_local
        health.last_successful_fetch_at = now_local
        if latest_punch_seen:
            health.last_fetched_punch_time = latest_punch_seen
        health.device_clock_time = dev_time_aware
        health.clock_drift_seconds = drift_seconds
        health.firmware_version = firmware
        health.device_log_count = len(logs)
        health.device_user_count = len(users)
        health.unmapped_user_codes_json = sorted(unmapped_codes)
        health.consecutive_failures = 0
        health.last_error = ""
        health.save()

        return {
            "ok": True,
            "ip_address": target_ip,
            "port": target_port,
            "serial_number": serial or target_serial,
            "serial_matches": (not target_serial) or (not serial) or (serial == target_serial),
            "firmware_version": firmware,
            "device_clock": dev_time_aware.isoformat() if dev_time_aware else None,
            "clock_drift_seconds": drift_seconds,
            "device_total_logs": len(logs),
            "device_user_count": len(users),
            "incremental_candidates": len(candidate_events),
            "inserted_count": inserted_count,
            "unmapped_user_codes": sorted(unmapped_codes),
            "affected_dates": sorted(affected_dates),
            "affected_employee_ids": sorted(affected_employee_ids),
        }
    finally:
        if conn is not None:
            try:
                conn.disconnect()
            except Exception:
                pass


def capture_essl_realtime_events(
    ip: str | None = None,
    port: int | None = None,
    expected_serial: str | None = None,
    on_punches: Callable[[list[date]], None] | None = None,
    max_idle_cycles: int = 4,
    should_stop: Callable[[], bool] | None = None,
) -> dict:
    """
    Listen for live TCP events from an eSSL device (with read-only fallback).
    Stores new punches immediately and invokes `on_punches(affected_dates)`.
    """
    target_ip, target_port, target_serial, device_obj = _resolve_device_target(
        ip=ip, port=port, expected_serial=expected_serial
    )
    ZK = _get_zk_class()
    conn = None
    zk = ZK(target_ip, port=target_port, timeout=10, password=0, force_udp=False, ommit_ping=True)
    captured = 0
    emp_lookup = _map_employee_lookup()
    try:
        conn = zk.connect()
        serial = str(conn.get_serialnumber() or target_serial).strip()
        idle_cycles = 0
        for event in conn.live_capture(new_timeout=5):
            if should_stop and should_stop():
                break
            if event is None:
                idle_cycles += 1
                if idle_cycles >= max_idle_cycles:
                    break
                continue
            idle_cycles = 0
            user_code = _normalize_user_code(getattr(event, "user_id", None))
            ts = getattr(event, "timestamp", None)
            if not user_code or ts is None:
                continue
            punch_dt = _to_aware_local(ts)
            emp = emp_lookup.get(user_code)
            now_local = timezone.localtime()
            obj, created = RawPunchLog.objects.get_or_create(
                user_code=user_code,
                punch_time=punch_dt,
                device=device_obj,
                defaults={
                    "source_table": "ESSL_REALTIME",
                    "employee": emp,
                    "direction": "in",
                    "verification_mode": f"ESSL:{getattr(event, 'status', 0)}",
                    "download_time": now_local,
                    "event_uid": make_event_uid(serial or target_ip, user_code, punch_dt),
                    "source_device_serial": serial,
                    "device_status": getattr(event, "status", 0),
                    "punch_state": str(getattr(event, "punch", 0)),
                    "sync_status": "PENDING",
                },
            )
            if created:
                captured += 1
                if on_punches:
                    on_punches([punch_dt.date()])
        return {"ok": True, "captured": captured}
    except Exception as exc:
        logger.warning("eSSL live_capture cycle ended with error: %s", exc)
        return {"ok": False, "captured": captured, "error": str(exc)}
    finally:
        if conn is not None:
            try:
                conn.disconnect()
            except Exception:
                pass
