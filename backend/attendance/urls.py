"""API URL routing for the attendance app."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from attendance import views

router = DefaultRouter()
router.register("departments", views.DepartmentViewSet, basename="department")
router.register("employees", views.EmployeeViewSet, basename="employee")
router.register("holidays", views.HolidayViewSet, basename="holiday")
router.register("leaves", views.LeaveRecordViewSet, basename="leave")
router.register("rule-versions", views.AttendanceRuleVersionViewSet, basename="rule-version")

urlpatterns = [
    path("auth/login/", views.login_view, name="api-login"),
    path("auth/logout/", views.logout_view, name="api-logout"),
    path("auth/me/", views.me_view, name="api-me"),
    path("dashboard/", views.dashboard_view, name="api-dashboard"),
    path("employees/<int:pk>/attendance/", views.employee_attendance_history, name="api-employee-attendance"),
    path("attendance/", views.attendance_list_view, name="api-attendance-list"),
    path("attendance/<int:pk>/override/", views.attendance_override_view, name="api-attendance-override"),
    path("attendance/monthly/", views.monthly_attendance_view, name="api-attendance-monthly"),
    path("attendance/recalculate/preview/", views.recalculate_preview_view, name="api-recalculate-preview"),
    path("attendance/recalculate/apply/", views.recalculate_apply_view, name="api-recalculate-apply"),
    path("attendance/auto-checkout/", views.auto_checkout_run_view, name="api-auto-checkout"),
    path("punches/", views.raw_punches_view, name="api-raw-punches"),
    path("reports/export/", views.export_report_view, name="api-reports-export"),
    path("import/template/", views.import_template_view, name="api-import-template"),
    path("import/preview/", views.import_preview_view, name="api-import-preview"),
    path("import/commit/", views.import_commit_view, name="api-import-commit"),
    path("import/error-report/", views.import_errors_download_view, name="api-import-error-report"),
    path("policy/", views.policy_view, name="api-policy"),
    path("sync/status/", views.sync_status_view, name="api-sync-status"),
    path("sync/monitor/", views.sync_monitor_view, name="api-sync-monitor"),
    path("sync/test-device/", views.sync_test_device_view, name="api-sync-test-device"),
    path("sync/test-db/", views.sync_test_db_view, name="api-sync-test-db"),
    path("sync/test-supabase/", views.sync_test_supabase_view, name="api-sync-test-supabase"),
    path("sync/supabase-storage/", views.supabase_storage_view, name="api-sync-supabase-storage"),
    path("sync/students-cloud/", views.sync_students_cloud_view, name="api-sync-students-cloud"),
    path("sync/fetch-now/", views.sync_fetch_now_view, name="api-sync-fetch-now"),
    path("sync/cloud-now/", views.sync_cloud_now_view, name="api-sync-cloud-now"),
    path("sync/retry-failed/", views.sync_retry_failed_view, name="api-sync-retry-failed"),
    path("sync/reconcile/", views.sync_reconcile_view, name="api-sync-reconcile"),
    path("sync/restart-worker/", views.sync_restart_worker_view, name="api-sync-restart-worker"),
    path("sync/diagnostic-logs/", views.sync_diagnostic_logs_view, name="api-sync-diagnostic-logs"),
    path("sync/trigger/", views.trigger_sync_view, name="api-sync-trigger"),
    path("sync/import-excel/", views.import_excel_view, name="api-sync-import-excel"),
    path("devices/", views.devices_view, name="api-devices"),
    path("whatsapp/config/", views.whatsapp_config_view, name="api-whatsapp-config"),
    path("whatsapp/preview/", views.whatsapp_preview_view, name="api-whatsapp-preview"),
    path("whatsapp/weekly-preview/", views.whatsapp_weekly_preview_view, name="api-whatsapp-weekly-preview"),
    path("whatsapp/weekly-card-preview/", views.whatsapp_weekly_card_preview_view, name="api-whatsapp-weekly-card-preview"),
    path("whatsapp/monthly-preview/", views.whatsapp_monthly_preview_view, name="api-whatsapp-monthly-preview"),
    path("whatsapp/monthly-card-preview/", views.whatsapp_monthly_card_preview_view, name="api-whatsapp-monthly-card-preview"),
    path("whatsapp/send-test/", views.whatsapp_send_test_view, name="api-whatsapp-send-test"),
    path("whatsapp/send-daily/", views.whatsapp_send_daily_view, name="api-whatsapp-send-daily"),
    path("whatsapp/send-teacher-daily/", views.whatsapp_send_teacher_daily_view, name="api-whatsapp-send-teacher-daily"),
    path("whatsapp/send-absent-alerts/", views.whatsapp_send_absent_alerts_view, name="api-whatsapp-send-absent-alerts"),
    path("whatsapp/send-late-alerts/", views.whatsapp_send_late_alerts_view, name="api-whatsapp-send-late-alerts"),
    path("whatsapp/send-weekly/", views.whatsapp_send_weekly_view, name="api-whatsapp-send-weekly"),
    path("whatsapp/send-monthly/", views.whatsapp_send_monthly_view, name="api-whatsapp-send-monthly"),
    path("whatsapp/bridge/status/", views.whatsapp_bridge_status_view, name="api-whatsapp-bridge-status"),
    path("whatsapp/bridge/connect/", views.whatsapp_bridge_connect_view, name="api-whatsapp-bridge-connect"),
    path("whatsapp/bridge/disconnect/", views.whatsapp_bridge_disconnect_view, name="api-whatsapp-bridge-disconnect"),
    path("whatsapp/logs/", views.whatsapp_logs_view, name="api-whatsapp-logs"),
    path("audit-logs/", views.audit_logs_view, name="api-audit-logs"),
    path("users/", views.users_view, name="api-users"),
    path("users/class-teachers/", views.class_teachers_setup_view, name="api-class-teachers-setup"),
    path("users/<int:pk>/", views.user_detail_view, name="api-user-detail"),
    path("", include(router.urls)),
]
