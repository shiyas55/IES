"""Database models for Irshad English School Smart Attendance Automation."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


class UserProfile(models.Model):
    ROLE_ADMIN = "ADMIN"
    ROLE_PRINCIPAL = "PRINCIPAL"
    ROLE_STOREKEEPER = "STOREKEEPER"
    ROLE_ACCOUNTANT = "ACCOUNTANT"
    ROLE_TEACHER = "TEACHER"
    ROLE_OFFICIAL = "OFFICIAL"
    ROLE_VIEWER = "VIEWER"
    ROLE_REPORT_VIEWER = "REPORT_VIEWER"
    ROLE_CHOICES = [
        (ROLE_ADMIN, "Administrator"),
        (ROLE_PRINCIPAL, "Principal"),
        (ROLE_STOREKEEPER, "Storekeeper"),
        (ROLE_ACCOUNTANT, "Accountant"),
        (ROLE_TEACHER, "Class Teacher"),
        (ROLE_OFFICIAL, "Official (Teacher Attendance Only)"),
        (ROLE_VIEWER, "Staff Viewer"),
        (ROLE_REPORT_VIEWER, "Report Viewer (Reports & Download Only)"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_ADMIN)
    phone_number = models.CharField(max_length=32, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.user.username} ({self.role})"


class Department(models.Model):
    source_id = models.IntegerField(null=True, blank=True, unique=True)
    name = models.CharField(max_length=100, unique=True)
    short_name = models.CharField(max_length=50, blank=True, default="")
    description = models.CharField(max_length=255, blank=True, default="")
    rule_overrides_json = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Shift(models.Model):
    source_id = models.IntegerField(null=True, blank=True, unique=True)
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=100)
    begin_time = models.CharField(max_length=16, default="09:00")
    end_time = models.CharField(max_length=16, default="18:30")
    duration_minutes = models.IntegerField(default=555)
    grace_minutes = models.IntegerField(default=10)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class Device(models.Model):
    source_id = models.IntegerField(null=True, blank=True, unique=True)
    name = models.CharField(max_length=150)
    short_name = models.CharField(max_length=100, blank=True, default="")
    serial_number = models.CharField(max_length=100, blank=True, default="")
    ip_address = models.CharField(max_length=64, blank=True, default="")
    connection_type = models.CharField(max_length=64, blank=True, default="Tcp/IP")
    device_direction = models.CharField(max_length=64, blank=True, default="")
    is_real_time = models.BooleanField(default=False)
    is_virtual = models.BooleanField(default=False)
    last_log_download_at = models.DateTimeField(null=True, blank=True)
    user_count = models.IntegerField(default=0)
    fp_count = models.IntegerField(default=0)
    att_logs_count = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["source_id", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.ip_address or 'virtual'})"


class Employee(models.Model):
    source_employee_id = models.IntegerField(null=True, blank=True, unique=True)
    employee_code = models.CharField(max_length=50, unique=True, db_index=True)
    device_code = models.CharField(max_length=50, blank=True, default="", db_index=True)
    full_name = models.CharField(max_length=150)
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, related_name="employees"
    )
    designation = models.CharField(max_length=100, blank=True, default="")
    employment_type = models.CharField(max_length=100, blank=True, default="")
    gender = models.CharField(max_length=32, blank=True, default="")
    date_of_joining = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=50, default="Working")
    is_active = models.BooleanField(default=True, db_index=True)
    phone_number = models.CharField(max_length=32, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    rule_overrides_json = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["department__name", "full_name"]

    def __str__(self) -> str:
        return f"{self.employee_code} - {self.full_name}"


class RawPunchLog(models.Model):
    source_table = models.CharField(max_length=64, blank=True, default="")
    source_log_id = models.IntegerField(null=True, blank=True)
    device = models.ForeignKey(
        Device, null=True, blank=True, on_delete=models.SET_NULL, related_name="raw_punches"
    )
    employee = models.ForeignKey(
        Employee, null=True, blank=True, on_delete=models.SET_NULL, related_name="raw_punches"
    )
    user_code = models.CharField(max_length=50, db_index=True)
    punch_time = models.DateTimeField(db_index=True)
    direction = models.CharField(max_length=32, blank=True, default="in")
    verification_mode = models.CharField(max_length=32, blank=True, default="")
    download_time = models.DateTimeField(null=True, blank=True)
    event_uid = models.CharField(max_length=128, blank=True, default="", db_index=True)
    source_device_serial = models.CharField(max_length=100, blank=True, default="")
    device_status = models.IntegerField(null=True, blank=True)
    punch_state = models.CharField(max_length=32, blank=True, default="CHECK")
    is_ignored = models.BooleanField(default=False, db_index=True)
    ignore_reason = models.CharField(max_length=120, blank=True, default="")
    sync_status = models.CharField(max_length=20, default="PENDING", db_index=True)
    synced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-punch_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["user_code", "punch_time", "device"],
                name="uniq_raw_punch_user_time_device",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user_code} @ {self.punch_time}"


class AttendanceRecord(models.Model):
    SOURCE_SMARTOFFICE = "SMARTOFFICE_DB"
    SOURCE_ESSL_DIRECT = "ESSL_DIRECT"
    SOURCE_EXCEL = "EXCEL_IMPORT"
    SOURCE_MANUAL = "MANUAL"
    SOURCE_CHOICES = [
        (SOURCE_SMARTOFFICE, "SmartOffice Database"),
        (SOURCE_ESSL_DIRECT, "eSSL Biometric Device"),
        (SOURCE_EXCEL, "Excel Report Import"),
        (SOURCE_MANUAL, "Administrator Entry"),
    ]

    PUNCTUALITY_NONE = "NONE"
    PUNCTUALITY_ON_TIME = "ON_TIME"
    PUNCTUALITY_LATE = "LATE"
    PUNCTUALITY_EARLY_DEPARTURE = "EARLY_DEPARTURE"
    PUNCTUALITY_LATE_AND_EARLY = "LATE_AND_EARLY"

    CHECKOUT_NONE = "NONE"
    CHECKOUT_PHYSICAL = "PHYSICAL"
    CHECKOUT_AUTO = "AUTO"
    CHECKOUT_MANUAL = "MANUAL"
    CHECKOUT_SMARTOFFICE_SE = "SMARTOFFICE_SE"

    STATUS_PRESENT = "P"
    STATUS_ABSENT = "A"
    STATUS_HALF_DAY = "½P"
    STATUS_WEEKLY_OFF = "WO"
    STATUS_WEEKLY_OFF_PRESENT = "WOP"
    STATUS_HALF_WEEKLY_OFF = "½P(WO)"
    STATUS_LEAVE = "L"
    STATUS_HOLIDAY = "HO"
    STATUS_CHOICES = [
        (STATUS_PRESENT, "Present"),
        (STATUS_ABSENT, "Absent"),
        (STATUS_HALF_DAY, "Half Day"),
        (STATUS_WEEKLY_OFF, "Weekly Off"),
        (STATUS_WEEKLY_OFF_PRESENT, "Present on Weekly Off"),
        (STATUS_HALF_WEEKLY_OFF, "Half Day on Weekly Off"),
        (STATUS_LEAVE, "On Leave"),
        (STATUS_HOLIDAY, "Holiday"),
    ]

    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="attendance_records"
    )
    attendance_date = models.DateField(db_index=True)
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, related_name="attendance_records"
    )
    shift = models.ForeignKey(
        Shift, null=True, blank=True, on_delete=models.SET_NULL, related_name="attendance_records"
    )
    shift_code = models.CharField(max_length=30, blank=True, default="")
    scheduled_in = models.CharField(max_length=20, blank=True, default="00:00")
    scheduled_out = models.CharField(max_length=20, blank=True, default="00:00")
    actual_in = models.CharField(max_length=32, blank=True, default="00:00")
    actual_out = models.CharField(max_length=32, blank=True, default="00:00")
    is_system_entry_out = models.BooleanField(default=False)
    work_duration_minutes = models.IntegerField(default=0)
    overtime_minutes = models.IntegerField(default=0)
    total_duration_minutes = models.IntegerField(default=0)
    late_by_minutes = models.IntegerField(default=0)
    early_by_minutes = models.IntegerField(default=0)
    school_late_minutes = models.IntegerField(default=0)
    school_early_minutes = models.IntegerField(default=0)

    status_code = models.CharField(max_length=20, default=STATUS_ABSENT, db_index=True)
    source_status_code = models.CharField(max_length=20, blank=True, default="")
    detailed_status = models.CharField(max_length=150, blank=True, default="")
    punch_records = models.TextField(blank=True, default="")

    missed_in_punch = models.BooleanField(default=False)
    missed_out_punch = models.BooleanField(default=False)
    is_on_leave = models.BooleanField(default=False)
    leave_type = models.CharField(max_length=50, blank=True, default="")
    is_holiday = models.BooleanField(default=False)
    is_weekly_off = models.BooleanField(default=False)
    is_late = models.BooleanField(default=False, db_index=True)
    is_early_departure = models.BooleanField(default=False, db_index=True)

    is_admin_overridden = models.BooleanField(default=False)
    override_reason = models.CharField(max_length=255, blank=True, default="")
    overridden_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="overridden_attendance",
    )
    overridden_at = models.DateTimeField(null=True, blank=True)

    source_type = models.CharField(
        max_length=32, choices=SOURCE_CHOICES, default=SOURCE_SMARTOFFICE
    )
    source_attendance_log_id = models.IntegerField(null=True, blank=True)
    last_synced_at = models.DateTimeField(default=timezone.now)

    punctuality_status = models.CharField(max_length=32, default=PUNCTUALITY_NONE, db_index=True)
    checkout_source = models.CharField(max_length=24, default=CHECKOUT_NONE, db_index=True)
    verified_checkout = models.BooleanField(default=False)
    auto_checkout_at = models.DateTimeField(null=True, blank=True)
    auto_checkout_reason = models.CharField(max_length=150, blank=True, default="")
    verified_work_minutes = models.IntegerField(default=0)
    estimated_work_minutes = models.IntegerField(default=0)
    is_half_day = models.BooleanField(default=False, db_index=True)
    half_day_reason = models.CharField(max_length=120, blank=True, default="")
    ambiguous_punch = models.BooleanField(default=False)
    review_note = models.CharField(max_length=255, blank=True, default="")
    rule_version = models.ForeignKey(
        "AttendanceRuleVersion",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="attendance_records",
    )
    last_calculated_at = models.DateTimeField(null=True, blank=True)
    cloud_synced_at = models.DateTimeField(null=True, blank=True)
    sync_version = models.IntegerField(default=1)

    class Meta:
        ordering = ["-attendance_date", "department__name", "employee__full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "attendance_date"],
                name="uniq_attendance_employee_date",
            )
        ]

    def __str__(self) -> str:
        return f"{self.attendance_date} | {self.employee.employee_code} ({self.status_code})"


class AttendancePolicy(models.Model):
    school_name = models.CharField(
        max_length=150, default="Irshad English School, Melattur"
    )
    school_start_time = models.CharField(max_length=10, default="08:30")
    school_end_time = models.CharField(max_length=10, default="14:00")
    working_hours_minutes = models.IntegerField(default=330)
    grace_late_minutes = models.IntegerField(default=0)
    grace_early_minutes = models.IntegerField(default=15)
    half_day_threshold_minutes = models.IntegerField(default=180)
    absent_threshold_minutes = models.IntegerField(default=60)
    weekly_off_days = models.CharField(max_length=100, default="Saturday,Sunday")
    use_smartoffice_status_as_truth = models.BooleanField(default=True)
    min_punch_pair_minutes = models.IntegerField(default=30)
    sync_interval_minutes = models.IntegerField(default=10)
    morning_sync_interval_minutes = models.IntegerField(default=1)
    afternoon_sync_interval_minutes = models.IntegerField(default=2)
    smartoffice_mdb_path = models.CharField(
        max_length=500,
        default=r"C:\Program Files (x86)\SmartOffice\Smart Office Suite\SmartOffice.mdb",
    )
    timezone_name = models.CharField(max_length=64, default="Asia/Kolkata")
    earliest_normal_checkout_time = models.CharField(max_length=10, default="09:00")
    afternoon_session_start = models.CharField(max_length=10, default="12:00")
    duplicate_protection_minutes = models.IntegerField(default=30)
    checkin_debounce_minutes = models.IntegerField(default=30)
    checkout_debounce_minutes = models.IntegerField(default=30)
    checkout_policy = models.CharField(max_length=32, default="LATEST_PUNCH")
    half_day_policy = models.CharField(max_length=32, default="MIN_HOURS")
    auto_checkout_enabled = models.BooleanField(default=True)
    auto_checkout_time = models.CharField(max_length=10, default="18:00")
    essl_device_ip = models.CharField(max_length=64, default="192.168.1.22")
    essl_device_port = models.IntegerField(default=4370)
    essl_device_serial = models.CharField(max_length=100, default="JNP2240200879")
    essl_direct_enabled = models.BooleanField(default=True)
    device_fetch_mode = models.CharField(max_length=20, default="POLLING")
    device_fetch_interval_seconds = models.IntegerField(default=30)
    supabase_sync_interval_seconds = models.IntegerField(default=15)
    sync_batch_size = models.IntegerField(default=200)
    max_sync_retries = models.IntegerField(default=5)
    report_color_mode = models.CharField(max_length=20, default="STATUS_CELL")
    active_rule_version = models.ForeignKey(
        "AttendanceRuleVersion",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    config_version = models.IntegerField(default=1)
    cloud_synced_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_solo(cls) -> "AttendancePolicy":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self) -> str:
        return f"Policy ({self.school_name})"


class Holiday(models.Model):
    holiday_date = models.DateField(unique=True)
    name = models.CharField(max_length=150)
    holiday_type = models.CharField(max_length=64, blank=True, default="Public Holiday")
    description = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-holiday_date"]

    def __str__(self) -> str:
        return f"{self.holiday_date} - {self.name}"


class LeaveRecord(models.Model):
    STATUS_APPROVED = "APPROVED"
    STATUS_PENDING = "PENDING"
    STATUS_REJECTED = "REJECTED"
    STATUS_CHOICES = [
        (STATUS_APPROVED, "Approved"),
        (STATUS_PENDING, "Pending"),
        (STATUS_REJECTED, "Rejected"),
    ]

    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="leave_records"
    )
    leave_date = models.DateField(db_index=True)
    leave_type = models.CharField(max_length=32, default="CL")
    duration_days = models.FloatField(default=1.0)
    reason = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_APPROVED
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_leaves",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-leave_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "leave_date"], name="uniq_leave_employee_date"
            )
        ]

    def __str__(self) -> str:
        return f"{self.employee.employee_code} | {self.leave_date} ({self.leave_type})"


class SyncLog(models.Model):
    MODE_LIVE_DB = "LIVE_DB"
    MODE_IMPORT = "IMPORT_MODE"

    STATUS_SUCCESS = "SUCCESS"
    STATUS_PARTIAL = "PARTIAL"
    STATUS_FAILED = "FAILED"

    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=32, default="SMARTOFFICE_DB")
    mode = models.CharField(max_length=32, default=MODE_LIVE_DB)
    status = models.CharField(max_length=20, default=STATUS_SUCCESS)
    records_fetched = models.IntegerField(default=0)
    records_created = models.IntegerField(default=0)
    records_updated = models.IntegerField(default=0)
    raw_punches_imported = models.IntegerField(default=0)
    failed_count = models.IntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    details_json = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"{self.started_at:%Y-%m-%d %H:%M} [{self.source}] {self.status}"


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    actor_username = models.CharField(max_length=150, blank=True, default="system")
    action = models.CharField(max_length=100)
    target_model = models.CharField(max_length=100, blank=True, default="")
    target_id = models.CharField(max_length=100, blank=True, default="")
    summary = models.TextField()
    ip_address = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} | {self.actor_username} | {self.action}"


class WhatsAppConfig(models.Model):
    PROVIDER_CLOUD = "CLOUD_API"
    PROVIDER_BRIDGE = "QR_BRIDGE"
    PROVIDER_CHOICES = [
        (PROVIDER_BRIDGE, "Local WhatsApp QR Bridge"),
        (PROVIDER_CLOUD, "Official Meta Cloud API"),
    ]

    enabled = models.BooleanField(default=False)
    provider = models.CharField(max_length=20, choices=PROVIDER_CHOICES, default=PROVIDER_CLOUD)
    bridge_url = models.CharField(max_length=255, default="http://127.0.0.1:8787")
    api_version = models.CharField(max_length=20, default="v21.0")
    phone_number_id = models.CharField(max_length=100, blank=True, default="")
    # Stored only if entered via admin settings; never exposed in GET responses.
    access_token = models.TextField(blank=True, default="")
    recipients_json = models.JSONField(default=list, blank=True)
    daily_report_time = models.CharField(max_length=10, default="09:30")
    daily_send_to_teachers = models.BooleanField(default=False)
    daily_teacher_time = models.CharField(max_length=10, default="14:30")
    absent_alert_to_teachers = models.BooleanField(default=False)
    late_alert_to_teachers = models.BooleanField(default=False)
    weekly_enabled = models.BooleanField(default=False)
    weekly_report_day = models.CharField(max_length=16, default="Friday")
    weekly_report_time = models.CharField(max_length=10, default="15:00")
    weekly_send_to_teachers = models.BooleanField(default=False)
    weekly_attach_pdf = models.BooleanField(default=True)
    use_template = models.BooleanField(default=False)
    template_name = models.CharField(
        max_length=100, blank=True, default="daily_attendance_summary"
    )
    template_language = models.CharField(max_length=20, default="en")
    message_template = models.TextField(
        default=(
            "IRSHAD ENGLISH SCHOOL\n"
            "DAILY TEACHER ATTENDANCE\n\n"
            "Date: {date}\n\n"
            "Total Staff: {total}\n"
            "Present: {present}\n"
            "Absent: {absent}\n"
            "Half Day: {half_day}\n"
            "Late: {late}\n\n"
            "Absent Teachers:\n{absent_list}\n\n"
            "Late Arrivals:\n{late_list}\n\n"
            "Report generated automatically."
        )
    )
    attach_document = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_solo(cls) -> "WhatsAppConfig":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class WhatsAppDeliveryLog(models.Model):
    STATUS_QUEUED = "QUEUED"
    STATUS_SENT = "SENT"
    STATUS_FAILED = "FAILED"
    STATUS_SKIPPED = "SKIPPED"

    sent_at = models.DateTimeField(default=timezone.now)
    report_date = models.DateField(null=True, blank=True)
    recipient_name = models.CharField(max_length=100, blank=True, default="")
    recipient_phone = models.CharField(max_length=32)
    message_type = models.CharField(max_length=32, default="DAILY_SUMMARY")
    status = models.CharField(max_length=20, default=STATUS_QUEUED)
    provider_message_id = models.CharField(max_length=150, blank=True, default="")
    retry_count = models.IntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    payload_preview = models.TextField(blank=True, default="")
    full_message = models.TextField(blank=True, default="")
    source_module = models.CharField(max_length=32, default="ATTENDANCE", db_index=True)
    idempotency_key = models.CharField(max_length=120, blank=True, default="", db_index=True)

    class Meta:
        ordering = ["-sent_at"]


class AttendanceRuleVersion(models.Model):
    version_number = models.PositiveIntegerField(default=1)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    department = models.ForeignKey(
        Department,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rule_versions",
    )
    employee = models.ForeignKey(
        Employee,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rule_versions",
    )
    effective_from = models.DateField(default=timezone.localdate)
    effective_to = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    rules_json = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_rule_versions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version_number", "-created_at"]

    def __str__(self) -> str:
        scope = (
            self.employee.employee_code
            if self.employee_id
            else (self.department.name if self.department_id else "School Default")
        )
        return f"v{self.version_number} - {self.name} ({scope})"


class IgnoredPunchLog(models.Model):
    raw_punch = models.ForeignKey(
        RawPunchLog,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ignored_logs",
    )
    employee = models.ForeignKey(
        Employee,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ignored_punches",
    )
    user_code = models.CharField(max_length=50, db_index=True)
    attendance_date = models.DateField(db_index=True)
    punch_time = models.DateTimeField(db_index=True)
    reference_punch_time = models.DateTimeField(null=True, blank=True)
    gap_minutes = models.FloatField(default=0.0)
    threshold_minutes = models.IntegerField(default=30)
    reason = models.CharField(max_length=120, default="DUPLICATE_WITHIN_WINDOW")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-punch_time"]


class SyncQueueItem(models.Model):
    STATUS_PENDING = "PENDING"
    STATUS_IN_PROGRESS = "IN_PROGRESS"
    STATUS_SYNCED = "SYNCED"
    STATUS_FAILED = "FAILED"
    STATUS_DEAD_LETTER = "DEAD_LETTER"

    entity_type = models.CharField(max_length=40, db_index=True)
    entity_pk = models.CharField(max_length=64, db_index=True)
    operation = models.CharField(max_length=16, default="UPSERT")
    payload_hash = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=20, default=STATUS_PENDING, db_index=True)
    retry_count = models.IntegerField(default=0)
    next_retry_at = models.DateTimeField(default=timezone.now, db_index=True)
    last_error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["next_retry_at", "id"]
        indexes = [
            models.Index(fields=["status", "next_retry_at"], name="idx_syncqueue_status_retry"),
            models.Index(fields=["entity_type", "entity_pk"], name="idx_syncqueue_entity"),
        ]


class ServiceHeartbeat(models.Model):
    STATUS_STARTING = "STARTING"
    STATUS_RUNNING = "RUNNING"
    STATUS_DEGRADED = "DEGRADED"
    STATUS_OFFLINE = "OFFLINE"
    STATUS_STOPPED = "STOPPED"

    service_name = models.CharField(max_length=64, unique=True, default="sync_worker")
    host_name = models.CharField(max_length=128, blank=True, default="")
    pid = models.IntegerField(default=0)
    status = models.CharField(max_length=20, default=STATUS_STARTING)
    fetch_mode = models.CharField(max_length=20, default="POLLING")
    last_heartbeat_at = models.DateTimeField(default=timezone.now)
    last_device_fetch_at = models.DateTimeField(null=True, blank=True)
    last_cloud_sync_at = models.DateTimeField(null=True, blank=True)
    last_auto_checkout_date = models.DateField(null=True, blank=True)
    pending_queue_count = models.IntegerField(default=0)
    failed_queue_count = models.IntegerField(default=0)
    last_error = models.TextField(blank=True, default="")
    meta_json = models.JSONField(default=dict, blank=True)


class DeviceHealth(models.Model):
    device = models.OneToOneField(
        Device, on_delete=models.CASCADE, related_name="health"
    )
    is_reachable = models.BooleanField(default=False)
    last_ping_at = models.DateTimeField(null=True, blank=True)
    last_successful_fetch_at = models.DateTimeField(null=True, blank=True)
    last_fetched_punch_time = models.DateTimeField(null=True, blank=True)
    device_clock_time = models.DateTimeField(null=True, blank=True)
    clock_drift_seconds = models.IntegerField(default=0)
    firmware_version = models.CharField(max_length=64, blank=True, default="")
    device_log_count = models.IntegerField(default=0)
    device_user_count = models.IntegerField(default=0)
    unmapped_user_codes_json = models.JSONField(default=list, blank=True)
    consecutive_failures = models.IntegerField(default=0)
    last_error = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)


class AttendanceCorrection(models.Model):
    TYPE_MANUAL_OVERRIDE = "MANUAL_OVERRIDE"
    TYPE_AUTO_TO_PHYSICAL = "AUTO_TO_PHYSICAL"
    TYPE_RECALCULATION = "RECALCULATION"
    TYPE_CLOUD_SYNC = "CLOUD_SYNC"

    attendance_record = models.ForeignKey(
        AttendanceRecord, on_delete=models.CASCADE, related_name="corrections"
    )
    correction_type = models.CharField(max_length=32, default=TYPE_MANUAL_OVERRIDE)
    before_json = models.JSONField(default=dict, blank=True)
    after_json = models.JSONField(default=dict, blank=True)
    reason = models.CharField(max_length=255, blank=True, default="")
    source = models.CharField(max_length=32, default="LOCAL")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="attendance_corrections",
    )
    actor_username = models.CharField(max_length=150, blank=True, default="system")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
