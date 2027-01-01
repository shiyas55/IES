"""Local-PC-only REST API views for Irshad English School 3D Campus & Timetable."""

from __future__ import annotations

import os
from datetime import datetime

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from attendance.models import AttendanceRecord, Employee, LeaveRecord
from attendance.permissions import IsAdminOrPrincipalReadOnly, IsAdminRole
from campus.models import BellPeriod, CampusRoom, ClassTimetableSlot, TeacherSubstitution
from campus.services import build_live_campus_state, ensure_campus_bootstrapped


def _local_pc_only_guard():
    if os.getenv("VERCEL"):
        return Response(
            {"detail": "School 3D Campus & Timetable is enabled on Local PC only."},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


def _parse_date(raw: str | None):
    if not raw:
        return timezone.localdate()
    try:
        return datetime.strptime(raw.strip(), "%Y-%m-%d").date()
    except ValueError:
        return timezone.localdate()


@api_view(["GET"])
@permission_classes([IsAdminOrPrincipalReadOnly])
def campus_live_state_view(request):
    blocked = _local_pc_only_guard()
    if blocked is not None:
        return blocked
    target_date = _parse_date(request.query_params.get("date"))
    period_id = request.query_params.get("period_id") or None
    payload = build_live_campus_state(target_date=target_date, period_id=period_id)
    return Response(payload)


@api_view(["GET"])
@permission_classes([IsAdminOrPrincipalReadOnly])
def campus_timetable_matrix_view(request):
    blocked = _local_pc_only_guard()
    if blocked is not None:
        return blocked
    ensure_campus_bootstrapped()
    day_of_week = (request.query_params.get("day_of_week") or "ALL").upper()
    periods = list(BellPeriod.objects.filter(is_active=True).order_by("order_index", "start_time"))
    rooms = list(
        CampusRoom.objects.filter(is_active=True)
        .select_related("division", "division__school_class", "in_charge_employee")
        .order_by("floor", "pos_z", "pos_x", "name")
    )
    slots = list(
        ClassTimetableSlot.objects.filter(day_of_week=day_of_week).select_related("teacher", "room", "period")
    )
    employees = list(
        Employee.objects.filter(is_active=True).select_related("department").order_by("full_name")
    )
    return Response(
        {
            "day_of_week": day_of_week,
            "periods": [
                {
                    "id": str(p.id),
                    "name": p.name,
                    "order_index": p.order_index,
                    "start_time": p.start_time,
                    "end_time": p.end_time,
                    "is_break": p.is_break,
                }
                for p in periods
            ],
            "rooms": [
                {
                    "id": str(r.id),
                    "code": r.code,
                    "name": r.name,
                    "room_type": r.room_type,
                    "building": r.building,
                    "floor": r.floor,
                    "pos_x": r.pos_x,
                    "pos_z": r.pos_z,
                    "phone_ext": r.phone_ext,
                    "in_charge_employee_id": r.in_charge_employee_id,
                    "in_charge_employee_name": r.in_charge_employee.full_name if r.in_charge_employee else "",
                }
                for r in rooms
            ],
            "slots": [
                {
                    "id": str(s.id),
                    "room_id": str(s.room_id),
                    "period_id": str(s.period_id),
                    "day_of_week": s.day_of_week,
                    "teacher_id": s.teacher_id,
                    "teacher_name": s.teacher.full_name if s.teacher else "",
                    "subject": s.subject,
                }
                for s in slots
            ],
            "employees": [
                {
                    "id": e.id,
                    "employee_code": e.employee_code,
                    "full_name": e.full_name,
                    "department_name": e.department.name if e.department else "",
                    "designation": e.designation or "",
                    "phone_number": e.phone_number or "",
                }
                for e in employees
            ],
        }
    )


@api_view(["POST"])
@permission_classes([IsAdminRole])
def campus_upsert_timetable_slot_view(request):
    blocked = _local_pc_only_guard()
    if blocked is not None:
        return blocked
    room_id = request.data.get("room_id")
    period_id = request.data.get("period_id")
    day_of_week = (request.data.get("day_of_week") or "ALL").upper()
    teacher_id = request.data.get("teacher_id")
    subject = str(request.data.get("subject") or "").strip()[:80]
    if not room_id or not period_id:
        return Response({"detail": "room_id and period_id are required."}, status=400)
    room = CampusRoom.objects.filter(id=room_id).first()
    period = BellPeriod.objects.filter(id=period_id).first()
    if not room or not period:
        return Response({"detail": "Room or bell period not found."}, status=404)

    if not teacher_id and not subject:
        ClassTimetableSlot.objects.filter(room=room, period=period, day_of_week=day_of_week).delete()
        return Response({"ok": True, "cleared": True})

    teacher = Employee.objects.filter(id=teacher_id).first() if teacher_id else None
    slot, _ = ClassTimetableSlot.objects.update_or_create(
        room=room,
        period=period,
        day_of_week=day_of_week,
        defaults={"teacher": teacher, "subject": subject},
    )
    return Response(
        {
            "ok": True,
            "slot": {
                "id": str(slot.id),
                "room_id": str(slot.room_id),
                "period_id": str(slot.period_id),
                "day_of_week": slot.day_of_week,
                "teacher_id": slot.teacher_id,
                "teacher_name": slot.teacher.full_name if slot.teacher else "",
                "subject": slot.subject,
            },
        }
    )


@api_view(["GET", "POST"])
@permission_classes([IsAdminOrPrincipalReadOnly])
def campus_periods_view(request):
    blocked = _local_pc_only_guard()
    if blocked is not None:
        return blocked
    ensure_campus_bootstrapped()
    if request.method == "GET":
        periods = BellPeriod.objects.filter(is_active=True).order_by("order_index", "start_time")
        return Response(
            [
                {
                    "id": str(p.id),
                    "name": p.name,
                    "order_index": p.order_index,
                    "start_time": p.start_time,
                    "end_time": p.end_time,
                    "is_break": p.is_break,
                }
                for p in periods
            ]
        )

    action = (request.data.get("action") or "upsert").lower()
    pid = request.data.get("id")
    if action == "delete" and pid:
        BellPeriod.objects.filter(id=pid).delete()
        return Response({"ok": True, "deleted": True})

    name = str(request.data.get("name") or "").strip()[:80]
    start_time = str(request.data.get("start_time") or "").strip()[:8]
    end_time = str(request.data.get("end_time") or "").strip()[:8]
    order_index = int(request.data.get("order_index") or 1)
    is_break = bool(request.data.get("is_break", False))
    if not name or not start_time or not end_time:
        return Response({"detail": "Name, start_time, and end_time are required."}, status=400)

    if pid:
        p = BellPeriod.objects.filter(id=pid).first()
        if not p:
            return Response({"detail": "Period not found."}, status=404)
        p.name = name
        p.start_time = start_time
        p.end_time = end_time
        p.order_index = order_index
        p.is_break = is_break
        p.save()
    else:
        p = BellPeriod.objects.create(
            name=name,
            start_time=start_time,
            end_time=end_time,
            order_index=order_index,
            is_break=is_break,
        )
    return Response(
        {
            "ok": True,
            "period": {
                "id": str(p.id),
                "name": p.name,
                "order_index": p.order_index,
                "start_time": p.start_time,
                "end_time": p.end_time,
                "is_break": p.is_break,
            },
        }
    )


@api_view(["GET", "POST"])
@permission_classes([IsAdminOrPrincipalReadOnly])
def campus_rooms_view(request):
    blocked = _local_pc_only_guard()
    if blocked is not None:
        return blocked
    ensure_campus_bootstrapped()
    if request.method == "GET":
        rooms = CampusRoom.objects.filter(is_active=True).select_related("in_charge_employee")
        return Response(
            [
                {
                    "id": str(r.id),
                    "code": r.code,
                    "name": r.name,
                    "room_type": r.room_type,
                    "building": r.building,
                    "floor": r.floor,
                    "pos_x": r.pos_x,
                    "pos_z": r.pos_z,
                    "width": r.width,
                    "depth": r.depth,
                    "phone_ext": r.phone_ext,
                    "in_charge_employee_id": r.in_charge_employee_id,
                    "capacity": r.capacity,
                }
                for r in rooms
            ]
        )

    action = (request.data.get("action") or "upsert").lower()
    rid = request.data.get("id")
    if action == "delete" and rid:
        CampusRoom.objects.filter(id=rid).delete()
        return Response({"ok": True, "deleted": True})

    name = str(request.data.get("name") or "").strip()[:120]
    if not name:
        return Response({"detail": "Room name is required."}, status=400)
    room_type = str(request.data.get("room_type") or CampusRoom.TYPE_LAB).upper()
    building = str(request.data.get("building") or "Main Block").strip()[:64]
    floor = int(request.data.get("floor") or 0)
    pos_x = float(request.data.get("pos_x") if request.data.get("pos_x") is not None else 0.0)
    pos_z = float(request.data.get("pos_z") if request.data.get("pos_z") is not None else 0.0)
    phone_ext = str(request.data.get("phone_ext") or "").strip()[:32]
    in_charge_id = request.data.get("in_charge_employee_id")
    emp = Employee.objects.filter(id=in_charge_id).first() if in_charge_id else None

    if rid:
        room = CampusRoom.objects.filter(id=rid).first()
        if not room:
            return Response({"detail": "Room not found."}, status=404)
        room.name = name
        room.room_type = room_type
        room.building = building
        room.floor = floor
        room.pos_x = pos_x
        room.pos_z = pos_z
        room.phone_ext = phone_ext
        room.in_charge_employee = emp
        room.save()
    else:
        code = str(request.data.get("code") or f"CUSTOM_{int(timezone.now().timestamp())}").upper()[:64]
        room = CampusRoom.objects.create(
            code=code,
            name=name,
            room_type=room_type,
            building=building,
            floor=floor,
            pos_x=pos_x,
            pos_z=pos_z,
            phone_ext=phone_ext,
            in_charge_employee=emp,
        )
    return Response({"ok": True, "id": str(room.id), "name": room.name})


@api_view(["POST"])
@permission_classes([IsAdminRole])
def campus_assign_substitute_view(request):
    blocked = _local_pc_only_guard()
    if blocked is not None:
        return blocked
    target_date = _parse_date(request.data.get("date"))
    room_id = request.data.get("room_id")
    period_id = request.data.get("period_id")
    sub_id = request.data.get("substitute_teacher_id")
    orig_id = request.data.get("original_teacher_id")
    reason = str(request.data.get("reason") or "Substitute Assigned").strip()[:120]

    room = CampusRoom.objects.filter(id=room_id).first()
    period = BellPeriod.objects.filter(id=period_id).first()
    if not room or not period:
        return Response({"detail": "Room or period not found."}, status=404)

    if not sub_id:
        TeacherSubstitution.objects.filter(date=target_date, room=room, period=period).delete()
        return Response({"ok": True, "cleared": True})

    sub_emp = Employee.objects.filter(id=sub_id).first()
    orig_emp = Employee.objects.filter(id=orig_id).first() if orig_id else None
    if not sub_emp:
        return Response({"detail": "Substitute teacher not found."}, status=404)

    TeacherSubstitution.objects.update_or_create(
        date=target_date,
        room=room,
        period=period,
        defaults={
            "original_teacher": orig_emp,
            "substitute_teacher": sub_emp,
            "reason": reason,
            "created_by_username": request.user.username,
        },
    )
    return Response({"ok": True, "substitute_name": sub_emp.full_name})


@api_view(["POST"])
@permission_classes([IsAdminRole])
def campus_mark_teacher_leave_view(request):
    """Mark a teacher ON LEAVE / ABSENT or PRESENT for a date so 3D classes immediately reflect it."""
    blocked = _local_pc_only_guard()
    if blocked is not None:
        return blocked
    target_date = _parse_date(request.data.get("date"))
    teacher_id = request.data.get("teacher_id")
    action_status = str(request.data.get("status") or "L").upper()  # L, A, or P
    reason = str(request.data.get("reason") or "Marked from School 3D Plan").strip()[:200]

    emp = Employee.objects.select_related("department").filter(id=teacher_id).first()
    if not emp:
        return Response({"detail": "Teacher / employee not found."}, status=404)

    with transaction.atomic():
        if action_status in ("L", "A"):
            if action_status == "L":
                LeaveRecord.objects.update_or_create(
                    employee=emp,
                    leave_date=target_date,
                    defaults={
                        "leave_type": "CL",
                        "duration_days": 1.0,
                        "reason": reason,
                        "status": LeaveRecord.STATUS_APPROVED,
                        "approved_by": request.user,
                    },
                )
            else:
                LeaveRecord.objects.filter(employee=emp, leave_date=target_date).delete()

            rec, created = AttendanceRecord.objects.get_or_create(
                employee=emp,
                attendance_date=target_date,
                defaults={
                    "department": emp.department,
                    "status_code": AttendanceRecord.STATUS_LEAVE if action_status == "L" else AttendanceRecord.STATUS_ABSENT,
                    "detailed_status": "On Leave" if action_status == "L" else "Absent",
                    "is_on_leave": action_status == "L",
                    "leave_type": "CL" if action_status == "L" else "",
                    "is_admin_overridden": True,
                    "override_reason": reason,
                    "overridden_by": request.user,
                    "overridden_at": timezone.now(),
                    "source_type": AttendanceRecord.SOURCE_MANUAL,
                },
            )
            if not created:
                rec.status_code = AttendanceRecord.STATUS_LEAVE if action_status == "L" else AttendanceRecord.STATUS_ABSENT
                rec.detailed_status = "On Leave" if action_status == "L" else "Absent"
                rec.is_on_leave = action_status == "L"
                rec.leave_type = "CL" if action_status == "L" else ""
                rec.is_admin_overridden = True
                rec.override_reason = reason
                rec.overridden_by = request.user
                rec.overridden_at = timezone.now()
                rec.save()
        else:
            LeaveRecord.objects.filter(employee=emp, leave_date=target_date).delete()
            rec, created = AttendanceRecord.objects.get_or_create(
                employee=emp,
                attendance_date=target_date,
                defaults={
                    "department": emp.department,
                    "status_code": AttendanceRecord.STATUS_PRESENT,
                    "detailed_status": "Present (Manual)",
                    "is_on_leave": False,
                    "leave_type": "",
                    "is_admin_overridden": True,
                    "override_reason": reason or "Cleared leave in School 3D",
                    "overridden_by": request.user,
                    "overridden_at": timezone.now(),
                    "source_type": AttendanceRecord.SOURCE_MANUAL,
                },
            )
            if not created:
                rec.status_code = AttendanceRecord.STATUS_PRESENT
                rec.detailed_status = "Present (Manual)"
                rec.is_on_leave = False
                rec.leave_type = ""
                rec.is_admin_overridden = True
                rec.override_reason = reason or "Cleared leave in School 3D"
                rec.overridden_by = request.user
                rec.overridden_at = timezone.now()
                rec.save()

    return Response({"ok": True, "teacher_name": emp.full_name, "status_code": action_status})
