"""Bulk standardize all 24 Class Teacher logins to Class username (e.g. 1A, LKGA) & uniform password."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import psycopg

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from auth_utils import make_pbkdf2_hash  # noqa: E402
from config import get_postgres_dsn  # noqa: E402

ROMAN_MAP = {
    "I": "1",
    "II": "2",
    "III": "3",
    "IV": "4",
    "V": "5",
    "VI": "6",
    "VII": "7",
    "VIII": "8",
    "IX": "9",
    "X": "10",
}


def division_to_username(class_name: str, div_name: str) -> str:
    cls_clean = re.sub(r"^CLASS\s*", "", (class_name or "").strip().upper())
    cls_clean = re.sub(r"[^A-Z0-9]+", "", cls_clean)
    div_clean = re.sub(r"[^A-Z0-9]+", "", (div_name or "").strip().upper())
    for rom, num in sorted(ROMAN_MAP.items(), key=lambda kv: -len(kv[0])):
        if div_clean.startswith(rom) and len(div_clean) > len(rom):
            return f"{num}{div_clean[len(rom):]}"
    if div_clean.startswith(cls_clean):
        return div_clean
    return f"{cls_clean}{div_clean}" or "TEACHER"


def apply_bulk_teacher_logins(dsn: str, default_password: str = "password") -> list[tuple[str, str]]:
    pw_hash = make_pbkdf2_hash(default_password)
    updated: list[tuple[str, str]] = []
    with psycopg.connect(dsn, connect_timeout=10, prepare_threshold=None) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT d.id, c.name, d.name, d.class_teacher_id
                FROM public.divisions d
                JOIN public.classes c ON c.id = d.school_class_id
                WHERE d.is_active = TRUE
                ORDER BY c.display_order ASC, d.name ASC
                """
            )
            divs = cur.fetchall()
            cur.execute("SELECT COALESCE(MAX(id), 0) FROM public.auth_user")
            next_uid = int(cur.fetchone()[0]) + 1

            for div_id, cls_name, div_name, teacher_id in divs:
                uname = division_to_username(cls_name, div_name)
                if teacher_id is not None:
                    cur.execute(
                        """
                        UPDATE public.auth_user
                        SET username = %s,
                            password = %s,
                            first_name = %s,
                            is_active = TRUE
                        WHERE id = %s
                        """,
                        (uname, pw_hash, f"{div_name} Class Teacher", teacher_id),
                    )
                    uid = teacher_id
                else:
                    cur.execute("SELECT id FROM public.auth_user WHERE LOWER(username) = LOWER(%s) LIMIT 1", (uname,))
                    existing = cur.fetchone()
                    if existing:
                        uid = int(existing[0])
                        cur.execute(
                            "UPDATE public.auth_user SET username=%s, password=%s, is_active=TRUE WHERE id=%s",
                            (uname, pw_hash, uid),
                        )
                    else:
                        uid = next_uid
                        next_uid += 1
                        cur.execute(
                            """
                            INSERT INTO public.auth_user (id, username, password, first_name, last_name, email, is_superuser, is_active)
                            VALUES (%s, %s, %s, %s, '', '', FALSE, TRUE)
                            """,
                            (uid, uname, pw_hash, f"{div_name} Class Teacher"),
                        )
                    cur.execute(
                        "UPDATE public.divisions SET class_teacher_id = %s WHERE id = %s",
                        (uid, div_id),
                    )
                cur.execute(
                    """
                    INSERT INTO public.attendance_userprofile (user_id, role)
                    VALUES (%s, 'TEACHER')
                    ON CONFLICT (user_id) DO UPDATE SET role = 'TEACHER'
                    """,
                    (uid,),
                )
                updated.append((div_name, uname))
        conn.commit()
    return updated


if __name__ == "__main__":
    pw = sys.argv[1] if len(sys.argv) > 1 else "password"
    dsn = get_postgres_dsn()
    res = apply_bulk_teacher_logins(dsn, pw)
    print(f"UPDATED {len(res)} CLASS TEACHERS (password={pw}):")
    for div_name, uname in res:
        print(f"  {div_name:8} -> username={uname}")
