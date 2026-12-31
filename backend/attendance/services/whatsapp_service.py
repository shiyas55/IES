"""WhatsApp integration service supporting Meta Cloud API and Local QR Bridge.

Supports:
- Daily Attendance Summary & Weekend Weekly Report delivery
- Official Meta WhatsApp Business Cloud API
- Local WhatsApp QR Bridge (free QR scan on school PC with PDF attachments)
"""

from __future__ import annotations

import base64
import logging
import os
import time
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

import requests
from django.utils import timezone

from attendance.models import AttendanceRecord, Employee, WhatsAppConfig, WhatsAppDeliveryLog
from attendance.services.monthly_card_image import render_teacher_monthly_report_png
from attendance.services.report_service import export_attendance_pdf, export_monthly_register_excel
from attendance.services.weekly_card_image import render_teacher_weekly_report_png

logger = logging.getLogger(__name__)


def normalize_whatsapp_phone(raw: str) -> str:
    """Normalize digits for WhatsApp (auto-prepend 91 for 10-digit Indian numbers)."""
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if not digits:
        return ""
    if digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if len(digits) == 10:
        digits = f"91{digits}"
    return digits


def resolve_whatsapp_credentials(cfg: WhatsAppConfig) -> tuple[str, str, str]:
    """Resolve API version, phone_number_id, and token (env takes precedence if set)."""
    api_version = (cfg.api_version or os.getenv("WHATSAPP_API_VERSION") or "v21.0").strip()
    phone_number_id = (
        os.getenv("WHATSAPP_PHONE_NUMBER_ID") or cfg.phone_number_id or ""
    ).strip()
    access_token = (
        os.getenv("WHATSAPP_ACCESS_TOKEN") or cfg.access_token or ""
    ).strip()
    return api_version, phone_number_id, access_token


def resolve_bridge_url(cfg: WhatsAppConfig | None = None) -> str:
    cfg = cfg or WhatsAppConfig.get_solo()
    return (
        os.getenv("WHATSAPP_BRIDGE_URL") or getattr(cfg, "bridge_url", "") or "http://127.0.0.1:8787"
    ).strip().rstrip("/")


def get_whatsapp_bridge_status(cfg: WhatsAppConfig | None = None) -> dict[str, Any]:
    """Fetch live QR / connection status from the local WhatsApp QR Bridge."""
    if os.getenv("VERCEL"):
        return {
            "ok": False,
            "reachable": False,
            "status": "LOCAL_ONLY",
            "connected": False,
            "error": "WhatsApp QR Bridge runs locally on the school PC.",
        }
    url = f"{resolve_bridge_url(cfg)}/status"
    try:
        resp = requests.get(url, timeout=4)
        data = resp.json()
        data["reachable"] = True
        return data
    except Exception as exc:
        return {
            "ok": False,
            "reachable": False,
            "status": "OFFLINE",
            "connected": False,
            "error": f"Bridge unreachable at {resolve_bridge_url(cfg)} ({exc})",
        }


def connect_whatsapp_bridge(cfg: WhatsAppConfig | None = None, force_fresh: bool = False) -> dict[str, Any]:
    url = f"{resolve_bridge_url(cfg)}/connect"
    try:
        resp = requests.post(url, json={"forceFresh": force_fresh}, timeout=12)
        data = resp.json()
        data["reachable"] = True
        return data
    except Exception as exc:
        return {
            "ok": False,
            "reachable": False,
            "status": "OFFLINE",
            "connected": False,
            "error": str(exc),
        }


def disconnect_whatsapp_bridge(cfg: WhatsAppConfig | None = None) -> dict[str, Any]:
    url = f"{resolve_bridge_url(cfg)}/disconnect"
    try:
        resp = requests.post(url, json={}, timeout=8)
        data = resp.json()
        data["reachable"] = True
        return data
    except Exception as exc:
        return {
            "ok": False,
            "reachable": False,
            "status": "OFFLINE",
            "connected": False,
            "error": str(exc),
        }


def compose_daily_attendance_message(target_date: date) -> tuple[str, dict[str, Any]]:
    """Build the daily school summary message from actual AttendanceRecord rows."""
    cfg = WhatsAppConfig.get_solo()
    qs = AttendanceRecord.objects.filter(
        attendance_date=target_date,
        employee__is_active=True,
    ).select_related("employee", "department")

    total = qs.count()
    present = qs.filter(status_code__in=["P", "WOP"]).count()
    absent_recs = list(qs.filter(status_code="A").order_by("department__name", "employee__full_name"))
    half_recs = list(qs.filter(status_code__in=["½P", "½P(WO)"]))
    late_recs = list(
        qs.filter(is_late=True).order_by("-school_late_minutes", "employee__full_name")
    )

    absent_lines = (
        "\n".join(f"- {r.employee.full_name} ({r.department.name})" for r in absent_recs)
        if absent_recs
        else "None"
    )
    late_lines = (
        "\n".join(
            f"- {r.employee.full_name} (In: {r.actual_in}, +{r.school_late_minutes or r.late_by_minutes}m)"
            for r in late_recs
        )
        if late_recs
        else "None"
    )

    message = cfg.message_template.format(
        date=target_date.strftime("%d-%b-%Y"),
        total=total,
        present=present,
        absent=len(absent_recs),
        half_day=len(half_recs),
        late=len(late_recs),
        absent_list=absent_lines,
        late_list=late_lines,
    )
    stats = {
        "date": target_date.isoformat(),
        "total": total,
        "present": present,
        "absent": len(absent_recs),
        "half_day": len(half_recs),
        "late": len(late_recs),
    }
    return message, stats


def compose_weekly_attendance_message(week_end_date: date) -> tuple[str, dict[str, Any]]:
    """Build a 7-day weekend attendance summary ending on `week_end_date`."""
    week_start = week_end_date - timedelta(days=6)
    qs = list(
        AttendanceRecord.objects.filter(
            attendance_date__gte=week_start,
            attendance_date__lte=week_end_date,
            employee__is_active=True,
        )
        .select_related("employee", "department")
        .order_by("employee__full_name", "attendance_date")
    )

    by_emp: dict[int, list[AttendanceRecord]] = defaultdict(list)
    for rec in qs:
        by_emp[rec.employee_id].append(rec)

    total_present = sum(1 for r in qs if r.status_code in {"P", "WOP"})
    total_absent = sum(1 for r in qs if r.status_code == "A")
    total_half = sum(1 for r in qs if r.status_code in {"½P", "½P(WO)"})
    total_late = sum(1 for r in qs if r.is_late)
    total_early = sum(1 for r in qs if r.is_early_departure)
    distinct_days = len({r.attendance_date for r in qs})

    late_rows: list[tuple[int, str]] = []
    absent_rows: list[tuple[int, str]] = []
    for emp_id, recs in by_emp.items():
        name = recs[0].employee.full_name
        l_cnt = sum(1 for r in recs if r.is_late)
        a_cnt = sum(1 for r in recs if r.status_code == "A")
        if l_cnt > 0:
            late_rows.append((l_cnt, f"- {name}: {l_cnt} late"))
        if a_cnt > 0:
            absent_rows.append((a_cnt, f"- {name}: {a_cnt} absent"))

    late_rows.sort(key=lambda x: (-x[0], x[1]))
    absent_rows.sort(key=lambda x: (-x[0], x[1]))

    late_block = "\n".join(line for _, line in late_rows[:12]) if late_rows else "None"
    absent_block = "\n".join(line for _, line in absent_rows[:12]) if absent_rows else "None"

    message = (
        "IRSHAD ENGLISH SCHOOL, MELATTUR\n"
        "WEEKEND WEEKLY ATTENDANCE REPORT\n\n"
        f"Period: {week_start.strftime('%d-%b-%Y')} to {week_end_date.strftime('%d-%b-%Y')}\n"
        f"Days Recorded: {distinct_days} | Active Staff: {len(by_emp)}\n\n"
        f"Total Present Entries: {total_present}\n"
        f"Total Absent Entries: {total_absent}\n"
        f"Half Day Entries: {total_half}\n"
        f"Late Arrivals (>08:30): {total_late}\n"
        f"Early Departures: {total_early}\n\n"
        f"Absences This Week:\n{absent_block}\n\n"
        f"Late Arrivals This Week:\n{late_block}\n\n"
        "Generated automatically by IES Attendance."
    )
    stats = {
        "start_date": week_start.isoformat(),
        "end_date": week_end_date.isoformat(),
        "days_recorded": distinct_days,
        "staff_count": len(by_emp),
        "present": total_present,
        "absent": total_absent,
        "half_day": total_half,
        "late": total_late,
        "early": total_early,
    }
    return message, stats


def compose_teacher_weekly_message(employee: Employee, week_start: date, week_end: date) -> str:
    """Build an individual teacher's full weekly attendance report message."""
    recs = list(
        AttendanceRecord.objects.filter(
            employee=employee,
            attendance_date__gte=week_start,
            attendance_date__lte=week_end,
        )
        .select_related("department")
        .order_by("attendance_date")
    )
    present = sum(1 for r in recs if r.status_code in {"P", "WOP"})
    absent = sum(1 for r in recs if r.status_code == "A")
    half = sum(1 for r in recs if r.status_code in {"½P", "½P(WO)"})
    late = sum(1 for r in recs if r.is_late)
    early = sum(1 for r in recs if r.is_early_departure)
    work_mins = sum(r.work_duration_minutes or 0 for r in recs)
    hrs, mins = divmod(work_mins, 60)

    day_lines = []
    for r in recs:
        in_str = r.actual_in[:5] if r.actual_in and r.actual_in != "00:00" else "--"
        out_str = r.actual_out[:5] if r.actual_out and r.actual_out != "00:00" else "--"
        d_hrs, d_mins = divmod(r.work_duration_minutes or 0, 60)
        tags = []
        if r.is_late:
            tags.append(f"+{r.school_late_minutes or r.late_by_minutes}m late")
        if r.is_early_departure:
            tags.append(f"-{r.school_early_minutes or r.early_by_minutes}m early")
        tag_str = f" [{', '.join(tags)}]" if tags else ""
        day_lines.append(
            f"{r.attendance_date.strftime('%a %d-%b')}: {r.status_code} | {in_str}-{out_str} ({d_hrs}h {d_mins:02d}m){tag_str}"
        )

    body_lines = "\n".join(day_lines) if day_lines else "No records logged this week."
    dept_name = employee.department.name if employee.department_id else ""
    return (
        f"IRSHAD ENGLISH SCHOOL, MELATTUR\n"
        f"WEEKLY FULL ATTENDANCE REPORT\n\n"
        f"Teacher: {employee.full_name} (Code {employee.employee_code})\n"
        f"Department: {dept_name}\n"
        f"Period: {week_start.strftime('%d-%b-%Y')} to {week_end.strftime('%d-%b-%Y')}\n\n"
        f"Present: {present} | Absent: {absent} | Half Day: {half}\n"
        f"Late (>08:30): {late} | Early Out: {early}\n"
        f"Total Work Hours: {hrs}h {mins:02d}m\n\n"
        f"Daily Breakdown:\n{body_lines}"
    )


def compose_teacher_daily_message(employee: Employee, rec: AttendanceRecord | None, target_date: date) -> str:
    """Build an individual teacher's daily attendance summary."""
    date_label = target_date.strftime("%d-%b-%Y (%a)")
    if rec is None:
        return (
            f"IRSHAD ENGLISH SCHOOL, MELATTUR\n"
            f"DAILY ATTENDANCE\n\n"
            f"Teacher: {employee.full_name} ({employee.employee_code})\n"
            f"Date: {date_label}\n"
            f"Status: No punch recorded"
        )
    in_str = rec.actual_in[:5] if rec.actual_in and rec.actual_in != "00:00" else "--"
    out_str = (
        "Missed OUT"
        if rec.is_system_entry_out or rec.missed_out_punch
        else (rec.actual_out[:5] if rec.actual_out and rec.actual_out != "00:00" else "--")
    )
    hrs, mins = divmod(rec.work_duration_minutes or 0, 60)
    notes = []
    if rec.is_late:
        notes.append(f"Late +{rec.school_late_minutes or rec.late_by_minutes}m (after 08:30)")
    if rec.is_early_departure:
        notes.append(f"Early Out -{rec.school_early_minutes or rec.early_by_minutes}m")
    note_line = f"\nNote: {'; '.join(notes)}" if notes else ""
    return (
        f"IRSHAD ENGLISH SCHOOL, MELATTUR\n"
        f"DAILY ATTENDANCE\n\n"
        f"Teacher: {employee.full_name} ({employee.employee_code})\n"
        f"Date: {date_label}\n"
        f"Status: {rec.status_code}\n"
        f"Check-in: {in_str} | Check-out: {out_str}\n"
        f"Work Duration: {hrs}h {mins:02d}m{note_line}"
    )


def _send_via_qr_bridge(
    cfg: WhatsAppConfig,
    clean_phone: str,
    message_text: str,
    attachment_bytes: bytes | None = None,
    attachment_filename: str = "",
    attachment_mimetype: str = "application/pdf",
) -> tuple[bool, str, str]:
    url = f"{resolve_bridge_url(cfg)}/send"
    payload: dict[str, Any] = {
        "to": clean_phone,
        "text": message_text,
    }
    if attachment_bytes:
        payload["documentBase64"] = base64.b64encode(attachment_bytes).decode("ascii")
        payload["fileName"] = attachment_filename or "attendance_report.pdf"
        payload["mimetype"] = attachment_mimetype
        payload["caption"] = message_text[:1024]
    try:
        resp = requests.post(url, json=payload, timeout=20)
        data = resp.json() if resp.content else {}
        if resp.status_code in (200, 201) and data.get("ok"):
            return True, str(data.get("messageId") or ""), ""
        return False, "", str(data.get("error") or f"HTTP {resp.status_code}")
    except Exception as exc:
        return False, "", str(exc)


def send_whatsapp_message(
    recipient_name: str,
    recipient_phone: str,
    message_text: str,
    report_date: date | None = None,
    message_type: str = "DAILY_SUMMARY",
    max_retries: int = 2,
    force_manual: bool = False,
    attachment_bytes: bytes | None = None,
    attachment_filename: str = "",
    attachment_mimetype: str = "application/pdf",
) -> WhatsAppDeliveryLog:
    """Send a WhatsApp message via Local QR Bridge or Official Meta Cloud API."""
    cfg = WhatsAppConfig.get_solo()
    api_version, phone_number_id, access_token = resolve_whatsapp_credentials(cfg)

    clean_phone = normalize_whatsapp_phone(recipient_phone)
    log = WhatsAppDeliveryLog.objects.create(
        report_date=report_date,
        recipient_name=recipient_name,
        recipient_phone=clean_phone,
        message_type=message_type,
        status=WhatsAppDeliveryLog.STATUS_QUEUED,
        payload_preview=message_text[:1000],
    )

    if not cfg.enabled and not force_manual:
        log.status = WhatsAppDeliveryLog.STATUS_SKIPPED
        log.error_message = "WhatsApp automation is disabled in Settings."
        log.save()
        return log

    if not clean_phone:
        log.status = WhatsAppDeliveryLog.STATUS_FAILED
        log.error_message = "Missing recipient phone number."
        log.save()
        return log

    provider = getattr(cfg, "provider", "CLOUD_API") or "CLOUD_API"
    if provider == "QR_BRIDGE":
        ok, msg_id, err = _send_via_qr_bridge(
            cfg,
            clean_phone,
            message_text,
            attachment_bytes=attachment_bytes,
            attachment_filename=attachment_filename,
            attachment_mimetype=attachment_mimetype,
        )
        if ok:
            log.status = WhatsAppDeliveryLog.STATUS_SENT
            log.provider_message_id = msg_id
            log.sent_at = timezone.now()
            log.save()
            return log
        log.status = WhatsAppDeliveryLog.STATUS_FAILED
        log.error_message = err
        log.save()
        return log

    if not phone_number_id or not access_token:
        log.status = WhatsAppDeliveryLog.STATUS_FAILED
        log.error_message = "Missing Phone Number ID, Access Token, or QR Bridge mode."
        log.save()
        return log

    url = f"https://graph.facebook.com/{api_version}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }

    if cfg.use_template and cfg.template_name:
        payload: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "to": clean_phone,
            "type": "template",
            "template": {
                "name": cfg.template_name,
                "language": {"code": cfg.template_language or "en"},
                "components": [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": message_text[:1024]}],
                    }
                ],
            },
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            "type": "text",
            "text": {"preview_url": False, "body": message_text},
        }

    last_err = ""
    for attempt in range(max_retries + 1):
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=15)
            if resp.status_code in (200, 201):
                body = resp.json()
                msg_id = ""
                msgs = body.get("messages") or []
                if msgs and isinstance(msgs[0], dict):
                    msg_id = msgs[0].get("id", "")
                log.status = WhatsAppDeliveryLog.STATUS_SENT
                log.provider_message_id = msg_id
                log.retry_count = attempt
                log.sent_at = timezone.now()
                log.save()
                return log
            last_err = f"HTTP {resp.status_code}: {resp.text[:300]}"
        except requests.RequestException as exc:
            last_err = str(exc)

        if attempt < max_retries:
            time.sleep(1.5 * (attempt + 1))

    log.status = WhatsAppDeliveryLog.STATUS_FAILED
    log.retry_count = max_retries
    log.error_message = last_err
    log.save()
    return log


def send_daily_reports_to_recipients(target_date: date, force_manual: bool = False) -> list[WhatsAppDeliveryLog]:
    """Send daily attendance summary to all active configured recipients."""
    cfg = WhatsAppConfig.get_solo()
    message_text, _ = compose_daily_attendance_message(target_date)
    logs: list[WhatsAppDeliveryLog] = []
    for rec in cfg.recipients_json or []:
        if not isinstance(rec, dict) or not rec.get("active", True):
            continue
        phone = str(rec.get("phone") or "").strip()
        if not phone:
            continue
        logs.append(
            send_whatsapp_message(
                recipient_name=str(rec.get("name") or "Administrator"),
                recipient_phone=phone,
                message_text=message_text,
                report_date=target_date,
                message_type="DAILY_SUMMARY",
                force_manual=force_manual,
            )
        )
    return logs


def send_weekly_reports(
    week_end_date: date,
    include_teachers: bool | None = None,
    force_manual: bool = False,
) -> list[WhatsAppDeliveryLog]:
    """Send weekend weekly attendance summary (and optional PDF + teacher summaries)."""
    cfg = WhatsAppConfig.get_solo()
    week_start = week_end_date - timedelta(days=6)
    message_text, _ = compose_weekly_attendance_message(week_end_date)

    pdf_bytes: bytes | None = None
    pdf_name = f"ies_weekly_attendance_{week_start}_{week_end_date}.pdf"
    if getattr(cfg, "provider", "CLOUD_API") == "QR_BRIDGE" and getattr(cfg, "weekly_attach_pdf", True):
        recs = list(
            AttendanceRecord.objects.filter(
                attendance_date__gte=week_start,
                attendance_date__lte=week_end_date,
                employee__is_active=True,
            )
            .select_related("employee", "department")
            .order_by("attendance_date", "department__name", "employee__full_name")
        )
        if recs:
            pdf_bytes = export_attendance_pdf(
                recs,
                title=f"Weekly Attendance Report ({week_start.strftime('%d-%b')} to {week_end_date.strftime('%d-%b-%Y')})",
            )

    logs: list[WhatsAppDeliveryLog] = []
    for rec in cfg.recipients_json or []:
        if not isinstance(rec, dict) or not rec.get("active", True):
            continue
        phone = str(rec.get("phone") or "").strip()
        if not phone:
            continue
        logs.append(
            send_whatsapp_message(
                recipient_name=str(rec.get("name") or "Administrator"),
                recipient_phone=phone,
                message_text=message_text,
                report_date=week_end_date,
                message_type="WEEKLY_SUMMARY",
                force_manual=force_manual,
                attachment_bytes=pdf_bytes,
                attachment_filename=pdf_name,
                attachment_mimetype="application/pdf",
            )
        )

    send_teachers = bool(cfg.weekly_send_to_teachers if include_teachers is None else include_teachers)
    if send_teachers:
        use_qr_bridge = getattr(cfg, "provider", "CLOUD_API") == "QR_BRIDGE"
        attach_pdf = bool(use_qr_bridge and getattr(cfg, "weekly_attach_pdf", True))
        teachers = (
            Employee.objects.filter(is_active=True)
            .exclude(phone_number="")
            .select_related("department")
            .order_by("full_name")
        )
        for emp in teachers:
            emp_recs = list(
                AttendanceRecord.objects.filter(
                    employee=emp,
                    attendance_date__gte=week_start,
                    attendance_date__lte=week_end_date,
                )
                .select_related("employee", "department")
                .order_by("attendance_date")
            )
            t_msg = compose_teacher_weekly_message(emp, week_start, week_end_date)
            t_attachment: bytes | None = None
            t_name = ""
            t_mime = "application/pdf"
            if use_qr_bridge:
                try:
                    t_attachment = render_teacher_weekly_report_png(
                        emp,
                        week_start,
                        week_end_date,
                        emp_recs,
                    )
                    t_name = f"ies_weekly_{emp.employee_code}_{week_start}_{week_end_date}.png"
                    t_mime = "image/png"
                    t_msg = (
                        f"*IRSHAD ENGLISH SCHOOL, MELATTUR*\n"
                        f"Weekly Attendance Report ({week_start.strftime('%d %b')} - {week_end_date.strftime('%d %b %Y')})\n"
                        f"Staff: *{emp.full_name}*"
                    )
                except Exception as exc:
                    logger.warning("Weekly PNG card failed for %s: %s", emp.employee_code, exc)
                    if attach_pdf and emp_recs:
                        t_attachment = export_attendance_pdf(
                            emp_recs,
                            title=f"Weekly Attendance - {emp.full_name} ({week_start.strftime('%d-%b')} to {week_end_date.strftime('%d-%b-%Y')})",
                        )
                        t_name = f"ies_weekly_{emp.employee_code}_{week_start}_{week_end_date}.pdf"
                        t_mime = "application/pdf"
            logs.append(
                send_whatsapp_message(
                    recipient_name=emp.full_name,
                    recipient_phone=emp.phone_number,
                    message_text=t_msg,
                    report_date=week_end_date,
                    message_type="WEEKLY_TEACHER",
                    force_manual=force_manual,
                    attachment_bytes=t_attachment,
                    attachment_filename=t_name,
                    attachment_mimetype=t_mime,
                )
            )
    return logs


def compose_monthly_attendance_message(year: int, month: int) -> tuple[str, dict[str, Any]]:
    """Build Admin/Principal monthly attendance summary text and stats for a calendar month."""
    import calendar as _cal

    last_day = _cal.monthrange(year, month)[1]
    month_start = date(year, month, 1)
    month_end = date(year, month, last_day)
    recs = list(
        AttendanceRecord.objects.filter(
            attendance_date__gte=month_start,
            attendance_date__lte=month_end,
            employee__is_active=True,
        )
        .select_related("employee", "department")
        .order_by("employee__full_name", "attendance_date")
    )
    total_present = sum(1 for r in recs if r.status_code in {"P", "WOP"})
    total_absent = sum(1 for r in recs if r.status_code == "A")
    total_half = sum(1 for r in recs if r.status_code in {"½P", "½P(WO)"})
    total_late = sum(1 for r in recs if r.is_late)
    total_early = sum(1 for r in recs if r.is_early_departure)
    distinct_days = len({r.attendance_date for r in recs})

    by_emp: dict[int, list[AttendanceRecord]] = defaultdict(list)
    for r in recs:
        by_emp[r.employee_id].append(r)

    late_rank = []
    abs_rank = []
    for emp_recs in by_emp.values():
        emp = emp_recs[0].employee
        lc = sum(1 for r in emp_recs if r.is_late)
        ac = sum(1 for r in emp_recs if r.status_code == "A")
        if lc:
            late_rank.append((lc, emp.full_name))
        if ac:
            abs_rank.append((ac, emp.full_name))
    late_rank.sort(reverse=True)
    abs_rank.sort(reverse=True)

    abs_block = "\n".join(f"- {name}: {cnt} day(s)" for cnt, name in abs_rank[:15]) or "- None"
    late_block = "\n".join(f"- {name}: {cnt} day(s)" for cnt, name in late_rank[:15]) or "- None"
    month_label = month_start.strftime("%B %Y")
    msg = (
        f"IRSHAD ENGLISH SCHOOL, MELATTUR\n"
        f"FULL MONTHLY ATTENDANCE REPORT ({month_label})\n\n"
        f"Days Logged: {distinct_days} | Staff Covered: {len(by_emp)}\n"
        f"Present Marks: {total_present} | Half Day: {total_half} | Absent Marks: {total_absent}\n"
        f"Late Arrivals (>08:30): {total_late} | Early Departures: {total_early}\n\n"
        f"Top Absences ({month_label}):\n{abs_block}\n\n"
        f"Top Late Arrivals ({month_label}):\n{late_block}\n\n"
        "Generated automatically by IES Attendance."
    )
    stats = {
        "year": year,
        "month": month,
        "month_label": month_label,
        "days_recorded": distinct_days,
        "staff_count": len(by_emp),
        "present": total_present,
        "absent": total_absent,
        "half_day": total_half,
        "late": total_late,
        "early": total_early,
    }
    return msg, stats


def compose_teacher_monthly_message(employee: Employee, year: int, month: int) -> str:
    """Build an individual teacher's monthly attendance text summary (fallback / caption)."""
    import calendar as _cal

    last_day = _cal.monthrange(year, month)[1]
    month_start = date(year, month, 1)
    month_end = date(year, month, last_day)
    recs = list(
        AttendanceRecord.objects.filter(
            employee=employee,
            attendance_date__gte=month_start,
            attendance_date__lte=month_end,
        ).order_by("attendance_date")
    )
    present = sum(1 for r in recs if r.status_code in {"P", "WOP"})
    absent = sum(1 for r in recs if r.status_code == "A")
    half = sum(1 for r in recs if r.status_code in {"½P", "½P(WO)"})
    late = sum(1 for r in recs if r.is_late)
    work_mins = sum(r.work_duration_minutes or 0 for r in recs)
    hrs, mins = divmod(work_mins, 60)
    month_label = month_start.strftime("%B %Y")
    return (
        f"*IRSHAD ENGLISH SCHOOL, MELATTUR*\n"
        f"Full Monthly Attendance Report — *{month_label}*\n"
        f"Staff: *{employee.full_name}* (ID {employee.employee_code})\n"
        f"Present: {present} | Half: {half} | Absent: {absent} | Late: {late} | Hours: {hrs}h {mins:02d}m"
    )


def send_monthly_reports(
    year: int,
    month: int,
    include_teachers: bool = True,
    include_admin: bool = True,
    force_manual: bool = False,
    template_style: str = "dark",
    employee_id: int | None = None,
) -> list[WhatsAppDeliveryLog]:
    """Send monthly attendance image cards to each teacher and optional summary + register to Admin recipients."""
    import calendar as _cal

    cfg = WhatsAppConfig.get_solo()
    last_day = _cal.monthrange(year, month)[1]
    month_start = date(year, month, 1)
    month_end = date(year, month, last_day)
    use_qr_bridge = getattr(cfg, "provider", "CLOUD_API") == "QR_BRIDGE"
    logs: list[WhatsAppDeliveryLog] = []

    if include_admin and not employee_id:
        admin_msg, _ = compose_monthly_attendance_message(year, month)
        excel_bytes: bytes | None = None
        excel_name = f"ies_monthly_register_{year}_{month:02d}.xlsx"
        if use_qr_bridge:
            try:
                excel_bytes = export_monthly_register_excel(year, month)
            except Exception as exc:
                logger.warning("Monthly register Excel export failed for %04d-%02d: %s", year, month, exc)
        for rec in cfg.recipients_json or []:
            if not rec.get("active", True):
                continue
            phone = str(rec.get("phone") or "").strip()
            name = str(rec.get("name") or rec.get("role") or "Administrator").strip()
            if not phone:
                continue
            logs.append(
                send_whatsapp_message(
                    recipient_name=name,
                    recipient_phone=phone,
                    message_text=admin_msg,
                    report_date=month_end,
                    message_type="MONTHLY_SUMMARY",
                    force_manual=force_manual,
                    attachment_bytes=excel_bytes,
                    attachment_filename=excel_name,
                    attachment_mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            )

    if include_teachers:
        teachers_qs = (
            Employee.objects.filter(is_active=True)
            .exclude(phone_number="")
            .select_related("department")
            .order_by("full_name")
        )
        if employee_id:
            teachers_qs = teachers_qs.filter(pk=employee_id)
        for emp in teachers_qs:
            emp_recs = list(
                AttendanceRecord.objects.filter(
                    employee=emp,
                    attendance_date__gte=month_start,
                    attendance_date__lte=month_end,
                )
                .select_related("employee", "department")
                .order_by("attendance_date")
            )
            caption_msg = compose_teacher_monthly_message(emp, year, month)
            t_attachment: bytes | None = None
            t_name = ""
            t_mime = "image/png"
            if use_qr_bridge:
                try:
                    t_attachment = render_teacher_monthly_report_png(
                        emp,
                        year,
                        month,
                        emp_recs,
                        template_style=template_style,
                    )
                    t_name = f"ies_monthly_{emp.employee_code}_{year}_{month:02d}.png"
                    t_mime = "image/png"
                except Exception as exc:
                    logger.warning("Monthly PNG card failed for %s: %s", emp.employee_code, exc)
            logs.append(
                send_whatsapp_message(
                    recipient_name=emp.full_name,
                    recipient_phone=emp.phone_number,
                    message_text=caption_msg,
                    report_date=month_end,
                    message_type="MONTHLY_TEACHER",
                    force_manual=force_manual,
                    attachment_bytes=t_attachment,
                    attachment_filename=t_name,
                    attachment_mimetype=t_mime,
                )
            )
    return logs


def _already_sent_phones(report_date: date, message_type: str) -> set[str]:
    return set(
        WhatsAppDeliveryLog.objects.filter(
            report_date=report_date,
            message_type=message_type,
            status=WhatsAppDeliveryLog.STATUS_SENT,
        ).values_list("recipient_phone", flat=True)
    )


def send_teacher_daily_reports(target_date: date, force_manual: bool = False) -> list[WhatsAppDeliveryLog]:
    """Send each active teacher with a phone number their individual Daily Attendance Report."""
    already = set() if force_manual else _already_sent_phones(target_date, "DAILY_TEACHER")
    rec_map = {
        r.employee_id: r
        for r in AttendanceRecord.objects.filter(
            attendance_date=target_date,
            employee__is_active=True,
        ).select_related("employee", "department")
    }
    teachers = (
        Employee.objects.filter(is_active=True)
        .exclude(phone_number="")
        .select_related("department")
        .order_by("full_name")
    )
    logs: list[WhatsAppDeliveryLog] = []
    for emp in teachers:
        norm = normalize_whatsapp_phone(emp.phone_number)
        if not norm or norm in already:
            continue
        msg = compose_teacher_daily_message(emp, rec_map.get(emp.id), target_date)
        logs.append(
            send_whatsapp_message(
                recipient_name=emp.full_name,
                recipient_phone=emp.phone_number,
                message_text=msg,
                report_date=target_date,
                message_type="DAILY_TEACHER",
                force_manual=force_manual,
            )
        )
    return logs


def send_absent_teacher_alerts(
    target_date: date,
    force_manual: bool = False,
    employee_id: int | None = None,
    department_id: int | None = None,
) -> list[WhatsAppDeliveryLog]:
    """Send an individual WhatsApp alert to each teacher marked Absent (A) on `target_date`."""
    already = set() if force_manual else _already_sent_phones(target_date, "ABSENT_ALERT")
    qs = AttendanceRecord.objects.filter(
        attendance_date=target_date,
        status_code=AttendanceRecord.STATUS_ABSENT,
        employee__is_active=True,
    )
    if employee_id:
        qs = qs.filter(employee_id=employee_id)
    else:
        qs = qs.exclude(employee__phone_number="")
    if department_id:
        qs = qs.filter(department_id=department_id)
    absent_recs = list(qs.select_related("employee").order_by("employee__full_name"))
    date_label = target_date.strftime("%d-%b-%Y (%a)")
    logs: list[WhatsAppDeliveryLog] = []
    for rec in absent_recs:
        emp = rec.employee
        norm = normalize_whatsapp_phone(emp.phone_number)
        if not norm or norm in already:
            continue
        msg = (
            f"IRSHAD ENGLISH SCHOOL, MELATTUR\n"
            f"ATTENDANCE ALERT - ABSENT\n\n"
            f"Dear {emp.full_name},\n"
            f"You are marked ABSENT today ({date_label}).\n"
            f"If you are on approved leave or missed punching, please inform the school office."
        )
        logs.append(
            send_whatsapp_message(
                recipient_name=emp.full_name,
                recipient_phone=emp.phone_number,
                message_text=msg,
                report_date=target_date,
                message_type="ABSENT_ALERT",
                force_manual=force_manual,
            )
        )
    return logs


def send_late_teacher_alerts(
    target_date: date,
    force_manual: bool = False,
    employee_id: int | None = None,
    department_id: int | None = None,
) -> list[WhatsAppDeliveryLog]:
    """Send an individual WhatsApp alert to each teacher marked Late (>08:30) on `target_date`."""
    already = set() if force_manual else _already_sent_phones(target_date, "LATE_ALERT")
    qs = AttendanceRecord.objects.filter(
        attendance_date=target_date,
        is_late=True,
        employee__is_active=True,
    )
    if employee_id:
        qs = qs.filter(employee_id=employee_id)
    else:
        qs = qs.exclude(employee__phone_number="")
    if department_id:
        qs = qs.filter(department_id=department_id)
    late_recs = list(qs.select_related("employee").order_by("actual_in", "employee__full_name"))
    date_label = target_date.strftime("%d-%b-%Y (%a)")
    logs: list[WhatsAppDeliveryLog] = []
    for rec in late_recs:
        emp = rec.employee
        norm = normalize_whatsapp_phone(emp.phone_number)
        if not norm or norm in already:
            continue
        late_mins = rec.school_late_minutes or rec.late_by_minutes or 0
        in_str = rec.actual_in[:5] if rec.actual_in else "--"
        msg = (
            f"IRSHAD ENGLISH SCHOOL, MELATTUR\n"
            f"ATTENDANCE ALERT - LATE ARRIVAL\n\n"
            f"Dear {emp.full_name},\n"
            f"Your arrival on {date_label} was recorded at {in_str} (+{late_mins}m after 08:30)."
        )
        logs.append(
            send_whatsapp_message(
                recipient_name=emp.full_name,
                recipient_phone=emp.phone_number,
                message_text=msg,
                report_date=target_date,
                message_type="LATE_ALERT",
                force_manual=force_manual,
            )
        )
    return logs


def flush_queued_whatsapp_messages(limit: int = 25) -> dict[str, int]:
    """Process QUEUED WhatsAppDeliveryLog entries via the local QR Bridge when connected."""
    if os.getenv("VERCEL"):
        return {"processed": 0, "sent": 0, "failed": 0}
    cfg = WhatsAppConfig.get_solo()
    bridge = get_whatsapp_bridge_status(cfg)
    if not bridge.get("connected"):
        return {"processed": 0, "sent": 0, "failed": 0}

    queued = list(
        WhatsAppDeliveryLog.objects.filter(status=WhatsAppDeliveryLog.STATUS_QUEUED)
        .order_by("sent_at")[:limit]
    )
    sent_count = 0
    failed_count = 0
    for item in queued:
        clean_phone = normalize_whatsapp_phone(item.recipient_phone)
        body_text = (item.full_message or item.payload_preview or "").strip()
        if not clean_phone or not body_text:
            item.status = WhatsAppDeliveryLog.STATUS_FAILED
            item.error_message = "Missing phone or message body."
            item.save(update_fields=["status", "error_message"])
            failed_count += 1
            continue
        ok, msg_id, err = _send_via_qr_bridge(cfg, clean_phone, body_text)
        if ok:
            item.status = WhatsAppDeliveryLog.STATUS_SENT
            item.provider_message_id = msg_id
            item.sent_at = timezone.now()
            item.error_message = ""
            item.save(update_fields=["status", "provider_message_id", "sent_at", "error_message"])
            sent_count += 1
        else:
            item.retry_count += 1
            item.error_message = err[:400]
            if item.retry_count >= 5:
                item.status = WhatsAppDeliveryLog.STATUS_FAILED
            item.save(update_fields=["retry_count", "error_message", "status"])
            failed_count += 1
    return {"processed": len(queued), "sent": sent_count, "failed": failed_count}
