from __future__ import annotations

from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from attendance.models import Department, Employee, UserProfile
from campus.models import BellPeriod, CampusRoom
from students.models import AcademicYear, Division, SchoolClass, Student, StudentAttendance


class LocalCampus3DTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="campus_admin", password="password123", is_staff=True, is_superuser=True
        )
        UserProfile.objects.create(user=self.admin, role=UserProfile.ROLE_ADMIN)
        self.client.force_authenticate(user=self.admin)

        self.dept_teach = Department.objects.create(name="Teaching Staff")
        self.dept_office = Department.objects.create(name="Office Staff")
        self.emp1 = Employee.objects.create(
            employee_code="T101",
            full_name="Fathima Teacher",
            department=self.dept_teach,
            designation="Class Teacher",
            phone_number="9496000101",
        )
        self.emp2 = Employee.objects.create(
            employee_code="T102",
            full_name="Rahul Substitute",
            department=self.dept_teach,
            designation="Teacher",
            phone_number="9496000102",
        )
        self.emp_office = Employee.objects.create(
            employee_code="O101",
            full_name="Salim Office",
            department=self.dept_office,
            designation="Office Clerk",
            phone_number="9496000103",
        )

        ay = AcademicYear.get_current()
        c1 = SchoolClass.objects.create(name="Class 1", display_order=3)
        self.div1 = Division.objects.create(school_class=c1, name="I-A")
        stu = Student.objects.create(
            admission_number="1001",
            full_name="Aman Student",
            current_class=c1,
            division=self.div1,
            academic_year=ay,
        )
        StudentAttendance.objects.create(
            student=stu,
            attendance_date=timezone.localdate(),
            school_class=c1,
            division=self.div1,
            status="PRESENT",
        )

    def test_campus_bootstrap_leave_alert_substitute_and_local_guard(self):
        today_str = timezone.localdate().isoformat()
        res = self.client.get(f"/api/campus/live-state/?date={today_str}")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["is_local_pc"])
        codes = {r["code"] for r in data["rooms"]}
        self.assertIn("PRINCIPAL", codes)
        self.assertIn("OFFICE", codes)
        self.assertIn("STORE", codes)
        self.assertIn("COMP_LAB", codes)
        self.assertIn("SCI_LAB", codes)
        self.assertIn(f"DIV_{self.div1.id}", codes)

        class_room = next(r for r in data["rooms"] if r["code"] == f"DIV_{self.div1.id}")
        self.assertEqual(class_room["student_stats"]["present"], 1)
        self.assertGreaterEqual(len(data["official_staff"]), 1)

        p1 = BellPeriod.objects.filter(is_break=False).order_by("order_index").first()
        p2 = BellPeriod.objects.filter(is_break=False).order_by("order_index")[1]
        slot_res = self.client.post(
            "/api/campus/timetable/slot/",
            {
                "room_id": class_room["id"],
                "period_id": str(p1.id),
                "day_of_week": "ALL",
                "teacher_id": self.emp1.id,
                "subject": "English",
            },
            format="json",
        )
        self.assertEqual(slot_res.status_code, 200)
        # emp2 teaches English in this same class in Period 2, and is FREE in Period 1
        self.client.post(
            "/api/campus/timetable/slot/",
            {
                "room_id": class_room["id"],
                "period_id": str(p2.id),
                "day_of_week": "ALL",
                "teacher_id": self.emp2.id,
                "subject": "English",
            },
            format="json",
        )

        # Mark emp1 on Leave -> class room becomes NO_TEACHER_ABSENT & leave_duties lists free match
        lv_res = self.client.post(
            "/api/campus/mark-teacher-leave/",
            {"date": today_str, "teacher_id": self.emp1.id, "status": "L"},
            format="json",
        )
        self.assertEqual(lv_res.status_code, 200)

        res2 = self.client.get(f"/api/campus/live-state/?date={today_str}&period_id={p1.id}").json()
        r2 = next(r for r in res2["rooms"] if r["id"] == class_room["id"])
        self.assertEqual(r2["alert_state"], "NO_TEACHER_ABSENT")
        self.assertEqual(res2["counts"]["no_teacher_absent"], 1)
        self.assertEqual(res2["counts"]["leave_duties_pending"], 1)
        duty = res2["leave_duties"][0]
        self.assertEqual(duty["status"], "NEEDS_SUB")
        cand = next(c for c in duty["free_candidates"] if c["id"] == self.emp2.id)
        self.assertTrue(cand["is_free"])
        self.assertTrue(cand["same_subject"])
        self.assertTrue(cand["teaches_this_class"])

        # Assign emp2 as substitute -> class room becomes SUBSTITUTE_ACTIVE & leave duty becomes COVERED
        sub_res = self.client.post(
            "/api/campus/assign-substitute/",
            {
                "date": today_str,
                "room_id": class_room["id"],
                "period_id": str(p1.id),
                "original_teacher_id": self.emp1.id,
                "substitute_teacher_id": self.emp2.id,
            },
            format="json",
        )
        self.assertEqual(sub_res.status_code, 200)

        res3 = self.client.get(f"/api/campus/live-state/?date={today_str}&period_id={p1.id}").json()
        r3 = next(r for r in res3["rooms"] if r["id"] == class_room["id"])
        self.assertEqual(r3["alert_state"], "SUBSTITUTE_ACTIVE")
        self.assertEqual(r3["substitute_teacher"]["id"], self.emp2.id)
        self.assertEqual(res3["counts"]["leave_duties_pending"], 0)
        self.assertEqual(res3["leave_duties"][0]["status"], "COVERED")

        # Vercel environment guard strictly blocks campus endpoints (Local PC only)
        with patch.dict("os.environ", {"VERCEL": "1"}):
            blocked = self.client.get(f"/api/campus/live-state/?date={today_str}")
            self.assertEqual(blocked.status_code, 403)
