"""Comprehensive test suite for Irshad English School Smart Attendance Automation."""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from attendance.models import (
    AttendanceCorrection,
    AttendancePolicy,
    AttendanceRecord,
    AttendanceRuleVersion,
    AuditLog,
    Department,
    Device,
    DeviceHealth,
    Employee,
    Holiday,
    IgnoredPunchLog,
    LeaveRecord,
    RawPunchLog,
    ServiceHeartbeat,
    SyncLog,
    SyncQueueItem,
    UserProfile,
    WhatsAppConfig,
    WhatsAppDeliveryLog,
)
from attendance.services.cloud_sync_service import (
    enqueue_entities,
    process_sync_queue,
    retry_failed_queue_items,
)
from attendance.services.excel_wizard_service import (
    commit_wizard_import,
    generate_import_error_report_excel,
    generate_import_template_excel,
    parse_tabular_upload,
)
from attendance.services.report_service import (
    export_attendance_csv,
    export_attendance_excel,
    export_attendance_pdf,
    export_monthly_register_excel,
)
from attendance.services.rules_engine import (
    apply_policy_to_record,
    apply_recalculation,
    preview_recalculation,
    run_auto_checkout_job,
)
from attendance.services.sync_service import import_from_excel, sync_from_smartoffice
from integrations.essl_device import fetch_from_essl_device
from attendance.services.whatsapp_service import (
    compose_daily_attendance_message,
    compose_weekly_attendance_message,
    send_absent_teacher_alerts,
    send_late_teacher_alerts,
    send_teacher_daily_reports,
    send_weekly_reports,
    send_whatsapp_message,
)
from integrations.excel_importer import parse_detailed_attendance_excel


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SAMPLE_XLS = PROJECT_ROOT / "DailyAttendance_DetailedReport.xls"


class ExcelImportAndRulesTests(TestCase):
    def setUp(self):
        self.policy = AttendancePolicy.get_solo()
        self.teaching = Department.objects.create(name="Teaching", short_name="Teaching")
        self.non_teaching = Department.objects.create(name="Non Teaching", short_name="Non Teaching")

    def test_excel_parser_and_idempotent_import(self):
        self.assertTrue(SAMPLE_XLS.exists(), f"Missing {SAMPLE_XLS}")
        parsed = parse_detailed_attendance_excel(SAMPLE_XLS)
        self.assertEqual(len(parsed.dates_found), 7)
        self.assertEqual(set(parsed.departments_found), {"Teaching", "Non Teaching"})
        self.assertEqual(len(parsed.records), 287)

        log1 = import_from_excel(SAMPLE_XLS)
        self.assertEqual(log1.status, SyncLog.STATUS_SUCCESS)
        self.assertEqual(log1.records_fetched, 287)
        self.assertEqual(AttendanceRecord.objects.count(), 287)

        # Second import must NOT duplicate rows
        log2 = import_from_excel(SAMPLE_XLS)
        self.assertEqual(log2.status, SyncLog.STATUS_SUCCESS)
        self.assertEqual(AttendanceRecord.objects.count(), 287)
        self.assertEqual(log2.records_created, 0)

        # Verify status breakdown matches SmartOffice report
        self.assertEqual(AttendanceRecord.objects.filter(status_code="P").count(), 104)
        self.assertEqual(AttendanceRecord.objects.filter(status_code="A").count(), 48)
        self.assertEqual(AttendanceRecord.objects.filter(status_code="½P").count(), 53)
        self.assertEqual(AttendanceRecord.objects.filter(status_code="WO").count(), 82)

    def test_missing_punch_multiple_punch_late_and_early(self):
        emp = Employee.objects.create(
            employee_code="T101",
            device_code="101",
            full_name="Test Teacher",
            department=self.teaching,
        )
        # Missing out punch with (SE)
        rec_missed = AttendanceRecord(
            employee=emp,
            attendance_date=date(2026, 12, 8),
            department=self.teaching,
            actual_in="08:25:00",
            actual_out="08:26:00(SE)",
            is_system_entry_out=True,
            work_duration_minutes=1,
            source_status_code="½P",
            missed_out_punch=True,
            punch_records="08:25:00(in),",
        )
        apply_policy_to_record(rec_missed, self.policy)
        rec_missed.save()
        self.assertEqual(rec_missed.status_code, "½P")
        self.assertFalse(rec_missed.is_early_departure)
        self.assertFalse(rec_missed.is_late)

        # Late arrival + early departure + multiple punches
        rec_multi = AttendanceRecord(
            employee=emp,
            attendance_date=date(2026, 12, 9),
            department=self.teaching,
            actual_in="08:52:00",  # > 08:30 + 10m grace
            actual_out="13:30:00",  # < 14:00 - 15m grace
            is_system_entry_out=False,
            work_duration_minutes=278,
            source_status_code="P",
            punch_records="08:52:00(in),11:00:00(out),11:15:00(in),13:30:00(out),",
        )
        apply_policy_to_record(rec_multi, self.policy)
        rec_multi.save()
        self.assertTrue(rec_multi.is_late)
        self.assertEqual(rec_multi.school_late_minutes, 22)
        self.assertTrue(rec_multi.is_early_departure)
        self.assertEqual(rec_multi.school_early_minutes, 30)

    def test_raw_punch_duplicate_prevention(self):
        dev = Device.objects.create(source_id=6, name="Principal Room", ip_address="192.168.1.22")
        emp = Employee.objects.create(
            employee_code="2", device_code="2", full_name="Syamjith", department=self.teaching
        )
        ts = timezone.make_aware(datetime(2026, 12, 14, 8, 30, 0))
        RawPunchLog.objects.create(
            source_table="DeviceLogs_12_2026",
            device=dev,
            employee=emp,
            user_code="2",
            punch_time=ts,
        )
        RawPunchLog.objects.bulk_create(
            [
                RawPunchLog(
                    source_table="DeviceLogs_12_2026",
                    device=dev,
                    employee=emp,
                    user_code="2",
                    punch_time=ts,
                )
            ],
            ignore_conflicts=True,
        )
        self.assertEqual(RawPunchLog.objects.count(), 1)

    def test_last_punch_resolution_conditions(self):
        emp = Employee.objects.create(
            employee_code="T102",
            device_code="102",
            full_name="Condition Teacher",
            department=self.teaching,
        )
        # Case 1: Real morning + afternoon punches (>= 15m apart) resolve stale (SE) Half Day -> Present
        rec_real = AttendanceRecord(
            employee=emp,
            attendance_date=date(2026, 7, 7),
            department=self.teaching,
            actual_in="08:18:29",
            actual_out="08:19:29(SE)",
            is_system_entry_out=True,
            missed_out_punch=True,
            work_duration_minutes=1,
            source_status_code="½P",
            status_code="½P",
        )
        t_in = timezone.make_aware(datetime(2026, 7, 7, 8, 18, 29))
        t_out = timezone.make_aware(datetime(2026, 7, 7, 13, 47, 59))
        apply_policy_to_record(rec_real, self.policy, raw_times=[t_in, t_out])
        self.assertFalse(rec_real.is_system_entry_out)
        self.assertEqual(rec_real.actual_in, "08:18:29")
        self.assertEqual(rec_real.actual_out, "13:47:59")
        self.assertEqual(rec_real.work_duration_minutes, 329)
        self.assertEqual(rec_real.status_code, "P")

        # Case 2: Rapid tap within 30m duplicate lock is ignored -> leaves 1 valid IN punch (missing OUT, NOT false Half Day)
        rec_tap = AttendanceRecord(
            employee=emp,
            attendance_date=date(2026, 12, 9),
            department=self.teaching,
            actual_in="08:20:00",
            actual_out="08:21:00(SE)",
            is_system_entry_out=True,
            missed_out_punch=True,
            work_duration_minutes=1,
            source_status_code="½P",
            status_code="½P",
        )
        t1 = timezone.make_aware(datetime(2026, 12, 9, 8, 20, 0))
        t2 = timezone.make_aware(datetime(2026, 12, 9, 8, 40, 0))  # 20 mins < 30m duplicate lock
        apply_policy_to_record(rec_tap, self.policy, raw_times=[t1, t2])
        self.assertTrue(rec_tap.missed_out_punch)
        self.assertEqual(rec_tap.checkout_source, AttendanceRecord.CHECKOUT_NONE)
        self.assertEqual(rec_tap.status_code, "P")
        self.assertFalse(rec_tap.is_half_day)

    def test_dynamic_sync_schedule_windows(self):
        from attendance.management.commands.run_sync_worker import get_active_sync_interval_minutes

        # Ensure default schedule is 8-9 AM: 1m, 2-3 PM: 2m, other: 10m
        self.policy.morning_sync_interval_minutes = 1
        self.policy.afternoon_sync_interval_minutes = 2
        self.policy.sync_interval_minutes = 10

        m_mins, _ = get_active_sync_interval_minutes(
            self.policy, timezone.make_aware(datetime(2026, 12, 15, 8, 30, 0))
        )
        a_mins, _ = get_active_sync_interval_minutes(
            self.policy, timezone.make_aware(datetime(2026, 12, 15, 14, 30, 0))
        )
        o_mins, _ = get_active_sync_interval_minutes(
            self.policy, timezone.make_aware(datetime(2026, 12, 15, 16, 10, 0))
        )
        self.assertEqual(m_mins, 1)
        self.assertEqual(a_mins, 2)
        self.assertEqual(o_mins, 10)


class SmartOfficeSyncAndExportTests(TestCase):
    def test_live_mdb_sync_and_parity_against_excel(self):
        mdb_path = Path(AttendancePolicy.get_solo().smartoffice_mdb_path)
        if not mdb_path.exists():
            self.skipTest("SmartOffice.mdb not present on test machine")

        log = sync_from_smartoffice(since_date=date(2026, 12, 8))
        self.assertEqual(log.status, SyncLog.STATUS_SUCCESS)
        self.assertEqual(log.mode, SyncLog.MODE_LIVE_DB)

        # Verify live SmartOffice parity dynamically for active employees over 08-14 Dec 2026
        active_count = Employee.objects.filter(is_active=True).count()
        self.assertGreater(active_count, 0)
        qs = AttendanceRecord.objects.filter(
            attendance_date__gte=date(2026, 12, 8),
            attendance_date__lte=date(2026, 12, 14),
            employee__is_active=True,
        )
        expected_count = active_count * 7
        self.assertEqual(qs.count(), expected_count)
        self.assertGreaterEqual(qs.filter(status_code="P").count(), qs.filter(source_status_code="P").count())

        # Re-running worker cycle (--once) must not create duplicates
        call_command("run_sync_worker", once=True)
        self.assertEqual(qs.count(), expected_count)

        # Test Excel, PDF, and CSV export generation
        sample_recs = list(qs[:20])
        xlsx_bytes = export_attendance_excel(sample_recs, title="Test Report")
        self.assertTrue(xlsx_bytes.startswith(b"PK"))
        import io as _io, openpyxl as _openpyxl
        wb = _openpyxl.load_workbook(_io.BytesIO(xlsx_bytes))
        self.assertEqual(wb.sheetnames, ["Attendance Report", "Staff Summary"])
        ws = wb["Attendance Report"]
        self.assertEqual(ws.freeze_panes, "A7")
        self.assertTrue(bool(ws.auto_filter.ref))
        wb.close()
        pdf_bytes = export_attendance_pdf(sample_recs, title="Test Report")
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))
        csv_bytes = export_attendance_csv(sample_recs)
        self.assertIn(b"Teacher Name", csv_bytes)
        self.assertIn(b"Working Hours", csv_bytes)


class SecurityAndWhatsAppTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser("admin_t", "a@test.local", "StrongPass123!")
        UserProfile.objects.create(user=self.admin, role=UserProfile.ROLE_ADMIN)

        self.viewer = User.objects.create_user("viewer_t", "v@test.local", "StrongPass123!")
        UserProfile.objects.create(user=self.viewer, role=UserProfile.ROLE_VIEWER)

        self.dept = Department.objects.create(name="Teaching")
        self.emp = Employee.objects.create(
            employee_code="1", device_code="1", full_name="Shafeekh KP", department=self.dept
        )
        self.rec = AttendanceRecord.objects.create(
            employee=self.emp,
            attendance_date=date(2026, 12, 14),
            department=self.dept,
            status_code="A",
            source_status_code="A",
        )

    def test_protected_endpoints_and_role_permissions(self):
        # Unauthenticated blocked
        resp = self.client.get("/api/dashboard/")
        self.assertEqual(resp.status_code, 401)

        # Viewer can read dashboard but cannot override attendance
        self.client.force_authenticate(user=self.viewer)
        self.assertEqual(self.client.get("/api/dashboard/").status_code, 200)
        resp_ov = self.client.post(
            f"/api/attendance/{self.rec.id}/override/",
            {"status_code": "P", "override_reason": "test"},
            format="json",
        )
        self.assertEqual(resp_ov.status_code, 403)

        # Admin can override and creates AuditLog
        self.client.force_authenticate(user=self.admin)
        resp_ok = self.client.post(
            f"/api/attendance/{self.rec.id}/override/",
            {"status_code": "P", "override_reason": "Approved duty"},
            format="json",
        )
        self.assertEqual(resp_ok.status_code, 200)
        self.rec.refresh_from_db()
        self.assertEqual(self.rec.status_code, "P")
        self.assertTrue(self.rec.is_admin_overridden)
        self.assertTrue(AuditLog.objects.filter(action="ATTENDANCE_OVERRIDE").exists())

        # Admin creates a REPORT_VIEWER user (Reports & Download only)
        with patch("attendance.views.sync_user_account_to_supabase", return_value={"ok": True, "skipped": True}):
            create_resp = self.client.post(
                "/api/users/",
                {"username": "report_only", "password": "StrongPass123!", "role": UserProfile.ROLE_REPORT_VIEWER},
                format="json",
            )
        self.assertEqual(create_resp.status_code, 201)
        self.assertEqual(create_resp.json()["role"], UserProfile.ROLE_REPORT_VIEWER)
        rep_user = User.objects.get(username="report_only")

        self.client.force_authenticate(user=rep_user)
        # Allowed: reports preview, export download, filters, sync status
        self.assertEqual(self.client.get("/api/attendance/").status_code, 200)
        self.assertEqual(self.client.get("/api/reports/export/?format=pdf&report_type=daily").status_code, 200)
        self.assertEqual(self.client.get("/api/departments/").status_code, 200)
        self.assertEqual(self.client.get("/api/employees/").status_code, 200)
        # Blocked: dashboard, monthly, settings, devices, sync monitor, users, import wizard
        for blocked_url in [
            "/api/dashboard/",
            "/api/attendance/monthly/",
            "/api/policy/",
            "/api/holidays/",
            "/api/devices/",
            "/api/sync/monitor/",
            "/api/whatsapp/preview/",
            "/api/users/",
        ]:
            self.assertEqual(self.client.get(blocked_url).status_code, 403, f"{blocked_url} should be 403")
        self.assertEqual(self.client.post("/api/import/preview/").status_code, 403)

        # Admin can disable & delete the non-superuser report user
        self.client.force_authenticate(user=self.admin)
        with patch("attendance.views.sync_user_account_to_supabase", return_value={"ok": True}):
            patch_resp = self.client.patch(f"/api/users/{rep_user.id}/", {"is_active": False}, format="json")
        self.assertEqual(patch_resp.status_code, 200)
        self.assertFalse(patch_resp.json()["is_active"])
        with patch("attendance.views.delete_user_account_from_supabase", return_value={"ok": True}):
            del_resp = self.client.delete(f"/api/users/{rep_user.id}/")
        self.assertEqual(del_resp.status_code, 200)
        self.assertFalse(User.objects.filter(pk=rep_user.id).exists())

    def test_whatsapp_disabled_by_default_and_mocked_send(self):
        cfg = WhatsAppConfig.get_solo()
        self.assertFalse(cfg.enabled)

        msg, stats = compose_daily_attendance_message(date(2026, 12, 14))
        self.assertIn("IRSHAD ENGLISH SCHOOL", msg)
        self.assertEqual(stats["absent"], 1)

        # Must skip when disabled
        skipped = send_whatsapp_message("Principal", "919999999999", msg, date(2026, 12, 14))
        self.assertEqual(skipped.status, WhatsAppDeliveryLog.STATUS_SKIPPED)

        # Enable with fake credentials & mock Graph API
        cfg.enabled = True
        cfg.phone_number_id = "123456789"
        cfg.access_token = "test-token"
        cfg.save()

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"messages": [{"id": "wamid.test123"}]}
        with patch("attendance.services.whatsapp_service.requests.post", return_value=mock_resp):
            sent = send_whatsapp_message("Principal", "919999999999", msg, date(2026, 12, 14))
        self.assertEqual(sent.status, WhatsAppDeliveryLog.STATUS_SENT)
        self.assertEqual(sent.provider_message_id, "wamid.test123")

        # Weekend weekly summary + QR bridge mocked delivery (auto-prepends 91 for 10-digit numbers)
        self.emp.phone_number = "9496841165"
        self.emp.save()
        wk_msg, wk_stats = compose_weekly_attendance_message(date(2026, 12, 14))
        self.assertIn("WEEKEND WEEKLY ATTENDANCE REPORT", wk_msg)
        self.assertEqual(wk_stats["absent"], 1)

        cfg.provider = WhatsAppConfig.PROVIDER_BRIDGE
        cfg.recipients_json = [{"name": "Principal", "role": "Principal", "phone": "9037432353", "active": True}]
        cfg.weekly_send_to_teachers = True
        cfg.weekly_attach_pdf = True
        cfg.save()

        bridge_resp = MagicMock()
        bridge_resp.status_code = 200
        bridge_resp.content = b'{"ok": true, "messageId": "qr.msg.1"}'
        bridge_resp.json.return_value = {"ok": True, "messageId": "qr.msg.1"}
        with patch("attendance.services.whatsapp_service.requests.post", return_value=bridge_resp) as post_mock:
            wk_logs = send_weekly_reports(date(2026, 12, 14))
        self.assertEqual(len(wk_logs), 2)
        self.assertTrue(all(l.status == WhatsAppDeliveryLog.STATUS_SENT for l in wk_logs))
        self.assertEqual({l.recipient_phone for l in wk_logs}, {"919037432353", "919496841165"})
        teacher_calls = [c.kwargs["json"] for c in post_mock.call_args_list if c.kwargs["json"].get("to") == "919496841165"]
        self.assertEqual(len(teacher_calls), 1)
        self.assertEqual(teacher_calls[0]["mimetype"], "image/png")
        self.assertTrue(teacher_calls[0]["fileName"].endswith(".png"))
        import base64 as _b64
        self.assertTrue(_b64.b64decode(teacher_calls[0]["documentBase64"]).startswith(b"\x89PNG"))

        self.client.force_authenticate(user=self.admin)
        self.assertEqual(self.client.get("/api/whatsapp/weekly-preview/?date=2026-12-14").status_code, 200)
        card_prev = self.client.get("/api/whatsapp/weekly-card-preview/?date=2026-12-14")
        self.assertEqual(card_prev.status_code, 200)
        self.assertTrue(_b64.b64decode(card_prev.json()["imageBase64"]).startswith(b"\x89PNG"))

        # Individual teacher daily, absent & late alerts
        with patch("attendance.services.whatsapp_service.requests.post", return_value=bridge_resp):
            td_logs = send_teacher_daily_reports(date(2026, 12, 14))
            abs_logs = send_absent_teacher_alerts(date(2026, 12, 14))
            # Duplicate auto-run on same date should skip already-sent absent alert
            abs_dup = send_absent_teacher_alerts(date(2026, 12, 14))
        self.assertEqual(len(td_logs), 1)
        self.assertEqual(len(abs_logs), 1)
        self.assertEqual(len(abs_dup), 0)

        self.rec.status_code = "P"
        self.rec.actual_in = "08:36:00"
        self.rec.is_late = True
        self.rec.school_late_minutes = 6
        self.rec.save()
        with patch("attendance.services.whatsapp_service.requests.post", return_value=bridge_resp):
            late_logs = send_late_teacher_alerts(date(2026, 12, 14))
            resp_late = self.client.post("/api/whatsapp/send-late-alerts/", {"date": "2026-12-14"}, format="json")
        self.assertEqual(len(late_logs), 1)
        self.assertEqual(resp_late.status_code, 200)

        # Monthly Attendance Image Templates & Admin Dispatch
        m_prev = self.client.get("/api/whatsapp/monthly-preview/?month=2026-12")
        self.assertEqual(m_prev.status_code, 200)
        self.assertEqual(len(m_prev.json()["templates"]), 3)
        for tpl_id in ("dark", "light", "emerald"):
            m_card = self.client.get(f"/api/whatsapp/monthly-card-preview/?month=2026-12&template={tpl_id}")
            self.assertEqual(m_card.status_code, 200)
            self.assertTrue(_b64.b64decode(m_card.json()["imageBase64"]).startswith(b"\x89PNG"))

        with patch("attendance.services.whatsapp_service.requests.post", return_value=bridge_resp) as m_post:
            resp_monthly = self.client.post(
                "/api/whatsapp/send-monthly/",
                {"month": "2026-12", "template": "light", "include_teachers": True, "include_admin": True},
                format="json",
            )
        self.assertEqual(resp_monthly.status_code, 200)
        self.assertEqual(len(resp_monthly.json()), 2)
        m_teacher = [c.kwargs["json"] for c in m_post.call_args_list if c.kwargs["json"].get("to") == "919496841165"]
        self.assertEqual(len(m_teacher), 1)
        self.assertEqual(m_teacher[0]["mimetype"], "image/png")
        self.assertTrue(_b64.b64decode(m_teacher[0]["documentBase64"]).startswith(b"\x89PNG"))
        m_admin = [c.kwargs["json"] for c in m_post.call_args_list if c.kwargs["json"].get("to") == "919037432353"]
        self.assertEqual(len(m_admin), 1)
        self.assertTrue(m_admin[0]["fileName"].endswith(".xlsx"))

        # Viewer must be blocked from Admin monthly send
        self.client.force_authenticate(user=self.viewer)
        self.assertEqual(
            self.client.post("/api/whatsapp/send-monthly/", {"month": "2026-12"}, format="json").status_code,
            403,
        )


class DeterministicRulesAndSyncRegressionTests(TestCase):
    """Covers all Section 21 regression scenarios for rules, auto-checkout, sync, Excel wizard & API."""

    def setUp(self):
        self.policy = AttendancePolicy.get_solo()
        self.policy.school_start_time = "08:30"
        self.policy.school_end_time = "14:00"
        self.policy.duplicate_protection_minutes = 30
        self.policy.checkin_debounce_minutes = 30
        self.policy.checkout_debounce_minutes = 30
        self.policy.grace_late_minutes = 0
        self.policy.grace_early_minutes = 15
        self.policy.auto_checkout_enabled = True
        self.policy.auto_checkout_time = "18:00"
        self.policy.save()

        self.dept = Department.objects.create(name="Teaching", short_name="Teaching")
        self.emp = Employee.objects.create(
            employee_code="201",
            device_code="201",
            full_name="Fathima Beevi",
            department=self.dept,
        )
        self.device = Device.objects.create(
            source_id=6,
            name="Main Terminal",
            serial_number="JNP2240200879",
            ip_address="192.168.1.22",
        )

    def _raw(self, d: date, hh: int, mm: int, ss: int = 0) -> RawPunchLog:
        dt = timezone.make_aware(datetime(d.year, d.month, d.day, hh, mm, ss))
        return RawPunchLog.objects.create(
            source_table="ESSL_TCP",
            device=self.device,
            employee=self.emp,
            user_code="201",
            punch_time=dt,
            source_device_serial="JNP2240200879",
        )

    def test_duplicate_lock_anchored_to_last_accepted_event(self):
        """Scenarios 1-4 & 7: 08:20 IN; 08:21, 08:23, 08:40 ignored; 14:00 OUT."""
        d = date(2026, 12, 10)
        punches = [
            self._raw(d, 8, 20),
            self._raw(d, 8, 21),
            self._raw(d, 8, 23),
            self._raw(d, 8, 40),
            self._raw(d, 14, 0),
        ]
        rec = AttendanceRecord.objects.create(
            employee=self.emp, attendance_date=d, department=self.dept
        )
        apply_policy_to_record(rec, self.policy, raw_times=punches)
        rec.save()

        self.assertEqual(rec.status_code, "P")
        self.assertEqual(rec.punctuality_status, AttendanceRecord.PUNCTUALITY_ON_TIME)
        self.assertEqual(rec.actual_in, "08:20:00")
        self.assertEqual(rec.actual_out, "14:00:00")
        self.assertEqual(rec.checkout_source, AttendanceRecord.CHECKOUT_PHYSICAL)
        self.assertTrue(rec.verified_checkout)
        self.assertEqual(RawPunchLog.objects.filter(is_ignored=True).count(), 3)
        self.assertEqual(IgnoredPunchLog.objects.count(), 3)

    def test_late_arrival_keeps_present_and_afternoon_checkin(self):
        """Scenarios 5 & 6: After 08:30 is P + LATE (0m grace); 12:15 first punch is check-in (never checkout)."""
        d0 = date(2026, 12, 10)
        rec0 = AttendanceRecord.objects.create(
            employee=self.emp, attendance_date=d0, department=self.dept
        )
        apply_policy_to_record(rec0, self.policy, raw_times=[self._raw(d0, 8, 30, 33), self._raw(d0, 14, 0)])
        self.assertFalse(rec0.is_late)
        self.assertEqual(rec0.school_late_minutes, 0)

        rec0_late = AttendanceRecord(employee=self.emp, attendance_date=date(2026, 12, 9), department=self.dept)
        apply_policy_to_record(
            rec0_late,
            self.policy,
            raw_times=[self._raw(date(2026, 12, 9), 8, 31, 0), self._raw(date(2026, 12, 9), 14, 0)],
        )
        self.assertTrue(rec0_late.is_late)
        self.assertEqual(rec0_late.school_late_minutes, 1)

        d1 = date(2026, 12, 11)
        rec1 = AttendanceRecord.objects.create(
            employee=self.emp, attendance_date=d1, department=self.dept
        )
        apply_policy_to_record(rec1, self.policy, raw_times=[self._raw(d1, 8, 35), self._raw(d1, 14, 5)])
        self.assertEqual(rec1.status_code, "P")
        self.assertFalse(rec1.is_half_day)
        self.assertTrue(rec1.is_late)
        self.assertEqual(rec1.school_late_minutes, 5)
        self.assertEqual(rec1.punctuality_status, AttendanceRecord.PUNCTUALITY_LATE)

        # Scenario 6: Afternoon arrival on working weekday (12:15 IN, 12:17 ignored, 17:15 OUT -> Present Afternoon Check-in)
        d2 = date(2026, 12, 16)
        rec2 = AttendanceRecord.objects.create(
            employee=self.emp, attendance_date=d2, department=self.dept
        )
        apply_policy_to_record(
            rec2,
            self.policy,
            raw_times=[self._raw(d2, 12, 15), self._raw(d2, 12, 17), self._raw(d2, 17, 15)],
        )
        self.assertEqual(rec2.actual_in, "12:15:00")
        self.assertEqual(rec2.actual_out, "17:15:00")
        self.assertIn("Afternoon", rec2.detailed_status)

    def test_early_departure_auto_checkout_and_delayed_physical_replacement(self):
        """Scenarios 8, 9, 10, 11, 17: Early out, missing out, 18:00 AUTO, out-of-order replacement."""
        d_early = date(2026, 12, 7)
        rec_e = AttendanceRecord.objects.create(
            employee=self.emp, attendance_date=d_early, department=self.dept
        )
        apply_policy_to_record(rec_e, self.policy, raw_times=[self._raw(d_early, 8, 25), self._raw(d_early, 13, 15)])
        self.assertEqual(rec_e.status_code, "P")
        self.assertTrue(rec_e.is_early_departure)
        self.assertEqual(rec_e.school_early_minutes, 45)
        self.assertEqual(rec_e.punctuality_status, AttendanceRecord.PUNCTUALITY_EARLY_DEPARTURE)

        d_auto = date(2026, 12, 14)
        p_in = self._raw(d_auto, 8, 25)
        rec_a = AttendanceRecord.objects.create(
            employee=self.emp, attendance_date=d_auto, department=self.dept
        )
        apply_policy_to_record(rec_a, self.policy, raw_times=[p_in])
        rec_a.save()
        self.assertEqual(rec_a.status_code, "P")
        self.assertTrue(rec_a.missed_out_punch)
        self.assertEqual(rec_a.checkout_source, AttendanceRecord.CHECKOUT_NONE)

        before_18 = timezone.make_aware(datetime(2026, 12, 14, 15, 0))
        res_early_job = run_auto_checkout_job(target_date=d_auto, policy=self.policy, now_local=before_18)
        self.assertEqual(res_early_job["applied"], 0)

        after_18 = timezone.make_aware(datetime(2026, 12, 14, 18, 5))
        res_job = run_auto_checkout_job(target_date=d_auto, policy=self.policy, now_local=after_18)
        self.assertEqual(res_job["applied"], 1)
        self.assertEqual(run_auto_checkout_job(target_date=d_auto, policy=self.policy, now_local=after_18)["applied"], 0)

        rec_a.refresh_from_db()
        self.assertEqual(rec_a.checkout_source, AttendanceRecord.CHECKOUT_AUTO)
        self.assertFalse(rec_a.verified_checkout)
        self.assertEqual(rec_a.overtime_minutes, 0)
        self.assertGreater(rec_a.estimated_work_minutes, 0)

        p_late_out = self._raw(d_auto, 19, 10)
        apply_policy_to_record(rec_a, self.policy, raw_times=[p_late_out, p_in])
        rec_a.save()
        self.assertEqual(rec_a.checkout_source, AttendanceRecord.CHECKOUT_PHYSICAL)
        self.assertTrue(rec_a.verified_checkout)
        self.assertEqual(rec_a.actual_out, "19:10:00")
        self.assertTrue(
            AttendanceCorrection.objects.filter(
                attendance_record=rec_a, correction_type=AttendanceCorrection.TYPE_AUTO_TO_PHYSICAL
            ).exists()
        )

    def test_essl_disconnect_retry_and_duplicate_fetch_idempotency(self):
        """Scenarios 12 & 16: Offline machine marks DeviceHealth unreachable; duplicate fetches deduplicated."""
        class _FailingZK:
            def __init__(self, *args, **kwargs):
                pass
            def connect(self):
                raise TimeoutError("192.168.1.22 timed out")

        with self.assertRaises(ConnectionError):
            fetch_from_essl_device(
                ip="192.168.1.22",
                device_obj=self.device,
                max_retries=2,
                retry_delay_base=0.0,
                zk_factory=_FailingZK,
            )
        health = DeviceHealth.objects.get(device=self.device)
        self.assertFalse(health.is_reachable)
        self.assertEqual(health.consecutive_failures, 1)

        class _LogItem:
            def __init__(self, uid, ts):
                self.user_id = uid
                self.timestamp = ts
                self.status = 1
                self.punch = 0

        class _MockConn:
            def get_serialnumber(self): return "JNP2240200879"
            def get_firmware_version(self): return "Ver 6.60"
            def get_device_name(self): return "x 2008"
            def get_time(self): return datetime(2026, 12, 15, 9, 0, 0)
            def get_users(self): return [MagicMock(user_id="201")]
            def get_attendance(self):
                return [_LogItem("201", datetime(2026, 12, 15, 8, 28, 0)), _LogItem("999", datetime(2026, 12, 15, 8, 29, 0))]
            def disconnect(self): pass

        class _MockZK:
            def __init__(self, *args, **kwargs): pass
            def connect(self): return _MockConn()

        r1 = fetch_from_essl_device(device_obj=self.device, zk_factory=_MockZK)
        r2 = fetch_from_essl_device(device_obj=self.device, zk_factory=_MockZK)
        self.assertEqual(r1["inserted_count"], 2)
        self.assertEqual(r2["inserted_count"], 0)
        self.assertEqual(r1["unmapped_user_codes"], ["999"])

    def test_sync_queue_offline_recovery_and_recalculation(self):
        """Scenarios 13, 14, 15, 18: Queue handles Supabase outage cleanly and recovers; rule changes recalculate."""
        with patch("attendance.services.cloud_sync_service.is_supabase_target_available", return_value=True):
            added = enqueue_entities("DEPARTMENT", [self.dept.id])
            self.assertEqual(added, 1)
            with patch(
                "attendance.services.cloud_sync_service.transaction.atomic",
                side_effect=RuntimeError("Supabase connection reset"),
            ):
                fail_res = process_sync_queue()
            self.assertFalse(fail_res["ok"])
            self.assertEqual(fail_res["failed"], 1)
            qitem = SyncQueueItem.objects.first()
            self.assertEqual(qitem.status, SyncQueueItem.STATUS_FAILED)
            self.assertEqual(retry_failed_queue_items(), 1)

        d = date(2026, 12, 5)
        rec = AttendanceRecord.objects.create(
            employee=self.emp, attendance_date=d, department=self.dept
        )
        apply_policy_to_record(rec, self.policy, raw_times=[self._raw(d, 8, 35), self._raw(d, 14, 0)])
        rec.save()
        rv = AttendanceRuleVersion.objects.create(
            version_number=2,
            name="Strict 08:40",
            department=self.dept,
            rules_json={"school_start_time": "08:40", "grace_late_minutes": 0},
        )
        prev = preview_recalculation(policy=self.policy, start_date=d, end_date=d, rule_version=rv)
        self.assertEqual(prev["changed_count"], 1)
        applied = apply_recalculation(policy=self.policy, start_date=d, end_date=d, rule_version=rv)
        self.assertEqual(applied["updated_count"], 1)
        rec.refresh_from_db()
        self.assertFalse(rec.is_late)

    def test_monthly_register_excel_and_import_wizard_validation(self):
        """Scenarios 19 & 20: Monthly register 4 sheets + A4 setup; Wizard rejects invalid/duplicate imports."""
        d = date(2026, 12, 10)
        AttendanceRecord.objects.create(
            employee=self.emp,
            attendance_date=d,
            department=self.dept,
            actual_in="08:25:00",
            actual_out="18:00:00",
            checkout_source=AttendanceRecord.CHECKOUT_AUTO,
            status_code="P",
            work_duration_minutes=575,
        )
        xlsx_reg = export_monthly_register_excel(2026, 12)
        import io as _io, openpyxl as _openpyxl
        wb = _openpyxl.load_workbook(_io.BytesIO(xlsx_reg))
        self.assertEqual(wb.sheetnames, ["Monthly Register", "In-Out Times", "Raw Punches", "Exceptions"])
        ws = wb["Monthly Register"]
        self.assertEqual(int(ws.page_setup.paperSize), int(ws.PAPERSIZE_A4))
        self.assertEqual(ws.cell(row=6, column=14).value, "AO")
        wb.close()

        tpl_bytes = generate_import_template_excel("HOLIDAYS")
        self.assertTrue(tpl_bytes.startswith(b"PK"))
        csv_payload = (
            "holiday_date,name,holiday_type,description\n"
            "2026-12-25,Christmas,Public,Break\n"
            "2026-12-25,Duplicate,Public,Dup\n"
            "bad-date,Invalid,Public,Err\n"
        ).encode("utf-8")
        headers, rows = parse_tabular_upload(csv_payload, "holidays.csv")
        res = commit_wizard_import("HOLIDAYS", headers, rows, overwrite_existing=False)
        self.assertEqual(res["created_count"], 1)
        self.assertEqual(res["error_count"], 2)
        self.assertEqual(res["skipped_count"], 1)
        err_xlsx = generate_import_error_report_excel(res["errors"])
        self.assertTrue(err_xlsx.startswith(b"PK"))

    def test_sync_monitor_and_import_api_endpoints(self):
        client = APIClient()
        admin = User.objects.create_superuser("adm_mon", "adm@test.local", "StrongPass123!")
        UserProfile.objects.create(user=admin, role=UserProfile.ROLE_ADMIN)
        client.force_authenticate(user=admin)

        mon_resp = client.get("/api/sync/monitor/")
        self.assertEqual(mon_resp.status_code, 200)
        self.assertIn("metrics", mon_resp.json())
        self.assertIn("local_db_connected", mon_resp.json()["metrics"])
        self.assertEqual(client.get("/api/import/template/?type=EMPLOYEES").status_code, 200)

        # Export API endpoints (PDF, XLSX, CSV, Monthly Register)
        pdf_resp = client.get("/api/reports/export/?format=pdf&report_type=daily")
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertTrue(pdf_resp.content.startswith(b"%PDF"))
        xlsx_resp = client.get("/api/reports/export/?format=xlsx&report_type=daily")
        self.assertEqual(xlsx_resp.status_code, 200)
        self.assertTrue(xlsx_resp.content.startswith(b"PK"))
        reg_resp = client.get("/api/reports/export/?format=xlsx&report_type=monthly_register&month=2026-12")
        self.assertEqual(reg_resp.status_code, 200)
        self.assertTrue(reg_resp.content.startswith(b"PK"))

        # Token persists across single-device logout so other devices stay logged in
        from rest_framework.authtoken.models import Token
        tok, _ = Token.objects.get_or_create(user=admin)
        self.assertEqual(client.post("/api/auth/logout/").status_code, 200)
        self.assertTrue(Token.objects.filter(key=tok.key).exists())
        self.assertEqual(client.post("/api/auth/logout/", {"all_devices": True}).status_code, 200)
        self.assertFalse(Token.objects.filter(key=tok.key).exists())
