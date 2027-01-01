"""DRF serializers for Central Student Database and Student Attendance."""

from __future__ import annotations

from rest_framework import serializers

from students.models import (
    AcademicYear,
    Division,
    SchoolClass,
    Student,
    StudentAdditionalDetail,
    StudentAttendance,
    StudentEnrollment,
    StudentGuardian,
    StudentImportLog,
    StudentTransport,
)


class AcademicYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicYear
        fields = ["id", "name", "start_date", "end_date", "is_current", "is_active"]


class DivisionSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source="school_class.name", read_only=True)
    class_teacher_username = serializers.CharField(
        source="class_teacher.username", read_only=True, default=""
    )
    class_teacher_name = serializers.SerializerMethodField()
    class_teacher_phone = serializers.SerializerMethodField()

    class Meta:
        model = Division
        fields = [
            "id",
            "school_class",
            "class_name",
            "name",
            "class_teacher",
            "class_teacher_username",
            "class_teacher_name",
            "class_teacher_phone",
            "is_active",
        ]

    def get_class_teacher_name(self, obj) -> str:
        if not obj.class_teacher:
            return ""
        return (obj.class_teacher.first_name or obj.class_teacher.username or "").strip()

    def get_class_teacher_phone(self, obj) -> str:
        if not obj.class_teacher:
            return ""
        try:
            return (obj.class_teacher.profile.phone_number or "").strip()
        except Exception:
            return ""


class SchoolClassSerializer(serializers.ModelSerializer):
    divisions = DivisionSerializer(many=True, read_only=True)

    class Meta:
        model = SchoolClass
        fields = ["id", "name", "code", "display_order", "is_active", "divisions"]


class StudentBillingSerializer(serializers.ModelSerializer):
    """Restricted student projection for Store billing & search."""

    class_id = serializers.UUIDField(source="current_class_id", read_only=True)
    class_name = serializers.CharField(source="current_class.name", read_only=True, default="")
    division_id = serializers.UUIDField(read_only=True)
    division_name = serializers.CharField(source="division.name", read_only=True, default="")
    academic_year_name = serializers.CharField(
        source="academic_year.name", read_only=True, default=""
    )
    parent_name = serializers.SerializerMethodField()
    mobile_number = serializers.SerializerMethodField()
    has_photo = serializers.SerializerMethodField()

    class Meta:
        model = Student
        fields = [
            "id",
            "admission_number",
            "full_name",
            "gender",
            "class_id",
            "class_name",
            "division_id",
            "division_name",
            "roll_number",
            "academic_year",
            "academic_year_name",
            "parent_name",
            "mobile_number",
            "whatsapp_number",
            "whatsapp_consent",
            "has_photo",
            "status",
        ]

    def get_has_photo(self, obj: Student) -> bool:
        import os

        return (not os.getenv("VERCEL")) and bool(obj.photo_filename)

    def get_parent_name(self, obj: Student) -> str:
        g = getattr(obj, "guardian", None)
        return g.primary_parent_name() if g else ""

    def get_mobile_number(self, obj: Student) -> str:
        g = getattr(obj, "guardian", None)
        return g.primary_mobile() if g else ""


class StudentMinimalTeacherSerializer(serializers.ModelSerializer):
    """Lightweight student projection (Name, Reg/Admission No, Class, Division, Roll No) for Class Teachers."""

    class_id = serializers.UUIDField(source="current_class_id", read_only=True)
    class_name = serializers.CharField(source="current_class.name", read_only=True, default="")
    division_id = serializers.UUIDField(read_only=True)
    division_name = serializers.CharField(source="division.name", read_only=True, default="")
    has_photo = serializers.SerializerMethodField()

    class Meta:
        model = Student
        fields = [
            "id",
            "admission_number",
            "full_name",
            "gender",
            "class_id",
            "class_name",
            "division_id",
            "division_name",
            "roll_number",
            "has_photo",
            "status",
        ]

    def get_has_photo(self, obj: Student) -> bool:
        import os

        return (not os.getenv("VERCEL")) and bool(obj.photo_filename)


class StudentGuardianSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentGuardian
        exclude = ["id", "student"]


class StudentAdditionalDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentAdditionalDetail
        exclude = ["id", "student"]


class StudentTransportSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentTransport
        exclude = ["id", "student"]


class StudentEnrollmentSerializer(serializers.ModelSerializer):
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    class_name = serializers.CharField(source="school_class.name", read_only=True, default="")
    division_name = serializers.CharField(source="division.name", read_only=True, default="")

    class Meta:
        model = StudentEnrollment
        fields = [
            "id",
            "academic_year",
            "academic_year_name",
            "school_class",
            "class_name",
            "division",
            "division_name",
            "roll_number",
            "status",
            "is_current",
            "remarks",
            "created_at",
        ]


class StudentImportLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentImportLog
        fields = "__all__"


class StudentAttendanceSerializer(serializers.ModelSerializer):
    admission_number = serializers.CharField(source="student.admission_number", read_only=True)
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    roll_number = serializers.CharField(source="student.roll_number", read_only=True)
    class_name = serializers.CharField(source="school_class.name", read_only=True, default="")
    division_name = serializers.CharField(source="division.name", read_only=True, default="")

    class Meta:
        model = StudentAttendance
        fields = [
            "id",
            "student",
            "admission_number",
            "student_name",
            "roll_number",
            "attendance_date",
            "school_class",
            "class_name",
            "division",
            "division_name",
            "status",
            "remarks",
            "marked_by_username",
            "whatsapp_queued",
            "updated_at",
        ]
