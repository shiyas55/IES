"""URL routing for IES Central Student Database & Student Attendance."""

from django.urls import path

from students import views

urlpatterns = [
    path("academic-years/", views.academic_years_view, name="students-academic-years"),
    path("classes/", views.classes_and_divisions_view, name="students-classes"),
    path("classes/create/", views.create_class_or_division_view, name="students-classes-create"),
    path("", views.students_list_view, name="students-list"),
    path("quick-register/", views.quick_register_student_view, name="students-quick-register"),
    path("promote/", views.promote_students_view, name="students-promote"),
    path("import/preview/", views.students_csv_preview_view, name="students-import-preview"),
    path("import/commit/", views.students_csv_commit_view, name="students-import-commit"),
    path("import/errors-csv/", views.students_import_errors_csv_view, name="students-import-errors-csv"),
    path("import/logs/", views.students_import_logs_view, name="students-import-logs"),
    path("export/", views.students_export_csv_view, name="students-export-csv"),
    path("attendance/", views.student_attendance_list_view, name="students-attendance-list"),
    path("attendance/mark/", views.mark_student_attendance_view, name="students-attendance-mark"),
    path("attendance/clear/", views.clear_student_attendance_view, name="students-attendance-clear"),
    path("attendance/absentees/", views.student_absentees_list_view, name="students-attendance-absentees"),
    path("attendance/send-absent-whatsapp/", views.send_student_absent_whatsapp_view, name="students-attendance-send-absent-wa"),
    path("attendance/teacher-confirm-list/", views.student_teacher_confirm_list_view, name="students-attendance-teacher-confirm-list"),
    path("attendance/teacher-login-logs/", views.student_teacher_login_logs_view, name="students-attendance-teacher-login-logs"),
    path("attendance/send-teacher-confirm-whatsapp/", views.send_teacher_confirm_whatsapp_view, name="students-attendance-send-teacher-confirm-wa"),
    path("attendance/sync-cloud/", views.sync_student_attendance_now_view, name="students-attendance-sync-cloud"),
    path("check-whatsapp-numbers/", views.check_student_whatsapp_numbers_view, name="students-check-whatsapp-numbers"),
    path("photo-config/", views.student_photo_config_view, name="students-photo-config"),
    path("photo-config/scan/", views.student_photo_scan_view, name="students-photo-scan"),
    path("photo-config/browse/", views.student_photo_browse_view, name="students-photo-browse"),
    path("photo-config/upload-folder/", views.student_photo_bulk_upload_view, name="students-photo-upload-folder"),
    path("gjschool/", views.gjschool_sync_config_view, name="students-gjschool-config"),
    path("gjschool/sync/", views.gjschool_sync_now_view, name="students-gjschool-sync"),
    path("<uuid:pk>/photo/", views.student_photo_view, name="students-photo"),
    path("<uuid:pk>/", views.student_detail_view, name="students-detail"),
]
