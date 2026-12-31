"""Automated tests for IES Standalone Student Attendance (Backend API + Local PC Auto-WhatsApp)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

PROJ_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJ_DIR / "backend"))
sys.path.insert(0, str(PROJ_DIR / "local_pc"))

from api import dispatch_request  # noqa: E402
from auth_utils import make_pbkdf2_hash  # noqa: E402
from db_adapter import StorageAdapter, init_sqlite_schema  # noqa: E402
from lambda_handler import handler as lambda_handler  # noqa: E402
from pc_sync_agent import process_pending_parent_whatsapp  # noqa: E402


class StudentAttendanceStandaloneTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_sa.db"
        init_sqlite_schema(self.db_path)
        self.db = StorageAdapter(backend="sqlite", sqlite_path=self.db_path)

        with self.db._sqlite() as conn:
            conn.execute(
                "INSERT INTO sa_users (id, username, password_hash, role, full_name, is_active) VALUES (?, ?, ?, ?, ?, 1)",
                ("10", "1a", make_pbkdf2_hash("Pass@1234"), "TEACHER", "Class 1A Teacher"),
            )
            conn.execute(
                "INSERT INTO sa_users (id, username, password_hash, role, full_name, is_active) VALUES (?, ?, ?, ?, ?, 1)",
                ("1", "admin", make_pbkdf2_hash("Admin@1234"), "ADMIN", "Principal Admin"),
            )
            conn.execute("INSERT INTO sa_classes (id, name, code, display_order) VALUES ('c1', 'Class 1', 'I', 1)")
            conn.execute(
                "INSERT INTO sa_divisions (id, school_class_id, name, class_teacher_id, class_teacher_username) VALUES ('d1', 'c1', 'I-A', '10', '1a')"
            )
            conn.execute(
                "INSERT INTO sa_divisions (id, school_class_id, name, class_teacher_id, class_teacher_username) VALUES ('d2', 'c1', 'I-B', '11', '1b')"
            )
            conn.execute(
                "INSERT INTO sa_students (id, admission_number, full_name, roll_number, current_class_id, division_id, parent_name, parent_phone, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE')",
                ("s1", "2501", "Amina Fathima", "1", "c1", "d1", "Parent One", "9496000001"),
            )
            conn.execute(
                "INSERT INTO sa_students (id, admission_number, full_name, roll_number, current_class_id, division_id, parent_name, parent_phone, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE')",
                ("s2", "2502", "Zayd Rahman", "2", "c1", "d1", "Parent Two", "9496000002"),
            )
            conn.execute(
                "INSERT INTO sa_students (id, admission_number, full_name, roll_number, current_class_id, division_id, parent_name, parent_phone, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE')",
                ("s3", "2503", "Hana Mariyam", "1", "c1", "d2", "Parent Three", "9496000003"),
            )
            conn.commit()

    def tearDown(self):
        self.tmp.cleanup()

    def test_teacher_login_class_isolation_live_mark_and_auto_whatsapp(self):
        # 1. Login via API
        sc, _, raw = dispatch_request(
            "POST",
            "/api/auth/login",
            body_bytes=json.dumps({"username": "1a", "password": "Pass@1234"}).encode(),
            db=self.db,
        )
        self.assertEqual(sc, 200)
        login_data = json.loads(raw)
        tok = login_data["token"]
        self.assertEqual(len(login_data["classes"][0]["divisions"]), 1)
        self.assertEqual(login_data["classes"][0]["divisions"][0]["id"], "d1")

        # 2. Fetch roster for assigned class (only s1 & s2, never s3 from I-B)
        sc, _, raw = dispatch_request(
            "GET",
            "/api/attendance",
            headers={"Authorization": f"Bearer {tok}"},
            db=self.db,
        )
        self.assertEqual(sc, 200)
        sheet = json.loads(raw)
        self.assertEqual([r["student_id"] for r in sheet["rows"]], ["s1", "s2"])

        # 3. Live mark s1 ABSENT and s2 LEAVE (remarks)
        sc1, _, _ = dispatch_request(
            "POST",
            "/api/attendance/mark-live",
            headers={"Authorization": f"Bearer {tok}"},
            body_bytes=json.dumps({"student_id": "s1", "status": "ABSENT"}).encode(),
            db=self.db,
        )
        sc2, _, _ = dispatch_request(
            "POST",
            "/api/attendance/mark-live",
            headers={"Authorization": f"Bearer {tok}"},
            body_bytes=json.dumps({"student_id": "s2", "status": "LEAVE", "remarks": "Medical leave"}).encode(),
            db=self.db,
        )
        self.assertEqual(sc1, 200)
        self.assertEqual(sc2, 200)

        # Cross-class mark rejected/ignored cleanly
        sc_other, _, raw_other = dispatch_request(
            "POST",
            "/api/attendance/mark-live",
            headers={"Authorization": f"Bearer {tok}"},
            body_bytes=json.dumps({"student_id": "s3", "status": "ABSENT"}).encode(),
            db=self.db,
        )
        self.assertEqual(sc_other, 200)
        self.assertEqual(json.loads(raw_other)["saved_count"], 0)

        # 4. Local PC Auto-WhatsApp sender processes ABSENT and LEAVE cleanly once
        today = sheet["date"]
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b'{"ok": true, "messageId": "wa.parent.1"}'
        mock_resp.json.return_value = {"ok": True, "messageId": "wa.parent.1"}
        post_mock = MagicMock(return_value=mock_resp)

        res1 = process_pending_parent_whatsapp(self.db, today, post_fn=post_mock, connected_override=True)
        self.assertEqual(res1["sent"], 2)
        self.assertEqual(post_mock.call_count, 2)
        sent_phones = {c.kwargs["json"]["to"] for c in post_mock.call_args_list}
        self.assertEqual(sent_phones, {"919496000001", "919496000002"})
        leave_calls = [c.kwargs["json"]["text"] for c in post_mock.call_args_list if c.kwargs["json"]["to"] == "919496000002"]
        self.assertIn("ON LEAVE", leave_calls[0])
        self.assertIn("Medical leave", leave_calls[0])

        # Second cycle must NOT duplicate sends
        res2 = process_pending_parent_whatsapp(self.db, today, post_fn=post_mock, connected_override=True)
        self.assertEqual(res2["sent"], 0)
        self.assertEqual(post_mock.call_count, 2)

        # 5. AWS Lambda handler smoke check
        l_res = lambda_handler({"requestContext": {"http": {"method": "GET"}}, "rawPath": "/api/health"})
        self.assertEqual(l_res["statusCode"], 200)

        # 6. Admin Global Adm/Name Search + Mark Remaining Present (preserving ABSENT/LEAVE)
        sc_adm, _, raw_adm = dispatch_request(
            "POST",
            "/api/auth/login",
            body_bytes=json.dumps({"username": "admin", "password": "Admin@1234"}).encode(),
            db=self.db,
        )
        self.assertEqual(sc_adm, 200)
        adm_tok = json.loads(raw_adm)["token"]

        sc_q, _, raw_q = dispatch_request(
            "GET",
            "/api/students/search",
            query_string="q=2503",
            headers={"Authorization": f"Bearer {adm_tok}"},
            db=self.db,
        )
        self.assertEqual(sc_q, 200)
        q_rows = json.loads(raw_q)["rows"]
        self.assertEqual(len(q_rows), 1)
        self.assertEqual(q_rows[0]["student_id"], "s3")

        sc_rem, _, raw_rem = dispatch_request(
            "POST",
            "/api/attendance/mark-remaining-present",
            headers={"Authorization": f"Bearer {adm_tok}"},
            body_bytes=b"{}",
            db=self.db,
        )
        self.assertEqual(sc_rem, 200)
        rem_data = json.loads(raw_rem)
        self.assertEqual(rem_data["marked_present_count"], 1)
        self.assertEqual(rem_data["summary"]["present"], 1)
        self.assertEqual(rem_data["summary"]["absent"], 1)
        self.assertEqual(rem_data["summary"]["leave"], 1)
        self.assertEqual(rem_data["summary"]["unmarked"], 0)


if __name__ == "__main__":
    unittest.main()
