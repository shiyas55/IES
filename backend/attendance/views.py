"""REST API views for Irshad English School Smart Attendance Automation."""

from __future__ import annotations

import json
import os
import tempfile
import time as _time
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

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
    Shift,
    SyncLog,
    SyncQueueItem,
    UserProfile,
    WhatsAppConfig,
    WhatsAppDeliveryLog,
)
from attendance.permissions import (
    IsAdminOrNonReportReadOnly,
    IsAdminOrPrincipalReadOnly,
    IsAdminRole,
    IsNotReportViewer,
    IsSuperAdmin,
    get_user_role,
)
from attendance.serializers import (
    AttendanceCorrectionSerializer,
    AttendancePolicySerializer,
    AttendanceRecordSerializer,
    AttendanceRuleVersionSerializer,
    AuditLogSerializer,
    DepartmentSerializer,
    DeviceHealthSerializer,
    DeviceSerializer,
    EmployeeSerializer,
    HolidaySerializer,
    IgnoredPunchLogSerializer,
    LeaveRecordSerializer,
    RawPunchLogSerializer,
    ServiceHeartbeatSerializer,
    ShiftSerializer,
    SyncLogSerializer,
    SyncQueueItemSerializer,
    UserAccountSerializer,
    WhatsAppConfigSerializer,
    WhatsAppDeliveryLogSerializer,
)
from attendance.services.cloud_sync_service import (
    check_internet_connectivity,
    delete_user_account_from_supabase,
    enqueue_all_unsynced,
    enqueue_entities,
    get_supabase_storage_status,
    is_supabase_target_available,
    process_sync_queue,
    reconcile_with_supabase,
    retry_failed_queue_items,
    sync_lightweight_students_to_supabase,
    sync_user_account_to_supabase,
    test_local_db_connection,
    test_supabase_connection,
)
from attendance.services.excel_wizard_service import (
    IMPORT_SCHEMAS,
    commit_wizard_import,
    generate_import_error_report_excel,
    generate_import_template_excel,
    parse_tabular_upload,
    validate_wizard_rows,
)
from attendance.services.report_service import (
    export_attendance_csv,
    export_attendance_excel,
    export_attendance_pdf,
    export_monthly_register_excel,
)
from attendance.services.rules_engine import (
    apply_recalculation,
    preview_recalculation,
    recalculate_records_for_policy,
    run_auto_checkout_job,
)
from attendance.services.sync_service import (
    import_from_excel,
    sync_from_essl_direct,
    sync_from_smartoffice,
)
from integrations.essl_device import test_essl_connection
from attendance.management.commands.run_sync_worker import get_active_sync_interval_minutes
from attendance.services.monthly_card_image import (
    MONTHLY_TEMPLATES,
    render_teacher_monthly_report_png,
)
from attendance.services.weekly_card_image import render_teacher_weekly_report_png
from attendance.services.whatsapp_service import (
    compose_daily_attendance_message,
    compose_monthly_attendance_message,
    compose_teacher_monthly_message,
    compose_weekly_attendance_message,
    connect_whatsapp_bridge,
    disconnect_whatsapp_bridge,
    get_whatsapp_bridge_status,
    send_absent_teacher_alerts,
    send_daily_reports_to_recipients,
    send_late_teacher_alerts,
    send_monthly_reports,
    send_teacher_daily_reports,
    send_weekly_reports,
    send_whatsapp_message,
)
from integrations.smartoffice_reader import probe_smartoffice_status


def _client_ip(request) -> str:
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def _record_audit(request, action: str, target_model: str = "", target_id: str = "", summary: str = "") -> None:
    user = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
    AuditLog.objects.create(
        actor=user,
        actor_username=user.username if user else "anonymous",
        action=action,
        target_model=target_model,
        target_id=str(target_id),
        summary=summary,
        ip_address=_client_ip(request),
    )


def _parse_date_param(raw: str | None, fallback: date | None = None) -> date | None:
    if not raw:
        return fallback
    try:
        return datetime.strptime(raw.strip(), "%Y-%m-%d").date()
    except ValueError:
        return fallback


_SYNC_STATUS_CACHE: dict[str, object] = {"ts": 0.0, "payload": None}
_COUNTS_CACHE: dict[str, object] = {"ts": 0.0, "records": 0, "punches": 0}


def _build_sync_status_payload(force_refresh: bool = False) -> dict:
    from django.db import connections

    now_epoch = _time.monotonic()
    if (
        not force_refresh
        and _SYNC_STATUS_CACHE["payload"] is not None
        and (now_epoch - float(_SYNC_STATUS_CACHE["ts"])) < 12.0
    ):
        return dict(_SYNC_STATUS_CACHE["payload"])

    policy = AttendancePolicy.get_solo()
    on_vercel = bool(os.getenv("VERCEL"))
    is_postgres = "postgresql" in connections.databases.get("default", {}).get("ENGINE", "")
    probe = (
        {"reachable": False, "mdb_path": "", "ldb_active": False, "modified_at": None}
        if (on_vercel or is_postgres)
        else probe_smartoffice_status(policy.smartoffice_mdb_path)
    )
    hb = ServiceHeartbeat.objects.filter(service_name="sync_worker").first()
    phys_device = Device.objects.filter(is_virtual=False).order_by("-is_real_time", "id").first()
    health = DeviceHealth.objects.filter(device=phys_device).first() if phys_device else DeviceHealth.objects.first()

    # Cache expensive table COUNT(*) queries for 60s on Postgres WAN
    if force_refresh or (now_epoch - float(_COUNTS_CACHE["ts"])) >= 60.0 or not (on_vercel or is_postgres):
        _COUNTS_CACHE["records"] = AttendanceRecord.objects.count()
        _COUNTS_CACHE["punches"] = RawPunchLog.objects.count()
        _COUNTS_CACHE["ts"] = now_epoch
    total_records_cached = int(_COUNTS_CACHE["records"])
    total_punches_cached = int(_COUNTS_CACHE["punches"])

    local_mdb = bool(probe["reachable"])
    hb_recent = bool(
        hb
        and hb.last_heartbeat_at
        and (timezone.now() - hb.last_heartbeat_at) <= timedelta(minutes=15)
        and hb.status != ServiceHeartbeat.STATUS_STOPPED
    )
    if on_vercel or is_postgres:
        connected = True
        mode = "CLOUD_SYNC"
        last_success_ts = (
            (hb.last_cloud_sync_at or hb.last_heartbeat_at)
            if hb
            else (health.last_successful_fetch_at if health else None)
        )
        last_status = hb.status if hb else "CONNECTED"
        last_error = hb.last_error if hb else ""
    else:
        last_success = (
            SyncLog.objects.filter(status__in=[SyncLog.STATUS_SUCCESS, SyncLog.STATUS_PARTIAL])
            .order_by("-finished_at")
            .first()
        )
        last_any = SyncLog.objects.order_by("-started_at").first()
        essl_live = bool(
            health
            and health.is_reachable
            and health.last_successful_fetch_at
            and (timezone.now() - health.last_successful_fetch_at) <= timedelta(minutes=10)
        )
        connected = local_mdb or hb_recent or essl_live
        mode = "LIVE_DB" if (local_mdb or essl_live) else "IMPORT_MODE"
        last_success_ts = (
            (last_success.finished_at if last_success else None)
            or (health.last_successful_fetch_at if health else None)
        )
        last_status = last_any.status if last_any else (hb.status if hb else None)
        last_error = last_any.error_message if last_any and last_any.status == SyncLog.STATUS_FAILED else ""

    payload = {
        "is_local_pc": not on_vercel,
        "mode": mode,
        "connected": connected,
        "worker_online": hb_recent,
        "mdb_reachable": probe["reachable"],
        "mdb_path": probe["mdb_path"],
        "ldb_active": probe["ldb_active"],
        "mdb_modified_at": probe["modified_at"],
        "last_successful_sync": last_success_ts,
        "last_sync_status": last_status,
        "last_sync_error": last_error,
        "total_records_imported": total_records_cached,
        "total_raw_punches": total_punches_cached,
        "failed_imports": 0 if (on_vercel or is_postgres) else SyncLog.objects.filter(status=SyncLog.STATUS_FAILED).count(),
        "sync_interval_minutes": policy.sync_interval_minutes,
        "morning_sync_interval_minutes": policy.morning_sync_interval_minutes,
        "afternoon_sync_interval_minutes": policy.afternoon_sync_interval_minutes,
        "active_sync_interval_minutes": get_active_sync_interval_minutes(policy, timezone.localtime())[0],
        "active_sync_window": get_active_sync_interval_minutes(policy, timezone.localtime())[1],
        "last_device_download": (
            (health.last_successful_fetch_at if health else None)
            or (phys_device.last_log_download_at if phys_device else None)
        ),
        "device_name": phys_device.name if phys_device else "Principal Room",
        "device_ip": phys_device.ip_address if phys_device else "192.168.1.22",
        "device_fetch_interval_seconds": getattr(policy, "device_fetch_interval_seconds", 30),
        "supabase_sync_interval_seconds": getattr(policy, "supabase_sync_interval_seconds", 15),
        "queue_pending": 0 if (on_vercel or is_postgres) else SyncQueueItem.objects.filter(status__in=[SyncQueueItem.STATUS_PENDING, SyncQueueItem.STATUS_FAILED]).count(),
        "queue_failed": 0 if (on_vercel or is_postgres) else SyncQueueItem.objects.filter(status__in=[SyncQueueItem.STATUS_FAILED, SyncQueueItem.STATUS_DEAD_LETTER]).count(),
    }
    _SYNC_STATUS_CACHE["payload"] = payload
    _SYNC_STATUS_CACHE["ts"] = now_epoch
    return dict(payload)


def _user_assigned_divisions(user) -> list[dict]:
    from students.models import Division

    return [
        {
            "id": str(d.id),
            "class_id": str(d.school_class_id),
            "class_name": d.school_class.name,
            "name": d.name,
        }
        for d in Division.objects.filter(class_teacher=user).select_related("school_class")
    ]


@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request):
    username = (request.data.get("username") or "").strip()
    password = request.data.get("password") or ""
    if not username or not password:
        return Response(
            {"detail": "Username and password are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    user = authenticate(request, username=username, password=password)
    if user is None:
        for matched_user in User.objects.filter(username__iexact=username).order_by("-is_active", "-id"):
            if matched_user.username == username:
                continue
            cand = authenticate(request, username=matched_user.username, password=password)
            if cand is not None:
                user = cand
                break
    if user is None:
        return Response(
            {"detail": "Invalid username or password."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    if not user.is_active:
        return Response(
            {"detail": "This account is disabled."},
            status=status.HTTP_403_FORBIDDEN,
        )
    token, _ = Token.objects.get_or_create(user=user)
    role = get_user_role(user)
    portal_mode = (request.data.get("portal") or "").strip().upper()
    if portal_mode == "TEACHER" and role != UserProfile.ROLE_TEACHER:
        return Response(
            {"detail": "This Teacher Login URL is restricted to Class Teacher accounts."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if portal_mode == "OFFICIAL" and role not in {UserProfile.ROLE_OFFICIAL, UserProfile.ROLE_REPORT_VIEWER}:
        return Response(
            {"detail": "This Official Login URL is restricted to Official / Report Viewer accounts."},
            status=status.HTTP_403_FORBIDDEN,
        )
    AuditLog.objects.create(
        actor=user,
        actor_username=user.username,
        action="LOGIN",
        target_model="User",
        target_id=str(user.id),
        summary=f"User '{user.username}' logged in ({role}).",
        ip_address=_client_ip(request),
    )
    last_login_info = None
    if role == UserProfile.ROLE_TEACHER:
        try:
            from students.models import TeacherLoginLog
            from attendance.services.cloud_sync_service import sync_single_teacher_login_log_to_supabase

            tlog = TeacherLoginLog.record_login(
                user=user,
                portal=portal_mode or "TEACHER",
                ip_address=_client_ip(request),
                user_agent=request.META.get("HTTP_USER_AGENT", ""),
                status_val=TeacherLoginLog.STATUS_LOGGED_IN,
            )
            last_login_info = {
                "status": tlog.status,
                "logged_in_at": tlog.logged_in_at.isoformat(),
                "device_label": tlog.device_label,
                "source": tlog.source,
                "portal": tlog.portal,
            }
            if is_supabase_target_available():
                import threading

                threading.Thread(
                    target=sync_single_teacher_login_log_to_supabase,
                    args=(user.username,),
                    daemon=True,
                ).start()
        except Exception:
            last_login_info = None
    return Response(
        {
            "token": token.key,
            "user": {
                "id": user.id,
                "username": user.username,
                "first_name": user.first_name,
                "email": user.email,
                "role": role,
                "is_superuser": bool(user.is_superuser),
                "assigned_divisions": _user_assigned_divisions(user),
                "last_login_log": last_login_info,
                "is_local_pc": not bool(os.getenv("VERCEL")),
            },
        }
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    _record_audit(request, "LOGOUT", "User", str(request.user.id), f"User '{request.user.username}' logged out.")
    if get_user_role(request.user) == UserProfile.ROLE_TEACHER:
        try:
            from students.models import TeacherLoginLog
            from attendance.services.cloud_sync_service import sync_single_teacher_login_log_to_supabase

            TeacherLoginLog.mark_logged_out(request.user)
            if is_supabase_target_available():
                import threading

                threading.Thread(
                    target=sync_single_teacher_login_log_to_supabase,
                    args=(request.user.username,),
                    daemon=True,
                ).start()
        except Exception:
            pass
    # Keep token alive for other devices unless explicitly signing out everywhere
    if str(request.data.get("all_devices", "")).lower() in ("1", "true", "yes"):
        Token.objects.filter(user=request.user).delete()
    return Response({"detail": "Logged out successfully."})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me_view(request):
    role = get_user_role(request.user)
    last_login_info = None
    if role == UserProfile.ROLE_TEACHER:
        try:
            from students.models import TeacherLoginLog

            tlog = TeacherLoginLog.objects.filter(teacher=request.user).order_by("-logged_in_at").first()
            if tlog:
                last_login_info = {
                    "status": tlog.status,
                    "logged_in_at": tlog.logged_in_at.isoformat(),
                    "device_label": tlog.device_label,
                    "source": tlog.source,
                    "portal": tlog.portal,
                }
        except Exception:
            last_login_info = None
    return Response(
        {
            "id": request.user.id,
            "username": request.user.username,
            "first_name": request.user.first_name,
            "email": request.user.email,
            "role": role,
            "is_superuser": bool(request.user.is_superuser),
            "assigned_divisions": _user_assigned_divisions(request.user),
            "last_login_log": last_login_info,
            "is_local_pc": not bool(os.getenv("VERCEL")),
        }
    )


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def dashboard_view(request):
    latest_date = AttendanceRecord.objects.order_by("-attendance_date").values_list("attendance_date", flat=True).first()
    requested_date = _parse_date_param(request.query_params.get("date"))
    target_date = requested_date or latest_date or timezone.localdate()

    # Single query per active department count + single query for day records (fast over WAN Postgres)
    dept_emp_counts = dict(
        Employee.objects.filter(is_active=True)
        .values("department_id")
        .annotate(total=Count("id"))
        .values_list("department_id", "total")
    )
    active_staff_count = sum(dept_emp_counts.values())

    day_records = list(
        AttendanceRecord.objects.filter(
            attendance_date=target_date, employee__is_active=True
        )
        .select_related("employee", "department", "overridden_by")
        .order_by("department__name", "employee__full_name")
    )

    present = sum(1 for r in day_records if r.status_code in ("P", "WOP"))
    absent = sum(1 for r in day_records if r.status_code == "A")
    half_day = sum(1 for r in day_records if r.status_code in ("½P", "½P(WO)"))
    late = sum(1 for r in day_records if r.is_late)
    early = sum(1 for r in day_records if r.is_early_departure)
    on_leave = sum(1 for r in day_records if r.status_code == "L" or r.is_on_leave)
    weekly_off = sum(1 for r in day_records if r.status_code == "WO")
    holiday = sum(1 for r in day_records if r.status_code == "HO" or r.is_holiday)
    auto_checkout = sum(1 for r in day_records if r.checkout_source == AttendanceRecord.CHECKOUT_AUTO)
    missing_checkout = sum(
        1
        for r in day_records
        if r.missed_out_punch and r.checkout_source == AttendanceRecord.CHECKOUT_NONE
    )

    denominator = present + absent + half_day + on_leave
    attendance_pct = round(((present + 0.5 * half_day) / denominator) * 100, 1) if denominator > 0 else 0.0

    by_dept: dict[int, list[AttendanceRecord]] = defaultdict(list)
    for rec in day_records:
        by_dept[rec.department_id].append(rec)

    dept_stats = []
    for dept in Department.objects.filter(is_active=True).order_by("name"):
        d_recs = by_dept.get(dept.id, [])
        d_total = dept_emp_counts.get(dept.id, 0)
        d_p = sum(1 for r in d_recs if r.status_code in ("P", "WOP"))
        d_a = sum(1 for r in d_recs if r.status_code == "A")
        d_hp = sum(1 for r in d_recs if r.status_code in ("½P", "½P(WO)"))
        d_late = sum(1 for r in d_recs if r.is_late)
        d_wo = sum(1 for r in d_recs if r.status_code == "WO")
        d_den = d_p + d_a + d_hp
        d_pct = round(((d_p + 0.5 * d_hp) / d_den) * 100, 1) if d_den > 0 else 0.0
        dept_stats.append(
            {
                "department_id": dept.id,
                "department_name": dept.name,
                "total": d_total,
                "present": d_p,
                "absent": d_a,
                "half_day": d_hp,
                "late": d_late,
                "weekly_off": d_wo,
                "percentage": d_pct,
            }
        )

    # 14-day attendance trend ending at target_date
    trend_start = target_date - timedelta(days=13)
    trend_qs = (
        AttendanceRecord.objects.filter(
            attendance_date__gte=trend_start,
            attendance_date__lte=target_date,
            employee__is_active=True,
        )
        .values("attendance_date")
        .annotate(
            present=Count("id", filter=Q(status_code__in=["P", "WOP"])),
            half_day=Count("id", filter=Q(status_code__in=["½P", "½P(WO)"])),
            absent=Count("id", filter=Q(status_code="A")),
            late=Count("id", filter=Q(is_late=True)),
            weekly_off=Count("id", filter=Q(status_code="WO")),
        )
        .order_by("attendance_date")
    )
    trend = [
        {
            "date": row["attendance_date"].isoformat(),
            "label": row["attendance_date"].strftime("%d %b"),
            "present": row["present"],
            "half_day": row["half_day"],
            "absent": row["absent"],
            "late": row["late"],
            "weekly_off": row["weekly_off"],
        }
        for row in trend_qs
    ]

    recent_punches = RawPunchLogSerializer(
        RawPunchLog.objects.select_related("employee", "employee__department", "device")[:20],
        many=True,
    ).data

    today_records = AttendanceRecordSerializer(day_records, many=True).data

    return Response(
        {
            "selected_date": target_date.isoformat(),
            "latest_available_date": latest_date.isoformat() if latest_date else None,
            "cards": {
                "total_employees": active_staff_count,
                "present": present,
                "absent": absent,
                "half_day": half_day,
                "late": late,
                "early_departure": early,
                "on_leave": on_leave,
                "weekly_off": weekly_off,
                "holiday": holiday,
                "auto_checkout": auto_checkout,
                "missing_checkout": missing_checkout,
                "attendance_percentage": attendance_pct,
            },
            "departments": dept_stats,
            "trend": trend,
            "recent_punches": recent_punches,
            "records": today_records,
            "sync_status": _build_sync_status_payload(),
        }
    )


class DepartmentViewSet(viewsets.ModelViewSet):
    serializer_class = DepartmentSerializer
    permission_classes = [IsAdminOrPrincipalReadOnly]

    def get_queryset(self):
        return Department.objects.annotate(
            employee_count=Count("employees", filter=Q(employees__is_active=True))
        ).order_by("name")


class EmployeeViewSet(viewsets.ModelViewSet):
    serializer_class = EmployeeSerializer
    permission_classes = [IsAdminOrPrincipalReadOnly]

    def get_queryset(self):
        qs = Employee.objects.select_related("department").all()
        dept = self.request.query_params.get("department")
        active = self.request.query_params.get("active")
        search = (self.request.query_params.get("search") or "").strip()
        if dept:
            qs = qs.filter(department_id=dept)
        if active in ("true", "1"):
            qs = qs.filter(is_active=True)
        elif active in ("false", "0"):
            qs = qs.filter(is_active=False)
        else:
            qs = qs.filter(is_active=True)
        if search:
            qs = qs.filter(
                Q(full_name__icontains=search)
                | Q(employee_code__icontains=search)
                | Q(department__name__icontains=search)
            )
        return qs.order_by("department__name", "full_name")

    def perform_update(self, serializer):
        emp = serializer.save()
        enqueue_entities("EMPLOYEE", [emp.id])
        _record_audit(
            self.request,
            "UPDATE_EMPLOYEE",
            "Employee",
            str(emp.id),
            f"Updated staff {emp.employee_code} ({emp.full_name}), phone='{emp.phone_number}'.",
        )


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def employee_attendance_history(request, pk: int):
    try:
        emp = Employee.objects.select_related("department").get(pk=pk)
    except Employee.DoesNotExist:
        return Response({"detail": "Employee not found."}, status=status.HTTP_404_NOT_FOUND)

    start_date = _parse_date_param(request.query_params.get("start_date"))
    end_date = _parse_date_param(request.query_params.get("end_date"))
    qs = AttendanceRecord.objects.filter(employee=emp).select_related("department", "employee")
    if start_date:
        qs = qs.filter(attendance_date__gte=start_date)
    if end_date:
        qs = qs.filter(attendance_date__lte=end_date)

    records = list(qs.order_by("-attendance_date")[:120])
    summary = {
        "present": sum(1 for r in records if r.status_code in ("P", "WOP")),
        "absent": sum(1 for r in records if r.status_code == "A"),
        "half_day": sum(1 for r in records if r.status_code in ("½P", "½P(WO)")),
        "late": sum(1 for r in records if r.is_late),
        "early": sum(1 for r in records if r.is_early_departure),
        "weekly_off": sum(1 for r in records if r.status_code == "WO"),
    }
    return Response(
        {
            "employee": EmployeeSerializer(emp).data,
            "summary": summary,
            "records": AttendanceRecordSerializer(records, many=True).data,
        }
    )


def _filter_attendance_queryset(request):
    qs = AttendanceRecord.objects.select_related(
        "employee", "department", "overridden_by"
    ).filter(employee__is_active=True)

    target_date = _parse_date_param(request.query_params.get("date"))
    start_date = _parse_date_param(request.query_params.get("start_date"))
    end_date = _parse_date_param(request.query_params.get("end_date"))
    dept = request.query_params.get("department")
    emp_id = request.query_params.get("employee")
    status_code = request.query_params.get("status")
    late_only = request.query_params.get("late_only")
    early_only = request.query_params.get("early_only")
    search = (request.query_params.get("search") or "").strip()

    if target_date:
        qs = qs.filter(attendance_date=target_date)
    if start_date:
        qs = qs.filter(attendance_date__gte=start_date)
    if end_date:
        qs = qs.filter(attendance_date__lte=end_date)
    if dept:
        qs = qs.filter(department_id=dept)
    if emp_id:
        qs = qs.filter(employee_id=emp_id)
    if status_code:
        if status_code == "P":
            qs = qs.filter(status_code__in=["P", "WOP"])
        elif status_code == "½P":
            qs = qs.filter(status_code__in=["½P", "½P(WO)"])
        else:
            qs = qs.filter(status_code=status_code)
    if late_only in ("true", "1"):
        qs = qs.filter(is_late=True)
    if early_only in ("true", "1"):
        qs = qs.filter(is_early_departure=True)
    if search:
        qs = qs.filter(
            Q(employee__full_name__icontains=search)
            | Q(employee__employee_code__icontains=search)
            | Q(department__name__icontains=search)
        )
    return qs.order_by("-attendance_date", "department__name", "employee__full_name")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def attendance_list_view(request):
    qs = _filter_attendance_queryset(request)
    if request.query_params.get("paginate") in ("1", "true", "yes"):
        page_num = int(request.query_params.get("page") or 1)
        page_size = max(10, min(200, int(request.query_params.get("page_size") or 50)))
        paginator = Paginator(qs, page_size)
        page_obj = paginator.get_page(page_num)
        return Response(
            {
                "count": paginator.count,
                "page": page_obj.number,
                "total_pages": paginator.num_pages,
                "results": AttendanceRecordSerializer(page_obj.object_list, many=True).data,
            }
        )
    return Response(AttendanceRecordSerializer(qs[:500], many=True).data)


@api_view(["POST"])
@permission_classes([IsAdminRole])
def attendance_override_view(request, pk: int):
    try:
        rec = AttendanceRecord.objects.select_related("employee").get(pk=pk)
    except AttendanceRecord.DoesNotExist:
        return Response({"detail": "Attendance record not found."}, status=status.HTTP_404_NOT_FOUND)

    new_status = (request.data.get("status_code") or "").strip()
    reason = (request.data.get("override_reason") or "").strip()
    valid_statuses = {c[0] for c in AttendanceRecord.STATUS_CHOICES}
    if new_status not in valid_statuses:
        return Response(
            {"detail": f"Invalid status_code '{new_status}'."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not reason:
        return Response(
            {"detail": "An administrator override reason is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    old_status = rec.status_code
    before_snap = {
        "status_code": rec.status_code,
        "actual_in": rec.actual_in,
        "actual_out": rec.actual_out,
        "checkout_source": rec.checkout_source,
    }
    rec.status_code = new_status
    if request.data.get("actual_in"):
        rec.actual_in = str(request.data["actual_in"]).strip()[:32]
    if request.data.get("actual_out"):
        rec.actual_out = str(request.data["actual_out"]).strip()[:32]
        rec.checkout_source = AttendanceRecord.CHECKOUT_MANUAL
        rec.verified_checkout = True
        rec.missed_out_punch = False
        rec.is_system_entry_out = False
    rec.is_half_day = new_status in {AttendanceRecord.STATUS_HALF_DAY, AttendanceRecord.STATUS_HALF_WEEKLY_OFF}
    rec.is_admin_overridden = True
    rec.override_reason = reason
    rec.overridden_by = request.user
    rec.overridden_at = timezone.now()
    rec.sync_version = (rec.sync_version or 1) + 1
    rec.save()

    AttendanceCorrection.objects.create(
        attendance_record=rec,
        correction_type=AttendanceCorrection.TYPE_MANUAL_OVERRIDE,
        before_json=before_snap,
        after_json={
            "status_code": rec.status_code,
            "actual_in": rec.actual_in,
            "actual_out": rec.actual_out,
            "checkout_source": rec.checkout_source,
        },
        reason=reason[:255],
        source="CLOUD" if os.getenv("VERCEL") else "LOCAL",
        actor=request.user,
        actor_username=request.user.username,
    )
    enqueue_entities("ATTENDANCE_RECORD", [rec.id])

    _record_audit(
        request,
        "ATTENDANCE_OVERRIDE",
        "AttendanceRecord",
        str(rec.id),
        f"{rec.employee.employee_code} ({rec.employee.full_name}) on {rec.attendance_date}: {old_status} -> {new_status} ({reason})",
    )
    return Response(AttendanceRecordSerializer(rec).data)


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def monthly_attendance_view(request):
    month_param = (request.query_params.get("month") or "").strip()
    if not month_param:
        latest = AttendanceRecord.objects.order_by("-attendance_date").first()
        ref = latest.attendance_date if latest else timezone.localdate()
        year, month = ref.year, ref.month
    else:
        try:
            dt = datetime.strptime(month_param, "%Y-%m")
            year, month = dt.year, dt.month
        except ValueError:
            return Response(
                {"detail": "Invalid month format. Expected YYYY-MM."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    dept = request.query_params.get("department")
    search = (request.query_params.get("search") or "").strip()

    emp_qs = Employee.objects.filter(is_active=True).select_related("department")
    if dept:
        emp_qs = emp_qs.filter(department_id=dept)
    if search:
        emp_qs = emp_qs.filter(
            Q(full_name__icontains=search) | Q(employee_code__icontains=search)
        )

    rec_qs = AttendanceRecord.objects.filter(
        attendance_date__year=year,
        attendance_date__month=month,
        employee__is_active=True,
    ).select_related("employee", "department")
    if dept:
        rec_qs = rec_qs.filter(department_id=dept)

    by_emp: dict[int, list[AttendanceRecord]] = defaultdict(list)
    for rec in rec_qs:
        by_emp[rec.employee_id].append(rec)

    rows = []
    for emp in emp_qs.order_by("department__name", "full_name"):
        recs = by_emp.get(emp.id, [])
        p = sum(1 for r in recs if r.status_code in ("P", "WOP"))
        hp = sum(1 for r in recs if r.status_code in ("½P", "½P(WO)"))
        a = sum(1 for r in recs if r.status_code == "A")
        wo = sum(1 for r in recs if r.status_code == "WO")
        ho = sum(1 for r in recs if r.status_code == "HO")
        lv = sum(1 for r in recs if r.status_code == "L" or r.is_on_leave)
        late = sum(1 for r in recs if r.is_late)
        early = sum(1 for r in recs if r.is_early_departure)
        work_mins = sum(r.work_duration_minutes for r in recs)
        den = p + a + hp + lv
        pct = round(((p + 0.5 * hp) / den) * 100, 1) if den > 0 else 0.0

        day_map = {r.attendance_date.day: r.status_code for r in recs}
        rows.append(
            {
                "employee_id": emp.id,
                "employee_code": emp.employee_code,
                "employee_name": emp.full_name,
                "department_name": emp.department.name,
                "present": p,
                "half_day": hp,
                "absent": a,
                "weekly_off": wo,
                "holiday": ho,
                "leave": lv,
                "late_count": late,
                "early_count": early,
                "work_minutes": work_mins,
                "attendance_percentage": pct,
                "days": day_map,
            }
        )

    return Response({"month": f"{year:04d}-{month:02d}", "rows": rows})


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def raw_punches_view(request):
    qs = RawPunchLog.objects.select_related("employee", "employee__department", "device")
    target_date = _parse_date_param(request.query_params.get("date"))
    emp_id = request.query_params.get("employee")
    search = (request.query_params.get("search") or "").strip()
    if target_date:
        qs = qs.filter(punch_time__date=target_date)
    if emp_id:
        qs = qs.filter(employee_id=emp_id)
    if search:
        qs = qs.filter(
            Q(user_code__icontains=search)
            | Q(employee__full_name__icontains=search)
            | Q(employee__employee_code__icontains=search)
        )
    return Response(RawPunchLogSerializer(qs[:300], many=True).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def export_report_view(request):
    fmt = (request.query_params.get("format") or "xlsx").lower()
    report_type = (request.query_params.get("report_type") or "daily").lower()
    color_mode = (request.query_params.get("color_mode") or "").upper() or None
    orientation = (request.query_params.get("orientation") or "landscape").lower()
    time_format = (request.query_params.get("time_format") or "12h").lower()

    if report_type == "monthly_register":
        month_param = (request.query_params.get("month") or "").strip()
        if month_param:
            try:
                dt = datetime.strptime(month_param, "%Y-%m")
                year, month = dt.year, dt.month
            except ValueError:
                ref = timezone.localdate()
                year, month = ref.year, ref.month
        else:
            latest = AttendanceRecord.objects.order_by("-attendance_date").first()
            ref = latest.attendance_date if latest else timezone.localdate()
            year, month = ref.year, ref.month
        dept_id = request.query_params.get("department")
        dept_int = int(dept_id) if (dept_id and str(dept_id).isdigit()) else None
        data = export_monthly_register_excel(
            year=year,
            month=month,
            department_id=dept_int,
            color_mode=color_mode,
            orientation=orientation,
        )
        _record_audit(
            request,
            "EXPORT_MONTHLY_REGISTER",
            "AttendanceRecord",
            f"{year:04d}-{month:02d}",
            f"Exported Monthly Register for {year:04d}-{month:02d} ({color_mode or 'DEFAULT'}).",
        )
        resp = HttpResponse(
            data,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resp["Content-Disposition"] = f'attachment; filename="ies_monthly_register_{year:04d}_{month:02d}.xlsx"'
        resp["Access-Control-Expose-Headers"] = "Content-Disposition"
        resp["Cache-Control"] = "no-store"
        return resp

    qs = _filter_attendance_queryset(request)

    title_map = {
        "daily": "Daily Staff Attendance Report",
        "absent": "Absent Staff Report",
        "late": "Late Arrivals Report",
        "early": "Early Departures Report",
        "department": "Department-Wise Attendance Report",
        "individual": "Individual Teacher Attendance Report",
        "monthly": "Monthly Attendance Detailed Report",
    }
    if report_type == "absent":
        qs = qs.filter(status_code="A")
    elif report_type == "late":
        qs = qs.filter(is_late=True)
    elif report_type == "early":
        qs = qs.filter(is_early_departure=True)

    records = list(qs)
    title = title_map.get(report_type, "Attendance Report")
    d_label = request.query_params.get("date") or (
        f"{request.query_params.get('start_date', '')} to {request.query_params.get('end_date', '')}".strip(" to")
    )

    _record_audit(
        request,
        "EXPORT_REPORT",
        "AttendanceRecord",
        report_type,
        f"Exported {len(records)} records as {fmt.upper()} ({report_type}).",
    )

    if fmt == "csv":
        data = export_attendance_csv(records)
        resp = HttpResponse(data, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="ies_{report_type}_attendance.csv"'
        resp["Access-Control-Expose-Headers"] = "Content-Disposition"
        resp["Cache-Control"] = "no-store"
        return resp
    if fmt == "pdf":
        data = export_attendance_pdf(records, title=title, subtitle=d_label)
        resp = HttpResponse(data, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="ies_{report_type}_attendance.pdf"'
        resp["Access-Control-Expose-Headers"] = "Content-Disposition"
        resp["Cache-Control"] = "no-store"
        return resp

    data = export_attendance_excel(
        records,
        title=title,
        subtitle=d_label,
        color_mode=color_mode,
        orientation=orientation,
        time_format=time_format,
    )
    resp = HttpResponse(
        data,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = f'attachment; filename="ies_{report_type}_attendance.xlsx"'
    resp["Access-Control-Expose-Headers"] = "Content-Disposition"
    resp["Cache-Control"] = "no-store"
    return resp


class HolidayViewSet(viewsets.ModelViewSet):
    queryset = Holiday.objects.all()
    serializer_class = HolidaySerializer
    permission_classes = [IsAdminOrNonReportReadOnly]


class LeaveRecordViewSet(viewsets.ModelViewSet):
    queryset = LeaveRecord.objects.select_related("employee", "employee__department").all()
    serializer_class = LeaveRecordSerializer
    permission_classes = [IsAdminOrNonReportReadOnly]

    def perform_create(self, serializer):
        leave = serializer.save(approved_by=self.request.user)
        _record_audit(
            self.request,
            "CREATE_LEAVE",
            "LeaveRecord",
            str(leave.id),
            f"Leave recorded for {leave.employee.full_name} on {leave.leave_date} ({leave.leave_type}).",
        )


@api_view(["GET", "PATCH"])
@permission_classes([IsAdminOrNonReportReadOnly])
def policy_view(request):
    policy = AttendancePolicy.get_solo()
    if request.method == "GET":
        return Response(AttendancePolicySerializer(policy).data)

    serializer = AttendancePolicySerializer(policy, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    policy = serializer.save()
    policy.config_version = (policy.config_version or 1) + 1
    policy.save(update_fields=["config_version", "updated_at"])
    enqueue_entities("ATTENDANCE_POLICY", [policy.id])

    recalculated = 0
    if request.data.get("recalculate"):
        res = apply_recalculation(
            policy=policy,
            include_overridden=False,
            actor=request.user,
            reason="Policy update recalculation",
        )
        recalculated = res["updated_count"]
        enqueue_entities("ATTENDANCE_RECORD", res.get("updated_record_ids", []))

    _record_audit(
        request,
        "UPDATE_POLICY",
        "AttendancePolicy",
        str(policy.id),
        f"Updated school attendance policy (use_smartoffice_status_as_truth={policy.use_smartoffice_status_as_truth}, recalculated={recalculated}).",
    )
    data = AttendancePolicySerializer(policy).data
    data["recalculated_count"] = recalculated
    return Response(data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def sync_status_view(request):
    logs = SyncLog.objects.order_by("-started_at")[:30]
    return Response(
        {
            "status": _build_sync_status_payload(),
            "logs": SyncLogSerializer(logs, many=True).data,
        }
    )


@api_view(["POST"])
@permission_classes([IsAdminRole])
def trigger_sync_view(request):
    full_history = bool(request.data.get("full_history", False))
    sync_log = sync_from_smartoffice(full_history=full_history)
    _record_audit(
        request,
        "MANUAL_SYNC",
        "SyncLog",
        str(sync_log.id),
        f"Manual SmartOffice sync finished with status {sync_log.status} (created={sync_log.records_created}, updated={sync_log.records_updated}).",
    )
    return Response(SyncLogSerializer(sync_log).data)


@api_view(["POST"])
@permission_classes([IsAdminRole])
@parser_classes([MultiPartParser])
def import_excel_view(request):
    upload = request.FILES.get("file")
    if not upload:
        return Response(
            {"detail": "Please upload a .xls or .xlsx attendance report file."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    suffix = Path(upload.name).suffix.lower()
    if suffix not in {".xls", ".xlsx", ".xlsm"}:
        return Response(
            {"detail": "Unsupported file type. Upload .xls or .xlsx."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            for chunk in upload.chunks():
                tmp.write(chunk)
            tmp_path = tmp.name
        sync_log = import_from_excel(tmp_path)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)

    _record_audit(
        request,
        "EXCEL_IMPORT",
        "SyncLog",
        str(sync_log.id),
        f"Imported Excel '{upload.name}': status={sync_log.status}, fetched={sync_log.records_fetched}, created={sync_log.records_created}, updated={sync_log.records_updated}.",
    )
    return Response(SyncLogSerializer(sync_log).data)


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def devices_view(request):
    devices = Device.objects.all()
    shifts = Shift.objects.all()
    return Response(
        {
            "devices": DeviceSerializer(devices, many=True).data,
            "shifts": ShiftSerializer(shifts, many=True).data,
            "sync_status": _build_sync_status_payload(),
        }
    )


@api_view(["GET", "PATCH"])
@permission_classes([IsAdminOrNonReportReadOnly])
def whatsapp_config_view(request):
    cfg = WhatsAppConfig.get_solo()
    if request.method == "GET":
        return Response(WhatsAppConfigSerializer(cfg).data)
    serializer = WhatsAppConfigSerializer(cfg, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    cfg = serializer.save()
    _record_audit(
        request,
        "UPDATE_WHATSAPP_CONFIG",
        "WhatsAppConfig",
        str(cfg.id),
        f"Updated WhatsApp settings (enabled={cfg.enabled}, recipients={len(cfg.recipients_json or [])}).",
    )
    return Response(WhatsAppConfigSerializer(cfg).data)


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def whatsapp_preview_view(request):
    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    target_date = _parse_date_param(
        request.query_params.get("date"),
        fallback=latest.attendance_date if latest else timezone.localdate(),
    )
    msg, stats = compose_daily_attendance_message(target_date)
    return Response({"message": msg, "stats": stats})


@api_view(["POST"])
@permission_classes([IsAdminRole])
def whatsapp_send_test_view(request):
    cfg = WhatsAppConfig.get_solo()
    phone = (request.data.get("phone") or "").strip()
    name = (request.data.get("name") or "Test Recipient").strip()
    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    target_date = _parse_date_param(
        request.data.get("date"),
        fallback=latest.attendance_date if latest else timezone.localdate(),
    )
    mode = (request.data.get("mode") or "daily").lower()
    att_bytes: bytes | None = None
    att_name = ""
    att_mime = "application/pdf"
    if mode == "weekly":
        msg, _ = compose_weekly_attendance_message(target_date)
    elif mode == "monthly":
        yr, mo = _parse_month_param(request.data.get("month"), target_date)
        template_style = (request.data.get("template") or "dark").strip().lower()
        emp_id = request.data.get("employee_id")
        emp = (
            Employee.objects.filter(pk=emp_id, is_active=True).select_related("department").first()
            if emp_id
            else None
        ) or (
            Employee.objects.filter(is_active=True).exclude(phone_number="").select_related("department").order_by("full_name").first()
            or Employee.objects.filter(is_active=True).select_related("department").order_by("full_name").first()
        )
        if emp and getattr(cfg, "provider", "CLOUD_API") == "QR_BRIDGE":
            import calendar as _cal

            last_day = _cal.monthrange(yr, mo)[1]
            recs = list(
                AttendanceRecord.objects.filter(
                    employee=emp,
                    attendance_date__gte=date(yr, mo, 1),
                    attendance_date__lte=date(yr, mo, last_day),
                )
                .select_related("employee", "department")
                .order_by("attendance_date")
            )
            att_bytes = render_teacher_monthly_report_png(emp, yr, mo, recs, template_style=template_style)
            att_name = f"ies_monthly_test_{emp.employee_code}_{yr}_{mo:02d}.png"
            att_mime = "image/png"
            msg = compose_teacher_monthly_message(emp, yr, mo)
        else:
            msg, _ = compose_monthly_attendance_message(yr, mo)
    else:
        msg, _ = compose_daily_attendance_message(target_date)
    log = send_whatsapp_message(
        recipient_name=name,
        recipient_phone=phone,
        message_text=msg,
        report_date=target_date,
        message_type="TEST",
        force_manual=(getattr(cfg, "provider", "CLOUD_API") == "QR_BRIDGE"),
        attachment_bytes=att_bytes,
        attachment_filename=att_name,
        attachment_mimetype=att_mime,
    )
    _record_audit(
        request,
        "WHATSAPP_TEST",
        "WhatsAppDeliveryLog",
        str(log.id),
        f"Triggered test WhatsApp report ({log.status}).",
    )
    return Response(WhatsAppDeliveryLogSerializer(log).data)


@api_view(["POST"])
@permission_classes([IsAdminRole])
def whatsapp_send_daily_view(request):
    cfg = WhatsAppConfig.get_solo()
    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    target_date = _parse_date_param(
        request.data.get("date"),
        fallback=latest.attendance_date if latest else timezone.localdate(),
    )
    logs = send_daily_reports_to_recipients(
        target_date,
        force_manual=(getattr(cfg, "provider", "CLOUD_API") == "QR_BRIDGE"),
    )
    _record_audit(
        request,
        "WHATSAPP_DAILY_SEND",
        "WhatsAppDeliveryLog",
        target_date.isoformat(),
        f"Dispatched daily WhatsApp summary for {target_date} to {len(logs)} recipient(s).",
    )
    return Response(WhatsAppDeliveryLogSerializer(logs, many=True).data)


@api_view(["POST"])
@permission_classes([IsAdminRole])
def whatsapp_send_teacher_daily_view(request):
    cfg = WhatsAppConfig.get_solo()
    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    target_date = _parse_date_param(
        request.data.get("date"),
        fallback=latest.attendance_date if latest else timezone.localdate(),
    )
    logs = send_teacher_daily_reports(
        target_date,
        force_manual=(getattr(cfg, "provider", "CLOUD_API") == "QR_BRIDGE"),
    )
    _record_audit(
        request,
        "WHATSAPP_TEACHER_DAILY",
        "WhatsAppDeliveryLog",
        target_date.isoformat(),
        f"Dispatched daily individual WhatsApp reports for {target_date} to {len(logs)} teacher(s).",
    )
    return Response(WhatsAppDeliveryLogSerializer(logs, many=True).data)


@api_view(["POST"])
@permission_classes([IsAdminRole])
def whatsapp_send_absent_alerts_view(request):
    cfg = WhatsAppConfig.get_solo()
    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    target_date = _parse_date_param(
        request.data.get("date"),
        fallback=latest.attendance_date if latest else timezone.localdate(),
    )
    emp_id = request.data.get("employee_id")
    dept_id = request.data.get("department_id")
    logs = send_absent_teacher_alerts(
        target_date,
        force_manual=(getattr(cfg, "provider", "CLOUD_API") == "QR_BRIDGE"),
        employee_id=int(emp_id) if emp_id else None,
        department_id=int(dept_id) if dept_id else None,
    )
    _record_audit(
        request,
        "WHATSAPP_ABSENT_ALERTS",
        "WhatsAppDeliveryLog",
        target_date.isoformat(),
        f"Dispatched absent WhatsApp alerts for {target_date} to {len(logs)} teacher(s).",
    )
    return Response(WhatsAppDeliveryLogSerializer(logs, many=True).data)


@api_view(["POST"])
@permission_classes([IsAdminRole])
def whatsapp_send_late_alerts_view(request):
    cfg = WhatsAppConfig.get_solo()
    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    target_date = _parse_date_param(
        request.data.get("date"),
        fallback=latest.attendance_date if latest else timezone.localdate(),
    )
    emp_id = request.data.get("employee_id")
    dept_id = request.data.get("department_id")
    logs = send_late_teacher_alerts(
        target_date,
        force_manual=(getattr(cfg, "provider", "CLOUD_API") == "QR_BRIDGE"),
        employee_id=int(emp_id) if emp_id else None,
        department_id=int(dept_id) if dept_id else None,
    )
    _record_audit(
        request,
        "WHATSAPP_LATE_ALERTS",
        "WhatsAppDeliveryLog",
        target_date.isoformat(),
        f"Dispatched late WhatsApp alerts for {target_date} to {len(logs)} teacher(s).",
    )
    return Response(WhatsAppDeliveryLogSerializer(logs, many=True).data)


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def whatsapp_weekly_preview_view(request):
    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    target_date = _parse_date_param(
        request.query_params.get("date"),
        fallback=latest.attendance_date if latest else timezone.localdate(),
    )
    msg, stats = compose_weekly_attendance_message(target_date)
    return Response({"message": msg, "stats": stats})


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def whatsapp_weekly_card_preview_view(request):
    import base64 as _b64

    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    target_date = _parse_date_param(
        request.query_params.get("date"),
        fallback=latest.attendance_date if latest else timezone.localdate(),
    )
    week_start = target_date - timedelta(days=6)
    emp_id = request.query_params.get("employee_id")
    emp = None
    if emp_id:
        emp = Employee.objects.filter(pk=emp_id, is_active=True).select_related("department").first()
    if emp is None:
        emp = (
            Employee.objects.filter(is_active=True)
            .exclude(phone_number="")
            .select_related("department")
            .order_by("full_name")
            .first()
        ) or Employee.objects.filter(is_active=True).select_related("department").order_by("full_name").first()
    if emp is None:
        return Response({"imageBase64": "", "employee": None, "week_start": week_start.isoformat(), "week_end": target_date.isoformat()})

    recs = list(
        AttendanceRecord.objects.filter(
            employee=emp,
            attendance_date__gte=week_start,
            attendance_date__lte=target_date,
        )
        .select_related("employee", "department")
        .order_by("attendance_date")
    )
    png_bytes = render_teacher_weekly_report_png(emp, week_start, target_date, recs)
    return Response({
        "imageBase64": _b64.b64encode(png_bytes).decode("ascii"),
        "employee": {"id": emp.id, "full_name": emp.full_name, "employee_code": emp.employee_code},
        "week_start": week_start.isoformat(),
        "week_end": target_date.isoformat(),
    })


def _parse_month_param(raw_month: str | None, fallback: date) -> tuple[int, int]:
    cleaned = str(raw_month or "").strip()
    if cleaned and "-" in cleaned:
        try:
            parts = cleaned.split("-")
            yr, mo = int(parts[0]), int(parts[1])
            if 2000 <= yr <= 2100 and 1 <= mo <= 12:
                return yr, mo
        except (ValueError, IndexError):
            pass
    return fallback.year, fallback.month


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def whatsapp_monthly_preview_view(request):
    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    fallback = latest.attendance_date if latest else timezone.localdate()
    yr, mo = _parse_month_param(request.query_params.get("month"), fallback)
    msg, stats = compose_monthly_attendance_message(yr, mo)
    templates = [{"id": k, "label": v["label"]} for k, v in MONTHLY_TEMPLATES.items()]
    return Response({"message": msg, "stats": stats, "templates": templates})


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def whatsapp_monthly_card_preview_view(request):
    import base64 as _b64
    import calendar as _cal

    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    fallback = latest.attendance_date if latest else timezone.localdate()
    yr, mo = _parse_month_param(request.query_params.get("month"), fallback)
    template_style = (request.query_params.get("template") or "dark").strip().lower()
    if template_style not in MONTHLY_TEMPLATES:
        template_style = "dark"

    emp_id = request.query_params.get("employee_id")
    emp = None
    if emp_id:
        emp = Employee.objects.filter(pk=emp_id, is_active=True).select_related("department").first()
    if emp is None:
        emp = (
            Employee.objects.filter(is_active=True)
            .exclude(phone_number="")
            .select_related("department")
            .order_by("full_name")
            .first()
        ) or Employee.objects.filter(is_active=True).select_related("department").order_by("full_name").first()

    month_str = f"{yr:04d}-{mo:02d}"
    if emp is None:
        return Response({
            "imageBase64": "",
            "employee": None,
            "month": month_str,
            "template": template_style,
            "templates": [{"id": k, "label": v["label"]} for k, v in MONTHLY_TEMPLATES.items()],
        })

    last_day = _cal.monthrange(yr, mo)[1]
    recs = list(
        AttendanceRecord.objects.filter(
            employee=emp,
            attendance_date__gte=date(yr, mo, 1),
            attendance_date__lte=date(yr, mo, last_day),
        )
        .select_related("employee", "department")
        .order_by("attendance_date")
    )
    png_bytes = render_teacher_monthly_report_png(emp, yr, mo, recs, template_style=template_style)
    return Response({
        "imageBase64": _b64.b64encode(png_bytes).decode("ascii"),
        "employee": {"id": emp.id, "full_name": emp.full_name, "employee_code": emp.employee_code},
        "month": month_str,
        "template": template_style,
        "templates": [{"id": k, "label": v["label"]} for k, v in MONTHLY_TEMPLATES.items()],
    })


@api_view(["POST"])
@permission_classes([IsAdminRole])
def whatsapp_send_monthly_view(request):
    cfg = WhatsAppConfig.get_solo()
    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    fallback = latest.attendance_date if latest else timezone.localdate()
    yr, mo = _parse_month_param(request.data.get("month"), fallback)
    include_teachers = bool(request.data.get("include_teachers", True))
    include_admin = bool(request.data.get("include_admin", True))
    template_style = (request.data.get("template") or "dark").strip().lower()
    if template_style not in MONTHLY_TEMPLATES:
        template_style = "dark"
    emp_id = request.data.get("employee_id")
    logs = send_monthly_reports(
        yr,
        mo,
        include_teachers=include_teachers,
        include_admin=include_admin,
        force_manual=(getattr(cfg, "provider", "CLOUD_API") == "QR_BRIDGE"),
        template_style=template_style,
        employee_id=int(emp_id) if emp_id else None,
    )
    _record_audit(
        request,
        "WHATSAPP_MONTHLY_SEND",
        "WhatsAppDeliveryLog",
        f"{yr:04d}-{mo:02d}",
        f"Dispatched full monthly report ({yr:04d}-{mo:02d}, template={template_style}) to {len(logs)} recipient(s).",
    )
    return Response(WhatsAppDeliveryLogSerializer(logs, many=True).data)


@api_view(["POST"])
@permission_classes([IsAdminRole])
def whatsapp_send_weekly_view(request):
    cfg = WhatsAppConfig.get_solo()
    latest = AttendanceRecord.objects.order_by("-attendance_date").first()
    target_date = _parse_date_param(
        request.data.get("date"),
        fallback=latest.attendance_date if latest else timezone.localdate(),
    )
    include_teachers = request.data.get("include_teachers")
    if include_teachers is not None:
        include_teachers = bool(include_teachers)
    logs = send_weekly_reports(
        target_date,
        include_teachers=include_teachers,
        force_manual=(getattr(cfg, "provider", "CLOUD_API") == "QR_BRIDGE"),
    )
    _record_audit(
        request,
        "WHATSAPP_WEEKLY_SEND",
        "WhatsAppDeliveryLog",
        target_date.isoformat(),
        f"Dispatched weekend weekly report ending {target_date} to {len(logs)} recipient(s).",
    )
    return Response(WhatsAppDeliveryLogSerializer(logs, many=True).data)


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def whatsapp_bridge_status_view(request):
    cfg = WhatsAppConfig.get_solo()
    return Response(get_whatsapp_bridge_status(cfg))


@api_view(["POST"])
@permission_classes([IsAdminRole])
def whatsapp_bridge_connect_view(request):
    if os.getenv("VERCEL"):
        return Response(
            {"ok": False, "error": "WhatsApp QR Bridge runs on the local school PC."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        from service_runner import start_whatsapp_bridge_hidden

        start_whatsapp_bridge_hidden()
        _time.sleep(0.8)
    except Exception:
        pass
    cfg = WhatsAppConfig.get_solo()
    force_fresh = bool(request.data.get("force_fresh", False))
    return Response(connect_whatsapp_bridge(cfg, force_fresh=force_fresh))


@api_view(["POST"])
@permission_classes([IsAdminRole])
def whatsapp_bridge_disconnect_view(request):
    if os.getenv("VERCEL"):
        return Response(
            {"ok": False, "error": "WhatsApp QR Bridge runs on the local school PC."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    cfg = WhatsAppConfig.get_solo()
    return Response(disconnect_whatsapp_bridge(cfg))


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def whatsapp_logs_view(request):
    logs = WhatsAppDeliveryLog.objects.order_by("-sent_at")[:100]
    return Response(WhatsAppDeliveryLogSerializer(logs, many=True).data)


@api_view(["GET"])
@permission_classes([IsAdminRole])
def audit_logs_view(request):
    logs = AuditLog.objects.order_by("-created_at")[:200]
    return Response(AuditLogSerializer(logs, many=True).data)


def _assign_teacher_divisions(user, role: str, data: dict) -> None:
    from students.models import Division

    if role != UserProfile.ROLE_TEACHER:
        Division.objects.filter(class_teacher=user).update(class_teacher=None)
        return
    if "assigned_division_ids" in data:
        div_ids = data.get("assigned_division_ids") or []
        Division.objects.filter(class_teacher=user).exclude(id__in=div_ids).update(class_teacher=None)
        if div_ids:
            Division.objects.filter(id__in=div_ids).update(class_teacher=user)
    elif "assigned_class_id" in data:
        cls_id = data.get("assigned_class_id")
        Division.objects.filter(class_teacher=user).update(class_teacher=None)
        if cls_id:
            Division.objects.filter(school_class_id=cls_id).update(class_teacher=user)


@api_view(["GET", "POST"])
@permission_classes([IsAdminRole])
def users_view(request):
    if request.method == "GET":
        users = User.objects.select_related("profile").order_by("username")
        return Response(UserAccountSerializer(users, many=True).data)

    username = (request.data.get("username") or "").strip()
    password = request.data.get("password") or ""
    email = (request.data.get("email") or "").strip()
    role = (request.data.get("role") or UserProfile.ROLE_REPORT_VIEWER).upper()
    min_pwd_len = 8 if role == UserProfile.ROLE_ADMIN else 4
    if not username or len(password) < min_pwd_len:
        return Response(
            {"detail": f"Username and a password of at least {min_pwd_len} characters are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if User.objects.filter(username=username).exists():
        return Response(
            {"detail": "Username already exists."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    allowed_roles = {
        UserProfile.ROLE_ADMIN,
        UserProfile.ROLE_PRINCIPAL,
        UserProfile.ROLE_STOREKEEPER,
        UserProfile.ROLE_ACCOUNTANT,
        UserProfile.ROLE_TEACHER,
        UserProfile.ROLE_OFFICIAL,
        UserProfile.ROLE_VIEWER,
        UserProfile.ROLE_REPORT_VIEWER,
    }
    if role not in allowed_roles:
        role = UserProfile.ROLE_REPORT_VIEWER

    first_name = (request.data.get("first_name") or request.data.get("teacher_name") or "").strip()
    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=first_name,
        is_staff=(role == UserProfile.ROLE_ADMIN),
    )
    UserProfile.objects.create(user=user, role=role)
    _assign_teacher_divisions(user, role, request.data)
    cloud_sync = sync_user_account_to_supabase(user, role)
    _record_audit(
        request,
        "CREATE_USER",
        "User",
        str(user.id),
        f"Created user '{username}' with role {role}.",
    )
    data = UserAccountSerializer(user).data
    data["cloud_synced"] = bool(cloud_sync.get("ok"))
    return Response(data, status=status.HTTP_201_CREATED)


@api_view(["PATCH", "DELETE"])
@permission_classes([IsAdminRole])
def user_detail_view(request, pk: int):
    try:
        target = User.objects.select_related("profile").get(pk=pk)
    except User.DoesNotExist:
        return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)

    if target.pk == request.user.pk:
        return Response(
            {"detail": "You cannot modify or delete your own signed-in account."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if target.is_superuser:
        return Response(
            {"detail": "Superuser account cannot be modified or deleted here."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if request.method == "DELETE":
        uname = target.username
        target.delete()
        delete_user_account_from_supabase(uname)
        _record_audit(request, "DELETE_USER", "User", str(pk), f"Deleted user '{uname}'.")
        return Response({"deleted": True, "username": uname})

    profile, _ = UserProfile.objects.get_or_create(user=target)
    if "first_name" in request.data or "teacher_name" in request.data:
        target.first_name = (request.data.get("first_name") or request.data.get("teacher_name") or "").strip()
    if "is_active" in request.data:
        target.is_active = bool(request.data.get("is_active"))
    if "role" in request.data:
        new_role = (request.data.get("role") or "").upper()
        if new_role in {
            UserProfile.ROLE_ADMIN,
            UserProfile.ROLE_PRINCIPAL,
            UserProfile.ROLE_STOREKEEPER,
            UserProfile.ROLE_ACCOUNTANT,
            UserProfile.ROLE_TEACHER,
            UserProfile.ROLE_OFFICIAL,
            UserProfile.ROLE_VIEWER,
            UserProfile.ROLE_REPORT_VIEWER,
        }:
            profile.role = new_role
            target.is_staff = new_role == UserProfile.ROLE_ADMIN
    if request.data.get("password"):
        pwd = str(request.data.get("password"))
        min_len = 8 if profile.role == UserProfile.ROLE_ADMIN else 4
        if len(pwd) < min_len:
            return Response(
                {"detail": f"Password must be at least {min_len} characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        target.set_password(pwd)

    target.save()
    profile.save()
    _assign_teacher_divisions(target, profile.role, request.data)
    sync_user_account_to_supabase(target, profile.role)
    _record_audit(
        request,
        "UPDATE_USER",
        "User",
        str(target.id),
        f"Updated user '{target.username}' (role={profile.role}, active={target.is_active}).",
    )
    return Response(UserAccountSerializer(target).data)


def _suggest_division_username(div) -> str:
    import re as _re

    cls_name = (div.school_class.name or "").strip().upper()
    div_name = (div.name or "").strip().upper()
    roman_map = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5", "VI": "6", "VII": "7", "VIII": "8", "IX": "9", "X": "10"}
    div_clean = _re.sub(r"[^A-Z0-9]+", "", div_name)
    for rom, num in sorted(roman_map.items(), key=lambda kv: -len(kv[0])):
        if div_clean.startswith(rom) and len(div_clean) > len(rom):
            return f"{num}{div_clean[len(rom):]}"
    cls_clean = _re.sub(r"^CLASS\s*", "", cls_name)
    cls_clean = _re.sub(r"[^A-Z0-9]+", "", cls_clean)
    if div_clean.startswith(cls_clean):
        return div_clean
    return f"{cls_clean}{div_clean}" or "TEACHER"


@api_view(["POST"])
@permission_classes([IsAdminRole])
def class_teachers_setup_view(request):
    """Assign/create Class Teacher logins per class division, or generate sample class logins."""
    from students.models import Division

    action = (request.data.get("action") or "upsert_one").lower()

    if action == "generate_samples":
        default_pwd = str(request.data.get("default_password") or "password").strip()
        if len(default_pwd) < 4:
            return Response({"detail": "Default passcode must be at least 4 characters."}, status=400)

        created = []
        skipped = []
        for div in Division.objects.filter(is_active=True).select_related("school_class", "class_teacher").order_by("school_class__display_order", "name"):
            if div.class_teacher is not None:
                skipped.append(f"{div.school_class.name} {div.name}")
                continue
            base_uname = _suggest_division_username(div)
            uname = base_uname
            suffix = 2
            while User.objects.filter(username=uname).exists():
                existing = User.objects.filter(username=uname).first()
                existing_role = get_user_role(existing) if existing else ""
                if existing and existing_role == UserProfile.ROLE_TEACHER and not Division.objects.filter(class_teacher=existing).exists():
                    break
                uname = f"{base_uname}_{suffix}"
                suffix += 1

            user = User.objects.filter(username=uname).first()
            if user is None:
                user = User.objects.create_user(
                    username=uname,
                    password=default_pwd,
                    first_name=f"{div.school_class.name} {div.name} Teacher",
                    is_staff=False,
                )
                UserProfile.objects.create(user=user, role=UserProfile.ROLE_TEACHER)
            else:
                prof, _ = UserProfile.objects.get_or_create(user=user)
                prof.role = UserProfile.ROLE_TEACHER
                prof.save(update_fields=["role"])
                user.set_password(default_pwd)
                if not user.first_name:
                    user.first_name = f"{div.school_class.name} {div.name} Teacher"
                user.save()

            div.class_teacher = user
            div.save(update_fields=["class_teacher"])
            sync_user_account_to_supabase(user, UserProfile.ROLE_TEACHER)
            created.append({
                "division_id": str(div.id),
                "class_label": f"{div.school_class.name} - {div.name}",
                "username": user.username,
                "teacher_name": user.first_name,
            })

        _record_audit(
            request,
            "GENERATE_CLASS_TEACHERS",
            "Division",
            "bulk",
            f"Generated {len(created)} class teacher sample login(s).",
        )
        return Response({"created_count": len(created), "created": created, "skipped": skipped})

    # Upsert a single class division's teacher login
    div_id = request.data.get("division_id")
    username = (request.data.get("username") or "").strip()
    password = str(request.data.get("password") or "")
    teacher_name = (request.data.get("teacher_name") or request.data.get("first_name") or "").strip()
    has_phone_field = "phone_number" in request.data
    phone_number = str(request.data.get("phone_number") or "").strip()
    allow_default_password = bool(request.data.get("allow_default_password", False))
    if not div_id:
        return Response({"detail": "division_id is required."}, status=400)
    div = Division.objects.select_related("school_class", "class_teacher").filter(pk=div_id).first()
    if not div:
        return Response({"detail": "Class division not found."}, status=404)

    current_user = div.class_teacher
    target_uname = username or (current_user.username if current_user else _suggest_division_username(div))
    existing_by_name = User.objects.filter(username=target_uname).first()
    if existing_by_name and (not current_user or existing_by_name.pk != current_user.pk):
        if existing_by_name.is_superuser or get_user_role(existing_by_name) != UserProfile.ROLE_TEACHER:
            return Response({"detail": f"Username '{target_uname}' is already used by another portal role."}, status=400)
        user = existing_by_name
    elif current_user:
        user = current_user
        user.username = target_uname
    else:
        effective_pwd = password or ("password" if allow_default_password else "")
        if len(effective_pwd) < 4:
            return Response({"detail": "Passcode / password (min 4 chars) is required for a new teacher login."}, status=400)
        user = User.objects.create_user(
            username=target_uname,
            password=effective_pwd,
            first_name=teacher_name or f"{div.school_class.name} {div.name} Teacher",
            is_staff=False,
        )
        UserProfile.objects.create(user=user, role=UserProfile.ROLE_TEACHER, phone_number=phone_number)

    if password:
        if len(password) < 4:
            return Response({"detail": "Passcode / password must be at least 4 characters."}, status=400)
        user.set_password(password)
    if teacher_name:
        user.first_name = teacher_name
    user.is_active = True
    user.is_staff = False
    user.save()
    prof, _ = UserProfile.objects.get_or_create(user=user)
    prof.role = UserProfile.ROLE_TEACHER
    update_fields = ["role"]
    if has_phone_field:
        prof.phone_number = phone_number
        update_fields.append("phone_number")
    prof.save(update_fields=update_fields)

    div.class_teacher = user
    div.save(update_fields=["class_teacher"])
    sync_user_account_to_supabase(user, UserProfile.ROLE_TEACHER)
    _record_audit(
        request,
        "ASSIGN_CLASS_TEACHER",
        "Division",
        str(div.id),
        f"Assigned {user.first_name or user.username} ({user.username}) to {div.school_class.name} - {div.name}.",
    )
    return Response({
        "ok": True,
        "division_id": str(div.id),
        "username": user.username,
        "teacher_name": user.first_name,
        "phone_number": prof.phone_number,
    })


# ---------------------------------------------------------------------------
# Synchronization Monitoring Dashboard, Actions, Recalculation & Import Wizard
# ---------------------------------------------------------------------------


def _get_lan_autorun_info() -> dict:
    """Detect local network URLs, Windows startup shortcut, and port 8765 firewall rule without UI popups."""
    import socket as _socket
    import subprocess as _sub
    import sys as _sys

    port = int(os.getenv("BACKEND_PORT", "8765") or 8765)
    if os.getenv("VERCEL") or "test" in _sys.argv:
        return {
            "lan_ip": "",
            "hostname": "",
            "port": port,
            "lan_url": "",
            "mdns_url": "",
            "teacher_lan_url": "",
            "startup_enabled": False,
            "firewall_open": False,
        }

    lan_ip = ""
    try:
        sock = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
        sock.settimeout(0.3)
        sock.connect(("192.168.1.1", 80))
        lan_ip = sock.getsockname()[0]
        sock.close()
    except Exception:
        try:
            lan_ip = _socket.gethostbyname(_socket.gethostname())
        except Exception:
            lan_ip = ""
    if lan_ip.startswith("127."):
        lan_ip = ""

    host = _socket.gethostname().strip().lower()
    mdns_host = f"{host}.local" if host else ""

    startup_enabled = False
    if os.name == "nt":
        appdata = os.getenv("APPDATA", "")
        if appdata:
            startup_dir = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
            startup_enabled = (startup_dir / "IES_Attendance_Silent.lnk").is_file() or (
                startup_dir / "IES Attendance AutoStart.lnk"
            ).is_file()

    firewall_open = False
    if os.name == "nt":
        try:
            proc = _sub.run(
                ["netsh", "advfirewall", "firewall", "show", "rule", "name=IES Attendance LAN 8765"],
                capture_output=True,
                text=True,
                timeout=1.5,
                creationflags=0x08000000,
            )
            firewall_open = proc.returncode == 0
        except Exception:
            firewall_open = False

    lan_url = f"http://{lan_ip}:{port}" if lan_ip else ""
    mdns_url = f"http://{mdns_host}:{port}" if mdns_host else ""
    return {
        "lan_ip": lan_ip,
        "hostname": host,
        "port": port,
        "lan_url": lan_url,
        "mdns_url": mdns_url,
        "teacher_lan_url": f"{lan_url}/teacher-login" if lan_url else "",
        "startup_enabled": startup_enabled,
        "firewall_open": firewall_open,
    }


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def sync_monitor_view(request):
    policy = AttendancePolicy.get_solo()
    hb = ServiceHeartbeat.objects.filter(service_name="sync_worker").first()
    worker_alive = bool(
        hb
        and (timezone.now() - hb.last_heartbeat_at).total_seconds() <= 120
        and hb.status not in {ServiceHeartbeat.STATUS_STOPPED, ServiceHeartbeat.STATUS_OFFLINE}
    )
    local_db_res = test_local_db_connection()
    internet_res = check_internet_connectivity(timeout=2.0) if not os.getenv("VERCEL") else {"connected": True, "host": "cloud"}
    supabase_res = test_supabase_connection()

    phys_device = Device.objects.filter(ip_address__gt="").order_by("-is_real_time", "id").first()
    health_qs = DeviceHealth.objects.select_related("device").all()
    primary_health = health_qs.filter(device=phys_device).first() if phys_device else health_qs.first()

    total_raw = RawPunchLog.objects.count()
    synced_raw = RawPunchLog.objects.filter(sync_status="SYNCED").count()
    pending_queue = SyncQueueItem.objects.filter(status=SyncQueueItem.STATUS_PENDING).count()
    failed_queue = SyncQueueItem.objects.filter(
        status__in=[SyncQueueItem.STATUS_FAILED, SyncQueueItem.STATUS_DEAD_LETTER]
    ).count()
    unmapped_raw = RawPunchLog.objects.filter(employee__isnull=True).count()
    unmapped_codes = primary_health.unmapped_user_codes_json if primary_health else []

    interval_s = max(5, int(getattr(policy, "device_fetch_interval_seconds", 30) or 30))
    next_sync_eta = (
        (hb.last_heartbeat_at + timedelta(seconds=interval_s)).isoformat()
        if hb and worker_alive
        else None
    )

    return Response(
        {
            "environment": "CLOUD_VERCEL" if os.getenv("VERCEL") else "LOCAL_CONNECTOR",
            "network": _get_lan_autorun_info(),
            "metrics": {
                "device_online": bool(primary_health and primary_health.is_reachable),
                "worker_running": worker_alive,
                "worker_status": hb.status if hb else "STOPPED",
                "worker_pid": hb.pid if hb else 0,
                "local_db_connected": bool(local_db_res.get("ok")),
                "internet_connected": bool(internet_res.get("connected")),
                "supabase_connected": bool(supabase_res.get("ok")),
                "total_raw_records": total_raw,
                "synced_records": synced_raw,
                "pending_records": pending_queue,
                "failed_records": failed_queue,
                "unmapped_records": unmapped_raw,
                "unmapped_codes": unmapped_codes,
                "last_biometric_fetch": (
                    (primary_health.last_successful_fetch_at.isoformat() if primary_health and primary_health.last_successful_fetch_at else None)
                    or (hb.last_device_fetch_at.isoformat() if hb and hb.last_device_fetch_at else None)
                ),
                "last_cloud_sync": hb.last_cloud_sync_at.isoformat() if hb and hb.last_cloud_sync_at else None,
                "last_service_heartbeat": hb.last_heartbeat_at.isoformat() if hb else None,
                "next_sync_attempt": next_sync_eta,
            },
            "device_health": DeviceHealthSerializer(health_qs, many=True).data,
            "heartbeat": ServiceHeartbeatSerializer(hb).data if hb else None,
            "recent_sync_logs": SyncLogSerializer(SyncLog.objects.order_by("-started_at")[:15], many=True).data,
            "recent_ignored_punches": IgnoredPunchLogSerializer(IgnoredPunchLog.objects.order_by("-punch_time")[:20], many=True).data,
            "failed_queue_items": SyncQueueItemSerializer(
                SyncQueueItem.objects.filter(status__in=[SyncQueueItem.STATUS_FAILED, SyncQueueItem.STATUS_DEAD_LETTER]).order_by("-updated_at")[:25],
                many=True,
            ).data,
        }
    )


@api_view(["POST"])
@permission_classes([IsAdminRole])
def sync_test_device_view(request):
    if os.getenv("VERCEL"):
        return Response({"ok": False, "error": "Direct biometric TCP is only reachable from the local school PC connector."}, status=status.HTTP_200_OK)
    res = test_essl_connection(include_counts=True)
    return Response(res)


@api_view(["POST"])
@permission_classes([IsAdminRole])
def sync_test_db_view(request):
    return Response(test_local_db_connection())


@api_view(["POST"])
@permission_classes([IsAdminRole])
def sync_test_supabase_view(request):
    return Response(test_supabase_connection())


@api_view(["GET"])
@permission_classes([IsAdminRole])
def supabase_storage_view(request):
    return Response(get_supabase_storage_status())


@api_view(["POST"])
@permission_classes([IsSuperAdmin])
def sync_students_cloud_view(request):
    res = sync_lightweight_students_to_supabase()
    return Response(res)


@api_view(["POST"])
@permission_classes([IsAdminRole])
def sync_fetch_now_view(request):
    if os.getenv("VERCEL"):
        return Response({"ok": False, "error": "Fetch Now triggers hardware communication on the local school PC."}, status=status.HTTP_400_BAD_REQUEST)
    full_history = bool(request.data.get("full_history", False))
    policy = AttendancePolicy.get_solo()
    essl_log = sync_from_essl_direct(full_history=full_history) if getattr(policy, "essl_direct_enabled", True) else None
    queue_res = process_sync_queue()
    _record_audit(request, "SYNC_FETCH_NOW", "SyncLog", str(essl_log.id if essl_log else ""), f"Triggered direct eSSL fetch now.")
    return Response(
        {
            "ok": bool(essl_log and essl_log.status == SyncLog.STATUS_SUCCESS),
            "sync_log": SyncLogSerializer(essl_log).data if essl_log else None,
            "cloud_sync": queue_res,
        }
    )


@api_view(["POST"])
@permission_classes([IsAdminRole])
def sync_cloud_now_view(request):
    if not is_supabase_target_available():
        return Response({"ok": True, "skipped": True, "message": "Currently running directly on Supabase Postgres."})
    enq = enqueue_all_unsynced(limit_per_type=5000)
    res = process_sync_queue(max_items=5000)
    _record_audit(request, "SYNC_CLOUD_NOW", "SyncQueueItem", "", f"Cloud sync triggered: synced={res.get('synced', 0)}, failed={res.get('failed', 0)}.")
    return Response({"enqueued": enq, **res})


@api_view(["POST"])
@permission_classes([IsAdminRole])
def sync_retry_failed_view(request):
    reset_count = retry_failed_queue_items()
    res = process_sync_queue()
    _record_audit(request, "SYNC_RETRY_FAILED", "SyncQueueItem", "", f"Reset {reset_count} failed items and processed queue.")
    return Response({"reset_count": reset_count, **res})


@api_view(["POST"])
@permission_classes([IsAdminRole])
def sync_reconcile_view(request):
    start_d = _parse_date_param(request.data.get("start_date"))
    end_d = _parse_date_param(request.data.get("end_date"))
    res = reconcile_with_supabase(start_date=start_d, end_date=end_d, queue_missing=True)
    push_res = process_sync_queue() if res.get("ok") else {}
    _record_audit(request, "SYNC_RECONCILE", "SyncQueueItem", "", f"Reconciled date range ({start_d}..{end_d}): missing_att={res.get('missing_attendance_in_supabase')}.")
    return Response({"reconciliation": res, "cloud_sync": push_res})


@api_view(["POST"])
@permission_classes([IsAdminRole])
def sync_restart_worker_view(request):
    if os.getenv("VERCEL"):
        return Response({"ok": False, "error": "Connector service runs on the local school PC and cannot be restarted from Vercel."}, status=status.HTTP_400_BAD_REQUEST)
    logs_dir = Path(settings.BASE_DIR) / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    flag_path = logs_dir / "worker_restart.flag"
    flag_path.write_text(timezone.now().isoformat(), encoding="utf-8")
    _record_audit(request, "RESTART_WORKER", "ServiceHeartbeat", "sync_worker", "Signaled background sync worker restart.")
    return Response({"ok": True, "message": "Restart signal dispatched to silent background worker."})


@api_view(["GET"])
@permission_classes([IsAdminRole])
def sync_diagnostic_logs_view(request):
    log_path = Path(settings.BASE_DIR) / "logs" / "attendance_app.log"
    lines: list[str] = []
    if log_path.exists():
        content = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        lines = content[-1000:]
    diag_header = {
        "generated_at": timezone.localtime().isoformat(),
        "local_db": test_local_db_connection(),
        "supabase": test_supabase_connection(),
        "queue_pending": SyncQueueItem.objects.filter(status=SyncQueueItem.STATUS_PENDING).count(),
        "queue_failed": SyncQueueItem.objects.filter(status__in=[SyncQueueItem.STATUS_FAILED, SyncQueueItem.STATUS_DEAD_LETTER]).count(),
    }
    text_out = "=== IES DIAGNOSTIC SNAPSHOT ===\n" + json.dumps(diag_header, indent=2, default=str) + "\n\n=== LOG TAIL ===\n" + "\n".join(lines)
    resp = HttpResponse(text_out, content_type="text/plain; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="ies_diagnostic_logs.txt"'
    return resp


class AttendanceRuleVersionViewSet(viewsets.ModelViewSet):
    queryset = AttendanceRuleVersion.objects.select_related("department", "employee").all()
    serializer_class = AttendanceRuleVersionSerializer
    permission_classes = [IsAdminOrNonReportReadOnly]

    def perform_create(self, serializer):
        rv = serializer.save(created_by=self.request.user)
        enqueue_entities("ATTENDANCE_RULE_VERSION", [rv.id])
        _record_audit(self.request, "CREATE_RULE_VERSION", "AttendanceRuleVersion", str(rv.id), f"Created rule version {rv.name} (v{rv.version_number}).")


@api_view(["POST"])
@permission_classes([IsAdminRole])
def recalculate_preview_view(request):
    policy = AttendancePolicy.get_solo()
    start_d = _parse_date_param(request.data.get("start_date"))
    end_d = _parse_date_param(request.data.get("end_date"))
    emp_id = request.data.get("employee_id")
    dept_id = request.data.get("department_id")
    rv_id = request.data.get("rule_version_id")
    include_overridden = bool(request.data.get("include_overridden", False))
    rv = AttendanceRuleVersion.objects.filter(pk=rv_id).first() if rv_id else None
    res = preview_recalculation(
        policy=policy,
        start_date=start_d,
        end_date=end_d,
        employee_id=int(emp_id) if emp_id else None,
        department_id=int(dept_id) if dept_id else None,
        include_overridden=include_overridden,
        rule_version=rv,
    )
    return Response(res)


@api_view(["POST"])
@permission_classes([IsAdminRole])
def recalculate_apply_view(request):
    policy = AttendancePolicy.get_solo()
    start_d = _parse_date_param(request.data.get("start_date"))
    end_d = _parse_date_param(request.data.get("end_date"))
    emp_id = request.data.get("employee_id")
    dept_id = request.data.get("department_id")
    rv_id = request.data.get("rule_version_id")
    include_overridden = bool(request.data.get("include_overridden", False))
    reason = (request.data.get("reason") or "Administrator historical recalculation").strip()
    rv = AttendanceRuleVersion.objects.filter(pk=rv_id).first() if rv_id else None
    res = apply_recalculation(
        policy=policy,
        start_date=start_d,
        end_date=end_d,
        employee_id=int(emp_id) if emp_id else None,
        department_id=int(dept_id) if dept_id else None,
        include_overridden=include_overridden,
        rule_version=rv,
        actor=request.user,
        reason=reason,
    )
    enqueue_entities("ATTENDANCE_RECORD", res.get("updated_record_ids", []))
    _record_audit(
        request,
        "RECALCULATE_ATTENDANCE",
        "AttendanceRecord",
        "",
        f"Recalculated {res['updated_count']}/{res['total_scanned']} records ({start_d}..{end_d}).",
    )
    return Response(res)


@api_view(["POST"])
@permission_classes([IsAdminRole])
def auto_checkout_run_view(request):
    target_d = _parse_date_param(request.data.get("date"))
    res = run_auto_checkout_job(target_date=target_d, now_local=timezone.localtime())
    enqueue_entities("ATTENDANCE_RECORD", res.get("touched_pks", []))
    _record_audit(request, "AUTO_CHECKOUT", "AttendanceRecord", str(target_d or "recent"), f"Auto checkout applied to {res.get('applied', 0)} records.")
    return Response(res)


@api_view(["GET"])
@permission_classes([IsNotReportViewer])
def import_template_view(request):
    itype = (request.query_params.get("type") or "EMPLOYEES").upper()
    if itype not in IMPORT_SCHEMAS:
        return Response({"detail": f"Unknown template type '{itype}'."}, status=status.HTTP_400_BAD_REQUEST)
    xlsx_bytes = generate_import_template_excel(itype)
    resp = HttpResponse(
        xlsx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = f'attachment; filename="ies_template_{itype.lower()}.xlsx"'
    return resp


@api_view(["POST"])
@permission_classes([IsAdminRole])
@parser_classes([MultiPartParser])
def import_preview_view(request):
    upload = request.FILES.get("file")
    itype = (request.data.get("import_type") or "EMPLOYEES").upper()
    overwrite = str(request.data.get("overwrite_existing", "false")).lower() in ("1", "true", "yes")
    mapping_raw = request.data.get("column_mapping")
    mapping = json.loads(mapping_raw) if mapping_raw else None
    if not upload:
        return Response({"detail": "Upload file is required."}, status=status.HTTP_400_BAD_REQUEST)
    headers, raw_rows = parse_tabular_upload(upload.read(), upload.name)
    res = validate_wizard_rows(itype, headers, raw_rows, column_mapping=mapping, overwrite_existing=overwrite)
    res.pop("valid_rows_internal", None)
    return Response(res)


@api_view(["POST"])
@permission_classes([IsAdminRole])
@parser_classes([MultiPartParser])
def import_commit_view(request):
    upload = request.FILES.get("file")
    itype = (request.data.get("import_type") or "EMPLOYEES").upper()
    overwrite = str(request.data.get("overwrite_existing", "false")).lower() in ("1", "true", "yes")
    mapping_raw = request.data.get("column_mapping")
    mapping = json.loads(mapping_raw) if mapping_raw else None
    if not upload:
        return Response({"detail": "Upload file is required."}, status=status.HTTP_400_BAD_REQUEST)
    headers, raw_rows = parse_tabular_upload(upload.read(), upload.name)
    res = commit_wizard_import(itype, headers, raw_rows, column_mapping=mapping, overwrite_existing=overwrite)
    _record_audit(
        request,
        "WIZARD_IMPORT",
        itype,
        upload.name,
        f"Imported {itype}: created={res['created_count']}, updated={res['updated_count']}, skipped={res['skipped_count']}, errors={res['error_count']}.",
    )
    return Response(res)


@api_view(["POST"])
@permission_classes([IsAdminRole])
def import_errors_download_view(request):
    errors = request.data.get("errors") or []
    xlsx_bytes = generate_import_error_report_excel(errors)
    resp = HttpResponse(
        xlsx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = 'attachment; filename="ies_import_errors.xlsx"'
    return resp
