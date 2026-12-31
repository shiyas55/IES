"""One-time / periodic script to copy existing IES students, classes, and teachers
from PostgreSQL (Supabase) into AWS DynamoDB Always-Free (25 GB) tables.

Usage:
    set AWS_REGION=ap-south-1
    set SA_DATABASE_URL=postgresql://...
    python aws/dynamodb_setup.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import boto3  # noqa: E402
from db_adapter import StorageAdapter, _pick_parent_phone  # noqa: E402


def seed_dynamodb() -> None:
    pg = StorageAdapter(backend="postgres")
    ddb = boto3.resource("dynamodb", region_name=os.getenv("AWS_REGION", "ap-south-1"))
    prefix = os.getenv("SA_DYNAMODB_TABLE_PREFIX", "ies_sa_")

    t_users = ddb.Table(f"{prefix}users")
    t_classes = ddb.Table(f"{prefix}classes")
    t_students = ddb.Table(f"{prefix}students")

    with pg._pg() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT u.id::text, u.username, u.password, u.is_superuser, u.is_active,
                       COALESCE(NULLIF(TRIM(u.first_name || ' ' || u.last_name), ''), u.username),
                       COALESCE(p.role, CASE WHEN u.is_superuser THEN 'ADMIN' ELSE 'TEACHER' END)
                FROM auth_user u
                LEFT JOIN attendance_userprofile p ON p.user_id = u.id
                WHERE u.is_active = TRUE
                """
            )
            users = cur.fetchall()

            cur.execute(
                """
                SELECT c.id::text, c.name, c.code, c.display_order,
                       d.id::text, d.name, COALESCE(d.class_teacher_id::text, '')
                FROM classes c
                JOIN divisions d ON d.school_class_id = c.id
                WHERE c.is_active = TRUE AND d.is_active = TRUE
                """
            )
            divs = cur.fetchall()

            cur.execute(
                """
                SELECT s.id::text, s.admission_number, s.full_name, COALESCE(s.roll_number, ''),
                       COALESCE(s.current_class_id::text, ''), COALESCE(s.division_id::text, ''),
                       COALESCE(c.name, ''), COALESCE(d.name, ''),
                       s.whatsapp_number, g.guardian_mobile_no, g.father_mobile, g.mother_mobile, g.phone,
                       COALESCE(g.present_guardian, g.fathers_name, g.mothers_name, '')
                FROM students s
                LEFT JOIN classes c ON c.id = s.current_class_id
                LEFT JOIN divisions d ON d.id = s.division_id
                LEFT JOIN student_guardians g ON g.student_id = s.id
                WHERE s.status = 'ACTIVE'
                """
            )
            students = cur.fetchall()

    with t_users.batch_writer() as b:
        for uid, uname, pw, su, active, fname, role in users:
            b.put_item(
                Item={
                    "username": uname.lower(),
                    "username_display": uname,
                    "id": uid,
                    "password_hash": pw,
                    "full_name": fname,
                    "role": "ADMIN" if su else str(role or "TEACHER").upper(),
                    "is_active": bool(active),
                }
            )

    with t_classes.batch_writer() as b:
        for cid, cname, ccode, ord_i, did, dname, tid in divs:
            b.put_item(
                Item={
                    "division_id": did,
                    "class_id": cid,
                    "class_name": cname,
                    "class_code": ccode or "",
                    "display_order": int(ord_i or 0),
                    "division_name": dname,
                    "class_teacher_id": tid,
                }
            )

    with t_students.batch_writer() as b:
        for r in students:
            phone = _pick_parent_phone(
                {
                    "whatsapp_number": r[8],
                    "guardian_mobile_no": r[9],
                    "father_mobile": r[10],
                    "mother_mobile": r[11],
                    "phone": r[12],
                }
            )
            b.put_item(
                Item={
                    "division_id": r[5] or "UNASSIGNED",
                    "student_id": r[0],
                    "admission_number": r[1],
                    "full_name": r[2],
                    "roll_number": r[3],
                    "class_id": r[4],
                    "class_name": r[6],
                    "division_name": r[7],
                    "parent_phone": phone,
                    "parent_name": r[13],
                    "status": "ACTIVE",
                }
            )

    print(f"Seeded DynamoDB: users={len(users)}, divisions={len(divs)}, students={len(students)}")


if __name__ == "__main__":
    seed_dynamodb()
