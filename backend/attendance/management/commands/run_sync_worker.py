"""Silent single-instance background synchronization service."""

from __future__ import annotations

import logging
import os
import signal
import socket
import sys
import time
from datetime import datetime
from datetime import time as dt_time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from attendance.models import (
    AttendancePolicy,
    RawPunchLog,
    ServiceHeartbeat,
    SyncQueueItem,
    WhatsAppConfig,
    WhatsAppDeliveryLog,
)
from attendance.services.cloud_sync_service import (
    enqueue_all_unsynced,
    enqueue_entities,
    process_sync_queue,
    pull_cloud_changes,
    sync_student_attendance_bidirectional,
)
from attendance.services.rules_engine import run_auto_checkout_job
from attendance.services.sync_service import sync_from_essl_direct, sync_from_smartoffice
from attendance.services.whatsapp_service import (
    flush_queued_whatsapp_messages,
    send_absent_teacher_alerts,
    send_daily_reports_to_recipients,
    send_late_teacher_alerts,
    send_teacher_daily_reports,
    send_weekly_reports,
)
from integrations.essl_device import capture_essl_realtime_events
from integrations.smartoffice_reader import probe_smartoffice_status

logger = logging.getLogger(__name__)


def get_active_sync_interval_minutes(policy: AttendancePolicy, now_local: datetime) -> tuple[int, str]:
    """Return (interval_minutes, window_label) for backward-compatible schedule rules."""
    t = now_local.time()
    if dt_time(8, 0) <= t < dt_time(9, 0):
        mins = max(1, min(60, int(getattr(policy, "morning_sync_interval_minutes", 1) or 1)))
        return mins, "08:00-09:00 Morning Rush"
    if dt_time(14, 0) <= t < dt_time(15, 0):
        mins = max(1, min(60, int(getattr(policy, "afternoon_sync_interval_minutes", 2) or 2)))
        return mins, "14:00-15:00 Afternoon Rush"
    mins = max(1, min(60, int(getattr(policy, "sync_interval_minutes", 10) or 10)))
    return mins, "Standard Schedule"


def get_active_fetch_interval_seconds(policy: AttendancePolicy, now_local: datetime) -> int:
    """Return effective device fetch interval in seconds (5, 10, 15, 30, 60, etc.)."""
    configured = int(getattr(policy, "device_fetch_interval_seconds", 30) or 30)
    return max(5, min(300, configured))


class _SingleInstanceGuard:
    """Prevents multiple concurrent continuous worker instances via Win32 mutex / POSIX flock."""

    def __init__(self, lock_path: Path):
        self.lock_path = lock_path
        self._mutex_handle = None
        self._fp = None

    def acquire(self) -> bool:
        if os.name == "nt":
            try:
                import ctypes

                kernel32 = ctypes.windll.kernel32
                handle = kernel32.CreateMutexW(None, False, "Local\\IESAttendanceSyncWorkerMutex")
                last_err = kernel32.GetLastError()
                if last_err == 183:  # ERROR_ALREADY_EXISTS
                    if handle:
                        kernel32.CloseHandle(handle)
                    return False
                self._mutex_handle = handle
                self.lock_path.parent.mkdir(parents=True, exist_ok=True)
                self.lock_path.write_text(str(os.getpid()), encoding="utf-8")
                return True
            except Exception as exc:
                logger.warning("Win32 mutex guard fallback: %s", exc)

        try:
            self.lock_path.parent.mkdir(parents=True, exist_ok=True)
            self._fp = open(self.lock_path, "w", encoding="utf-8")
            if os.name != "nt":
                import fcntl

                fcntl.flock(self._fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._fp.write(str(os.getpid()))
            self._fp.flush()
            return True
        except OSError:
            return False

    def release(self) -> None:
        if os.name == "nt" and self._mutex_handle:
            try:
                import ctypes

                ctypes.windll.kernel32.CloseHandle(self._mutex_handle)
            except Exception:
                pass
            self._mutex_handle = None
        if self._fp:
            try:
                self._fp.close()
            except Exception:
                pass
            self._fp = None
        try:
            if self.lock_path.exists():
                self.lock_path.unlink()
        except OSError:
            pass


class Command(BaseCommand):
    help = "Run silent background attendance fetching & cloud synchronization worker."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Run one sync cycle and exit")

    def _update_heartbeat(
        self,
        status: str,
        fetch_mode: str,
        last_device_fetch_at=None,
        last_cloud_sync_at=None,
        last_error: str = "",
        meta: dict | None = None,
    ) -> None:
        try:
            pending = SyncQueueItem.objects.filter(
                status__in=[SyncQueueItem.STATUS_PENDING, SyncQueueItem.STATUS_FAILED]
            ).count()
            failed = SyncQueueItem.objects.filter(
                status__in=[SyncQueueItem.STATUS_FAILED, SyncQueueItem.STATUS_DEAD_LETTER]
            ).count()
            hb, _ = ServiceHeartbeat.objects.get_or_create(service_name="sync_worker")
            hb.host_name = socket.gethostname()[:128]
            hb.pid = os.getpid()
            hb.status = status
            hb.fetch_mode = fetch_mode
            hb.last_heartbeat_at = timezone.now()
            if last_device_fetch_at is not None:
                hb.last_device_fetch_at = last_device_fetch_at
            if last_cloud_sync_at is not None:
                hb.last_cloud_sync_at = last_cloud_sync_at
            hb.pending_queue_count = pending
            hb.failed_queue_count = failed
            hb.last_error = last_error[:500]
            if meta is not None:
                hb.meta_json = meta
            hb.save()
            enqueue_entities("SERVICE_HEARTBEAT", [hb.id])
        except Exception:
            logger.exception("Failed updating ServiceHeartbeat")

    def handle(self, *args, **options):
        once_mode = bool(options.get("once"))
        logs_dir = Path(settings.BASE_DIR) / "logs"
        restart_flag = logs_dir / "worker_restart.flag"
        guard = _SingleInstanceGuard(logs_dir / "sync_worker.lock")

        if not once_mode and not guard.acquire():
            logger.info("Another instance of sync_worker is already running; exiting cleanly.")
            return

        running = True
        restart_requested = False

        def _stop(signum, frame):
            nonlocal running
            running = False

        signal.signal(signal.SIGINT, _stop)
        signal.signal(signal.SIGTERM, _stop)

        if restart_flag.exists():
            try:
                restart_flag.unlink()
            except OSError:
                pass

        logger.info("IES Silent Background Attendance Worker started (PID=%s, once=%s)", os.getpid(), once_mode)

        last_smartoffice_ts = 0.0
        last_gjschool_ts = 0.0
        last_cloud_pull_ts = 0.0
        last_student_att_sync_ts = 0.0
        last_device_fetch_at = None
        last_cloud_sync_at = None
        enqueued_boot = False

        try:
            while running:
                close_old_connections()
                policy = AttendancePolicy.get_solo()
                now_local = timezone.localtime()
                fetch_interval = get_active_fetch_interval_seconds(policy, now_local)
                fetch_mode = getattr(policy, "device_fetch_mode", "POLLING") or "POLLING"
                cycle_error = ""

                # On first continuous cycle, queue any historical records not yet synced to Supabase
                if not enqueued_boot and not once_mode:
                    try:
                        enqueue_all_unsynced(limit_per_type=5000)
                    except Exception:
                        logger.exception("Boot enqueue failed")
                    enqueued_boot = True

                # 1) Direct eSSL biometric fetch (5s/10s/15s/30s/60s or REALTIME fallback)
                if getattr(policy, "essl_direct_enabled", True) and not once_mode:
                    try:
                        if fetch_mode == "REALTIME":
                            rt = capture_essl_realtime_events(
                                should_stop=lambda: not running or restart_flag.exists(),
                            )
                            if not rt.get("ok"):
                                elog = sync_from_essl_direct(full_history=False)
                                if elog.status != elog.STATUS_SUCCESS:
                                    cycle_error = elog.error_message
                            last_device_fetch_at = timezone.now()
                        else:
                            elog = sync_from_essl_direct(full_history=False)
                            if elog.status == elog.STATUS_SUCCESS:
                                last_device_fetch_at = timezone.now()
                            else:
                                cycle_error = elog.error_message
                    except Exception as exc:
                        cycle_error = str(exc)
                        logger.exception("eSSL direct fetch cycle error")

                # 2) Supplemental SmartOffice MDB check (every 180s or always in --once mode)
                now_epoch = time.time()
                if once_mode or (now_epoch - last_smartoffice_ts >= 180):
                    try:
                        probe = probe_smartoffice_status(policy.smartoffice_mdb_path)
                        if probe.get("reachable"):
                            slog = sync_from_smartoffice(full_history=False)
                            if slog.status == slog.STATUS_SUCCESS:
                                last_device_fetch_at = timezone.now()
                            elif not cycle_error:
                                cycle_error = slog.error_message
                        last_smartoffice_ts = now_epoch
                    except Exception as exc:
                        if not cycle_error:
                            cycle_error = str(exc)
                        logger.exception("SmartOffice MDB supplemental sync error")

                # 2b) Read-only e-School Solutions (OFFICE2\GJ -> SCHOOL2627) student live sync
                gjschool_interval = max(
                    60,
                    int(getattr(settings, "GJSCHOOL_SYNC_INTERVAL_MINUTES", 10) or 10) * 60,
                )
                if (
                    not once_mode
                    and getattr(settings, "GJSCHOOL_SYNC_ENABLED", False)
                    and getattr(settings, "GJSCHOOL_SQL_USER", "")
                    and (now_epoch - last_gjschool_ts >= gjschool_interval)
                ):
                    try:
                        from students.services.gjschool_sync_service import sync_students_from_gjschool

                        sync_students_from_gjschool()
                        last_gjschool_ts = now_epoch
                    except Exception as exc:
                        last_gjschool_ts = now_epoch
                        logger.warning("e-School student live sync error: %s", exc)

                # 3) Automatic checkout recovery & today 18:00 check
                try:
                    auto_res = run_auto_checkout_job(policy=policy, now_local=timezone.localtime())
                    if auto_res.get("touched_pks"):
                        enqueue_entities("ATTENDANCE_RECORD", auto_res["touched_pks"])
                except Exception as exc:
                    logger.exception("Auto checkout job failed")
                    if not cycle_error:
                        cycle_error = str(exc)

                # 4) Pull versioned policy/corrections from Supabase & push durable queue batches
                if not once_mode:
                    try:
                        if now_epoch - last_cloud_pull_ts >= 30:
                            pull_cloud_changes()
                            last_cloud_pull_ts = now_epoch
                        if now_epoch - last_student_att_sync_ts >= 60:
                            sync_student_attendance_bidirectional(days_back=7)
                            last_student_att_sync_ts = now_epoch
                        sync_res = process_sync_queue()
                        if sync_res.get("ok") and not sync_res.get("skipped"):
                            last_cloud_sync_at = timezone.now()
                        elif sync_res.get("last_error") and not cycle_error:
                            cycle_error = sync_res["last_error"]
                    except Exception as exc:
                        if not cycle_error:
                            cycle_error = str(exc)
                        logger.exception("Cloud sync queue processing error")

                # 5) Daily, Absent, Late & Weekend Weekly WhatsApp summary schedule
                try:
                    wa_cfg = WhatsAppConfig.get_solo()
                    if wa_cfg.enabled:
                        now_local = timezone.localtime()
                        today = now_local.date()

                        target_hhmm = (wa_cfg.daily_report_time or "09:30").strip()
                        try:
                            target_t = datetime.strptime(target_hhmm, "%H:%M").time()
                        except ValueError:
                            target_t = datetime.strptime("09:30", "%H:%M").time()

                        if wa_cfg.recipients_json and now_local.time() >= target_t:
                            already_sent = WhatsAppDeliveryLog.objects.filter(
                                report_date=today,
                                message_type="DAILY_SUMMARY",
                                status=WhatsAppDeliveryLog.STATUS_SENT,
                            ).exists()
                            if not already_sent:
                                send_daily_reports_to_recipients(today)

                        if getattr(wa_cfg, "absent_alert_to_teachers", False) and now_local.time() >= target_t:
                            send_absent_teacher_alerts(today)

                        if getattr(wa_cfg, "late_alert_to_teachers", False):
                            send_late_teacher_alerts(today)

                        if getattr(wa_cfg, "daily_send_to_teachers", False):
                            dt_hhmm = (getattr(wa_cfg, "daily_teacher_time", "14:30") or "14:30").strip()
                            try:
                                dt_t = datetime.strptime(dt_hhmm, "%H:%M").time()
                            except ValueError:
                                dt_t = datetime.strptime("14:30", "%H:%M").time()
                            if now_local.time() >= dt_t:
                                send_teacher_daily_reports(today)

                        if getattr(wa_cfg, "weekly_enabled", False):
                            wk_day = (getattr(wa_cfg, "weekly_report_day", "Friday") or "Friday").strip().lower()
                            today_day = now_local.strftime("%A").lower()
                            if today_day == wk_day:
                                wk_hhmm = (getattr(wa_cfg, "weekly_report_time", "15:00") or "15:00").strip()
                                try:
                                    wk_t = datetime.strptime(wk_hhmm, "%H:%M").time()
                                except ValueError:
                                    wk_t = datetime.strptime("15:00", "%H:%M").time()
                                already_wk = WhatsAppDeliveryLog.objects.filter(
                                    report_date=today,
                                    message_type__in=["WEEKLY_SUMMARY", "WEEKLY_TEACHER"],
                                    status=WhatsAppDeliveryLog.STATUS_SENT,
                                ).exists()
                                if now_local.time() >= wk_t and not already_wk:
                                    send_weekly_reports(today)
                except Exception:
                    logger.exception("WhatsApp check error")

                # 5b) Flush centralized queued WhatsApp messages (Store receipts, payment alerts, student absentees)
                if not once_mode:
                    try:
                        flush_queued_whatsapp_messages(limit=25)
                    except Exception:
                        logger.exception("WhatsApp queue flush error")

                hb_status = (
                    ServiceHeartbeat.STATUS_DEGRADED if cycle_error else ServiceHeartbeat.STATUS_RUNNING
                )
                self._update_heartbeat(
                    status=hb_status,
                    fetch_mode=fetch_mode,
                    last_device_fetch_at=last_device_fetch_at,
                    last_cloud_sync_at=last_cloud_sync_at,
                    last_error=cycle_error,
                    meta={"interval_seconds": fetch_interval},
                )
                if not once_mode:
                    try:
                        process_sync_queue(batch_size=50, max_items=50)
                    except Exception:
                        pass

                if once_mode:
                    break

                # Sleep in 1s slices, flushing cloud queue mid-sleep if supabase interval is shorter
                cloud_interval = max(5, int(getattr(policy, "supabase_sync_interval_seconds", 15) or 15))
                elapsed_cloud = 0
                for _ in range(fetch_interval):
                    if not running:
                        break
                    if restart_flag.exists():
                        restart_requested = True
                        running = False
                        break
                    time.sleep(1)
                    elapsed_cloud += 1
                    if elapsed_cloud >= cloud_interval:
                        elapsed_cloud = 0
                        try:
                            process_sync_queue()
                        except Exception:
                            pass

            self._update_heartbeat(
                status=ServiceHeartbeat.STATUS_STOPPED,
                fetch_mode=getattr(AttendancePolicy.get_solo(), "device_fetch_mode", "POLLING"),
                last_device_fetch_at=last_device_fetch_at,
                last_cloud_sync_at=last_cloud_sync_at,
            )
        finally:
            guard.release()

        if restart_requested:
            logger.info("Worker restart flag detected; re-execing silent background worker.")
            try:
                restart_flag.unlink()
            except OSError:
                pass
            os.execv(sys.executable, [sys.executable] + sys.argv)
