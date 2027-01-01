"""Bootstrap and live bell-time + teacher-leave state for Local School 3D Campus."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

from django.db.models import Count, Q
from django.utils import timezone

from attendance.models import AttendanceRecord, Employee, LeaveRecord
from campus.models import BellPeriod, CampusRoom, ClassTimetableSlot, TeacherSubstitution
from students.models import Division, Student, StudentAttendance

DEFAULT_BELL_PERIODS = [
    ("Morning Assembly", 1, "08:30", "08:45", True),
    ("Period 1", 2, "08:45", "09:30", False),
    ("Period 2", 3, "09:30", "10:15", False),
    ("Short Break", 4, "10:15", "10:30", True),
    ("Period 3", 5, "10:30", "11:15", False),
    ("Period 4", 6, "11:15", "12:00", False),
    ("Lunch Break", 7, "12:00", "12:45", True),
    ("Period 5", 8, "12:45", "13:30", False),
    ("Period 6", 9, "13:30", "14:15", False),
    ("Period 7", 10, "14:15", "15:00", False),
]


def _norm_name(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (val or "").lower())


def _match_employee_for_user(user, emp_list: list[Employee]) -> Employee | None:
    if not user:
        return None
    u_phone = ""
    try:
        u_phone = re.sub(r"\D+", "", user.profile.phone_number or "")[-10:]
    except Exception:
        u_phone = ""
    if u_phone and len(u_phone) >= 10:
        for e in emp_list:
            e_ph = re.sub(r"\D+", "", e.phone_number or "")[-10:]
            if e_ph and e_ph == u_phone:
                return e
    u_full = _norm_name(f"{user.first_name} {user.last_name}".strip() or user.username)
    if u_full:
        for e in emp_list:
            if _norm_name(e.full_name) == u_full:
                return e
    return None


def _is_official_employee(emp: Employee) -> bool:
    dname = (emp.department.name if emp.department else "").lower().strip()
    desig = (emp.designation or "").lower().strip()
    if "non" in dname or any(k in dname for k in ("office", "admin", "store", "support")):
        return True
    if any(k in desig for k in ("principal", "office", "clerk", "account", "store", "peon", "lab")):
        return True
    return False


def _floor_for_class_order(display_order: int, class_name: str) -> int:
    cname = (class_name or "").upper()
    if "LKG" in cname or "UKG" in cname or display_order <= 2:
        return 0
    if display_order <= 6:
        return 1
    return 2


def ensure_campus_bootstrapped() -> None:
    """Idempotently populate default bell periods, facilities, and all classroom 3D layouts."""
    if not BellPeriod.objects.exists():
        BellPeriod.objects.bulk_create(
            [
                BellPeriod(
                    name=name,
                    order_index=idx,
                    start_time=st,
                    end_time=et,
                    is_break=brk,
                    is_active=True,
                )
                for (name, idx, st, et, brk) in DEFAULT_BELL_PERIODS
            ]
        )

    all_emps = list(Employee.objects.filter(is_active=True).select_related("department").order_by("full_name"))
    official_emps = [e for e in all_emps if _is_official_employee(e)]
    principal_emp = next((e for e in all_emps if "principal" in (e.designation or "").lower()), official_emps[0] if official_emps else None)
    office_emp = next((e for e in official_emps if "principal" not in (e.designation or "").lower()), principal_emp)

    # Fixed school facility rooms placed cleanly along West / East / Courtyard wings
    facilities = [
        ("PRINCIPAL", "Principal Room", CampusRoom.TYPE_PRINCIPAL, "Admin & Office Wing", 0, -18.0, -10.0, 5.4, 4.6, principal_emp, 6),
        ("OFFICE", "Official Staff & Office", CampusRoom.TYPE_OFFICE, "Admin & Office Wing", 0, -18.0, -3.5, 5.4, 5.2, office_emp, 12),
        ("STORE", "School Store & Billing", CampusRoom.TYPE_STORE, "Admin & Office Wing", 0, -18.0, 3.5, 5.4, 5.2, office_emp, 15),
        ("STAFF_ROOM", "Teachers Staff Room", CampusRoom.TYPE_STAFF_ROOM, "Admin & Office Wing", 0, -18.0, 10.0, 5.4, 4.6, None, 25),
        ("COMP_LAB", "Computer Lab", CampusRoom.TYPE_LAB, "Lab & Library Wing", 1, -18.0, -5.0, 6.2, 6.5, None, 40),
        ("LIBRARY", "School Library", CampusRoom.TYPE_LIBRARY, "Lab & Library Wing", 1, -18.0, 4.5, 6.2, 6.5, None, 45),
        ("SCI_LAB", "Science Lab", CampusRoom.TYPE_LAB, "Lab & Library Wing", 2, -18.0, 0.0, 6.2, 7.5, None, 40),
    ]
    existing_codes = set(CampusRoom.objects.values_list("code", flat=True))
    for code, name, rtype, bldg, floor, px, pz, w, d, emp, cap in facilities:
        if code not in existing_codes:
            CampusRoom.objects.create(
                code=code,
                name=name,
                room_type=rtype,
                building=bldg,
                floor=floor,
                pos_x=px,
                pos_z=pz,
                width=w,
                depth=d,
                in_charge_employee=emp,
                phone_ext=(emp.phone_number if emp else ""),
                capacity=cap,
            )
            existing_codes.add(code)

    # Sync every active division into a 3D classroom
    active_divs = list(
        Division.objects.filter(is_active=True, school_class__is_active=True)
        .select_related("school_class", "class_teacher", "class_teacher__profile")
        .order_by("school_class__display_order", "name")
    )
    by_floor: dict[int, list[Division]] = {0: [], 1: [], 2: []}
    for div in active_divs:
        fl = _floor_for_class_order(div.school_class.display_order, div.school_class.name)
        by_floor[fl].append(div)

    p1 = BellPeriod.objects.filter(is_break=False, is_active=True).order_by("order_index").first()
    existing_rooms_by_code = {r.code: r for r in CampusRoom.objects.all()}

    for fl, divs in by_floor.items():
        cols = 4 if len(divs) > 6 else max(1, min(4, len(divs)))
        for idx, div in enumerate(divs):
            code = f"DIV_{div.id}"
            cls_name = div.school_class.name
            d_name = div.name
            room_name = d_name if d_name.upper().startswith(cls_name.upper()) else f"{cls_name} - {d_name}"
            col = idx % max(1, cols)
            row = idx // max(1, cols)
            px = -4.5 + col * 6.8
            pz = -8.0 + row * 6.8
            bldg = "KG Wing" if fl == 0 else ("Primary Academic Block" if fl == 1 else "High School Block")
            room = existing_rooms_by_code.get(code)
            matched_emp = _match_employee_for_user(div.class_teacher, all_emps)
            if room is None:
                room = CampusRoom.objects.create(
                    code=code,
                    name=room_name,
                    room_type=CampusRoom.TYPE_CLASSROOM,
                    building=bldg,
                    floor=fl,
                    pos_x=px,
                    pos_z=pz,
                    width=5.6,
                    depth=5.0,
                    division=div,
                    in_charge_employee=matched_emp,
                    phone_ext=(matched_emp.phone_number if matched_emp else ""),
                    capacity=36,
                )
                existing_rooms_by_code[code] = room
                if p1 and matched_emp:
                    ClassTimetableSlot.objects.get_or_create(
                        room=room,
                        period=p1,
                        day_of_week="ALL",
                        defaults={"teacher": matched_emp, "subject": "Class Teacher Hour"},
                    )
            else:
                updates = []
                if room.division_id != div.id:
                    room.division = div
                    updates.append("division")
                if not room.in_charge_employee_id and matched_emp:
                    room.in_charge_employee = matched_emp
                    updates.append("in_charge_employee")
                if updates:
                    room.save(update_fields=updates)


def _hhmm_to_minutes(hhmm: str) -> int:
    try:
        parts = hhmm.strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return -1


def _serialize_teacher(
    emp: Employee | None,
    att_map: dict[int, AttendanceRecord],
    leave_map: dict[int, LeaveRecord],
    busy_map: dict[int, str] | None = None,
) -> dict[str, Any] | None:
    if not emp:
        return None
    att = att_map.get(emp.id)
    lv = leave_map.get(emp.id)
    st_code = att.status_code if att else ("L" if lv else "UNMARKED")
    is_absent_or_leave = bool(
        lv is not None or st_code in (AttendanceRecord.STATUS_ABSENT, AttendanceRecord.STATUS_LEAVE)
    )
    return {
        "id": emp.id,
        "employee_code": emp.employee_code,
        "full_name": emp.full_name,
        "designation": emp.designation or "",
        "department_name": emp.department.name if emp.department else "",
        "phone_number": emp.phone_number or "",
        "attendance_status": st_code,
        "actual_in": (att.actual_in if att else "") or "",
        "is_late": bool(att.is_late) if att else False,
        "is_absent_or_leave": is_absent_or_leave,
        "on_leave_reason": (lv.reason if lv else (att.override_reason if att else "")) or "",
        "busy_room": (busy_map or {}).get(emp.id, ""),
    }


def build_live_campus_state(
    target_date: date,
    period_id: str | None = None,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    ensure_campus_bootstrapped()

    local_now = timezone.localtime(now_dt or timezone.now())
    now_hhmm = local_now.strftime("%H:%M")
    now_mins = local_now.hour * 60 + local_now.minute
    weekday_map = {0: "MON", 1: "TUE", 2: "WED", 3: "THU", 4: "FRI", 5: "SAT", 6: "SUN"}
    day_code = weekday_map.get(target_date.weekday(), "MON")

    periods = list(BellPeriod.objects.filter(is_active=True).order_by("order_index", "start_time"))
    active_period: BellPeriod | None = None
    live_period: BellPeriod | None = None

    for p in periods:
        s_m = _hhmm_to_minutes(p.start_time)
        e_m = _hhmm_to_minutes(p.end_time)
        if s_m <= now_mins < e_m:
            live_period = p
            break

    if period_id:
        active_period = next((p for p in periods if str(p.id) == str(period_id)), None)
    if active_period is None:
        active_period = live_period or next((p for p in periods if not p.is_break), periods[0] if periods else None)

    next_bell_seconds = 0
    if live_period:
        end_m = _hhmm_to_minutes(live_period.end_time)
        next_bell_seconds = max(0, (end_m - now_mins) * 60 - local_now.second)
        bell_status_label = f"{live_period.name} ({live_period.start_time}–{live_period.end_time})"
    else:
        bell_status_label = f"Outside Live Bell ({now_hhmm}) · Viewing {active_period.name if active_period else 'Schedule'}"

    employees = list(
        Employee.objects.filter(is_active=True).select_related("department").order_by("full_name")
    )
    att_map = {
        r.employee_id: r
        for r in AttendanceRecord.objects.filter(attendance_date=target_date, employee__is_active=True)
    }
    leave_map = {
        lv.employee_id: lv
        for lv in LeaveRecord.objects.filter(leave_date=target_date, status=LeaveRecord.STATUS_APPROVED)
    }

    rooms = list(
        CampusRoom.objects.filter(is_active=True)
        .select_related("division", "division__school_class", "division__class_teacher", "in_charge_employee", "in_charge_employee__department")
        .order_by("floor", "pos_z", "pos_x", "name")
    )

    # Build full-day timetable & substitution maps across all periods so we know:
    # 1) Every teacher's subjects, classes taught, and total duties today
    # 2) Busy vs Free teachers per period
    # 3) All duties belonging to Absent / On-Leave teachers across the whole day
    all_day_slots = list(
        ClassTimetableSlot.objects.filter(day_of_week__in=["ALL", day_code], period__is_active=True)
        .select_related("room", "period", "teacher", "teacher__department")
        .order_by("period__order_index", "room__floor", "room__name")
    )
    resolved_slots: dict[tuple[str, str], ClassTimetableSlot] = {}
    for sl in all_day_slots:
        sk = (str(sl.room_id), str(sl.period_id))
        if sk not in resolved_slots or sl.day_of_week == day_code:
            resolved_slots[sk] = sl

    all_day_subs: dict[tuple[str, str], TeacherSubstitution] = {
        (str(sub.room_id), str(sub.period_id)): sub
        for sub in TeacherSubstitution.objects.filter(date=target_date)
        .select_related("original_teacher", "original_teacher__department", "substitute_teacher", "substitute_teacher__department")
    }

    teacher_subjects: dict[int, set[str]] = {}
    teacher_room_ids: dict[int, set[str]] = {}
    teacher_duties_count: dict[int, int] = {}
    busy_by_period: dict[str, dict[int, tuple[str, str]]] = {}

    for (rk, pk), sl in resolved_slots.items():
        if sl.teacher_id:
            if sl.subject and sl.subject.strip().lower() not in ("class teacher hour",):
                teacher_subjects.setdefault(sl.teacher_id, set()).add(sl.subject.strip())
            teacher_room_ids.setdefault(sl.teacher_id, set()).add(rk)
            sub = all_day_subs.get((rk, pk))
            eff_tid = sub.substitute_teacher_id if (sub and sub.substitute_teacher_id) else sl.teacher_id
            teacher_duties_count[eff_tid] = teacher_duties_count.get(eff_tid, 0) + 1
            eff_att = att_map.get(eff_tid)
            eff_lv = leave_map.get(eff_tid)
            if not eff_lv and (not eff_att or eff_att.status_code not in ("A", "L")):
                busy_by_period.setdefault(pk, {})[eff_tid] = (
                    sl.room.name if sl.room else "",
                    sl.subject or "",
                )
    for (rk, pk), sub in all_day_subs.items():
        if (rk, pk) not in resolved_slots and sub.substitute_teacher_id:
            tid = sub.substitute_teacher_id
            teacher_duties_count[tid] = teacher_duties_count.get(tid, 0) + 1
            eff_att = att_map.get(tid)
            eff_lv = leave_map.get(tid)
            if not eff_lv and (not eff_att or eff_att.status_code not in ("A", "L")):
                r_obj = next((r for r in rooms if str(r.id) == rk), None)
                busy_by_period.setdefault(pk, {})[tid] = (r_obj.name if r_obj else "", "Sub Duty")

    active_pk = str(active_period.id) if active_period else ""
    busy_map: dict[int, str] = {
        tid: pair[0] for tid, pair in busy_by_period.get(active_pk, {}).items()
    }
    busy_subj_map: dict[int, str] = {
        tid: pair[1] for tid, pair in busy_by_period.get(active_pk, {}).items()
    }

    slots_by_room: dict[str, ClassTimetableSlot] = {}
    subs_by_room: dict[str, TeacherSubstitution] = {}
    if active_period:
        for (rk, pk), sl in resolved_slots.items():
            if pk == active_pk:
                slots_by_room[rk] = sl
        for (rk, pk), sub in all_day_subs.items():
            if pk == active_pk:
                subs_by_room[rk] = sub

    # Student counts + today's StudentAttendance counts per division
    div_ids = [r.division_id for r in rooms if r.division_id]
    stu_totals = dict(
        Student.objects.filter(division_id__in=div_ids, status=Student.STATUS_ACTIVE)
        .values_list("division_id")
        .annotate(cnt=Count("id"))
    )
    stu_att_stats = {
        row["division_id"]: row
        for row in StudentAttendance.objects.filter(
            division_id__in=div_ids,
            attendance_date=target_date,
            student__status=Student.STATUS_ACTIVE,
        )
        .values("division_id")
        .annotate(
            marked=Count("id"),
            present=Count("id", filter=Q(status=StudentAttendance.STATUS_PRESENT)),
            absent=Count("id", filter=Q(status=StudentAttendance.STATUS_ABSENT)),
            leave=Count("id", filter=Q(status=StudentAttendance.STATUS_LEAVE)),
            late=Count("id", filter=Q(status=StudentAttendance.STATUS_LATE)),
        )
    }

    # Official / non-teaching staff list for Office / Store / Principal rooms
    official_staff = [_serialize_teacher(e, att_map, leave_map, busy_map) for e in employees if _is_official_employee(e)]

    room_payloads = []
    no_teacher_alerts = []
    is_break_period = bool(active_period and active_period.is_break)

    for room in rooms:
        rk = str(room.id)
        slot = slots_by_room.get(rk)
        sub = subs_by_room.get(rk)
        sched_emp = (slot.teacher if slot and slot.teacher else None) or (
            room.in_charge_employee if room.room_type != CampusRoom.TYPE_CLASSROOM else None
        )
        sub_emp = sub.substitute_teacher if sub and sub.substitute_teacher else None
        eff_emp = sub_emp or sched_emp

        sched_data = _serialize_teacher(sched_emp, att_map, leave_map, busy_map)
        sub_data = _serialize_teacher(sub_emp, att_map, leave_map, busy_map)
        eff_data = _serialize_teacher(eff_emp, att_map, leave_map, busy_map)

        if room.room_type in (
            CampusRoom.TYPE_OFFICE,
            CampusRoom.TYPE_PRINCIPAL,
            CampusRoom.TYPE_STORE,
            CampusRoom.TYPE_STAFF_ROOM,
            CampusRoom.TYPE_LIBRARY,
            CampusRoom.TYPE_HALL,
        ):
            if sched_data and sched_data["is_absent_or_leave"] and not sub_data:
                alert_state = "NO_TEACHER_ABSENT"
            elif sub_data:
                alert_state = "SUBSTITUTE_ACTIVE"
            else:
                alert_state = "FACILITY_OPEN"
        elif is_break_period:
            alert_state = "BREAK_TIME"
        elif sub_data:
            if sub_data["is_absent_or_leave"]:
                alert_state = "NO_TEACHER_ABSENT"
            else:
                alert_state = "SUBSTITUTE_ACTIVE"
        elif sched_data:
            if sched_data["is_absent_or_leave"]:
                alert_state = "NO_TEACHER_ABSENT"
            else:
                alert_state = "TEACHER_IN_CLASS"
        else:
            alert_state = "NO_TEACHER_UNASSIGNED" if room.room_type == CampusRoom.TYPE_CLASSROOM else "FACILITY_OPEN"

        div_id = room.division_id
        st_stat = stu_att_stats.get(div_id) if div_id else None
        student_stats = {
            "total": int(stu_totals.get(div_id, 0) or 0) if div_id else 0,
            "marked": int(st_stat["marked"] or 0) if st_stat else 0,
            "present": int(st_stat["present"] or 0) if st_stat else 0,
            "absent": int(st_stat["absent"] or 0) if st_stat else 0,
            "leave": int(st_stat["leave"] or 0) if st_stat else 0,
            "late": int(st_stat["late"] or 0) if st_stat else 0,
        }

        class_tr_name = ""
        class_tr_phone = ""
        if room.division and room.division.class_teacher:
            ct = room.division.class_teacher
            class_tr_name = f"{ct.first_name} {ct.last_name}".strip() or ct.username
            try:
                class_tr_phone = (ct.profile.phone_number or "").strip()
            except Exception:
                class_tr_phone = ""

        item = {
            "id": rk,
            "code": room.code,
            "name": room.name,
            "room_type": room.room_type,
            "building": room.building,
            "floor": room.floor,
            "pos_x": room.pos_x,
            "pos_z": room.pos_z,
            "width": room.width,
            "depth": room.depth,
            "division_id": str(div_id) if div_id else "",
            "class_teacher_name": class_tr_name,
            "class_teacher_phone": class_tr_phone,
            "phone_ext": room.phone_ext or (eff_data["phone_number"] if eff_data else ""),
            "capacity": room.capacity,
            "subject": (slot.subject if slot else "") or (room.get_room_type_display()),
            "scheduled_teacher": sched_data,
            "substitute_teacher": sub_data,
            "effective_teacher": eff_data,
            "alert_state": alert_state,
            "student_stats": student_stats,
            "staff_list": official_staff if room.room_type in (CampusRoom.TYPE_OFFICE, CampusRoom.TYPE_STORE, CampusRoom.TYPE_PRINCIPAL) else [],
        }
        room_payloads.append(item)
        if alert_state in ("NO_TEACHER_ABSENT", "NO_TEACHER_UNASSIGNED"):
            no_teacher_alerts.append(item)

    def _build_free_candidates(target_room_id: str, target_period_id: str, target_subject: str) -> list[dict[str, Any]]:
        subj_low = (target_subject or "").strip().lower()
        period_busy = busy_by_period.get(str(target_period_id), {})
        cands = []
        for emp in employees:
            if _is_official_employee(emp):
                continue
            t_ser = _serialize_teacher(emp, att_map, leave_map)
            if not t_ser or t_ser["is_absent_or_leave"]:
                continue
            b_pair = period_busy.get(emp.id)
            is_free = b_pair is None
            subjs = sorted(teacher_subjects.get(emp.id, set()))
            teaches_cls = str(target_room_id) in teacher_room_ids.get(emp.id, set())
            same_subj = bool(
                subj_low
                and subj_low not in ("class teacher hour", "classroom")
                and any(subj_low in s.lower() or s.lower() in subj_low for s in subjs)
            )
            cands.append({
                **t_ser,
                "is_free": is_free,
                "busy_in_period": b_pair[0] if b_pair else "",
                "subjects": subjs,
                "teaches_this_class": teaches_cls,
                "same_subject": same_subj,
                "duties_today_count": teacher_duties_count.get(emp.id, 0),
            })
        cands.sort(
            key=lambda x: (
                0 if x["is_free"] else 1,
                0 if (x["teaches_this_class"] and x["same_subject"]) else (1 if x["same_subject"] else (2 if x["teaches_this_class"] else 3)),
                x["duties_today_count"],
                x["full_name"],
            )
        )
        return cands

    teachers_directory = []
    for emp in employees:
        t_ser = _serialize_teacher(emp, att_map, leave_map, busy_map)
        if not t_ser:
            continue
        t_ser["subjects"] = sorted(teacher_subjects.get(emp.id, set()))
        t_ser["teaches_room_ids"] = sorted(teacher_room_ids.get(emp.id, set()))
        t_ser["duties_today_count"] = teacher_duties_count.get(emp.id, 0)
        t_ser["busy_subject"] = busy_subj_map.get(emp.id, "")
        t_ser["is_official"] = _is_official_employee(emp)
        t_ser["is_free_now"] = bool(not t_ser["is_absent_or_leave"] and not t_ser["busy_room"])
        teachers_directory.append(t_ser)

    # Full-day Leave Teachers & All Their Duties (with Free Teacher check per period & subject)
    leave_duties = []
    for (rk, pk), sl in sorted(
        resolved_slots.items(),
        key=lambda kv: (kv[1].period.order_index if kv[1].period else 99, kv[1].room.floor if kv[1].room else 0, kv[1].room.name if kv[1].room else ""),
    ):
        if not sl.period or sl.period.is_break or not sl.teacher:
            continue
        t_ser = _serialize_teacher(sl.teacher, att_map, leave_map, busy_map)
        if not t_ser or not t_ser["is_absent_or_leave"]:
            continue
        sub = all_day_subs.get((rk, pk))
        sub_ser = _serialize_teacher(sub.substitute_teacher, att_map, leave_map, busy_map) if (sub and sub.substitute_teacher) else None
        leave_duties.append({
            "slot_key": f"{rk}:{pk}",
            "room_id": rk,
            "room_name": sl.room.name if sl.room else "",
            "floor": sl.room.floor if sl.room else 0,
            "period_id": pk,
            "period_name": sl.period.name,
            "start_time": sl.period.start_time,
            "end_time": sl.period.end_time,
            "subject": sl.subject or "Class Hour",
            "leave_teacher": t_ser,
            "substitute_teacher": sub_ser,
            "status": "COVERED" if sub_ser else "NEEDS_SUB",
            "free_candidates": _build_free_candidates(rk, pk, sl.subject or ""),
        })

    leave_teachers_today = [
        t for t in teachers_directory if t["is_absent_or_leave"] and not t["is_official"]
    ]

    return {
        "is_local_pc": True,
        "date": target_date.isoformat(),
        "now_time": local_now.strftime("%H:%M:%S"),
        "now_display": local_now.strftime("%I:%M %p"),
        "day_code": day_code,
        "bell_status_label": bell_status_label,
        "next_bell_in_seconds": next_bell_seconds,
        "active_period": {
            "id": str(active_period.id),
            "name": active_period.name,
            "start_time": active_period.start_time,
            "end_time": active_period.end_time,
            "is_break": active_period.is_break,
        }
        if active_period
        else None,
        "all_periods": [
            {
                "id": str(p.id),
                "name": p.name,
                "order_index": p.order_index,
                "start_time": p.start_time,
                "end_time": p.end_time,
                "is_break": p.is_break,
                "is_live": bool(live_period and live_period.id == p.id),
            }
            for p in periods
        ],
        "rooms": room_payloads,
        "no_teacher_alerts": no_teacher_alerts,
        "leave_duties": leave_duties,
        "leave_teachers_today": leave_teachers_today,
        "counts": {
            "total_rooms": len(room_payloads),
            "classrooms": sum(1 for r in room_payloads if r["room_type"] == CampusRoom.TYPE_CLASSROOM),
            "teacher_in_class": sum(1 for r in room_payloads if r["alert_state"] == "TEACHER_IN_CLASS"),
            "substitute_active": sum(1 for r in room_payloads if r["alert_state"] == "SUBSTITUTE_ACTIVE"),
            "no_teacher_absent": sum(1 for r in room_payloads if r["alert_state"] == "NO_TEACHER_ABSENT"),
            "no_teacher_unassigned": sum(1 for r in room_payloads if r["alert_state"] == "NO_TEACHER_UNASSIGNED"),
            "leave_duties_total": len(leave_duties),
            "leave_duties_pending": sum(1 for d in leave_duties if d["status"] == "NEEDS_SUB"),
            "free_teachers_now": sum(1 for t in teachers_directory if t["is_free_now"] and not t["is_official"]),
        },
        "teachers_directory": teachers_directory,
        "official_staff": official_staff,
    }
