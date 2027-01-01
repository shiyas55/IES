"""Local-PC-only models for Irshad English School 3D Plan, Bell Schedule & Teacher Timetable."""

from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone


class BellPeriod(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=80)
    order_index = models.IntegerField(default=1, db_index=True)
    start_time = models.CharField(max_length=8)  # HH:MM (24h)
    end_time = models.CharField(max_length=8)    # HH:MM (24h)
    is_break = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "campus_bell_periods"
        ordering = ["order_index", "start_time"]

    def __str__(self) -> str:
        return f"{self.name} ({self.start_time}-{self.end_time})"


class CampusRoom(models.Model):
    TYPE_CLASSROOM = "CLASSROOM"
    TYPE_LAB = "LAB"
    TYPE_OFFICE = "OFFICE"
    TYPE_PRINCIPAL = "PRINCIPAL"
    TYPE_STORE = "STORE"
    TYPE_STAFF_ROOM = "STAFF_ROOM"
    TYPE_LIBRARY = "LIBRARY"
    TYPE_HALL = "HALL"
    TYPE_CHOICES = [
        (TYPE_CLASSROOM, "Classroom"),
        (TYPE_LAB, "Lab"),
        (TYPE_OFFICE, "Official Staff / Office"),
        (TYPE_PRINCIPAL, "Principal Room"),
        (TYPE_STORE, "School Store"),
        (TYPE_STAFF_ROOM, "Staff Room"),
        (TYPE_LIBRARY, "Library"),
        (TYPE_HALL, "Hall"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    room_type = models.CharField(
        max_length=32, choices=TYPE_CHOICES, default=TYPE_CLASSROOM, db_index=True
    )
    building = models.CharField(max_length=64, default="Main Block")
    floor = models.IntegerField(default=0, db_index=True)
    pos_x = models.FloatField(default=0.0)
    pos_z = models.FloatField(default=0.0)
    width = models.FloatField(default=6.0)
    depth = models.FloatField(default=5.0)
    division = models.ForeignKey(
        "students.Division",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="campus_rooms",
    )
    in_charge_employee = models.ForeignKey(
        "attendance.Employee",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="in_charge_rooms",
    )
    phone_ext = models.CharField(max_length=32, blank=True, default="")
    capacity = models.IntegerField(default=35)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "campus_rooms"
        ordering = ["floor", "pos_z", "pos_x", "name"]

    def __str__(self) -> str:
        return f"{self.name} (Floor {self.floor})"


class ClassTimetableSlot(models.Model):
    DAY_CHOICES = [
        ("ALL", "All Working Days"),
        ("MON", "Monday"),
        ("TUE", "Tuesday"),
        ("WED", "Wednesday"),
        ("THU", "Thursday"),
        ("FRI", "Friday"),
        ("SAT", "Saturday"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    room = models.ForeignKey(
        CampusRoom, on_delete=models.CASCADE, related_name="timetable_slots"
    )
    period = models.ForeignKey(
        BellPeriod, on_delete=models.CASCADE, related_name="timetable_slots"
    )
    day_of_week = models.CharField(max_length=16, choices=DAY_CHOICES, default="ALL")
    teacher = models.ForeignKey(
        "attendance.Employee",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="timetable_slots",
    )
    subject = models.CharField(max_length=80, blank=True, default="")
    notes = models.CharField(max_length=200, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "campus_timetable_slots"
        ordering = ["period__order_index", "room__floor", "room__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["room", "period", "day_of_week"],
                name="uniq_campus_room_period_day",
            )
        ]


class TeacherSubstitution(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField(default=timezone.localdate, db_index=True)
    room = models.ForeignKey(
        CampusRoom, on_delete=models.CASCADE, related_name="substitutions"
    )
    period = models.ForeignKey(
        BellPeriod, on_delete=models.CASCADE, related_name="substitutions"
    )
    original_teacher = models.ForeignKey(
        "attendance.Employee",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="replaced_slots",
    )
    substitute_teacher = models.ForeignKey(
        "attendance.Employee",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="substitute_slots",
    )
    reason = models.CharField(max_length=120, blank=True, default="")
    created_by_username = models.CharField(max_length=150, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "campus_substitutions"
        ordering = ["-date", "period__order_index"]
        constraints = [
            models.UniqueConstraint(
                fields=["date", "room", "period"],
                name="uniq_campus_sub_date_room_period",
            )
        ]
