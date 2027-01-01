"""Unified database adapter for PostgreSQL (Supabase/RDS), AWS DynamoDB (Always-Free), and Local SQLite."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from auth_utils import verify_password
from config import get_db_backend, get_postgres_dsn, get_sqlite_path


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_phone_digits(raw: str) -> str:
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if not digits:
        return ""
    if digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if len(digits) == 10:
        digits = f"91{digits}"
    return digits


def _pick_parent_phone(row: dict[str, Any]) -> str:
    for key in (
        "whatsapp_number",
        "guardian_mobile_no",
        "father_mobile",
        "mother_mobile",
        "phone",
        "parent_phone",
    ):
        val = str(row.get(key) or "").strip()
        if val:
            return val
    return ""


def init_sqlite_schema(db_path: Path | None = None) -> Path:
    path = db_path or get_sqlite_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(
            """
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS sa_users (
                id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'TEACHER',
                full_name TEXT NOT NULL DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS sa_classes (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                code TEXT NOT NULL DEFAULT '',
                display_order INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS sa_divisions (
                id TEXT PRIMARY KEY,
                school_class_id TEXT NOT NULL,
                name TEXT NOT NULL,
                class_teacher_id TEXT DEFAULT '',
                class_teacher_username TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS sa_students (
                id TEXT PRIMARY KEY,
                admission_number TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                roll_number TEXT NOT NULL DEFAULT '',
                current_class_id TEXT NOT NULL DEFAULT '',
                division_id TEXT NOT NULL DEFAULT '',
                parent_name TEXT NOT NULL DEFAULT '',
                parent_phone TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ACTIVE',
                updated_at TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS sa_attendance (
                id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                attendance_date TEXT NOT NULL,
                school_class_id TEXT NOT NULL DEFAULT '',
                division_id TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'PRESENT',
                remarks TEXT NOT NULL DEFAULT '',
                marked_by_id TEXT DEFAULT '',
                marked_by_username TEXT NOT NULL DEFAULT '',
                whatsapp_queued INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT '',
                UNIQUE(student_id, attendance_date)
            );
            CREATE TABLE IF NOT EXISTS wa_parent_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                attendance_date TEXT NOT NULL,
                status_sent TEXT NOT NULL,
                student_name TEXT NOT NULL DEFAULT '',
                class_label TEXT NOT NULL DEFAULT '',
                recipient_phone TEXT NOT NULL DEFAULT '',
                delivery_status TEXT NOT NULL DEFAULT 'PENDING',
                provider_message_id TEXT NOT NULL DEFAULT '',
                error_message TEXT NOT NULL DEFAULT '',
                message_text TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT '',
                UNIQUE(student_id, attendance_date, status_sent)
            );
            """
        )
        conn.commit()
    finally:
        conn.close()
    return path


class StorageAdapter:
    """Backend-agnostic data access layer."""

    _pg_tls = threading.local()

    def __init__(self, backend: str | None = None, sqlite_path: Path | None = None):
        self.backend = (backend or get_db_backend()).lower()
        self.sqlite_path = sqlite_path or get_sqlite_path()
        if self.backend == "sqlite":
            init_sqlite_schema(self.sqlite_path)

    # ------------------------------------------------------------------
    # Connection helpers
    # ------------------------------------------------------------------
    @contextmanager
    def _pg(self):
        import psycopg

        dsn = get_postgres_dsn()
        if not dsn:
            raise RuntimeError("PostgreSQL DSN not configured (SA_DATABASE_URL / SUPABASE_DB_URL).")
        conn = getattr(self._pg_tls, "conn", None)
        cached_dsn = getattr(self._pg_tls, "dsn", "")
        if conn is not None and (conn.closed or getattr(conn, "broken", False) or cached_dsn != dsn):
            try:
                conn.close()
            except Exception:
                pass
            conn = None
        if conn is None:
            conn = psycopg.connect(dsn, connect_timeout=10, prepare_threshold=None)
            self._pg_tls.conn = conn
            self._pg_tls.dsn = dsn
        try:
            yield conn
            if not conn.closed:
                conn.commit()
        except Exception:
            try:
                if not conn.closed:
                    conn.rollback()
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass
                self._pg_tls.conn = None
            raise

    @contextmanager
    def _sqlite(self):
        init_sqlite_schema(self.sqlite_path)
        conn = sqlite3.connect(str(self.sqlite_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _ddb(self):
        import boto3

        region = os.getenv("AWS_REGION", "ap-south-1")
        return boto3.resource("dynamodb", region_name=region)

    def _ddb_table(self, suffix: str):
        prefix = os.getenv("SA_DYNAMODB_TABLE_PREFIX", "ies_sa_")
        return self._ddb().Table(f"{prefix}{suffix}")

    # ------------------------------------------------------------------
    # Authentication & Users
    # ------------------------------------------------------------------
    def authenticate_user(self, username: str, password: str) -> dict[str, Any] | None:
        uname = (username or "").strip()
        if not uname or not password:
            return None

        if self.backend == "postgres":
            with self._pg() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT u.id, u.username, u.password, u.is_superuser, u.is_active,
                               COALESCE(NULLIF(TRIM(u.first_name || ' ' || u.last_name), ''), u.username) AS full_name,
                               COALESCE(p.role, CASE WHEN u.is_superuser THEN 'ADMIN' ELSE 'TEACHER' END) AS role
                        FROM auth_user u
                        LEFT JOIN attendance_userprofile p ON p.user_id = u.id
                        WHERE LOWER(u.username) = LOWER(%s)
                        ORDER BY (u.username = %s) DESC, u.is_active DESC, u.id DESC
                        LIMIT 1
                        """,
                        (uname, uname),
                    )
                    row = cur.fetchone()
                    if not row or not row[4]:
                        return None
                    if not verify_password(password, row[2]):
                        return None
                    role = "ADMIN" if row[3] else str(row[6] or "TEACHER").upper()
                    if role not in {"ADMIN", "PRINCIPAL", "TEACHER"}:
                        return None
                    return {
                        "id": str(row[0]),
                        "username": row[1],
                        "full_name": row[5],
                        "role": role,
                    }

        if self.backend == "dynamodb":
            resp = self._ddb_table("users").get_item(Key={"username": uname.lower()})
            item = resp.get("Item")
            if not item or not item.get("is_active", True):
                return None
            if not verify_password(password, item.get("password_hash", "")):
                return None
            return {
                "id": str(item.get("id") or uname.lower()),
                "username": item.get("username_display") or uname,
                "full_name": item.get("full_name") or uname,
                "role": str(item.get("role") or "TEACHER").upper(),
            }

        with self._sqlite() as conn:
            row = conn.execute(
                "SELECT id, username, password_hash, role, full_name, is_active FROM sa_users WHERE LOWER(username)=LOWER(?) LIMIT 1",
                (uname,),
            ).fetchone()
            if not row or not row["is_active"]:
                return None
            if not verify_password(password, row["password_hash"]):
                return None
            return {
                "id": str(row["id"]),
                "username": row["username"],
                "full_name": row["full_name"] or row["username"],
                "role": str(row["role"] or "TEACHER").upper(),
            }

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        uname = (username or "").strip()
        if not uname:
            return None
        if self.backend == "postgres":
            with self._pg() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT u.id, u.username, u.is_superuser, u.is_active,
                               COALESCE(NULLIF(TRIM(u.first_name || ' ' || u.last_name), ''), u.username),
                               COALESCE(p.role, CASE WHEN u.is_superuser THEN 'ADMIN' ELSE 'TEACHER' END)
                        FROM auth_user u
                        LEFT JOIN attendance_userprofile p ON p.user_id = u.id
                        WHERE LOWER(u.username) = LOWER(%s)
                        LIMIT 1
                        """,
                        (uname,),
                    )
                    r = cur.fetchone()
                    if not r or not r[3]:
                        return None
                    return {
                        "id": str(r[0]),
                        "username": r[1],
                        "full_name": r[4],
                        "role": "ADMIN" if r[2] else str(r[5] or "TEACHER").upper(),
                    }
        if self.backend == "dynamodb":
            item = self._ddb_table("users").get_item(Key={"username": uname.lower()}).get("Item")
            if not item:
                return None
            return {
                "id": str(item.get("id") or uname.lower()),
                "username": item.get("username_display") or uname,
                "full_name": item.get("full_name") or uname,
                "role": str(item.get("role") or "TEACHER").upper(),
            }
        with self._sqlite() as conn:
            r = conn.execute(
                "SELECT id, username, role, full_name FROM sa_users WHERE LOWER(username)=LOWER(?) AND is_active=1 LIMIT 1",
                (uname,),
            ).fetchone()
            return dict(r) if r else None

    # ------------------------------------------------------------------
    # Classes & Divisions
    # ------------------------------------------------------------------
    def list_classes_for_user(self, user: dict[str, Any]) -> list[dict[str, Any]]:
        role = str(user.get("role") or "").upper()
        user_id = str(user.get("id") or "")
        is_teacher = role == "TEACHER"

        if self.backend == "postgres":
            with self._pg() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT c.id::text, c.name, c.code, c.display_order,
                               d.id::text, d.name, d.class_teacher_id::text
                        FROM classes c
                        JOIN divisions d ON d.school_class_id = c.id
                        WHERE c.is_active = TRUE AND d.is_active = TRUE
                        ORDER BY c.display_order ASC, c.name ASC, d.name ASC
                        """
                    )
                    rows = cur.fetchall()
        elif self.backend == "dynamodb":
            items = self._ddb_table("classes").scan().get("Items", [])
            items.sort(key=lambda x: (int(x.get("display_order", 0)), str(x.get("class_name", "")), str(x.get("division_name", ""))))
            rows = [
                (
                    str(it["class_id"]),
                    str(it["class_name"]),
                    str(it.get("class_code", "")),
                    int(it.get("display_order", 0)),
                    str(it["division_id"]),
                    str(it["division_name"]),
                    str(it.get("class_teacher_id", "")),
                )
                for it in items
            ]
        else:
            with self._sqlite() as conn:
                qrows = conn.execute(
                    """
                    SELECT c.id, c.name, c.code, c.display_order,
                           d.id AS div_id, d.name AS div_name, d.class_teacher_id
                    FROM sa_classes c
                    JOIN sa_divisions d ON d.school_class_id = c.id
                    ORDER BY c.display_order ASC, c.name ASC, d.name ASC
                    """
                ).fetchall()
                rows = [
                    (r["id"], r["name"], r["code"], r["display_order"], r["div_id"], r["div_name"], str(r["class_teacher_id"] or ""))
                    for r in qrows
                ]

        by_class: dict[str, dict[str, Any]] = {}
        for cid, cname, ccode, order_i, did, dname, teacher_id in rows:
            if is_teacher and str(teacher_id or "") != user_id:
                continue
            grp = by_class.setdefault(
                cid,
                {
                    "id": cid,
                    "name": cname,
                    "code": ccode,
                    "display_order": int(order_i or 0),
                    "divisions": [],
                },
            )
            grp["divisions"].append({"id": did, "name": dname, "class_teacher_id": str(teacher_id or "")})
        return list(by_class.values())

    # ------------------------------------------------------------------
    # Class Roster + Today's Attendance
    # ------------------------------------------------------------------
    def get_attendance_sheet(
        self,
        user: dict[str, Any],
        target_date: str,
        division_id: str | None = None,
        class_id: str | None = None,
    ) -> dict[str, Any]:
        classes = self.list_classes_for_user(user)
        allowed_div_ids = [d["id"] for c in classes for d in c["divisions"]]
        if not allowed_div_ids:
            return {"date": target_date, "classes": [], "selected_division_id": "", "rows": []}

        chosen_div = division_id if division_id in allowed_div_ids else ""
        if not chosen_div and class_id:
            for c in classes:
                if c["id"] == class_id and c["divisions"]:
                    chosen_div = c["divisions"][0]["id"]
                    break
        if not chosen_div:
            chosen_div = allowed_div_ids[0]

        if self.backend == "postgres":
            with self._pg() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT s.id::text, s.admission_number, s.full_name, s.roll_number,
                               c.name, d.name, s.whatsapp_number,
                               g.guardian_mobile_no, g.father_mobile, g.mother_mobile, g.phone,
                               COALESCE(g.present_guardian, g.fathers_name, g.mothers_name, ''),
                               a.status, COALESCE(a.remarks, ''), a.whatsapp_queued, a.updated_at
                        FROM students s
                        LEFT JOIN classes c ON c.id = s.current_class_id
                        LEFT JOIN divisions d ON d.id = s.division_id
                        LEFT JOIN student_guardians g ON g.student_id = s.id
                        LEFT JOIN student_attendance a
                          ON a.student_id = s.id AND a.attendance_date = %s::date
                        WHERE s.status = 'ACTIVE' AND s.division_id = %s::uuid
                        ORDER BY s.full_name ASC
                        """,
                        (target_date, chosen_div),
                    )
                    raw_rows = cur.fetchall()
            out_rows = []
            for r in raw_rows:
                p_phone = _pick_parent_phone(
                    {
                        "whatsapp_number": r[6],
                        "guardian_mobile_no": r[7],
                        "father_mobile": r[8],
                        "mother_mobile": r[9],
                        "phone": r[10],
                    }
                )
                out_rows.append(
                    {
                        "student_id": r[0],
                        "admission_number": r[1],
                        "full_name": r[2],
                        "roll_number": r[3] or "",
                        "class_name": r[4] or "",
                        "division_name": r[5] or "",
                        "parent_name": r[11] or "",
                        "parent_phone": p_phone,
                        "status": r[12] or "UNMARKED",
                        "remarks": r[13] or "",
                        "whatsapp_queued": bool(r[14]),
                        "updated_at": r[15].isoformat() if r[15] else "",
                    }
                )
        elif self.backend == "dynamodb":
            from boto3.dynamodb.conditions import Key

            stu_items = self._ddb_table("students").query(
                KeyConditionExpression=Key("division_id").eq(chosen_div)
            ).get("Items", [])
            att_items = self._ddb_table("attendance").query(
                KeyConditionExpression=Key("attendance_date").eq(target_date)
            ).get("Items", [])
            att_map = {a["student_id"]: a for a in att_items}
            stu_items.sort(key=lambda x: str(x.get("full_name", "")))
            out_rows = []
            for s in stu_items:
                if s.get("status", "ACTIVE") != "ACTIVE":
                    continue
                att = att_map.get(s["student_id"], {})
                out_rows.append(
                    {
                        "student_id": s["student_id"],
                        "admission_number": s.get("admission_number", ""),
                        "full_name": s.get("full_name", ""),
                        "roll_number": s.get("roll_number", ""),
                        "class_name": s.get("class_name", ""),
                        "division_name": s.get("division_name", ""),
                        "parent_name": s.get("parent_name", ""),
                        "parent_phone": s.get("parent_phone", ""),
                        "status": att.get("status", "UNMARKED"),
                        "remarks": att.get("remarks", ""),
                        "whatsapp_queued": bool(att.get("whatsapp_queued", False)),
                        "updated_at": att.get("updated_at", ""),
                    }
                )
        else:
            with self._sqlite() as conn:
                qrows = conn.execute(
                    """
                    SELECT s.id, s.admission_number, s.full_name, s.roll_number,
                           c.name AS class_name, d.name AS division_name,
                           s.parent_name, s.parent_phone,
                           a.status AS att_status, COALESCE(a.remarks, '') AS remarks,
                           COALESCE(a.whatsapp_queued, 0) AS whatsapp_queued,
                           COALESCE(a.updated_at, '') AS updated_at,
                           w.delivery_status AS wa_delivery_status
                    FROM sa_students s
                    LEFT JOIN sa_classes c ON c.id = s.current_class_id
                    LEFT JOIN sa_divisions d ON d.id = s.division_id
                    LEFT JOIN sa_attendance a ON a.student_id = s.id AND a.attendance_date = ?
                    LEFT JOIN wa_parent_logs w
                      ON w.student_id = s.id AND w.attendance_date = ? AND w.status_sent = a.status
                    WHERE s.status = 'ACTIVE' AND s.division_id = ?
                    ORDER BY s.full_name ASC
                    """,
                    (target_date, target_date, chosen_div),
                ).fetchall()
                out_rows = [
                    {
                        "student_id": r["id"],
                        "admission_number": r["admission_number"],
                        "full_name": r["full_name"],
                        "roll_number": r["roll_number"] or "",
                        "class_name": r["class_name"] or "",
                        "division_name": r["division_name"] or "",
                        "parent_name": r["parent_name"] or "",
                        "parent_phone": r["parent_phone"] or "",
                        "status": r["att_status"] or "UNMARKED",
                        "remarks": r["remarks"] or "",
                        "whatsapp_queued": bool(r["whatsapp_queued"]),
                        "whatsapp_status": r["wa_delivery_status"] or "",
                        "updated_at": r["updated_at"] or "",
                    }
                    for r in qrows
                ]

        # Attach local WhatsApp delivery status cleanly when running on local PC alongside Postgres/DynamoDB
        wa_map = self.get_local_wa_status_map(target_date)
        for row in out_rows:
            if not row.get("whatsapp_status"):
                info = wa_map.get((row["student_id"], row["status"]))
                if info:
                    row["whatsapp_status"] = info["delivery_status"]

        return {
            "date": target_date,
            "backend": self.backend,
            "classes": classes,
            "selected_division_id": chosen_div,
            "rows": out_rows,
        }

    # ------------------------------------------------------------------
    # Instant Live Mark & Batch Save
    # ------------------------------------------------------------------
    def mark_students_live(
        self,
        user: dict[str, Any],
        target_date: str,
        entries: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Save attendance entries immediately to active DB + mirror locally when SQLite file exists."""
        allowed_divs = {d["id"] for c in self.list_classes_for_user(user) for d in c["divisions"]}
        if not allowed_divs:
            raise PermissionError("No assigned class found for this account.")

        saved: list[dict[str, Any]] = []
        now_iso = _now_iso()
        valid_statuses = {"PRESENT", "ABSENT", "LEAVE", "LATE"}

        clean_entries: list[dict[str, Any]] = []
        for item in entries:
            sid = str(item.get("student_id") or "").strip()
            st = str(item.get("status") or "").strip().upper()
            rem = str(item.get("remarks") or "").strip()[:255]
            if not sid or st not in valid_statuses:
                continue
            clean_entries.append({"student_id": sid, "status": st, "remarks": rem})

        if not clean_entries:
            return {"saved_count": 0, "rows": []}

        if self.backend == "postgres":
            with self._pg() as conn:
                with conn.cursor() as cur:
                    for item in clean_entries:
                        cur.execute(
                            "SELECT id::text, current_class_id::text, division_id::text FROM students WHERE id = %s::uuid LIMIT 1",
                            (item["student_id"],),
                        )
                        stu = cur.fetchone()
                        if not stu or (stu[2] and stu[2] not in allowed_divs):
                            continue
                        wa_flag = item["status"] in {"ABSENT", "LEAVE"}
                        rec_id = str(uuid.uuid4())
                        marked_id = int(user["id"]) if str(user.get("id", "")).isdigit() else None
                        cur.execute(
                            """
                            INSERT INTO student_attendance
                              (id, student_id, attendance_date, school_class_id, division_id,
                               status, remarks, marked_by_id, marked_by_username, whatsapp_queued,
                               created_at, updated_at)
                            VALUES (%s::uuid, %s::uuid, %s::date, %s::uuid, %s::uuid,
                                    %s, %s, %s, %s, %s, NOW(), NOW())
                            ON CONFLICT (student_id, attendance_date)
                            DO UPDATE SET
                              status = EXCLUDED.status,
                              remarks = EXCLUDED.remarks,
                              marked_by_id = EXCLUDED.marked_by_id,
                              marked_by_username = EXCLUDED.marked_by_username,
                              whatsapp_queued = EXCLUDED.whatsapp_queued,
                              updated_at = NOW()
                            """,
                            (
                                rec_id,
                                item["student_id"],
                                target_date,
                                stu[1],
                                stu[2],
                                item["status"],
                                item["remarks"],
                                marked_id,
                                user["username"],
                                wa_flag,
                            ),
                        )
                        saved.append(
                            {
                                "student_id": item["student_id"],
                                "status": item["status"],
                                "remarks": item["remarks"],
                                "whatsapp_queued": wa_flag,
                                "updated_at": now_iso,
                            }
                        )
                conn.commit()
        elif self.backend == "dynamodb":
            tbl = self._ddb_table("attendance")
            with tbl.batch_writer() as batch:
                for item in clean_entries:
                    wa_flag = item["status"] in {"ABSENT", "LEAVE"}
                    batch.put_item(
                        Item={
                            "attendance_date": target_date,
                            "student_id": item["student_id"],
                            "status": item["status"],
                            "remarks": item["remarks"],
                            "marked_by_username": user["username"],
                            "whatsapp_queued": wa_flag,
                            "updated_at": now_iso,
                        }
                    )
                    saved.append(
                        {
                            "student_id": item["student_id"],
                            "status": item["status"],
                            "remarks": item["remarks"],
                            "whatsapp_queued": wa_flag,
                            "updated_at": now_iso,
                        }
                    )
        else:
            with self._sqlite() as conn:
                for item in clean_entries:
                    stu = conn.execute(
                        "SELECT id, current_class_id, division_id FROM sa_students WHERE id=? LIMIT 1",
                        (item["student_id"],),
                    ).fetchone()
                    if not stu or (stu["division_id"] and stu["division_id"] not in allowed_divs):
                        continue
                    wa_flag = 1 if item["status"] in {"ABSENT", "LEAVE"} else 0
                    conn.execute(
                        """
                        INSERT INTO sa_attendance
                          (id, student_id, attendance_date, school_class_id, division_id,
                           status, remarks, marked_by_id, marked_by_username, whatsapp_queued, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(student_id, attendance_date) DO UPDATE SET
                           status=excluded.status,
                           remarks=excluded.remarks,
                           marked_by_id=excluded.marked_by_id,
                           marked_by_username=excluded.marked_by_username,
                           whatsapp_queued=excluded.whatsapp_queued,
                           updated_at=excluded.updated_at
                        """,
                        (
                            str(uuid.uuid4()),
                            item["student_id"],
                            target_date,
                            stu["current_class_id"],
                            stu["division_id"],
                            item["status"],
                            item["remarks"],
                            str(user["id"]),
                            user["username"],
                            wa_flag,
                            now_iso,
                        ),
                    )
                    saved.append(
                        {
                            "student_id": item["student_id"],
                            "status": item["status"],
                            "remarks": item["remarks"],
                            "whatsapp_queued": bool(wa_flag),
                            "updated_at": now_iso,
                        }
                    )
                conn.commit()

        # Also update local PC SQLite cache seamlessly if running on PC alongside cloud DB
        if self.backend != "sqlite" and self.sqlite_path.exists():
            try:
                with self._sqlite() as lconn:
                    for item in saved:
                        lconn.execute(
                            """
                            INSERT INTO sa_attendance
                              (id, student_id, attendance_date, status, remarks, marked_by_username, whatsapp_queued, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(student_id, attendance_date) DO UPDATE SET
                              status=excluded.status,
                              remarks=excluded.remarks,
                              marked_by_username=excluded.marked_by_username,
                              whatsapp_queued=excluded.whatsapp_queued,
                              updated_at=excluded.updated_at
                            """,
                            (
                                str(uuid.uuid4()),
                                item["student_id"],
                                target_date,
                                item["status"],
                                item["remarks"],
                                user["username"],
                                1 if item["whatsapp_queued"] else 0,
                                now_iso,
                            ),
                        )
                    lconn.commit()
            except Exception:
                pass

        return {"saved_count": len(saved), "date": target_date, "rows": saved}

    # ------------------------------------------------------------------
    # Absentees & Leave Summary + Local WhatsApp Logs
    # ------------------------------------------------------------------
    def list_absentees(self, user: dict[str, Any], target_date: str) -> list[dict[str, Any]]:
        allowed_divs = {d["id"] for c in self.list_classes_for_user(user) for d in c["divisions"]}
        if not allowed_divs:
            return []

        rows: list[dict[str, Any]] = []
        if self.backend == "postgres":
            with self._pg() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT s.id::text, s.admission_number, s.full_name,
                               c.name, d.name, d.id::text,
                               a.status, COALESCE(a.remarks, ''), a.marked_by_username, a.updated_at,
                               s.whatsapp_number, g.guardian_mobile_no, g.father_mobile, g.mother_mobile, g.phone,
                               COALESCE(g.present_guardian, g.fathers_name, g.mothers_name, '')
                        FROM student_attendance a
                        JOIN students s ON s.id = a.student_id
                        LEFT JOIN classes c ON c.id = s.current_class_id
                        LEFT JOIN divisions d ON d.id = s.division_id
                        LEFT JOIN student_guardians g ON g.student_id = s.id
                        WHERE a.attendance_date = %s::date
                          AND a.status IN ('ABSENT', 'LEAVE')
                        ORDER BY c.display_order ASC, d.name ASC, s.full_name ASC
                        """,
                        (target_date,),
                    )
                    for r in cur.fetchall():
                        if r[5] and r[5] not in allowed_divs:
                            continue
                        p_phone = _pick_parent_phone(
                            {
                                "whatsapp_number": r[10],
                                "guardian_mobile_no": r[11],
                                "father_mobile": r[12],
                                "mother_mobile": r[13],
                                "phone": r[14],
                            }
                        )
                        rows.append(
                            {
                                "student_id": r[0],
                                "admission_number": r[1],
                                "full_name": r[2],
                                "class_name": r[3] or "",
                                "division_name": r[4] or "",
                                "status": r[6],
                                "remarks": r[7] or "",
                                "marked_by": r[8] or "",
                                "updated_at": r[9].isoformat() if r[9] else "",
                                "parent_phone": p_phone,
                                "parent_name": r[15] or "",
                            }
                        )
        elif self.backend == "dynamodb":
            from boto3.dynamodb.conditions import Key

            att_items = self._ddb_table("attendance").query(
                KeyConditionExpression=Key("attendance_date").eq(target_date)
            ).get("Items", [])
            stu_scan = self._ddb_table("students").scan().get("Items", [])
            stu_map = {s["student_id"]: s for s in stu_scan}
            for a in att_items:
                if a.get("status") not in {"ABSENT", "LEAVE"}:
                    continue
                stu = stu_map.get(a["student_id"], {})
                if stu.get("division_id") and stu["division_id"] not in allowed_divs:
                    continue
                rows.append(
                    {
                        "student_id": a["student_id"],
                        "admission_number": stu.get("admission_number", ""),
                        "full_name": stu.get("full_name", ""),
                        "class_name": stu.get("class_name", ""),
                        "division_name": stu.get("division_name", ""),
                        "status": a.get("status", ""),
                        "remarks": a.get("remarks", ""),
                        "marked_by": a.get("marked_by_username", ""),
                        "updated_at": a.get("updated_at", ""),
                        "parent_phone": stu.get("parent_phone", ""),
                        "parent_name": stu.get("parent_name", ""),
                    }
                )
        else:
            with self._sqlite() as conn:
                qrows = conn.execute(
                    """
                    SELECT s.id, s.admission_number, s.full_name,
                           c.name AS class_name, d.name AS division_name, d.id AS division_id,
                           a.status, COALESCE(a.remarks, '') AS remarks, a.marked_by_username, a.updated_at,
                           s.parent_phone, s.parent_name
                    FROM sa_attendance a
                    JOIN sa_students s ON s.id = a.student_id
                    LEFT JOIN sa_classes c ON c.id = s.current_class_id
                    LEFT JOIN sa_divisions d ON d.id = s.division_id
                    WHERE a.attendance_date = ? AND a.status IN ('ABSENT', 'LEAVE')
                    ORDER BY d.name ASC, s.full_name ASC
                    """,
                    (target_date,),
                ).fetchall()
                for r in qrows:
                    if r["division_id"] and r["division_id"] not in allowed_divs:
                        continue
                    rows.append(
                        {
                            "student_id": r["id"],
                            "admission_number": r["admission_number"],
                            "full_name": r["full_name"],
                            "class_name": r["class_name"] or "",
                            "division_name": r["division_name"] or "",
                            "status": r["status"],
                            "remarks": r["remarks"] or "",
                            "marked_by": r["marked_by_username"] or "",
                            "updated_at": r["updated_at"] or "",
                            "parent_phone": r["parent_phone"] or "",
                            "parent_name": r["parent_name"] or "",
                        }
                    )

        wa_map = self.get_local_wa_status_map(target_date)
        for row in rows:
            info = wa_map.get((row["student_id"], row["status"]))
            row["whatsapp_status"] = info["delivery_status"] if info else "QUEUED_FOR_PC"
            row["whatsapp_error"] = info["error_message"] if info else ""
        return rows

    def get_local_wa_status_map(self, target_date: str) -> dict[tuple[str, str], dict[str, Any]]:
        if not self.sqlite_path.exists():
            return {}
        try:
            with self._sqlite() as conn:
                qrows = conn.execute(
                    """
                    SELECT student_id, status_sent, delivery_status, error_message, updated_at
                    FROM wa_parent_logs
                    WHERE attendance_date = ?
                    """,
                    (target_date,),
                ).fetchall()
                return {(r["student_id"], r["status_sent"]): dict(r) for r in qrows}
        except Exception:
            return {}

    def search_students(
        self,
        user: dict[str, Any],
        target_date: str,
        query: str,
        limit: int = 40,
    ) -> list[dict[str, Any]]:
        """Search active students by Admission No, Name, or Roll No across allowed divisions."""
        q = (query or "").strip()
        if not q:
            return []
        allowed_divs = [d["id"] for c in self.list_classes_for_user(user) for d in c["divisions"]]
        if not allowed_divs:
            return []

        like_pat = f"%{q}%"
        rows: list[dict[str, Any]] = []
        if self.backend == "postgres":
            with self._pg() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT s.id::text, s.admission_number, s.full_name, s.roll_number,
                               c.name, d.name, d.id::text,
                               s.whatsapp_number, g.guardian_mobile_no, g.father_mobile, g.mother_mobile, g.phone,
                               COALESCE(g.present_guardian, g.fathers_name, g.mothers_name, ''),
                               a.status, COALESCE(a.remarks, ''), a.updated_at
                        FROM students s
                        LEFT JOIN classes c ON c.id = s.current_class_id
                        LEFT JOIN divisions d ON d.id = s.division_id
                        LEFT JOIN student_guardians g ON g.student_id = s.id
                        LEFT JOIN student_attendance a
                          ON a.student_id = s.id AND a.attendance_date = %s::date
                        WHERE s.status = 'ACTIVE'
                          AND (s.division_id IS NULL OR s.division_id::text = ANY(%s))
                          AND (
                            s.admission_number ILIKE %s
                            OR s.full_name ILIKE %s
                            OR s.roll_number ILIKE %s
                          )
                        ORDER BY
                          CASE WHEN LOWER(s.admission_number) = LOWER(%s) THEN 0
                               WHEN s.admission_number ILIKE %s THEN 1
                               ELSE 2 END,
                          c.display_order ASC, d.name ASC, s.full_name ASC
                        LIMIT %s
                        """,
                        (target_date, allowed_divs, like_pat, like_pat, like_pat, q, f"{q}%", limit),
                    )
                    for r in cur.fetchall():
                        p_phone = _pick_parent_phone(
                            {
                                "whatsapp_number": r[7],
                                "guardian_mobile_no": r[8],
                                "father_mobile": r[9],
                                "mother_mobile": r[10],
                                "phone": r[11],
                            }
                        )
                        rows.append(
                            {
                                "student_id": r[0],
                                "admission_number": r[1],
                                "full_name": r[2],
                                "roll_number": r[3] or "",
                                "class_name": r[4] or "",
                                "division_name": r[5] or "",
                                "division_id": r[6] or "",
                                "parent_name": r[12] or "",
                                "parent_phone": p_phone,
                                "status": r[13] or "UNMARKED",
                                "remarks": r[14] or "",
                                "updated_at": r[15].isoformat() if r[15] else "",
                            }
                        )
        elif self.backend == "dynamodb":
            from boto3.dynamodb.conditions import Key

            allowed_set = set(allowed_divs)
            ql = q.lower()
            stu_scan = self._ddb_table("students").scan().get("Items", [])
            att_items = self._ddb_table("attendance").query(
                KeyConditionExpression=Key("attendance_date").eq(target_date)
            ).get("Items", [])
            att_map = {a["student_id"]: a for a in att_items}
            for s in stu_scan:
                if s.get("status", "ACTIVE") != "ACTIVE":
                    continue
                if s.get("division_id") and s["division_id"] not in allowed_set:
                    continue
                adm = str(s.get("admission_number", "")).lower()
                nm = str(s.get("full_name", "")).lower()
                rl = str(s.get("roll_number", "")).lower()
                if ql in adm or ql in nm or ql in rl:
                    att = att_map.get(s["student_id"], {})
                    rows.append(
                        {
                            "student_id": s["student_id"],
                            "admission_number": s.get("admission_number", ""),
                            "full_name": s.get("full_name", ""),
                            "roll_number": s.get("roll_number", ""),
                            "class_name": s.get("class_name", ""),
                            "division_name": s.get("division_name", ""),
                            "division_id": s.get("division_id", ""),
                            "parent_name": s.get("parent_name", ""),
                            "parent_phone": s.get("parent_phone", ""),
                            "status": att.get("status", "UNMARKED"),
                            "remarks": att.get("remarks", ""),
                            "updated_at": att.get("updated_at", ""),
                        }
                    )
            rows.sort(key=lambda x: (0 if x["admission_number"].lower() == ql else 1, x["full_name"]))
            rows = rows[:limit]
        else:
            with self._sqlite() as conn:
                placeholders = ",".join("?" for _ in allowed_divs)
                qrows = conn.execute(
                    f"""
                    SELECT s.id, s.admission_number, s.full_name, s.roll_number,
                           c.name AS class_name, d.name AS division_name, d.id AS division_id,
                           s.parent_name, s.parent_phone,
                           a.status AS att_status, COALESCE(a.remarks, '') AS remarks,
                           COALESCE(a.updated_at, '') AS updated_at
                    FROM sa_students s
                    LEFT JOIN sa_classes c ON c.id = s.current_class_id
                    LEFT JOIN sa_divisions d ON d.id = s.division_id
                    LEFT JOIN sa_attendance a ON a.student_id = s.id AND a.attendance_date = ?
                    WHERE s.status = 'ACTIVE'
                      AND (s.division_id = '' OR s.division_id IN ({placeholders}))
                      AND (
                        LOWER(s.admission_number) LIKE LOWER(?)
                        OR LOWER(s.full_name) LIKE LOWER(?)
                        OR LOWER(s.roll_number) LIKE LOWER(?)
                      )
                    ORDER BY CASE WHEN LOWER(s.admission_number) = LOWER(?) THEN 0 ELSE 1 END,
                             d.name ASC, s.full_name ASC
                    LIMIT ?
                    """,
                    (target_date, *allowed_divs, like_pat, like_pat, like_pat, q, limit),
                ).fetchall()
                for r in qrows:
                    rows.append(
                        {
                            "student_id": r["id"],
                            "admission_number": r["admission_number"],
                            "full_name": r["full_name"],
                            "roll_number": r["roll_number"] or "",
                            "class_name": r["class_name"] or "",
                            "division_name": r["division_name"] or "",
                            "division_id": r["division_id"] or "",
                            "parent_name": r["parent_name"] or "",
                            "parent_phone": r["parent_phone"] or "",
                            "status": r["att_status"] or "UNMARKED",
                            "remarks": r["remarks"] or "",
                            "updated_at": r["updated_at"] or "",
                        }
                    )

        wa_map = self.get_local_wa_status_map(target_date)
        for row in rows:
            info = wa_map.get((row["student_id"], row["status"]))
            row["whatsapp_status"] = info["delivery_status"] if info else ""
        return rows

    def get_school_summary(self, user: dict[str, Any], target_date: str) -> dict[str, Any]:
        """Return Present / Absent / Leave / Unmarked totals across all allowed divisions."""
        allowed_divs = [d["id"] for c in self.list_classes_for_user(user) for d in c["divisions"]]
        if not allowed_divs:
            return {"date": target_date, "total": 0, "present": 0, "absent": 0, "leave": 0, "unmarked": 0}

        present = absent = leave = unmarked = total = 0
        if self.backend == "postgres":
            with self._pg() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT COALESCE(a.status, 'UNMARKED') AS st, count(*)
                        FROM students s
                        LEFT JOIN student_attendance a
                          ON a.student_id = s.id AND a.attendance_date = %s::date
                        WHERE s.status = 'ACTIVE'
                          AND (s.division_id IS NULL OR s.division_id::text = ANY(%s))
                        GROUP BY COALESCE(a.status, 'UNMARKED')
                        """,
                        (target_date, allowed_divs),
                    )
                    for st, cnt in cur.fetchall():
                        c_i = int(cnt)
                        total += c_i
                        if st in {"PRESENT", "LATE"}:
                            present += c_i
                        elif st == "ABSENT":
                            absent += c_i
                        elif st == "LEAVE":
                            leave += c_i
                        else:
                            unmarked += c_i
        elif self.backend == "dynamodb":
            from boto3.dynamodb.conditions import Key

            allowed_set = set(allowed_divs)
            stu_scan = self._ddb_table("students").scan().get("Items", [])
            att_items = self._ddb_table("attendance").query(
                KeyConditionExpression=Key("attendance_date").eq(target_date)
            ).get("Items", [])
            att_map = {a["student_id"]: a.get("status", "UNMARKED") for a in att_items}
            for s in stu_scan:
                if s.get("status", "ACTIVE") != "ACTIVE":
                    continue
                if s.get("division_id") and s["division_id"] not in allowed_set:
                    continue
                total += 1
                st = att_map.get(s["student_id"], "UNMARKED")
                if st in {"PRESENT", "LATE"}:
                    present += 1
                elif st == "ABSENT":
                    absent += 1
                elif st == "LEAVE":
                    leave += 1
                else:
                    unmarked += 1
        else:
            with self._sqlite() as conn:
                placeholders = ",".join("?" for _ in allowed_divs)
                qrows = conn.execute(
                    f"""
                    SELECT COALESCE(a.status, 'UNMARKED') AS st, count(*) AS cnt
                    FROM sa_students s
                    LEFT JOIN sa_attendance a ON a.student_id = s.id AND a.attendance_date = ?
                    WHERE s.status = 'ACTIVE'
                      AND (s.division_id = '' OR s.division_id IN ({placeholders}))
                    GROUP BY COALESCE(a.status, 'UNMARKED')
                    """,
                    (target_date, *allowed_divs),
                ).fetchall()
                for r in qrows:
                    c_i = int(r["cnt"])
                    total += c_i
                    st = r["st"]
                    if st in {"PRESENT", "LATE"}:
                        present += c_i
                    elif st == "ABSENT":
                        absent += c_i
                    elif st == "LEAVE":
                        leave += c_i
                    else:
                        unmarked += c_i

        return {
            "date": target_date,
            "total": total,
            "present": present,
            "absent": absent,
            "leave": leave,
            "unmarked": unmarked,
        }

    def mark_remaining_present(
        self,
        user: dict[str, Any],
        target_date: str,
        division_id: str | None = None,
    ) -> dict[str, Any]:
        """Mark every UNMARKED active student PRESENT without overwriting existing Absent/Leave marks."""
        allowed_divs = [d["id"] for c in self.list_classes_for_user(user) for d in c["divisions"]]
        if not allowed_divs:
            raise PermissionError("No assigned class found.")

        if division_id:
            if division_id not in allowed_divs:
                raise PermissionError("You can only mark your assigned class.")
            target_divs = [division_id]
        else:
            target_divs = allowed_divs

        marked_count = 0
        now_iso = _now_iso()

        if self.backend == "postgres":
            with self._pg() as conn:
                with conn.cursor() as cur:
                    marked_id = int(user["id"]) if str(user.get("id", "")).isdigit() else None
                    cur.execute(
                        """
                        INSERT INTO student_attendance
                          (id, student_id, attendance_date, school_class_id, division_id,
                           status, remarks, marked_by_id, marked_by_username, whatsapp_queued,
                           created_at, updated_at)
                        SELECT md5(s.id::text || ':' || %s)::uuid,
                               s.id, %s::date, s.current_class_id, s.division_id,
                               'PRESENT', '', %s, %s, FALSE, NOW(), NOW()
                        FROM students s
                        WHERE s.status = 'ACTIVE'
                          AND (s.division_id IS NULL OR s.division_id::text = ANY(%s))
                        ON CONFLICT (student_id, attendance_date) DO NOTHING
                        """,
                        (target_date, target_date, marked_id, user["username"], target_divs),
                    )
                    marked_count = int(cur.rowcount or 0)
                conn.commit()
        elif self.backend == "dynamodb":
            from boto3.dynamodb.conditions import Key

            t_set = set(target_divs)
            stu_scan = self._ddb_table("students").scan().get("Items", [])
            att_items = self._ddb_table("attendance").query(
                KeyConditionExpression=Key("attendance_date").eq(target_date)
            ).get("Items", [])
            existing = {a["student_id"] for a in att_items}
            tbl = self._ddb_table("attendance")
            with tbl.batch_writer() as batch:
                for s in stu_scan:
                    if s.get("status", "ACTIVE") != "ACTIVE":
                        continue
                    if s.get("division_id") and s["division_id"] not in t_set:
                        continue
                    if s["student_id"] in existing:
                        continue
                    batch.put_item(
                        Item={
                            "attendance_date": target_date,
                            "student_id": s["student_id"],
                            "status": "PRESENT",
                            "remarks": "",
                            "marked_by_username": user["username"],
                            "whatsapp_queued": False,
                            "updated_at": now_iso,
                        }
                    )
                    marked_count += 1
        else:
            with self._sqlite() as conn:
                placeholders = ",".join("?" for _ in target_divs)
                candidates = conn.execute(
                    f"""
                    SELECT s.id, s.current_class_id, s.division_id
                    FROM sa_students s
                    LEFT JOIN sa_attendance a ON a.student_id = s.id AND a.attendance_date = ?
                    WHERE s.status = 'ACTIVE'
                      AND (s.division_id = '' OR s.division_id IN ({placeholders}))
                      AND a.id IS NULL
                    """,
                    (target_date, *target_divs),
                ).fetchall()
                for c_row in candidates:
                    conn.execute(
                        """
                        INSERT INTO sa_attendance
                          (id, student_id, attendance_date, school_class_id, division_id,
                           status, remarks, marked_by_id, marked_by_username, whatsapp_queued, updated_at)
                        VALUES (?, ?, ?, ?, ?, 'PRESENT', '', ?, ?, 0, ?)
                        ON CONFLICT(student_id, attendance_date) DO NOTHING
                        """,
                        (
                            str(uuid.uuid4()),
                            c_row["id"],
                            target_date,
                            c_row["current_class_id"],
                            c_row["division_id"],
                            str(user["id"]),
                            user["username"],
                            now_iso,
                        ),
                    )
                    marked_count += 1
                conn.commit()

        return {
            "date": target_date,
            "marked_present_count": marked_count,
            "summary": self.get_school_summary(user, target_date),
        }
