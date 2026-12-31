"""Local School PC Background Daemon:
1. Mirrors Cloud Student Roster, Teachers, and Daily Attendance into Local SQLite DB.
2. Automatically sends Parent WhatsApp Alerts via local WhatsApp QR Bridge
   whenever any student is marked ABSENT or LEAVE from mobile/AWS or local PC.
"""

from __future__ import annotations

import logging
import os
import signal
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import get_db_backend, get_postgres_dsn, get_sqlite_path, get_whatsapp_bridge_url  # noqa: E402
from db_adapter import StorageAdapter, init_sqlite_schema, normalize_phone_digits  # noqa: E402

LOGS_DIR = Path(__file__).resolve().parent
LOGS_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s %(message)s",
    handlers=[
        logging.FileHandler(LOGS_DIR / "pc_sync.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("pc_sync_agent")


def _today_ist() -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()


def check_bridge_connected(bridge_url: str | None = None) -> bool:
    url = (bridge_url or get_whatsapp_bridge_url()).rstrip("/")
    try:
        resp = requests.get(f"{url}/health", timeout=3)
        data = resp.json() if resp.content else {}
        return bool(resp.status_code == 200 and data.get("connected"))
    except Exception:
        return False


def compose_parent_message(row: dict[str, Any], target_date: str) -> str:
    name = str(row.get("full_name") or "Student").strip()
    cls = str(row.get("division_name") or row.get("class_name") or "").strip()
    cls_part = f" ({cls})" if cls else ""
    status = str(row.get("status") or "").upper()
    remarks = str(row.get("remarks") or "").strip()

    if status == "LEAVE":
        note_line = f"\nNote: {remarks}" if remarks else ""
        return (
            f"IRSHAD ENGLISH SCHOOL, MELATTUR\n"
            f"STUDENT LEAVE NOTICE\n\n"
            f"Dear Parent of {name}{cls_part},\n"
            f"Your ward is marked ON LEAVE today ({target_date}).{note_line}"
        )
    return (
        f"IRSHAD ENGLISH SCHOOL, MELATTUR\n"
        f"STUDENT ABSENCE ALERT\n\n"
        f"Dear Parent of {name}{cls_part},\n"
        f"Your ward was marked ABSENT today ({target_date}). "
        f"Please inform the class teacher if on leave."
    )


def mirror_cloud_to_local_sqlite(cloud_db: StorageAdapter, local_db: StorageAdapter, target_date: str) -> dict[str, int]:
    """Copy Cloud DB master data & today's attendance cleanly into full local PC SQLite DB."""
    if cloud_db.backend == "sqlite":
        return {"students": 0, "attendance": 0}

    init_sqlite_schema(local_db.sqlite_path)
    counts = {"students": 0, "attendance": 0}

    if cloud_db.backend == "postgres":
        with cloud_db._pg() as pconn:
            with pconn.cursor() as pcur:
                pcur.execute(
                    """
                    SELECT u.id::text, u.username, u.password,
                           COALESCE(p.role, CASE WHEN u.is_superuser THEN 'ADMIN' ELSE 'TEACHER' END),
                           COALESCE(NULLIF(TRIM(u.first_name || ' ' || u.last_name), ''), u.username),
                           CASE WHEN u.is_active THEN 1 ELSE 0 END
                    FROM auth_user u
                    LEFT JOIN attendance_userprofile p ON p.user_id = u.id
                    """
                )
                users = pcur.fetchall()

                pcur.execute("SELECT id::text, name, code, display_order FROM classes WHERE is_active = TRUE")
                classes = pcur.fetchall()

                pcur.execute(
                    """
                    SELECT d.id::text, d.school_class_id::text, d.name, COALESCE(d.class_teacher_id::text, ''), COALESCE(u.username, '')
                    FROM divisions d
                    LEFT JOIN auth_user u ON u.id = d.class_teacher_id
                    WHERE d.is_active = TRUE
                    """
                )
                divisions = pcur.fetchall()

                pcur.execute(
                    """
                    SELECT s.id::text, s.admission_number, s.full_name, COALESCE(s.roll_number, ''),
                           COALESCE(s.current_class_id::text, ''), COALESCE(s.division_id::text, ''),
                           COALESCE(g.present_guardian, g.fathers_name, g.mothers_name, ''),
                           COALESCE(NULLIF(s.whatsapp_number, ''), NULLIF(g.guardian_mobile_no, ''),
                                    NULLIF(g.father_mobile, ''), NULLIF(g.mother_mobile, ''), NULLIF(g.phone, ''), ''),
                           s.status
                    FROM students s
                    LEFT JOIN student_guardians g ON g.student_id = s.id
                    WHERE s.status = 'ACTIVE'
                    """
                )
                students = pcur.fetchall()

                pcur.execute(
                    """
                    SELECT id::text, student_id::text, attendance_date::text,
                           COALESCE(school_class_id::text, ''), COALESCE(division_id::text, ''),
                           status, COALESCE(remarks, ''), COALESCE(marked_by_id::text, ''),
                           COALESCE(marked_by_username, ''), CASE WHEN whatsapp_queued THEN 1 ELSE 0 END,
                           updated_at::text
                    FROM student_attendance
                    WHERE attendance_date >= (%s::date - INTERVAL '7 days')
                    """,
                    (target_date,),
                )
                att_rows = pcur.fetchall()

        with local_db._sqlite() as lconn:
            for u in users:
                lconn.execute(
                    """
                    INSERT INTO sa_users (id, username, password_hash, role, full_name, is_active)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                      username=excluded.username, password_hash=excluded.password_hash,
                      role=excluded.role, full_name=excluded.full_name, is_active=excluded.is_active
                    """,
                    u,
                )
            for c in classes:
                lconn.execute(
                    "INSERT INTO sa_classes (id, name, code, display_order) VALUES (?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, code=excluded.code, display_order=excluded.display_order",
                    c,
                )
            for d in divisions:
                lconn.execute(
                    "INSERT INTO sa_divisions (id, school_class_id, name, class_teacher_id, class_teacher_username) VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET school_class_id=excluded.school_class_id, name=excluded.name, class_teacher_id=excluded.class_teacher_id, class_teacher_username=excluded.class_teacher_username",
                    d,
                )
            for s in students:
                lconn.execute(
                    """
                    INSERT INTO sa_students (id, admission_number, full_name, roll_number, current_class_id, division_id, parent_name, parent_phone, status, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
                    ON CONFLICT(id) DO UPDATE SET
                      admission_number=excluded.admission_number, full_name=excluded.full_name,
                      roll_number=excluded.roll_number, current_class_id=excluded.current_class_id,
                      division_id=excluded.division_id, parent_name=excluded.parent_name,
                      parent_phone=excluded.parent_phone, status=excluded.status, updated_at=datetime('now')
                    """,
                    s,
                )
            for a in att_rows:
                lconn.execute(
                    """
                    INSERT INTO sa_attendance (id, student_id, attendance_date, school_class_id, division_id, status, remarks, marked_by_id, marked_by_username, whatsapp_queued, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(student_id, attendance_date) DO UPDATE SET
                      status=excluded.status, remarks=excluded.remarks,
                      marked_by_id=excluded.marked_by_id, marked_by_username=excluded.marked_by_username,
                      whatsapp_queued=excluded.whatsapp_queued, updated_at=excluded.updated_at
                    """,
                    a,
                )
            lconn.commit()
        counts["students"] = len(students)
        counts["attendance"] = len(att_rows)

    elif cloud_db.backend == "dynamodb":
        from boto3.dynamodb.conditions import Key

        stu_items = cloud_db._ddb_table("students").scan().get("Items", [])
        att_items = cloud_db._ddb_table("attendance").query(
            KeyConditionExpression=Key("attendance_date").eq(target_date)
        ).get("Items", [])
        with local_db._sqlite() as lconn:
            for s in stu_items:
                lconn.execute(
                    """
                    INSERT INTO sa_students (id, admission_number, full_name, roll_number, current_class_id, division_id, parent_name, parent_phone, status, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
                    ON CONFLICT(id) DO UPDATE SET
                      full_name=excluded.full_name, parent_name=excluded.parent_name,
                      parent_phone=excluded.parent_phone, status=excluded.status, updated_at=datetime('now')
                    """,
                    (
                        s["student_id"],
                        s.get("admission_number", s["student_id"]),
                        s.get("full_name", ""),
                        s.get("roll_number", ""),
                        s.get("class_id", ""),
                        s.get("division_id", ""),
                        s.get("parent_name", ""),
                        s.get("parent_phone", ""),
                        s.get("status", "ACTIVE"),
                    ),
                )
            for a in att_items:
                lconn.execute(
                    """
                    INSERT INTO sa_attendance (id, student_id, attendance_date, status, remarks, marked_by_username, whatsapp_queued, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(student_id, attendance_date) DO UPDATE SET
                      status=excluded.status, remarks=excluded.remarks,
                      marked_by_username=excluded.marked_by_username, updated_at=excluded.updated_at
                    """,
                    (
                        f"{a['student_id']}_{target_date}",
                        a["student_id"],
                        target_date,
                        a.get("status", "PRESENT"),
                        a.get("remarks", ""),
                        a.get("marked_by_username", ""),
                        1 if a.get("whatsapp_queued") else 0,
                        a.get("updated_at", ""),
                    ),
                )
            lconn.commit()
        counts["students"] = len(stu_items)
        counts["attendance"] = len(att_items)

    return counts


def process_pending_parent_whatsapp(
    local_db: StorageAdapter,
    target_date: str,
    bridge_url: str | None = None,
    post_fn=requests.post,
    connected_override: bool | None = None,
) -> dict[str, int]:
    """Automatically dispatch WhatsApp alerts on local PC for newly ABSENT / LEAVE students."""
    url = (bridge_url or get_whatsapp_bridge_url()).rstrip("/")
    bridge_ready = connected_override if connected_override is not None else check_bridge_connected(url)

    stats = {"checked": 0, "sent": 0, "failed": 0, "skipped_no_phone": 0, "waiting_bridge": 0}
    with local_db._sqlite() as conn:
        pending = conn.execute(
            """
            SELECT a.student_id, a.attendance_date, a.status, COALESCE(a.remarks, '') AS remarks,
                   s.full_name, COALESCE(c.name, '') AS class_name, COALESCE(d.name, '') AS division_name,
                   COALESCE(s.parent_phone, '') AS parent_phone,
                   COALESCE(w.delivery_status, '') AS delivery_status
            FROM sa_attendance a
            JOIN sa_students s ON s.id = a.student_id
            LEFT JOIN sa_classes c ON c.id = s.current_class_id
            LEFT JOIN sa_divisions d ON d.id = s.division_id
            LEFT JOIN wa_parent_logs w
              ON w.student_id = a.student_id
             AND w.attendance_date = a.attendance_date
             AND w.status_sent = a.status
            WHERE a.attendance_date = ?
              AND a.status IN ('ABSENT', 'LEAVE')
              AND (w.delivery_status IS NULL OR w.delivery_status NOT IN ('SENT', 'NO_PHONE'))
            ORDER BY d.name ASC, s.full_name ASC
            """,
            (target_date,),
        ).fetchall()

        for row in pending:
            stats["checked"] += 1
            rdict = dict(row)
            digits = normalize_phone_digits(rdict.get("parent_phone", ""))
            cls_label = rdict.get("division_name") or rdict.get("class_name") or ""
            msg = compose_parent_message(rdict, target_date)

            if not digits:
                conn.execute(
                    """
                    INSERT INTO wa_parent_logs
                      (student_id, attendance_date, status_sent, student_name, class_label, recipient_phone, delivery_status, error_message, message_text, updated_at)
                    VALUES (?, ?, ?, ?, ?, '', 'NO_PHONE', 'Missing parent WhatsApp phone', ?, datetime('now'))
                    ON CONFLICT(student_id, attendance_date, status_sent) DO UPDATE SET
                      delivery_status='NO_PHONE', error_message='Missing parent WhatsApp phone', updated_at=datetime('now')
                    """,
                    (rdict["student_id"], target_date, rdict["status"], rdict["full_name"], cls_label, msg),
                )
                stats["skipped_no_phone"] += 1
                continue

            if not bridge_ready:
                stats["waiting_bridge"] += 1
                continue

            try:
                resp = post_fn(f"{url}/send", json={"to": digits, "text": msg}, timeout=15)
                data = resp.json() if getattr(resp, "content", None) else {}
                if resp.status_code in (200, 201) and data.get("ok"):
                    msg_id = str(data.get("messageId") or "")
                    conn.execute(
                        """
                        INSERT INTO wa_parent_logs
                          (student_id, attendance_date, status_sent, student_name, class_label, recipient_phone, delivery_status, provider_message_id, error_message, message_text, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, 'SENT', ?, '', ?, datetime('now'))
                        ON CONFLICT(student_id, attendance_date, status_sent) DO UPDATE SET
                          recipient_phone=excluded.recipient_phone,
                          delivery_status='SENT',
                          provider_message_id=excluded.provider_message_id,
                          error_message='',
                          message_text=excluded.message_text,
                          updated_at=datetime('now')
                        """,
                        (rdict["student_id"], target_date, rdict["status"], rdict["full_name"], cls_label, digits, msg_id, msg),
                    )
                    stats["sent"] += 1
                else:
                    err = str(data.get("error") or f"HTTP {resp.status_code}")[:300]
                    conn.execute(
                        """
                        INSERT INTO wa_parent_logs
                          (student_id, attendance_date, status_sent, student_name, class_label, recipient_phone, delivery_status, error_message, message_text, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, 'FAILED', ?, ?, datetime('now'))
                        ON CONFLICT(student_id, attendance_date, status_sent) DO UPDATE SET
                          delivery_status='FAILED', error_message=excluded.error_message, updated_at=datetime('now')
                        """,
                        (rdict["student_id"], target_date, rdict["status"], rdict["full_name"], cls_label, digits, err, msg),
                    )
                    stats["failed"] += 1
            except Exception as exc:
                err = str(exc)[:300]
                conn.execute(
                    """
                    INSERT INTO wa_parent_logs
                      (student_id, attendance_date, status_sent, student_name, class_label, recipient_phone, delivery_status, error_message, message_text, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'FAILED', ?, ?, datetime('now'))
                    ON CONFLICT(student_id, attendance_date, status_sent) DO UPDATE SET
                      delivery_status='FAILED', error_message=excluded.error_message, updated_at=datetime('now')
                    """,
                    (rdict["student_id"], target_date, rdict["status"], rdict["full_name"], cls_label, digits, err, msg),
                )
                stats["failed"] += 1
        conn.commit()
    return stats


def run_once() -> dict[str, Any]:
    target_date = _today_ist()
    cloud_backend = get_db_backend()
    cloud_db = StorageAdapter(backend=cloud_backend)
    local_db = StorageAdapter(backend="sqlite", sqlite_path=get_sqlite_path())
    mirror_stats = mirror_cloud_to_local_sqlite(cloud_db, local_db, target_date)
    wa_stats = process_pending_parent_whatsapp(local_db, target_date)
    return {"date": target_date, "cloud_backend": cloud_backend, "mirror": mirror_stats, "whatsapp": wa_stats}


def main() -> None:
    once = "--once" in sys.argv
    interval = max(5, int(os.getenv("SA_PC_SYNC_SECONDS", "10") or 10))
    running = True

    def _stop(_signum, _frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    logger.info("Student Attendance Local PC Auto-Sync & WhatsApp Worker started (backend=%s, interval=%ss)", get_db_backend(), interval)

    while running:
        try:
            res = run_once()
            if res["whatsapp"]["sent"] or res["whatsapp"]["failed"]:
                logger.info("Cycle %s -> mirrored=%s whatsapp=%s", res["date"], res["mirror"], res["whatsapp"])
        except Exception as exc:
            logger.warning("Sync cycle error: %s", exc)
        if once:
            break
        for _ in range(interval):
            if not running:
                break
            time.sleep(1)


if __name__ == "__main__":
    main()
