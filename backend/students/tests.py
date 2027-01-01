"""Tests for Central Student PostgreSQL Database, 41-Column CSV Import, Attendance, and RBAC."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import tempfile
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from attendance.models import UserProfile, WhatsAppDeliveryLog
from students.models import (
    AcademicYear,
    Division,
    SchoolClass,
    Student,
    StudentAdditionalDetail,
    StudentAttendance,
    StudentEnrollment,
    StudentGuardian,
    StudentTransport,
)
from students.services.csv_import_service import (
    EXPECTED_CSV_HEADERS,
    commit_students_csv_import,
    normalize_class_value,
    parse_csv_date,
    validate_and_prepare_students_csv,
)


class StudentCSVAndDatabaseTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser("stu_admin", "adm@ies.local", "StrongPass123!")
        UserProfile.objects.create(user=self.admin, role=UserProfile.ROLE_ADMIN)

        self.storekeeper = User.objects.create_user("stu_store", "st@ies.local", "StrongPass123!")
        UserProfile.objects.create(user=self.storekeeper, role=UserProfile.ROLE_STOREKEEPER)

        self.teacher = User.objects.create_user("stu_teacher", "t@ies.local", "StrongPass123!")
        UserProfile.objects.create(user=self.teacher, role=UserProfile.ROLE_TEACHER)

        self.official = User.objects.create_user("stu_official", "off@ies.local", "StrongPass123!")
        UserProfile.objects.create(user=self.official, role=UserProfile.ROLE_OFFICIAL)

    def test_class_normalization_and_date_parsing(self):
        self.assertEqual(normalize_class_value("Std-LKG")[0], "LKG")
        self.assertEqual(normalize_class_value("Std-UKG")[0], "UKG")
        self.assertEqual(normalize_class_value("Std-I")[0], "Class 1")
        self.assertEqual(normalize_class_value("Std-V")[0], "Class 5")
        self.assertEqual(normalize_class_value("Std-X")[0], "Class 10")

        d, err = parse_csv_date("09/May/2022")
        self.assertIsNone(err)
        self.assertEqual(d, date(2022, 5, 9))
        d2, err2 = parse_csv_date("")
        self.assertIsNone(d2)
        self.assertIsNone(err2)

    def test_41_column_csv_import_idempotent_and_no_fake_values(self):
        header_line = ",".join(EXPECTED_CSV_HEADERS)
        row1 = [
            "1", "1025", "09/May/2022", "Std-I", "Muhammed Ameen", "Male", "Std-V", "A",
            "15/Aug/2016", "Abdul Rahman", "Fathima", "9876543210", "", "Melattur House",
            "English", "10 Years", "Melattur", "Yes", "Route 1", "Bus Stop A", "OBC", "12",
            "Fifteenth August", "9876543210", "Business", "Abdul Rahman", "Business", "Father",
            "", "Homemaker", "Malayalam", "Indian", "5", "Perinthalmanna", "Abdul Rahman",
            "Business", "Father", "English", "IES LKG", "Islam", "General",
        ]
        # Row 2 has missing optional numbers & invalid admission no on row 3
        row2 = [
            "2", "1026", "10/Jun/2023", "Std-LKG", "Aisha Mariyam", "Female", "Std-LKG", "B",
            "01/Jan/2020", "Hameed", "Suhara", "", "", "",
            "English", "6 Years", "", "", "", "", "", "4",
            "", "", "", "", "", "", "", "", "Malayalam", "Indian", "1", "", "", "", "", "English", "", "", "",
        ]
        row3_bad = [""] * 41
        row3_bad[4] = "Missing AdmNo"

        csv_bytes = "\n".join([
            header_line,
            ",".join(row1),
            ",".join(row2),
            ",".join(row3_bad),
        ]).encode("utf-8")

        preview = validate_and_prepare_students_csv(csv_bytes, academic_year_name="2026-27")
        self.assertEqual(preview["total_rows"], 3)
        self.assertEqual(preview["valid_count"], 2)
        self.assertEqual(preview["error_count"], 1)
        self.assertEqual(preview["missing_expected_headers"], [])

        res1 = commit_students_csv_import(csv_bytes, "Dec 07 - students data - Data.csv", academic_year_name="2026-27")
        self.assertEqual(res1["created_count"], 2)
        self.assertEqual(res1["error_count"], 1)
        self.assertEqual(Student.objects.count(), 2)

        ameen = Student.objects.get(admission_number="1025")
        self.assertEqual(ameen.current_class.name, "Class 5")
        self.assertEqual(ameen.division.name, "A")
        self.assertEqual(ameen.guardian.guardian_mobile_no, "9876543210")
        self.assertEqual(ameen.whatsapp_number, "9876543210")
        self.assertTrue(ameen.whatsapp_consent)
        self.assertEqual(ameen.transport.bus_route, "Route 1")
        self.assertEqual(ameen.additional_detail.caste, "OBC")

        # Missing fields must remain empty (no fake values)
        aisha = Student.objects.get(admission_number="1026")
        self.assertEqual(aisha.current_class.name, "LKG")
        self.assertEqual(aisha.guardian.guardian_mobile_no, "")
        self.assertEqual(aisha.guardian.phone, "")
        self.assertEqual(aisha.whatsapp_number, "")
        self.assertFalse(aisha.whatsapp_consent)

        # Repeated import updates existing without duplicates
        res2 = commit_students_csv_import(csv_bytes, "Dec 07 - students data - Data.csv", academic_year_name="2026-27")
        self.assertEqual(res2["created_count"], 0)
        self.assertEqual(res2["updated_count"], 2)
        self.assertEqual(Student.objects.count(), 2)

    def test_permissions_quick_register_and_student_attendance_whatsapp(self):
        cls5 = SchoolClass.objects.create(name="Class 5", code="Std-V", display_order=7)
        div_a = Division.objects.create(school_class=cls5, name="A", class_teacher=self.teacher)
        div_b = Division.objects.create(school_class=cls5, name="B")
        AcademicYear.get_current()

        # Storekeeper CANNOT quick-register or edit students (Super Admin ONLY)
        self.client.force_authenticate(user=self.storekeeper)
        reg_blocked = self.client.post(
            "/api/students/quick-register/",
            {"admission_number": "2001", "full_name": "Zaid Khan"},
            format="json",
        )
        self.assertEqual(reg_blocked.status_code, 403)

        # Super Admin registers student in Class 5 A and another in Class 5 B
        self.client.force_authenticate(user=self.admin)
        reg = self.client.post(
            "/api/students/quick-register/",
            {
                "admission_number": "2001",
                "full_name": "Zaid Khan",
                "class_id": str(cls5.id),
                "division_id": str(div_a.id),
                "parent_name": "Salim Khan",
                "mobile_number": "9847001122",
                "whatsapp_number": "9847001122",
                "whatsapp_consent": True,
            },
            format="json",
        )
        self.assertEqual(reg.status_code, 201)
        stu_id = reg.json()["id"]

        reg_b = self.client.post(
            "/api/students/quick-register/",
            {
                "admission_number": "2002",
                "full_name": "Other Class Student",
                "class_id": str(cls5.id),
                "division_id": str(div_b.id),
            },
            format="json",
        )
        self.assertEqual(reg_b.status_code, 201)
        stu_b_id = reg_b.json()["id"]

        # Duplicate admission number prevented
        dup = self.client.post(
            "/api/students/quick-register/",
            {"admission_number": "2001", "full_name": "Dup"},
            format="json",
        )
        self.assertEqual(dup.status_code, 409)

        # Storekeeper can view student search, cannot see sensitive additional_detail or edit
        self.client.force_authenticate(user=self.storekeeper)
        det_store = self.client.get(f"/api/students/{stu_id}/").json()
        self.assertIsNone(det_store["additional"])
        self.assertEqual(
            self.client.patch(f"/api/students/{stu_id}/", {"full_name": "Hacked"}, format="json").status_code,
            403,
        )

        # Admin CAN see additional_detail
        self.client.force_authenticate(user=self.admin)
        det_admin = self.client.get(f"/api/students/{stu_id}/").json()
        self.assertIsNotNone(det_admin["additional"])

        # Class teacher sees ONLY their assigned class (Class 5 A) and NOT Class 5 B
        self.client.force_authenticate(user=self.teacher)
        t_list = self.client.get("/api/students/").json()["results"]
        self.assertEqual([x["admission_number"] for x in t_list], ["2001"])
        self.assertEqual(self.client.get(f"/api/students/{stu_b_id}/").status_code, 403)

        # Official gets ONLY Teacher Attendance views, blocked from Students & Store
        self.client.force_authenticate(user=self.official)
        self.assertEqual(self.client.get("/api/attendance/").status_code, 200)
        self.assertEqual(self.client.get("/api/students/").status_code, 403)
        self.assertEqual(self.client.get("/api/store/sales/").status_code, 403)

        # Class teacher marks ABSENT and queues WhatsApp message (preventing duplicate queue)
        self.client.force_authenticate(user=self.teacher)
        att_resp = self.client.post(
            "/api/students/attendance/mark/",
            {
                "date": "2026-12-17",
                "queue_absent_whatsapp": True,
                "entries": [{"student_id": stu_id, "status": "ABSENT", "remarks": "Sick"}],
            },
            format="json",
        )
        self.assertEqual(att_resp.status_code, 200)
        self.assertEqual(att_resp.json()["saved_count"], 1)
        self.assertEqual(att_resp.json()["whatsapp_queued_count"], 1)
        self.assertEqual(
            WhatsAppDeliveryLog.objects.filter(message_type="STUDENT_ABSENT", status="QUEUED").count(),
            1,
        )

        # Local-only student photo upload, folder config & teacher scoping
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile

        with tempfile.TemporaryDirectory() as tmpdir:
            self.client.force_authenticate(user=self.admin)
            cfg_resp = self.client.patch(
                "/api/students/photo-config/",
                {"folder_path": tmpdir},
                format="json",
            )
            self.assertEqual(cfg_resp.status_code, 200)
            self.assertTrue(cfg_resp.json()["available"])

            img_file = SimpleUploadedFile("2001.png", b"\x89PNG\r\n\x1a\nfake", content_type="image/png")
            up_resp = self.client.post(f"/api/students/{stu_id}/photo/", {"photo": img_file})
            self.assertEqual(up_resp.status_code, 200)
            self.assertTrue(up_resp.json()["has_photo"])

            # Storekeeper cannot upload/modify photo folder
            self.client.force_authenticate(user=self.storekeeper)
            self.assertEqual(
                self.client.patch("/api/students/photo-config/", {"folder_path": tmpdir}, format="json").status_code,
                403,
            )
            img_file2 = SimpleUploadedFile("2001.png", b"\x89PNG\r\n\x1a\nfake", content_type="image/png")
            self.assertEqual(self.client.post(f"/api/students/{stu_id}/photo/", {"photo": img_file2}).status_code, 403)

            # Authenticated fetch via token works for admin & assigned teacher, blocked on Vercel
            from rest_framework.authtoken.models import Token

            t_tok, _ = Token.objects.get_or_create(user=self.teacher)
            self.client.force_authenticate(user=None)
            self.assertEqual(self.client.get(f"/api/students/{stu_id}/photo/?t={t_tok.key}").status_code, 200)
            with patch.dict("os.environ", {"VERCEL": "1"}):
                self.assertEqual(self.client.get(f"/api/students/{stu_id}/photo/?t={t_tok.key}").status_code, 404)

    def test_portal_login_short_teacher_password_and_bulk_photo_folder_upload(self):
        # 4-character password allowed for non-admin teacher/official user creation
        self.client.force_authenticate(user=self.admin)
        create_resp = self.client.post(
            "/api/users/",
            {"username": "tr_class1", "password": "1234", "role": UserProfile.ROLE_TEACHER},
            format="json",
        )
        self.assertEqual(create_resp.status_code, 201)

        # Admin / storekeeper cannot sign in via TEACHER or OFFICIAL portals
        self.client.force_authenticate(user=None)
        self.assertEqual(
            self.client.post(
                "/api/auth/login/",
                {"username": "stu_store", "password": "StrongPass123!", "portal": "TEACHER"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/auth/login/",
                {"username": "stu_teacher", "password": "StrongPass123!", "portal": "OFFICIAL"},
                format="json",
            ).status_code,
            403,
        )

        # Teacher portal allows TEACHER (with 4-char password too), Official portal allows OFFICIAL
        tr_login = self.client.post(
            "/api/auth/login/",
            {"username": "tr_class1", "password": "1234", "portal": "TEACHER"},
            format="json",
        )
        self.assertEqual(tr_login.status_code, 200)
        self.assertEqual(tr_login.json()["user"]["role"], UserProfile.ROLE_TEACHER)

        off_login = self.client.post(
            "/api/auth/login/",
            {"username": "stu_official", "password": "StrongPass123!", "portal": "OFFICIAL"},
            format="json",
        )
        self.assertEqual(off_login.status_code, 200)
        self.assertEqual(off_login.json()["user"]["role"], UserProfile.ROLE_OFFICIAL)

        # Bulk folder upload matches student admission number
        ay = AcademicYear.objects.create(name="2026-27", is_current=True)
        cls5 = SchoolClass.objects.create(name="Class 5", display_order=5)
        div_a = Division.objects.create(school_class=cls5, name="A")
        stu = Student.objects.create(
            admission_number="KG1837",
            full_name="Eshal OP",
            current_class=cls5,
            division=div_a,
            academic_year=ay,
        )

        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile

        with tempfile.TemporaryDirectory() as tmpdir:
            self.client.force_authenticate(user=self.admin)
            self.assertEqual(
                self.client.patch("/api/students/photo-config/", {"folder_path": tmpdir}, format="json").status_code,
                200,
            )
            f1 = SimpleUploadedFile("KG1837.jpg", b"\xff\xd8\xff\xe0fakejpg", content_type="image/jpeg")
            f2 = SimpleUploadedFile("UNKNOWN99.png", b"\x89PNGfake", content_type="image/png")
            bulk_resp = self.client.post(
                "/api/students/photo-config/upload-folder/",
                {"photos": [f1, f2]},
            )
            self.assertEqual(bulk_resp.status_code, 200)
            body = bulk_resp.json()
            self.assertEqual(body["saved_files"], 1)
            self.assertEqual(body["matched_students"], 1)
            stu.refresh_from_db()
            self.assertEqual(stu.photo_filename, "KG1837.jpg")

            # Also test matching by Student Name in local folder scan & bulk upload
            stu2 = Student.objects.create(
                admission_number="KG1838",
                full_name="Aibin Ahmed",
                current_class=cls5,
                division=div_a,
                academic_year=ay,
            )
            f3 = SimpleUploadedFile("Aibin Ahmed.png", b"\x89PNGfakename", content_type="image/png")
            name_resp = self.client.post(
                "/api/students/photo-config/upload-folder/",
                {"photos": [f3]},
            )
            self.assertEqual(name_resp.status_code, 200)
            self.assertEqual(name_resp.json()["matched_students"], 1)
            stu2.refresh_from_db()
            self.assertEqual(stu2.photo_filename, "KG1838.png")

            # Direct local folder scan by Student Name (e.g. "01. Eshal OP.jpg")
            import os
            with open(os.path.join(tmpdir, "01. Eshal OP.jpg"), "wb") as fp:
                fp.write(b"\xff\xd8\xff\xe0jpg")
            scan_resp = self.client.post("/api/students/photo-config/scan/", {"folder_path": tmpdir}, format="json")
            self.assertEqual(scan_resp.status_code, 200)
            self.assertGreaterEqual(scan_resp.json()["matched_students"], 1)
            stu.refresh_from_db()
            self.assertEqual(stu.photo_filename, "01. Eshal OP.jpg")


class GJSchoolStudentSyncTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser("adm_gj", "adm_gj@test.local", "StrongPass123!")
        UserProfile.objects.create(user=self.admin, role=UserProfile.ROLE_ADMIN)
        self.teacher = User.objects.create_user("tr_gj", "tr_gj@test.local", "StrongPass123!")
        UserProfile.objects.create(user=self.teacher, role=UserProfile.ROLE_TEACHER)

    def test_gjschool_readonly_sync_photos_and_preserves_existing_whatsapp(self):
        from integrations.gjschool_reader import GJSchoolSnapshot
        from students.models import StudentPhotoConfig
        from students.services.gjschool_sync_service import sync_students_from_gjschool

        snap = GJSchoolSnapshot(
            server="192.168.1.140,49721",
            database="SCHOOL2627",
            student_table="dbo.Students",
            students=[
                {
                    "source_student_id": "102",
                    "sl_no": 1,
                    "admission_number": "102",
                    "full_name": "Amina K",
                    "gender": "Girls",
                    "course_raw": "Std-V",
                    "division_raw": "A",
                    "roll_number": "1",
                    "fathers_name": "Kareem",
                    "guardian_mobile_no": "9496000001",
                    "status": "ACTIVE",
                }
            ],
        )

        with tempfile.TemporaryDirectory() as src_dir, tempfile.TemporaryDirectory() as dst_dir:
            with open(Path(src_dir) / "102", "wb") as fp:
                fp.write(b"\xff\xd8\xff\xe0\x00\x10JFIFfake")

            cfg = StudentPhotoConfig.get_solo()
            cfg.folder_path = dst_dir
            cfg.save()

            with self.settings(GJSCHOOL_PHOTOS_DIR=src_dir):
                with patch("students.services.gjschool_sync_service.fetch_gjschool_students_snapshot", return_value=snap):
                    with patch("students.services.gjschool_sync_service.sync_lightweight_students_to_supabase", return_value={"ok": True}):
                        res1 = sync_students_from_gjschool()
                        stu = Student.objects.get(admission_number="102")
                        self.assertEqual(res1["created_count"], 1)
                        self.assertEqual(res1["photos_synced"], 1)
                        self.assertEqual(stu.current_class.name, "Class 5")
                        self.assertEqual(stu.division.name, "A")
                        self.assertEqual(stu.photo_filename, "102.jpg")

                        # Preserve manually opted-in WhatsApp number on subsequent re-sync
                        stu.whatsapp_number = "9876543210"
                        stu.whatsapp_consent = True
                        stu.save()
                        res2 = sync_students_from_gjschool()
                        stu.refresh_from_db()
                        self.assertEqual(res2["created_count"], 0)
                        self.assertEqual(stu.whatsapp_number, "9876543210")
                        self.assertTrue(stu.whatsapp_consent)

        self.client.force_authenticate(user=self.teacher)
        self.assertEqual(self.client.get("/api/students/gjschool/").status_code, 403)
        self.client.force_authenticate(user=self.admin)
        resp = self.client.get("/api/students/gjschool/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("database", resp.json())

    def test_xlsx_and_cr_csv_import_no_500(self):
        import io
        import openpyxl
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_authenticate(user=self.admin)

        # 1. CSV using bare \r line endings + multiline quoted field
        cr_csv = b"Adm. No,Name,Course,Division,Present Address\r1001,Zainab P,Std-I,A,\"Line1\nLine2\"\r"
        f_csv = SimpleUploadedFile("students_cr.csv", cr_csv, content_type="text/csv")
        r_prev = self.client.post("/api/students/import/preview/", {"file": f_csv, "academic_year": "2026-27"})
        self.assertEqual(r_prev.status_code, 200)
        self.assertEqual(r_prev.json()["valid_count"], 1)

        # 2. Excel .xlsx workbook upload directly to CSV preview/commit
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Adm. No", "Name", "Course", "Division", "Guardian MobileNo"])
        ws.append([1002, "Hadiya K", "LKG", "B", 9496000012])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        f_xlsx = SimpleUploadedFile(
            "students.xlsx",
            buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        r_xlsx = self.client.post("/api/students/import/preview/", {"file": f_xlsx, "academic_year": "2026-27"})
        self.assertEqual(r_xlsx.status_code, 200)
        self.assertEqual(r_xlsx.json()["valid_count"], 1)
        self.assertEqual(r_xlsx.json()["preview_rows"][0]["admission_number"], "1002")

    def test_teacher_mobile_attendance_today_present_absent_only(self):
        from django.utils import timezone

        ay = AcademicYear.objects.create(name="2026-27", is_current=True)
        cls1 = SchoolClass.objects.create(name="Class 1", display_order=1)
        div_a = Division.objects.create(school_class=cls1, name="A", class_teacher=self.teacher)
        div_b = Division.objects.create(school_class=cls1, name="B")
        s1 = Student.objects.create(admission_number="501", full_name="Amina C1", current_class=cls1, division=div_a, academic_year=ay)
        s2 = Student.objects.create(admission_number="502", full_name="Other Div", current_class=cls1, division=div_b, academic_year=ay)

        self.client.force_authenticate(user=self.teacher)
        # List returns ONLY own class students, stripped of sensitive contact metadata
        list_resp = self.client.get("/api/students/attendance/?date=2025-01-01")
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(list_resp.json()["date"], timezone.localdate().isoformat())
        rows = list_resp.json()["rows"]
        self.assertEqual([r["full_name"] for r in rows], ["Amina C1"])
        self.assertEqual(rows[0]["admission_number"], "")
        self.assertEqual(rows[0]["guardian_mobile"], "")

        # Past date rejected
        past_resp = self.client.post(
            "/api/students/attendance/mark/",
            {"date": "2025-01-01", "entries": [{"student_id": str(s1.id), "status": "ABSENT"}]},
            format="json",
        )
        self.assertEqual(past_resp.status_code, 403)

        # Today accepts PRESENT/ABSENT/LATE, drops LEAVE & remarks, ignores other division
        today_resp = self.client.post(
            "/api/students/attendance/mark/",
            {
                "date": timezone.localdate().isoformat(),
                "entries": [
                    {"student_id": str(s1.id), "status": "ABSENT", "remarks": "Blocked remark"},
                    {"student_id": str(s2.id), "status": "PRESENT"},
                ],
            },
            format="json",
        )
        self.assertEqual(today_resp.status_code, 200)
        self.assertEqual(today_resp.json()["saved_count"], 1)
        rec = StudentAttendance.objects.get(student=s1, attendance_date=timezone.localdate())
        self.assertEqual(rec.status, StudentAttendance.STATUS_ABSENT)
        self.assertEqual(rec.remarks, "")

        late_resp = self.client.post(
            "/api/students/attendance/mark/",
            {
                "date": timezone.localdate().isoformat(),
                "entries": [{"student_id": str(s1.id), "status": "LATE"}],
            },
            format="json",
        )
        self.assertEqual(late_resp.status_code, 200)
        self.assertEqual(late_resp.json()["saved_count"], 1)

        leave_resp = self.client.post(
            "/api/students/attendance/mark/",
            {
                "date": timezone.localdate().isoformat(),
                "entries": [{"student_id": str(s1.id), "status": "LEAVE"}],
            },
            format="json",
        )
        self.assertEqual(leave_resp.status_code, 200)
        self.assertEqual(leave_resp.json()["saved_count"], 0)

        # Admin creates combined Class + Division and reassigns teacher class via /api/users/<id>/
        self.client.force_authenticate(user=self.admin)
        cd_resp = self.client.post(
            "/api/students/classes/create/",
            {"kind": "CLASS_DIVISION", "class_name": "Std-II", "division_name": "A"},
            format="json",
        )
        self.assertEqual(cd_resp.status_code, 201)
        new_div_id = cd_resp.json()["division"]["id"]
        self.assertEqual(cd_resp.json()["class"]["name"], "Class 2")

        patch_resp = self.client.patch(
            f"/api/users/{self.teacher.id}/",
            {"assigned_division_ids": [new_div_id], "first_name": "Shifa Parveen"},
            format="json",
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.assertEqual([d["id"] for d in patch_resp.json()["assigned_divisions"]], [new_div_id])
        self.assertEqual(patch_resp.json()["first_name"], "Shifa Parveen")

        # Class teacher bulk/row setup generates unassigned logins cleanly
        bulk_resp = self.client.post(
            "/api/users/class-teachers/",
            {"action": "generate_samples", "default_password": "TestPin2026"},
            format="json",
        )
        self.assertEqual(bulk_resp.status_code, 200)
        self.assertGreaterEqual(bulk_resp.json()["created_count"], 1)

    def test_absent_list_and_manual_whatsapp_send_skips_updated_present(self):
        from django.utils import timezone
        from attendance.models import WhatsAppConfig

        WhatsAppConfig.get_solo()
        ay = AcademicYear.objects.create(name="2026-27", is_current=True)
        cls1 = SchoolClass.objects.create(name="Class 3", display_order=3)
        div_a = Division.objects.create(school_class=cls1, name="A", class_teacher=self.teacher)
        stu_a = Student.objects.create(
            admission_number="601",
            full_name="Absent Kid",
            current_class=cls1,
            division=div_a,
            academic_year=ay,
            whatsapp_number="9496000011",
            whatsapp_consent=True,
        )
        stu_b = Student.objects.create(
            admission_number="602",
            full_name="Updated Present Kid",
            current_class=cls1,
            division=div_a,
            academic_year=ay,
            whatsapp_number="9496000022",
            whatsapp_consent=True,
        )
        today_str = timezone.localdate().isoformat()

        # Teacher marks both ABSENT without auto-queuing WhatsApp
        self.client.force_authenticate(user=self.teacher)
        r_mark = self.client.post(
            "/api/students/attendance/mark/",
            {
                "date": today_str,
                "queue_absent_whatsapp": False,
                "entries": [
                    {"student_id": str(stu_a.id), "status": "ABSENT"},
                    {"student_id": str(stu_b.id), "status": "ABSENT"},
                ],
            },
            format="json",
        )
        self.assertEqual(r_mark.status_code, 200)
        self.assertEqual(r_mark.json()["whatsapp_queued_count"], 0)

        # Teacher updates stu_b to PRESENT
        self.client.post(
            "/api/students/attendance/mark/",
            {"date": today_str, "queue_absent_whatsapp": False, "entries": [{"student_id": str(stu_b.id), "status": "PRESENT"}]},
            format="json",
        )

        # Admin sees ONLY Absent Kid in absentees list and manually triggers WhatsApp
        self.client.force_authenticate(user=self.admin)
        abs_resp = self.client.get(f"/api/students/attendance/absentees/?date={today_str}")
        self.assertEqual(abs_resp.status_code, 200)
        self.assertEqual([r["admission_number"] for r in abs_resp.json()["rows"]], ["601"])

        with patch("attendance.services.whatsapp_service.get_whatsapp_bridge_status", return_value={"connected": True}):
            with patch("attendance.services.whatsapp_service._send_via_qr_bridge", return_value=(True, "msg-601", "")) as m_send:
                send_resp = self.client.post(
                    "/api/students/attendance/send-absent-whatsapp/",
                    {"date": today_str},
                    format="json",
                )
                self.assertEqual(send_resp.status_code, 200)
                self.assertEqual(send_resp.json()["sent_count"], 1)
                self.assertEqual(m_send.call_count, 1)

    def test_all_classes_filter_and_whatsapp_number_audit(self):
        ay = AcademicYear.objects.create(name="2026-27", is_current=True)
        c1 = SchoolClass.objects.create(name="Class 1", display_order=1)
        c2 = SchoolClass.objects.create(name="Class 2", display_order=2)
        d1 = Division.objects.create(school_class=c1, name="I-A")
        d2 = Division.objects.create(school_class=c2, name="II-A")
        Student.objects.create(
            admission_number="701",
            full_name="Valid Student",
            current_class=c1,
            division=d1,
            academic_year=ay,
            whatsapp_number="9496000001",
        )
        Student.objects.create(
            admission_number="702",
            full_name="Short Phone Student",
            current_class=c2,
            division=d2,
            academic_year=ay,
            whatsapp_number="790772276",
        )
        Student.objects.create(
            admission_number="703",
            full_name="Missing Phone Student",
            current_class=c2,
            division=d2,
            academic_year=ay,
            whatsapp_number="",
        )

        self.client.force_authenticate(user=self.admin)
        all_resp = self.client.get("/api/students/attendance/?class_id=ALL")
        self.assertEqual(all_resp.status_code, 200)
        self.assertEqual(len(all_resp.json()["rows"]), 3)

        chk_resp = self.client.get("/api/students/check-whatsapp-numbers/")
        self.assertEqual(chk_resp.status_code, 200)
        chk_data = chk_resp.json()
        self.assertEqual(chk_data["total"], 3)
        self.assertEqual(chk_data["valid_format_count"], 1)
        self.assertEqual(chk_data["invalid_count"], 1)
        self.assertEqual(chk_data["missing_count"], 1)
        self.assertEqual(len(chk_data["issues"]), 2)
        self.assertEqual(len(chk_data["class_groups"]), 1)
        self.assertIn("Short Phone Student (702)", chk_data["class_groups"][0]["message"])

    def test_teacher_confirm_list_and_send_whatsapp(self):
        from django.utils import timezone
        from attendance.models import Department, Employee

        dept = Department.objects.create(name="Teaching")
        Employee.objects.create(
            employee_code="EMP01",
            full_name="Test Class Teacher",
            department=dept,
            phone_number="9496000011",
            is_active=True,
        )
        t_user = User.objects.create_user(username="va_tr", password="password", first_name="V-A Teacher")
        UserProfile.objects.create(user=t_user, role=UserProfile.ROLE_TEACHER)
        ay = AcademicYear.objects.create(name="2026-27", is_current=True)
        c5 = SchoolClass.objects.create(name="Class 5", display_order=5)
        d5a = Division.objects.create(school_class=c5, name="V-A", class_teacher=t_user)
        s1 = Student.objects.create(
            admission_number="801",
            full_name="Absent One",
            current_class=c5,
            division=d5a,
            academic_year=ay,
            whatsapp_number="9847000001",
        )
        s2 = Student.objects.create(
            admission_number="802",
            full_name="Present Two",
            current_class=c5,
            division=d5a,
            academic_year=ay,
            whatsapp_number="9847000002",
        )
        today_str = timezone.localdate().isoformat()
        StudentAttendance.objects.create(
            student=s1, attendance_date=timezone.localdate(), school_class=c5, division=d5a, status="ABSENT"
        )
        StudentAttendance.objects.create(
            student=s2, attendance_date=timezone.localdate(), school_class=c5, division=d5a, status="PRESENT"
        )

        # Teachers cannot access admin confirmation endpoint
        self.client.force_authenticate(user=t_user)
        self.assertEqual(self.client.get(f"/api/students/attendance/teacher-confirm-list/?date={today_str}").status_code, 403)

        self.client.force_authenticate(user=self.admin)
        res = self.client.get(f"/api/students/attendance/teacher-confirm-list/?date={today_str}")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["total_absent"], 1)
        self.assertEqual(len(data["groups"]), 1)
        grp = data["groups"][0]
        self.assertEqual(grp["class_label"], "Class 5 - V-A")
        self.assertIn("Absent One (801)", grp["message"])
        self.assertNotIn("Present Two", grp["message"])
        self.assertEqual(len(data["staff_phones"]), 1)

        with patch("attendance.services.whatsapp_service.get_whatsapp_bridge_status", return_value={"connected": True}):
            with patch("attendance.services.whatsapp_service._send_via_qr_bridge", return_value=(True, "msg-t1", "")) as m_send:
                send_res = self.client.post(
                    "/api/students/attendance/send-teacher-confirm-whatsapp/",
                    {
                        "date": today_str,
                        "phone": "9496000011",
                        "recipient_name": "Test Class Teacher",
                        "message": grp["message"],
                        "division_id": str(d5a.id),
                        "save_teacher_phone": True,
                    },
                    format="json",
                )
                self.assertEqual(send_res.status_code, 200)
                self.assertEqual(send_res.json()["wa_phone"], "919496000011")
                self.assertEqual(m_send.call_count, 1)

        # Phone was saved to division's class teacher profile for next load
        t_user.profile.refresh_from_db()
        self.assertEqual(t_user.profile.phone_number, "9496000011")
        self.assertEqual(
            WhatsAppDeliveryLog.objects.filter(message_type="TEACHER_ABSENT_CONFIRM", status="SENT").count(),
            1,
        )

        # Parent Absent WhatsApp message includes assigned Class Teacher's name & number
        with patch("attendance.services.whatsapp_service.get_whatsapp_bridge_status", return_value={"connected": True}):
            with patch("attendance.services.whatsapp_service._send_via_qr_bridge", return_value=(True, "msg-p1", "")) as p_send:
                parent_send = self.client.post(
                    "/api/students/attendance/send-absent-whatsapp/",
                    {"date": today_str, "student_ids": [str(s1.id)]},
                    format="json",
                )
                self.assertEqual(parent_send.status_code, 200)
                self.assertEqual(parent_send.json()["sent_count"], 1)
                sent_body = p_send.call_args[0][2]
                self.assertIn("marked *ABSENT* today", sent_body)
                self.assertIn("If your child is NOT absent, please inform the School Office or Class Teacher.", sent_body)
                self.assertIn("Class Teacher: V-A Teacher (9496000011)", sent_body)

        # Admin assigns teacher + phone by class via /api/users/class-teachers/
        d5b = Division.objects.create(school_class=c5, name="V-B")
        assign_res = self.client.post(
            "/api/users/class-teachers/",
            {
                "action": "upsert_one",
                "division_id": str(d5b.id),
                "teacher_name": "Test Class Teacher",
                "phone_number": "9847123456",
                "username": "5b",
                "allow_default_password": True,
            },
            format="json",
        )
        self.assertEqual(assign_res.status_code, 200)
        self.assertEqual(assign_res.json()["phone_number"], "9847123456")
        classes_res = self.client.get("/api/students/classes/").json()
        div_b_payload = next(d for c in classes_res for d in c["divisions"] if d["id"] == str(d5b.id))
        self.assertEqual(div_b_payload["class_teacher_phone"], "9847123456")
        self.assertEqual(div_b_payload["class_teacher_name"], "Test Class Teacher")

        # Class 5 V-B has an active student but no attendance marks yet -> listed in not_entered_classes
        Student.objects.create(
            admission_number="803",
            full_name="Unmarked Kid",
            current_class=c5,
            division=d5b,
            academic_year=ay,
            whatsapp_number="9847000003",
        )
        res2 = self.client.get(f"/api/students/attendance/teacher-confirm-list/?date={today_str}").json()
        self.assertEqual(res2["entered_count"], 1)
        self.assertEqual(res2["not_entered_count"], 1)
        self.assertEqual(res2["all_marked_count"], 1)
        self.assertEqual(res2["all_not_marked_count"], 1)
        self.assertEqual(len(res2["all_classes"]), 2)
        self.assertEqual(res2["not_entered_classes"][0]["division_id"], str(d5b.id))
        self.assertIn("has not been entered yet", res2["not_entered_classes"][0]["reminder_message"])

        # Clear/reset attendance returns marks back to Not Entered
        clr = self.client.post(
            "/api/students/attendance/clear/",
            {"date": today_str, "division_id": str(d5a.id)},
            format="json",
        )
        self.assertEqual(clr.status_code, 200)
        self.assertEqual(clr.json()["cleared_count"], 2)
        res3 = self.client.get(f"/api/students/attendance/teacher-confirm-list/?date={today_str}").json()
        self.assertEqual(res3["entered_count"], 0)
        self.assertEqual(res3["not_entered_count"], 2)

        # Quick register & PATCH trigger two-way student cloud sync helper
        with patch("students.views._try_sync_students_cloud", return_value={"ok": True, "pulled": 0, "pushed": 1}) as m_sync:
            reg = self.client.post(
                "/api/students/quick-register/",
                {
                    "admission_number": "901",
                    "full_name": "Synced Student",
                    "class_id": str(c5.id),
                    "division_id": str(d5b.id),
                    "whatsapp_number": "9847000901",
                },
                format="json",
            )
            self.assertEqual(reg.status_code, 201)
            self.assertGreaterEqual(m_sync.call_count, 1)
            sid = reg.json()["id"]
            upd = self.client.patch(f"/api/students/{sid}/", {"full_name": "Synced Student Edited"}, format="json")
            self.assertEqual(upd.status_code, 200)
            self.assertGreaterEqual(m_sync.call_count, 2)

    def test_teacher_login_log_replaces_old_and_exposes_status(self):
        from django.utils import timezone
        from students.models import AcademicYear, Division, SchoolClass, Student, TeacherLoginLog

        ay = AcademicYear.get_current()
        c6 = SchoolClass.objects.create(name="Class 6", display_order=6)
        d6a = Division.objects.create(school_class=c6, name="VI-A")
        t_user = User.objects.create_user(username="6a", password="password", first_name="VI-A Teacher")
        UserProfile.objects.create(user=t_user, role=UserProfile.ROLE_TEACHER, phone_number="9496000066")
        d6a.class_teacher = t_user
        d6a.save()
        Student.objects.create(
            admission_number="9601",
            full_name="Class Six Kid",
            current_class=c6,
            division=d6a,
            academic_year=ay,
        )

        # First teacher login creates 1 temporary log row
        self.client.force_authenticate(user=None)
        r1 = self.client.post(
            "/api/auth/login/",
            {"username": "6a", "password": "password", "portal": "TEACHER"},
            format="json",
            HTTP_USER_AGENT="Mozilla/5.0 (Linux; Android 13) Mobile Safari",
        )
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["user"]["last_login_log"]["status"], "LOGGED_IN")
        self.assertEqual(r1.json()["user"]["last_login_log"]["device_label"], "Android Mobile")
        self.assertEqual(TeacherLoginLog.objects.filter(teacher=t_user).count(), 1)
        first_id = TeacherLoginLog.objects.get(teacher=t_user).id

        # Second teacher login deletes the old log row and stores only the latest one
        r2 = self.client.post(
            "/api/auth/login/",
            {"username": "6a", "password": "password", "portal": "TEACHER"},
            format="json",
            HTTP_USER_AGENT="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)",
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(TeacherLoginLog.objects.filter(teacher=t_user).count(), 1)
        second_log = TeacherLoginLog.objects.get(teacher=t_user)
        self.assertNotEqual(second_log.id, first_id)
        self.assertEqual(second_log.device_label, "iPhone")
        self.assertEqual(second_log.class_label, "Class 6 - VI-A")

        # Admin sees teacher login status & last login in teacher-confirm-list
        today_str = timezone.localdate().isoformat()
        self.client.force_authenticate(user=self.admin)
        board = self.client.get(f"/api/students/attendance/teacher-confirm-list/?date={today_str}").json()
        self.assertEqual(board["all_logged_in_today_count"], 1)
        self.assertEqual(len(board["teacher_login_logs"]), 1)
        cls_entry = next(c for c in board["all_classes"] if c["division_id"] == str(d6a.id))
        self.assertEqual(cls_entry["teacher_login_status"], "LOGGED_IN_TODAY")
        self.assertEqual(cls_entry["teacher_login_device"], "iPhone")

        # Teacher logout flips status to LOGGED_OUT without losing last login timestamp
        self.client.force_authenticate(user=t_user)
        out = self.client.post("/api/auth/logout/", {}, format="json")
        self.assertEqual(out.status_code, 200)
        second_log.refresh_from_db()
        self.assertEqual(second_log.status, TeacherLoginLog.STATUS_LOGGED_OUT)

        # Admin can clear temporary login logs cleanly
        self.client.force_authenticate(user=self.admin)
        clr = self.client.delete("/api/students/attendance/teacher-login-logs/")
        self.assertEqual(clr.status_code, 200)
        self.assertEqual(clr.json()["deleted_count"], 1)
        self.assertEqual(TeacherLoginLog.objects.count(), 0)




