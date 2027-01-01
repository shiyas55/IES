"""Centralized Student PostgreSQL models for Irshad English School."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class AcademicYear(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=32, unique=True)  # e.g., 2026-27
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "academic_years"
        ordering = ["-name"]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def get_current(cls) -> "AcademicYear":
        yr = cls.objects.filter(is_current=True, is_active=True).first()
        if yr:
            return yr
        yr, _ = cls.objects.get_or_create(
            name="2026-27",
            defaults={"is_current": True, "is_active": True},
        )
        return yr


class SchoolClass(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=40, unique=True)  # LKG, UKG, Class 1..Class 10
    code = models.CharField(max_length=40, blank=True, default="")  # Std-LKG, Std-I..
    display_order = models.IntegerField(default=0, db_index=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "classes"
        ordering = ["display_order", "name"]

    def __str__(self) -> str:
        return self.name


class Division(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.CASCADE, related_name="divisions"
    )
    name = models.CharField(max_length=24)  # A, B, C
    class_teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_divisions",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "divisions"
        ordering = ["school_class__display_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["school_class", "name"],
                name="uniq_division_class_name",
            )
        ]

    def __str__(self) -> str:
        return f"{self.school_class.name} - {self.name}"


class Student(models.Model):
    STATUS_ACTIVE = "ACTIVE"
    STATUS_INACTIVE = "INACTIVE"
    STATUS_TRANSFERRED = "TRANSFERRED"
    STATUS_PASSED_OUT = "PASSED_OUT"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_INACTIVE, "Inactive"),
        (STATUS_TRANSFERRED, "Transferred"),
        (STATUS_PASSED_OUT, "Passed Out"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sl_no = models.IntegerField(null=True, blank=True)
    admission_number = models.CharField(max_length=64, unique=True, db_index=True)
    admission_date = models.DateField(null=True, blank=True)
    admit_course = models.CharField(max_length=100, blank=True, default="")
    full_name = models.CharField(max_length=200, db_index=True)
    gender = models.CharField(max_length=32, blank=True, default="")
    current_class = models.ForeignKey(
        SchoolClass,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="students",
    )
    course_raw = models.CharField(max_length=100, blank=True, default="")
    division = models.ForeignKey(
        Division,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="students",
    )
    division_raw = models.CharField(max_length=32, blank=True, default="")
    roll_number = models.CharField(max_length=32, blank=True, default="")
    academic_year = models.ForeignKey(
        AcademicYear,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="students",
    )
    dob = models.DateField(null=True, blank=True)
    dob_in_words = models.CharField(max_length=200, blank=True, default="")
    age_as_on_ref = models.CharField(max_length=64, blank=True, default="")
    whatsapp_number = models.CharField(max_length=32, blank=True, default="")
    whatsapp_consent = models.BooleanField(default=False)
    photo_filename = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "students"
        ordering = ["current_class__display_order", "division__name", "full_name"]
        indexes = [
            models.Index(fields=["full_name"], name="idx_students_name"),
            models.Index(fields=["current_class", "division"], name="idx_students_class_div"),
            models.Index(fields=["status"], name="idx_students_status"),
        ]

    def __str__(self) -> str:
        return f"{self.admission_number} - {self.full_name}"


class StudentGuardian(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.OneToOneField(
        Student, on_delete=models.CASCADE, related_name="guardian"
    )
    fathers_name = models.CharField(max_length=200, blank=True, default="")
    father_mobile = models.CharField(max_length=32, blank=True, default="")
    father_occupation = models.CharField(max_length=120, blank=True, default="")
    mothers_name = models.CharField(max_length=200, blank=True, default="")
    mother_mobile = models.CharField(max_length=32, blank=True, default="")
    mother_occupation = models.CharField(max_length=120, blank=True, default="")
    guardian_mobile_no = models.CharField(
        max_length=32, blank=True, default="", db_index=True
    )
    phone = models.CharField(max_length=32, blank=True, default="")
    guardian_from_admission_register = models.CharField(
        max_length=200, blank=True, default=""
    )
    guardian_occupation = models.CharField(max_length=120, blank=True, default="")
    guardian_relation = models.CharField(max_length=64, blank=True, default="")
    present_guardian = models.CharField(max_length=200, blank=True, default="")
    present_guardian_occupation = models.CharField(
        max_length=120, blank=True, default=""
    )
    present_guardian_relation = models.CharField(max_length=64, blank=True, default="")
    present_address = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "student_guardians"

    def primary_parent_name(self) -> str:
        return (
            self.present_guardian
            or self.fathers_name
            or self.guardian_from_admission_register
            or self.mothers_name
            or ""
        )

    def primary_mobile(self) -> str:
        return (
            self.guardian_mobile_no
            or self.father_mobile
            or self.mother_mobile
            or self.phone
            or ""
        )


class StudentAdditionalDetail(models.Model):
    """Restricted sensitive demographic/background details for authorized admins only."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.OneToOneField(
        Student, on_delete=models.CASCADE, related_name="additional_detail"
    )
    admit_medium = models.CharField(max_length=64, blank=True, default="")
    present_medium = models.CharField(max_length=64, blank=True, default="")
    area = models.CharField(max_length=120, blank=True, default="")
    caste = models.CharField(max_length=100, blank=True, default="")
    mother_tongue = models.CharField(max_length=64, blank=True, default="")
    nationality = models.CharField(max_length=64, blank=True, default="")
    no_of_years = models.CharField(max_length=32, blank=True, default="")
    place_of_birth = models.CharField(max_length=120, blank=True, default="")
    prev_school_details = models.TextField(blank=True, default="")
    religion = models.CharField(max_length=64, blank=True, default="")
    reservation = models.CharField(max_length=100, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "student_additional_details"


class StudentTransport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.OneToOneField(
        Student, on_delete=models.CASCADE, related_name="transport"
    )
    bus = models.CharField(max_length=100, blank=True, default="")
    bus_route = models.CharField(max_length=150, blank=True, default="")
    bus_stop = models.CharField(max_length=150, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "student_transport"


class StudentEnrollment(models.Model):
    STATUS_ENROLLED = "ENROLLED"
    STATUS_PROMOTED = "PROMOTED"
    STATUS_TRANSFERRED = "TRANSFERRED"
    STATUS_INACTIVE = "INACTIVE"
    STATUS_CHOICES = [
        (STATUS_ENROLLED, "Enrolled"),
        (STATUS_PROMOTED, "Promoted"),
        (STATUS_TRANSFERRED, "Transferred"),
        (STATUS_INACTIVE, "Inactive"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name="enrollments"
    )
    academic_year = models.ForeignKey(
        AcademicYear, on_delete=models.PROTECT, related_name="enrollments"
    )
    school_class = models.ForeignKey(
        SchoolClass, null=True, blank=True, on_delete=models.PROTECT
    )
    division = models.ForeignKey(
        Division, null=True, blank=True, on_delete=models.SET_NULL
    )
    roll_number = models.CharField(max_length=32, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_ENROLLED
    )
    is_current = models.BooleanField(default=True)
    remarks = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "student_enrollments"
        ordering = ["-academic_year__name", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "academic_year"],
                name="uniq_student_enrollment_year",
            )
        ]


class StudentImportLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file_name = models.CharField(max_length=255)
    academic_year_label = models.CharField(max_length=32, default="2026-27")
    total_rows = models.IntegerField(default=0)
    created_count = models.IntegerField(default=0)
    updated_count = models.IntegerField(default=0)
    skipped_count = models.IntegerField(default=0)
    error_count = models.IntegerField(default=0)
    errors_json = models.JSONField(default=list, blank=True)
    imported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="student_import_logs",
    )
    imported_by_username = models.CharField(max_length=150, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "student_import_logs"
        ordering = ["-created_at"]


class StudentAttendance(models.Model):
    STATUS_PRESENT = "PRESENT"
    STATUS_ABSENT = "ABSENT"
    STATUS_LEAVE = "LEAVE"
    STATUS_LATE = "LATE"
    STATUS_CHOICES = [
        (STATUS_PRESENT, "Present"),
        (STATUS_ABSENT, "Absent"),
        (STATUS_LEAVE, "Leave"),
        (STATUS_LATE, "Late"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name="student_attendance_records"
    )
    attendance_date = models.DateField(default=timezone.localdate, db_index=True)
    school_class = models.ForeignKey(
        SchoolClass, null=True, blank=True, on_delete=models.SET_NULL
    )
    division = models.ForeignKey(
        Division, null=True, blank=True, on_delete=models.SET_NULL
    )
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default=STATUS_PRESENT, db_index=True
    )
    remarks = models.CharField(max_length=255, blank=True, default="")
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="marked_student_attendance",
    )
    marked_by_username = models.CharField(max_length=150, blank=True, default="")
    whatsapp_queued = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "student_attendance"
        ordering = ["-attendance_date", "student__full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "attendance_date"],
                name="uniq_student_attendance_date",
            )
        ]


class StudentPhotoConfig(models.Model):
    """Local-only student photo folder path (never synced to Supabase)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    folder_path = models.CharField(max_length=500, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "student_photo_config"

    @classmethod
    def get_solo(cls) -> "StudentPhotoConfig":
        obj = cls.objects.first()
        if obj:
            return obj
        return cls.objects.create()

    def resolved_dir(self):
        from pathlib import Path

        raw = (self.folder_path or "").strip()
        if raw:
            return Path(raw).expanduser()
        return Path(settings.BASE_DIR).parent / "student_photos"


def detect_device_label(user_agent: str) -> str:
    """Summarize browser User-Agent into a concise device label."""
    ua = (user_agent or "").lower()
    if not ua:
        return ""
    if "android" in ua:
        return "Android Mobile"
    if "iphone" in ua:
        return "iPhone"
    if "ipad" in ua:
        return "iPad"
    if "windows" in ua:
        return "Windows PC"
    if "macintosh" in ua or "mac os" in ua:
        return "Mac"
    if "linux" in ua:
        return "Linux"
    return "Web Browser"


class TeacherLoginLog(models.Model):
    """Temporary latest login record per Class Teacher (deletes old row when a new login arrives)."""

    STATUS_LOGGED_IN = "LOGGED_IN"
    STATUS_LOGGED_OUT = "LOGGED_OUT"
    STATUS_CHOICES = [
        (STATUS_LOGGED_IN, "Logged In"),
        (STATUS_LOGGED_OUT, "Logged Out"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="teacher_login_logs",
    )
    username = models.CharField(max_length=150, db_index=True)
    teacher_name = models.CharField(max_length=150, blank=True, default="")
    class_label = models.CharField(max_length=120, blank=True, default="")
    portal = models.CharField(max_length=32, blank=True, default="TEACHER")
    status = models.CharField(
        max_length=32, choices=STATUS_CHOICES, default=STATUS_LOGGED_IN
    )
    device_label = models.CharField(max_length=120, blank=True, default="")
    ip_address = models.CharField(max_length=64, blank=True, default="")
    source = models.CharField(max_length=32, blank=True, default="LOCAL_PC")
    logged_in_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "teacher_login_logs"
        ordering = ["-logged_in_at"]

    def __str__(self) -> str:
        return f"{self.username} ({self.status} @ {self.logged_in_at})"

    @classmethod
    def record_login(
        cls,
        user,
        portal: str = "TEACHER",
        ip_address: str = "",
        user_agent: str = "",
        status_val: str = STATUS_LOGGED_IN,
        logged_in_at=None,
        source: str | None = None,
        using: str = "default",
    ) -> "TeacherLoginLog":
        import os
        from django.db import transaction
        from django.db.models import Q

        ts = logged_in_at or timezone.now()
        src = source or ("VERCEL_CLOUD" if os.getenv("VERCEL") else "LOCAL_PC")
        divs = list(
            Division.objects.using(using)
            .filter(class_teacher=user, is_active=True)
            .select_related("school_class")
            .order_by("school_class__display_order", "name")
        )
        cls_lbl = ", ".join(
            d.name
            if (d.name or "").upper().startswith((d.school_class.name or "").upper())
            else f"{d.school_class.name} - {d.name}"
            for d in divs
        )
        t_name = (f"{user.first_name} {user.last_name}".strip() or user.username)[:150]
        dev_lbl = detect_device_label(user_agent)[:120]

        with transaction.atomic(using=using):
            cls.objects.using(using).filter(
                Q(teacher=user) | Q(username__iexact=user.username)
            ).delete()
            return cls.objects.using(using).create(
                teacher=user,
                username=user.username[:150],
                teacher_name=t_name,
                class_label=cls_lbl[:120],
                portal=(portal or "TEACHER")[:32],
                status=(status_val or cls.STATUS_LOGGED_IN)[:32],
                device_label=dev_lbl,
                ip_address=(ip_address or "")[:64],
                source=src[:32],
                logged_in_at=ts,
            )

    @classmethod
    def mark_logged_out(cls, user, using: str = "default") -> int:
        from django.db.models import Q

        return (
            cls.objects.using(using)
            .filter(Q(teacher=user) | Q(username__iexact=user.username))
            .update(status=cls.STATUS_LOGGED_OUT)
        )

