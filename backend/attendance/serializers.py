"""DRF serializers for attendance, sync, policy, reports, and WhatsApp."""

from django.contrib.auth.models import User
from rest_framework import serializers

from attendance.models import (
    AttendanceCorrection,
    AttendancePolicy,
    AttendanceRecord,
    AttendanceRuleVersion,
    AuditLog,
    Department,
    Device,
    DeviceHealth,
    Employee,
    Holiday,
    IgnoredPunchLog,
    LeaveRecord,
    RawPunchLog,
    ServiceHeartbeat,
    Shift,
    SyncLog,
    SyncQueueItem,
    UserProfile,
    WhatsAppConfig,
    WhatsAppDeliveryLog,
)
from attendance.services.whatsapp_service import resolve_whatsapp_credentials


class DepartmentSerializer(serializers.ModelSerializer):
    employee_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Department
        fields = [
            "id",
            "source_id",
            "name",
            "short_name",
            "description",
            "rule_overrides_json",
            "is_active",
            "employee_count",
        ]


class ShiftSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shift
        fields = [
            "id",
            "source_id",
            "code",
            "name",
            "begin_time",
            "end_time",
            "duration_minutes",
            "grace_minutes",
            "is_active",
        ]


class DeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Device
        fields = [
            "id",
            "source_id",
            "name",
            "short_name",
            "serial_number",
            "ip_address",
            "connection_type",
            "device_direction",
            "is_real_time",
            "is_virtual",
            "last_log_download_at",
            "user_count",
            "fp_count",
            "att_logs_count",
        ]


class EmployeeSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = Employee
        fields = [
            "id",
            "source_employee_id",
            "employee_code",
            "device_code",
            "full_name",
            "department",
            "department_name",
            "designation",
            "employment_type",
            "gender",
            "date_of_joining",
            "status",
            "is_active",
            "phone_number",
            "email",
            "rule_overrides_json",
        ]


class RawPunchLogSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(
        source="employee.full_name", read_only=True, default=""
    )
    employee_code = serializers.CharField(
        source="employee.employee_code", read_only=True, default=""
    )
    department_name = serializers.CharField(
        source="employee.department.name", read_only=True, default=""
    )
    device_name = serializers.CharField(
        source="device.name", read_only=True, default=""
    )

    class Meta:
        model = RawPunchLog
        fields = [
            "id",
            "source_table",
            "user_code",
            "employee_code",
            "employee_name",
            "department_name",
            "device_name",
            "punch_time",
            "direction",
            "verification_mode",
            "download_time",
            "event_uid",
            "source_device_serial",
            "device_status",
            "punch_state",
            "is_ignored",
            "ignore_reason",
            "sync_status",
            "synced_at",
        ]


class AttendanceRecordSerializer(serializers.ModelSerializer):
    employee_code = serializers.CharField(source="employee.employee_code", read_only=True)
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    employee_phone = serializers.CharField(source="employee.phone_number", read_only=True, default="")
    department_name = serializers.CharField(source="department.name", read_only=True)
    overridden_by_username = serializers.CharField(
        source="overridden_by.username", read_only=True, default=""
    )

    class Meta:
        model = AttendanceRecord
        fields = [
            "id",
            "employee",
            "employee_code",
            "employee_name",
            "employee_phone",
            "attendance_date",
            "department",
            "department_name",
            "shift_code",
            "scheduled_in",
            "scheduled_out",
            "actual_in",
            "actual_out",
            "is_system_entry_out",
            "work_duration_minutes",
            "overtime_minutes",
            "total_duration_minutes",
            "late_by_minutes",
            "early_by_minutes",
            "school_late_minutes",
            "school_early_minutes",
            "status_code",
            "source_status_code",
            "detailed_status",
            "punch_records",
            "missed_in_punch",
            "missed_out_punch",
            "is_on_leave",
            "leave_type",
            "is_holiday",
            "is_weekly_off",
            "is_late",
            "is_early_departure",
            "is_admin_overridden",
            "override_reason",
            "overridden_by_username",
            "overridden_at",
            "source_type",
            "last_synced_at",
            "punctuality_status",
            "checkout_source",
            "verified_checkout",
            "auto_checkout_at",
            "auto_checkout_reason",
            "verified_work_minutes",
            "estimated_work_minutes",
            "is_half_day",
            "half_day_reason",
            "ambiguous_punch",
            "review_note",
            "rule_version",
            "last_calculated_at",
            "cloud_synced_at",
            "sync_version",
        ]


class AttendancePolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendancePolicy
        fields = [
            "id",
            "school_name",
            "school_start_time",
            "school_end_time",
            "working_hours_minutes",
            "grace_late_minutes",
            "grace_early_minutes",
            "half_day_threshold_minutes",
            "absent_threshold_minutes",
            "weekly_off_days",
            "use_smartoffice_status_as_truth",
            "min_punch_pair_minutes",
            "sync_interval_minutes",
            "morning_sync_interval_minutes",
            "afternoon_sync_interval_minutes",
            "smartoffice_mdb_path",
            "timezone_name",
            "earliest_normal_checkout_time",
            "afternoon_session_start",
            "duplicate_protection_minutes",
            "checkin_debounce_minutes",
            "checkout_debounce_minutes",
            "checkout_policy",
            "half_day_policy",
            "auto_checkout_enabled",
            "auto_checkout_time",
            "essl_device_ip",
            "essl_device_port",
            "essl_device_serial",
            "essl_direct_enabled",
            "device_fetch_mode",
            "device_fetch_interval_seconds",
            "supabase_sync_interval_seconds",
            "sync_batch_size",
            "max_sync_retries",
            "report_color_mode",
            "active_rule_version",
            "config_version",
            "cloud_synced_at",
            "updated_at",
        ]


class HolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = Holiday
        fields = ["id", "holiday_date", "name", "holiday_type", "description"]


class LeaveRecordSerializer(serializers.ModelSerializer):
    employee_code = serializers.CharField(source="employee.employee_code", read_only=True)
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    department_name = serializers.CharField(
        source="employee.department.name", read_only=True
    )

    class Meta:
        model = LeaveRecord
        fields = [
            "id",
            "employee",
            "employee_code",
            "employee_name",
            "employee_phone",
            "department_name",
            "leave_date",
            "leave_type",
            "duration_days",
            "reason",
            "status",
            "created_at",
        ]


class SyncLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncLog
        fields = [
            "id",
            "started_at",
            "finished_at",
            "source",
            "mode",
            "status",
            "records_fetched",
            "records_created",
            "records_updated",
            "raw_punches_imported",
            "failed_count",
            "error_message",
            "details_json",
        ]


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = [
            "id",
            "actor_username",
            "action",
            "target_model",
            "target_id",
            "summary",
            "ip_address",
            "created_at",
        ]


class WhatsAppConfigSerializer(serializers.ModelSerializer):
    has_access_token = serializers.SerializerMethodField()
    access_token_input = serializers.CharField(
        write_only=True, required=False, allow_blank=True
    )

    class Meta:
        model = WhatsAppConfig
        fields = [
            "id",
            "enabled",
            "provider",
            "bridge_url",
            "api_version",
            "phone_number_id",
            "has_access_token",
            "access_token_input",
            "recipients_json",
            "daily_report_time",
            "daily_send_to_teachers",
            "daily_teacher_time",
            "absent_alert_to_teachers",
            "late_alert_to_teachers",
            "weekly_enabled",
            "weekly_report_day",
            "weekly_report_time",
            "weekly_send_to_teachers",
            "weekly_attach_pdf",
            "use_template",
            "template_name",
            "template_language",
            "message_template",
            "attach_document",
            "updated_at",
        ]

    def get_has_access_token(self, obj: WhatsAppConfig) -> bool:
        _, _, token = resolve_whatsapp_credentials(obj)
        return bool(token)

    def update(self, instance: WhatsAppConfig, validated_data: dict) -> WhatsAppConfig:
        token_input = validated_data.pop("access_token_input", None)
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        if token_input is not None and token_input.strip() != "":
            instance.access_token = token_input.strip()
        instance.save()
        return instance


class WhatsAppDeliveryLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = WhatsAppDeliveryLog
        fields = [
            "id",
            "sent_at",
            "report_date",
            "recipient_name",
            "recipient_phone",
            "message_type",
            "status",
            "provider_message_id",
            "retry_count",
            "error_message",
            "payload_preview",
        ]


class UserAccountSerializer(serializers.ModelSerializer):
    role = serializers.CharField(source="profile.role", read_only=True, default="VIEWER")
    assigned_divisions = serializers.SerializerMethodField()
    last_login_log = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "email",
            "is_active",
            "is_superuser",
            "role",
            "assigned_divisions",
            "last_login",
            "last_login_log",
        ]

    def get_assigned_divisions(self, obj):
        from students.models import Division

        return [
            {
                "id": str(d.id),
                "class_id": str(d.school_class_id),
                "class_name": d.school_class.name,
                "name": d.name,
            }
            for d in Division.objects.filter(class_teacher=obj).select_related("school_class")
        ]

    def get_last_login_log(self, obj):
        from students.models import TeacherLoginLog

        tlog = TeacherLoginLog.objects.filter(teacher=obj).order_by("-logged_in_at").first()
        if not tlog:
            return None
        return {
            "status": tlog.status,
            "logged_in_at": tlog.logged_in_at.isoformat(),
            "device_label": tlog.device_label,
            "source": tlog.source,
            "portal": tlog.portal,
            "ip_address": tlog.ip_address,
        }


class AttendanceRuleVersionSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True, default="")
    employee_name = serializers.CharField(source="employee.full_name", read_only=True, default="")

    class Meta:
        model = AttendanceRuleVersion
        fields = [
            "id",
            "version_number",
            "name",
            "description",
            "department",
            "department_name",
            "employee",
            "employee_name",
            "effective_from",
            "effective_to",
            "is_active",
            "rules_json",
            "created_at",
        ]


class IgnoredPunchLogSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True, default="")

    class Meta:
        model = IgnoredPunchLog
        fields = [
            "id",
            "user_code",
            "employee_name",
            "attendance_date",
            "punch_time",
            "reference_punch_time",
            "gap_minutes",
            "threshold_minutes",
            "reason",
            "created_at",
        ]


class AttendanceCorrectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendanceCorrection
        fields = [
            "id",
            "attendance_record",
            "correction_type",
            "before_json",
            "after_json",
            "reason",
            "source",
            "actor_username",
            "created_at",
        ]


class ServiceHeartbeatSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceHeartbeat
        fields = [
            "service_name",
            "host_name",
            "pid",
            "status",
            "fetch_mode",
            "last_heartbeat_at",
            "last_device_fetch_at",
            "last_cloud_sync_at",
            "last_auto_checkout_date",
            "pending_queue_count",
            "failed_queue_count",
            "last_error",
            "meta_json",
        ]


class DeviceHealthSerializer(serializers.ModelSerializer):
    device_name = serializers.CharField(source="device.name", read_only=True)
    ip_address = serializers.CharField(source="device.ip_address", read_only=True)
    serial_number = serializers.CharField(source="device.serial_number", read_only=True)

    class Meta:
        model = DeviceHealth
        fields = [
            "id",
            "device",
            "device_name",
            "ip_address",
            "serial_number",
            "is_reachable",
            "last_ping_at",
            "last_successful_fetch_at",
            "last_fetched_punch_time",
            "device_clock_time",
            "clock_drift_seconds",
            "firmware_version",
            "device_log_count",
            "device_user_count",
            "unmapped_user_codes_json",
            "consecutive_failures",
            "last_error",
            "updated_at",
        ]


class SyncQueueItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncQueueItem
        fields = [
            "id",
            "entity_type",
            "entity_pk",
            "operation",
            "status",
            "retry_count",
            "next_retry_at",
            "last_error",
            "created_at",
            "synced_at",
        ]
