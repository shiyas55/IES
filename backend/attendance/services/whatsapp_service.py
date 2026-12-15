"""Official WhatsApp Business Cloud API integration service.

Never sends messages unless WhatsAppConfig.enabled is True, credentials exist
(via environment variables or admin settings), and recipients are configured.
"""

from __future__ import annotations

import logging
import os
import time
from datetime import date
from typing import Any

import requests
from django.utils import timezone

from attendance.models import AttendanceRecord, WhatsAppConfig, WhatsAppDeliveryLog

logger = logging.getLogger(__name__)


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


def send_whatsapp_message(
    recipient_name: str,
    recipient_phone: str,
    message_text: str,
    report_date: date | None = None,
    message_type: str = "DAILY_SUMMARY",
    max_retries: int = 2,
) -> WhatsAppDeliveryLog:
    """Send a single WhatsApp Cloud API message with retry & delivery logging."""
    cfg = WhatsAppConfig.get_solo()
    api_version, phone_number_id, access_token = resolve_whatsapp_credentials(cfg)

    clean_phone = "".join(ch for ch in recipient_phone if ch.isdigit())
    log = WhatsAppDeliveryLog.objects.create(
        report_date=report_date,
        recipient_name=recipient_name,
        recipient_phone=clean_phone,
        message_type=message_type,
        status=WhatsAppDeliveryLog.STATUS_QUEUED,
        payload_preview=message_text[:1000],
    )

    if not cfg.enabled:
        log.status = WhatsAppDeliveryLog.STATUS_SKIPPED
        log.error_message = "WhatsApp automation is disabled in Settings."
        log.save()
        return log

    if not phone_number_id or not access_token or not clean_phone:
        log.status = WhatsAppDeliveryLog.STATUS_FAILED
        log.error_message = "Missing Phone Number ID, Access Token, or recipient phone."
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


def send_daily_reports_to_recipients(target_date: date) -> list[WhatsAppDeliveryLog]:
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
            )
        )
    return logs
