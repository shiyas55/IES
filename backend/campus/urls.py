"""URL routing for Local-PC-only School 3D Campus & Timetable."""

from django.urls import path

from campus import views

urlpatterns = [
    path("live-state/", views.campus_live_state_view, name="campus-live-state"),
    path("timetable/", views.campus_timetable_matrix_view, name="campus-timetable"),
    path("timetable/slot/", views.campus_upsert_timetable_slot_view, name="campus-timetable-slot"),
    path("periods/", views.campus_periods_view, name="campus-periods"),
    path("rooms/", views.campus_rooms_view, name="campus-rooms"),
    path("assign-substitute/", views.campus_assign_substitute_view, name="campus-assign-substitute"),
    path("mark-teacher-leave/", views.campus_mark_teacher_leave_view, name="campus-mark-teacher-leave"),
]
