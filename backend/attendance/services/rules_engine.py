"""Deterministic school attendance rules engine.

Responsibilities:
- Resolve effective rule version (employee -> department -> school default).
- Sort chronological biometric punches in Asia/Kolkata timezone.
- Apply configurable duplicate punch protection anchored to the last accepted event.
- Ensure first valid punch of the day is ALWAYS check-in (even >= 12:00 PM).
- Never treat a second punch as checkout solely by count or clock time.
- Separate Attendance Status (P/A/½P/L/HO/WO) from Punctuality Status (ON_TIME/LATE/EARLY_DEPARTURE).
- Handle automatic checkout (default 18:00) idempotently without overwriting verified physical checkouts.
- Support safe preview & historical recalculation with audit trails.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Iterable, Sequence

from django.db import transaction
from django.utils import timezone

from attendance.models import (
    AttendanceCorrection,
    AttendancePolicy,
    AttendanceRecord,
    AttendanceRuleVersion,
    Department,
    Employee,
    Holiday,
    IgnoredPunchLog,
    LeaveRecord,
    RawPunchLog,
)

MIN_VALID_PAIR_MINUTES = 30


@dataclass
class EffectiveRules:
    school_start_time: str = "08:30"
    school_end_time: str = "14:00"
    earliest_normal_checkout_time: str = "09:00"
    afternoon_session_start: str = "12:00"
    duplicate_protection_minutes: int = 30
    checkin_debounce_minutes: int = 30
    checkout_debounce_minutes: int = 30
    grace_late_minutes: int = 10
    grace_early_minutes: int = 15
    checkout_policy: str = "LATEST_PUNCH"
    half_day_policy: str = "MIN_HOURS"
    half_day_threshold_minutes: int = 180
    absent_threshold_minutes: int = 60
    working_hours_minutes: int = 330
    auto_checkout_enabled: bool = True
    auto_checkout_time: str = "18:00"
    weekly_off_days: str = "Saturday,Sunday"
    timezone_name: str = "Asia/Kolkata"
    use_smartoffice_status_as_truth: bool = True


def parse_clock_minutes(time_str: str | None) -> int | None:
    """Parse 'HH:MM', 'HH:MM:SS', or 'HH:MM:SS(SE)' into minutes since midnight."""
    if not time_str:
        return None
    cleaned = re.sub(r"\(.*?\)", "", str(time_str)).strip()
    if not cleaned or cleaned in {"00:00", "00:00:00", "0:00", "--", "-"}:
        return None
    match = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", cleaned)
    if not match:
        return None
    hh = int(match.group(1))
    mm = int(match.group(2))
    if hh >= 24 or mm >= 60:
        return None
    return hh * 60 + mm


def _apply_overrides(rules: EffectiveRules, data: dict | None) -> EffectiveRules:
    if not data or not isinstance(data, dict):
        return rules
    for key in EffectiveRules.__dataclass_fields__:
        if key in data and data[key] not in (None, ""):
            val = data[key]
            cur = getattr(rules, key)
            if isinstance(cur, bool):
                if isinstance(val, str):
                    val = val.lower() in ("1", "true", "yes")
                else:
                    val = bool(val)
            elif isinstance(cur, int):
                try:
                    val = int(val)
                except (TypeError, ValueError):
                    continue
            setattr(rules, key, val)
    return rules


def resolve_effective_rules(
    employee: Employee | None,
    att_date: date,
    policy: AttendancePolicy,
    rule_version_override: AttendanceRuleVersion | None = None,
) -> tuple[EffectiveRules, AttendanceRuleVersion | None]:
    """Resolve EffectiveRules in order: explicit override -> employee -> department -> school."""
    rules = EffectiveRules(
        school_start_time=policy.school_start_time or "08:30",
        school_end_time=policy.school_end_time or "14:00",
        earliest_normal_checkout_time=getattr(policy, "earliest_normal_checkout_time", "09:00") or "09:00",
        afternoon_session_start=getattr(policy, "afternoon_session_start", "12:00") or "12:00",
        duplicate_protection_minutes=int(
            getattr(policy, "duplicate_protection_minutes", None)
            if getattr(policy, "duplicate_protection_minutes", None) is not None
            else getattr(policy, "min_punch_pair_minutes", 30)
        ),
        checkin_debounce_minutes=int(getattr(policy, "checkin_debounce_minutes", 30) or 30),
        checkout_debounce_minutes=int(getattr(policy, "checkout_debounce_minutes", 30) or 30),
        grace_late_minutes=int(policy.grace_late_minutes or 0),
        grace_early_minutes=int(policy.grace_early_minutes or 0),
        checkout_policy=getattr(policy, "checkout_policy", "LATEST_PUNCH") or "LATEST_PUNCH",
        half_day_policy=getattr(policy, "half_day_policy", "MIN_HOURS") or "MIN_HOURS",
        half_day_threshold_minutes=int(policy.half_day_threshold_minutes or 180),
        absent_threshold_minutes=int(policy.absent_threshold_minutes or 60),
        working_hours_minutes=int(policy.working_hours_minutes or 330),
        auto_checkout_enabled=bool(getattr(policy, "auto_checkout_enabled", True)),
        auto_checkout_time=getattr(policy, "auto_checkout_time", "18:00") or "18:00",
        weekly_off_days=policy.weekly_off_days or "Saturday,Sunday",
        timezone_name=getattr(policy, "timezone_name", "Asia/Kolkata") or "Asia/Kolkata",
        use_smartoffice_status_as_truth=bool(policy.use_smartoffice_status_as_truth),
    )

    if rule_version_override is not None:
        _apply_overrides(rules, rule_version_override.rules_json)
        return rules, rule_version_override

    active_rv = policy.active_rule_version
    if active_rv and active_rv.rules_json:
        _apply_overrides(rules, active_rv.rules_json)

    # Department rule overrides
    if employee and employee.department_id:
        dept = employee.department
        if getattr(dept, "rule_overrides_json", None):
            _apply_overrides(rules, dept.rule_overrides_json)
        dept_rv = (
            AttendanceRuleVersion.objects.filter(
                department_id=dept.id,
                employee__isnull=True,
                is_active=True,
                effective_from__lte=att_date,
            )
            .filter(models_effective_to_q(att_date))
            .order_by("-version_number", "-id")
            .first()
        )
        if dept_rv:
            _apply_overrides(rules, dept_rv.rules_json)
            active_rv = dept_rv

    # Employee rule overrides
    if employee is not None:
        if getattr(employee, "rule_overrides_json", None):
            _apply_overrides(rules, employee.rule_overrides_json)
        emp_rv = (
            AttendanceRuleVersion.objects.filter(
                employee_id=employee.id,
                is_active=True,
                effective_from__lte=att_date,
            )
            .filter(models_effective_to_q(att_date))
            .order_by("-version_number", "-id")
            .first()
        )
        if emp_rv:
            _apply_overrides(rules, emp_rv.rules_json)
            active_rv = emp_rv

    return rules, active_rv


def models_effective_to_q(att_date: date):
    from django.db.models import Q

    return Q(effective_to__isnull=True) | Q(effective_to__gte=att_date)


def compute_school_schedule_deltas(
    actual_in: str,
    actual_out: str,
    is_system_entry_out: bool,
    policy: AttendancePolicy | EffectiveRules,
    checkout_source: str = AttendanceRecord.CHECKOUT_NONE,
) -> tuple[int, int]:
    """Compute late-arrival and early-departure minutes against configured schedule."""
    start_mins = parse_clock_minutes(policy.school_start_time)
    if start_mins is None:
        start_mins = 8 * 60 + 30
    end_mins = parse_clock_minutes(policy.school_end_time)
    if end_mins is None:
        end_mins = 14 * 60

    grace_late = int(getattr(policy, "grace_late_minutes", 0) or 0)
    grace_early = int(getattr(policy, "grace_early_minutes", 0) or 0)

    in_mins = parse_clock_minutes(actual_in)
    # Never compute early departure from synthetic (SE) or AUTO 18:00 checkouts
    out_mins = (
        None
        if (is_system_entry_out or checkout_source in {AttendanceRecord.CHECKOUT_AUTO, AttendanceRecord.CHECKOUT_SMARTOFFICE_SE})
        else parse_clock_minutes(actual_out)
    )

    school_late = 0
    if in_mins is not None and in_mins > start_mins + grace_late:
        school_late = in_mins - start_mins

    school_early = 0
    if out_mins is not None and out_mins < end_mins - grace_early:
        school_early = end_mins - out_mins

    return school_late, school_early


def is_weekly_off_date(att_date: date, policy: AttendancePolicy | EffectiveRules) -> bool:
    day_name = att_date.strftime("%A").lower()
    configured = {
        d.strip().lower() for d in (policy.weekly_off_days or "").split(",") if d.strip()
    }
    return day_name in configured


@dataclass
class PunchItem:
    dt: datetime
    raw_obj: RawPunchLog | None = None
    device_status: int | None = None
    punch_state: str = ""
    device_direction: str = ""


def _normalize_punches(raw_items: Iterable[datetime | RawPunchLog]) -> list[PunchItem]:
    tz = timezone.get_current_timezone()
    normalized: list[PunchItem] = []
    for item in raw_items:
        if isinstance(item, RawPunchLog):
            dt_local = timezone.localtime(item.punch_time, tz) if timezone.is_aware(item.punch_time) else timezone.make_aware(item.punch_time, tz)
            normalized.append(
                PunchItem(
                    dt=dt_local,
                    raw_obj=item,
                    device_status=item.device_status,
                    punch_state=(item.punch_state or "").strip(),
                    device_direction=(item.device.device_direction if item.device else "").strip(),
                )
            )
        elif isinstance(item, datetime):
            dt_local = timezone.localtime(item, tz) if timezone.is_aware(item) else timezone.make_aware(item, tz)
            normalized.append(PunchItem(dt=dt_local))
    normalized.sort(key=lambda x: x.dt)
    return normalized


def filter_duplicate_punches(
    raw_items: Iterable[datetime | RawPunchLog],
    duplicate_window_minutes: int = 30,
    checkin_debounce_minutes: int | None = None,
    checkout_debounce_minutes: int | None = None,
) -> tuple[list[PunchItem], list[dict]]:
    """
    Filter duplicate punches chronologically.
    The duplicate window is anchored strictly to the LAST ACCEPTED punch event,
    so a chain of rapid taps (08:20, 08:21, 08:23, 08:40) stays anchored at 08:20
    and never extends the lock indefinitely!
    """
    ordered = _normalize_punches(raw_items)
    if not ordered:
        return [], []

    dup_mins = max(0, min(120, int(duplicate_window_minutes)))
    in_debounce = max(dup_mins, int(checkin_debounce_minutes)) if checkin_debounce_minutes is not None else dup_mins
    out_debounce = max(dup_mins, int(checkout_debounce_minutes)) if checkout_debounce_minutes is not None else dup_mins

    accepted: list[PunchItem] = [ordered[0]]
    ignored: list[dict] = []
    last_accepted = ordered[0]

    for idx in range(1, len(ordered)):
        candidate = ordered[idx]
        gap_seconds = (candidate.dt - last_accepted.dt).total_seconds()
        gap_minutes = round(gap_seconds / 60.0, 2)
        threshold = in_debounce if len(accepted) == 1 else out_debounce
        if gap_minutes < threshold:
            ignored.append(
                {
                    "item": candidate,
                    "reference_dt": last_accepted.dt,
                    "gap_minutes": gap_minutes,
                    "threshold_minutes": threshold,
                    "reason": (
                        f"Duplicate punch within {threshold}m of accepted event "
                        f"at {last_accepted.dt.strftime('%H:%M:%S')}"
                    ),
                }
            )
            continue
        accepted.append(candidate)
        last_accepted = candidate

    return accepted, ignored


def _select_checkout_punch(
    accepted: list[PunchItem],
    rules: EffectiveRules,
) -> tuple[PunchItem | None, bool, str]:
    """Select valid checkout from accepted[1:] according to configured checkout_policy."""
    if len(accepted) < 2:
        return None, False, ""

    candidates = accepted[1:]
    earliest_out_mins = parse_clock_minutes(rules.earliest_normal_checkout_time)
    if earliest_out_mins is None:
        earliest_out_mins = 9 * 60
    end_mins = parse_clock_minutes(rules.school_end_time) or (14 * 60)

    policy_mode = (rules.checkout_policy or "LATEST_PUNCH").upper()
    ambiguous = False
    note = ""

    # Policy 1: Explicit terminal direction or reliable device state
    if policy_mode in {"DEVICE_STATUS", "EXPLICIT_TERMINALS"}:
        explicit_outs = [
            p
            for p in candidates
            if p.device_direction.upper() == "OUT"
            or str(p.punch_state).upper() in {"1", "OUT", "CHECKOUT"}
        ]
        if explicit_outs:
            return explicit_outs[-1], False, ""
        ambiguous = True
        note = "Device did not report explicit OUT state; review punches."

    # Policy 2: Prefer punch near school ending time
    if policy_mode == "PREFER_SCHOOL_END":
        eligible = [
            p for p in candidates if (p.dt.hour * 60 + p.dt.minute) >= earliest_out_mins
        ]
        pool = eligible or candidates
        chosen = min(pool, key=lambda p: (abs((p.dt.hour * 60 + p.dt.minute) - end_mins), -p.dt.timestamp()))
        if len(candidates) > 2:
            ambiguous = True
            note = f"{len(accepted)} accepted punches on day; selected closest to school end."
        return chosen, ambiguous, note

    # Policy 3: First valid checkout after earliest_normal_checkout_time
    if policy_mode in {"FIRST_VALID_CHECKOUT", "SECOND_PUNCH"}:
        eligible = [
            p for p in candidates if (p.dt.hour * 60 + p.dt.minute) >= earliest_out_mins
        ]
        chosen = eligible[0] if eligible else candidates[0]
        return chosen, False, ""

    # Default (LATEST_PUNCH / TIME_WINDOW / SHIFT_AWARE):
    # Filter candidates using duplicate debounce (already done!) and use latest valid punch.
    eligible = [
        p for p in candidates if (p.dt.hour * 60 + p.dt.minute) >= earliest_out_mins
    ]
    if not eligible and policy_mode == "TIME_WINDOW":
        # Earlier than earliest_normal_checkout_time in strict time-window mode
        ambiguous = True
        note = (
            f"Second punch at {candidates[-1].dt.strftime('%H:%M')} is before earliest normal "
            f"checkout ({rules.earliest_normal_checkout_time}); marked for review."
        )
        return candidates[-1], ambiguous, note

    chosen = eligible[-1] if eligible else candidates[-1]
    if len(candidates) > 3:
        ambiguous = True
        note = f"Multiple accepted punches ({len(accepted)}); using last valid punch {chosen.dt.strftime('%H:%M')}."
    return chosen, ambiguous, note


def _sync_ignored_punch_records(
    ignored_list: list[dict],
    record: AttendanceRecord,
) -> None:
    """Persist ignore flags on RawPunchLog and write IgnoredPunchLog entries idempotently."""
    for entry in ignored_list:
        item: PunchItem = entry["item"]
        raw = item.raw_obj
        if raw is not None and raw.pk:
            if not raw.is_ignored or raw.ignore_reason != entry["reason"]:
                raw.is_ignored = True
                raw.ignore_reason = entry["reason"][:120]
                raw.save(update_fields=["is_ignored", "ignore_reason"])
            IgnoredPunchLog.objects.get_or_create(
                raw_punch=raw,
                defaults={
                    "employee": record.employee,
                    "user_code": raw.user_code,
                    "attendance_date": record.attendance_date,
                    "punch_time": raw.punch_time,
                    "reference_punch_time": entry["reference_dt"],
                    "gap_minutes": entry["gap_minutes"],
                    "threshold_minutes": entry["threshold_minutes"],
                    "reason": entry["reason"][:120],
                },
            )


def _compute_punctuality_status(late_mins: int, early_mins: int) -> str:
    if late_mins > 0 and early_mins > 0:
        return AttendanceRecord.PUNCTUALITY_LATE_AND_EARLY
    if late_mins > 0:
        return AttendanceRecord.PUNCTUALITY_LATE
    if early_mins > 0:
        return AttendanceRecord.PUNCTUALITY_EARLY_DEPARTURE
    return AttendanceRecord.PUNCTUALITY_ON_TIME


def resolve_record_from_raw_punches(
    record: AttendanceRecord,
    raw_times: Sequence[datetime | RawPunchLog],
    policy: AttendancePolicy,
    min_pair_minutes: int | None = None,
) -> bool:
    """Resolve deterministic attendance state from RawPunchLog / datetimes."""
    if record.is_admin_overridden or not raw_times:
        return False

    rules, rule_version = resolve_effective_rules(record.employee, record.attendance_date, policy)
    dup_window = (
        int(min_pair_minutes)
        if min_pair_minutes is not None
        else rules.duplicate_protection_minutes
    )
    accepted, ignored = filter_duplicate_punches(
        raw_times,
        duplicate_window_minutes=dup_window,
        checkin_debounce_minutes=rules.checkin_debounce_minutes,
        checkout_debounce_minutes=rules.checkout_debounce_minutes,
    )
    if record.employee_id:
        _sync_ignored_punch_records(ignored, record)

    # Mark accepted RawPunchLogs un-ignored if previously flagged under older threshold
    for idx, acc in enumerate(accepted):
        if acc.raw_obj and acc.raw_obj.pk and acc.raw_obj.is_ignored:
            acc.raw_obj.is_ignored = False
            acc.raw_obj.ignore_reason = ""
            acc.raw_obj.save(update_fields=["is_ignored", "ignore_reason"])

    if not accepted:
        return False

    check_in_dt = accepted[0].dt
    in_mins = check_in_dt.hour * 60 + check_in_dt.minute
    afternoon_mins = parse_clock_minutes(rules.afternoon_session_start) or (12 * 60)
    is_afternoon_checkin = in_mins >= afternoon_mins

    previous_checkout_source = record.checkout_source
    previous_out = record.actual_out

    checkout_item, ambiguous, review_note = _select_checkout_punch(accepted, rules)

    record.actual_in = check_in_dt.strftime("%H:%M:%S")
    record.missed_in_punch = False
    record.rule_version = rule_version
    record.last_calculated_at = timezone.now()
    record.ambiguous_punch = ambiguous
    record.review_note = review_note[:255]
    record.punch_records = ",".join(
        f"{p.dt.strftime('%H:%M:%S')}({'in' if idx == 0 else 'out'})"
        for idx, p in enumerate(accepted)
    )

    if checkout_item is not None:
        check_out_dt = checkout_item.dt
        span_minutes = max(0, int((check_out_dt - check_in_dt).total_seconds() // 60))

        # Audit transition if delayed genuine checkout replaces an earlier AUTO checkout
        if (
            previous_checkout_source == AttendanceRecord.CHECKOUT_AUTO
            and record.pk
        ):
            AttendanceCorrection.objects.create(
                attendance_record=record,
                correction_type=AttendanceCorrection.TYPE_AUTO_TO_PHYSICAL,
                before_json={
                    "actual_out": previous_out,
                    "checkout_source": previous_checkout_source,
                    "verified_checkout": False,
                },
                after_json={
                    "actual_out": check_out_dt.strftime("%H:%M:%S"),
                    "checkout_source": AttendanceRecord.CHECKOUT_PHYSICAL,
                    "verified_checkout": True,
                },
                reason="Delayed physical checkout replaced automatic checkout",
                source="SYSTEM",
                actor_username="system",
            )

        record.actual_out = check_out_dt.strftime("%H:%M:%S")
        record.checkout_source = AttendanceRecord.CHECKOUT_PHYSICAL
        record.verified_checkout = True
        record.auto_checkout_at = None
        record.auto_checkout_reason = ""
        record.is_system_entry_out = False
        record.missed_out_punch = False
        record.work_duration_minutes = span_minutes
        record.total_duration_minutes = span_minutes
        record.verified_work_minutes = span_minutes
        record.estimated_work_minutes = 0

        # Evaluate half-day strictly by configured half_day_policy (NEVER from punch count!)
        hd_policy = (rules.half_day_policy or "MIN_HOURS").upper()
        is_half_day = False
        hd_reason = ""
        if hd_policy == "MIN_HOURS":
            if span_minutes < rules.half_day_threshold_minutes:
                is_half_day = True
                hd_reason = f"Verified duration {span_minutes}m < {rules.half_day_threshold_minutes}m"
        elif hd_policy == "SESSION_BASED":
            out_mins = check_out_dt.hour * 60 + check_out_dt.minute
            if is_afternoon_checkin:
                is_half_day = True
                hd_reason = "Afternoon session only (checked in at/after session start)"
            elif out_mins < afternoon_mins:
                is_half_day = True
                hd_reason = "Morning session only (checked out before afternoon session)"
        # APPROVED_LEAVE_OR_MANUAL / DISABLED do not auto-mark half-day from punches

        record.is_half_day = is_half_day
        record.half_day_reason = hd_reason[:120]

        if record.is_weekly_off or is_weekly_off_date(record.attendance_date, rules):
            record.is_weekly_off = True
            record.status_code = (
                AttendanceRecord.STATUS_HALF_WEEKLY_OFF
                if is_half_day
                else AttendanceRecord.STATUS_WEEKLY_OFF_PRESENT
            )
            record.detailed_status = (
                "Half Day on Weekly Off" if is_half_day else "Present on Weekly Off"
            )
        elif is_half_day:
            record.status_code = AttendanceRecord.STATUS_HALF_DAY
            record.detailed_status = f"Half Day ({hd_reason})"
        else:
            record.status_code = AttendanceRecord.STATUS_PRESENT
            if is_afternoon_checkin:
                record.detailed_status = "Present (Afternoon Check-in & Checkout)"
            else:
                record.detailed_status = "Present (Verified Biometric Check-in & Checkout)"
    else:
        # Only a valid check-in (duplicates already filtered!) - DO NOT mark false half-day!
        # Preserve existing AUTO checkout if already applied until replaced by physical punch.
        if record.checkout_source == AttendanceRecord.CHECKOUT_AUTO:
            auto_mins = parse_clock_minutes(record.actual_out) or parse_clock_minutes(rules.auto_checkout_time) or (18 * 60)
            est_mins = max(0, auto_mins - in_mins)
            record.estimated_work_minutes = est_mins
            record.work_duration_minutes = est_mins
            record.total_duration_minutes = est_mins
            record.verified_work_minutes = 0
            record.verified_checkout = False
            record.overtime_minutes = 0
            record.missed_out_punch = True
            record.is_half_day = False
            record.half_day_reason = ""
            record.status_code = (
                AttendanceRecord.STATUS_WEEKLY_OFF_PRESENT
                if (record.is_weekly_off or is_weekly_off_date(record.attendance_date, rules))
                else AttendanceRecord.STATUS_PRESENT
            )
            record.detailed_status = f"Present (Auto Checkout @ {rules.auto_checkout_time})"
        else:
            record.actual_out = "00:00"
            record.checkout_source = AttendanceRecord.CHECKOUT_NONE
            record.verified_checkout = False
            record.is_system_entry_out = False
            record.missed_out_punch = True
            record.work_duration_minutes = 0
            record.total_duration_minutes = 0
            record.verified_work_minutes = 0
            record.estimated_work_minutes = 0
            record.is_half_day = False
            record.half_day_reason = ""
            record.status_code = (
                AttendanceRecord.STATUS_WEEKLY_OFF_PRESENT
                if (record.is_weekly_off or is_weekly_off_date(record.attendance_date, rules))
                else AttendanceRecord.STATUS_PRESENT
            )
            record.detailed_status = (
                "Present (Afternoon Check-in - Missing Checkout)"
                if is_afternoon_checkin
                else "Present (Checked In - Missing Checkout)"
            )

    return True


def apply_policy_to_record(
    record: AttendanceRecord,
    policy: AttendancePolicy,
    holiday_dates: set[date] | None = None,
    approved_leave: LeaveRecord | None = None,
    raw_times: Sequence[datetime | RawPunchLog] | None = None,
    rule_version_override: AttendanceRuleVersion | None = None,
) -> None:
    """Apply deterministic raw-punch resolution, schedule deltas, and leave/holiday/late rules."""
    rules, active_rv = resolve_effective_rules(
        record.employee if record.employee_id else None,
        record.attendance_date,
        policy,
        rule_version_override=rule_version_override,
    )

    if record.is_admin_overridden:
        school_late, school_early = compute_school_schedule_deltas(
            record.actual_in,
            record.actual_out,
            record.is_system_entry_out,
            rules,
            checkout_source=record.checkout_source,
        )
        record.school_late_minutes = school_late
        record.school_early_minutes = school_early
        return

    if holiday_dates and record.attendance_date in holiday_dates:
        record.is_holiday = True

    if approved_leave is not None:
        record.is_on_leave = True
        record.leave_type = approved_leave.leave_type

    resolved = False
    if raw_times:
        resolved = resolve_record_from_raw_punches(record, raw_times, policy)

    school_late, school_early = compute_school_schedule_deltas(
        record.actual_in,
        record.actual_out,
        record.is_system_entry_out,
        rules,
        checkout_source=record.checkout_source,
    )
    record.school_late_minutes = school_late
    record.school_early_minutes = school_early
    record.rule_version = active_rv or record.rule_version
    record.last_calculated_at = timezone.now()

    if approved_leave is not None and approved_leave.duration_days == 0.5 and not resolved:
        record.status_code = AttendanceRecord.STATUS_HALF_DAY
        record.is_half_day = True
        record.half_day_reason = f"Approved Half-Day Leave ({approved_leave.leave_type})"

    if resolved:
        # Leave approval with 0.5 days also sets half-day cleanly while preserving verified times
        if approved_leave is not None and approved_leave.duration_days == 0.5:
            record.is_half_day = True
            record.status_code = AttendanceRecord.STATUS_HALF_DAY
            record.half_day_reason = f"Approved Half-Day Leave ({approved_leave.leave_type})"
        effective_late = max(0, school_late)
        effective_early = max(0, school_early)
        record.late_by_minutes = effective_late
        record.early_by_minutes = effective_early
        record.is_late = effective_late > 0
        record.is_early_departure = effective_early > 0
        record.punctuality_status = _compute_punctuality_status(effective_late, effective_early)
        return

    # If no raw punches passed: preserve existing imported SmartOffice / manual baseline
    if policy.use_smartoffice_status_as_truth and record.source_status_code:
        record.status_code = record.source_status_code
        effective_late = school_late if school_late > 0 else (record.late_by_minutes or 0)
        effective_early = (
            0
            if record.is_system_entry_out or record.checkout_source == AttendanceRecord.CHECKOUT_AUTO
            else (school_early if school_early > 0 else (record.early_by_minutes or 0))
        )
        record.is_late = effective_late > 0
        record.is_early_departure = effective_early > 0
        if record.status_code in {AttendanceRecord.STATUS_ABSENT, AttendanceRecord.STATUS_HOLIDAY, AttendanceRecord.STATUS_WEEKLY_OFF, AttendanceRecord.STATUS_LEAVE}:
            record.punctuality_status = AttendanceRecord.PUNCTUALITY_NONE
        else:
            record.punctuality_status = _compute_punctuality_status(effective_late, effective_early)
        if record.status_code == AttendanceRecord.STATUS_HALF_DAY:
            record.is_half_day = True
        return

    if record.is_holiday or (holiday_dates and record.attendance_date in holiday_dates):
        record.status_code = AttendanceRecord.STATUS_HOLIDAY
        record.is_holiday = True
        record.is_late = False
        record.is_early_departure = False
        record.punctuality_status = AttendanceRecord.PUNCTUALITY_NONE
        return

    if approved_leave is not None:
        if approved_leave.duration_days == 0.5:
            record.status_code = AttendanceRecord.STATUS_HALF_DAY
            record.is_half_day = True
            record.half_day_reason = f"Approved Half-Day Leave ({approved_leave.leave_type})"
        else:
            record.status_code = AttendanceRecord.STATUS_LEAVE
        record.is_late = False
        record.is_early_departure = False
        record.punctuality_status = AttendanceRecord.PUNCTUALITY_NONE
        return

    if is_weekly_off_date(record.attendance_date, rules) and record.work_duration_minutes == 0:
        record.status_code = AttendanceRecord.STATUS_WEEKLY_OFF
        record.is_weekly_off = True
        record.is_late = False
        record.is_early_departure = False
        record.punctuality_status = AttendanceRecord.PUNCTUALITY_NONE
        return

    in_mins = parse_clock_minutes(record.actual_in)
    if in_mins is None and record.work_duration_minutes == 0:
        record.status_code = AttendanceRecord.STATUS_ABSENT
        record.punctuality_status = AttendanceRecord.PUNCTUALITY_NONE
    elif record.missed_out_punch or record.checkout_source in {AttendanceRecord.CHECKOUT_NONE, AttendanceRecord.CHECKOUT_AUTO}:
        record.status_code = AttendanceRecord.STATUS_PRESENT
        record.is_half_day = False
        record.is_late = school_late > 0
        record.is_early_departure = False
        record.punctuality_status = _compute_punctuality_status(school_late, 0)
    elif record.work_duration_minutes < rules.half_day_threshold_minutes and rules.half_day_policy == "MIN_HOURS":
        record.status_code = AttendanceRecord.STATUS_HALF_DAY
        record.is_half_day = True
        record.is_late = school_late > 0
        record.is_early_departure = school_early > 0
        record.punctuality_status = _compute_punctuality_status(school_late, school_early)
    else:
        record.status_code = AttendanceRecord.STATUS_PRESENT
        record.is_half_day = False
        record.is_late = school_late > 0
        record.is_early_departure = school_early > 0
        record.punctuality_status = _compute_punctuality_status(school_late, school_early)


def build_raw_punch_map(
    start_date: date | None = None,
    end_date: date | None = None,
    employee_ids: list[int] | None = None,
    include_objects: bool = False,
) -> dict[tuple[int, date], list]:
    """Group RawPunchLog objects or timestamps by (employee_id, local_date)."""
    qs = RawPunchLog.objects.select_related("device").filter(employee__isnull=False)
    if start_date:
        qs = qs.filter(punch_time__date__gte=start_date - timedelta(days=1))
    if end_date:
        qs = qs.filter(punch_time__date__lte=end_date + timedelta(days=1))
    if employee_ids:
        qs = qs.filter(employee_id__in=employee_ids)

    punch_map: dict[tuple[int, date], list] = {}
    if include_objects:
        for obj in qs.order_by("punch_time").iterator():
            local_d = timezone.localtime(obj.punch_time).date()
            if start_date and local_d < start_date:
                continue
            if end_date and local_d > end_date:
                continue
            punch_map.setdefault((obj.employee_id, local_d), []).append(obj)
    else:
        for emp_id, punch_dt in qs.values_list("employee_id", "punch_time").order_by("punch_time"):
            local_d = timezone.localtime(punch_dt).date()
            if start_date and local_d < start_date:
                continue
            if end_date and local_d > end_date:
                continue
            punch_map.setdefault((emp_id, local_d), []).append(punch_dt)
    return punch_map


def run_auto_checkout_job(
    target_date: date | None = None,
    policy: AttendancePolicy | None = None,
    now_local: datetime | None = None,
    lookback_days: int = 3,
) -> dict:
    """
    Idempotent automatic checkout job.
    Applies AUTO checkout (default 18:00) for employees who checked in without
    a physical checkout once the configured auto_checkout_time has passed.
    Also recovers missed past dates within `lookback_days`.
    """
    policy = policy or AttendancePolicy.get_solo()
    now_dt = timezone.localtime(now_local) if now_local else timezone.localtime()
    today_d = target_date or now_dt.date()

    if not getattr(policy, "auto_checkout_enabled", True):
        return {"applied": 0, "skipped_disabled": True, "dates_checked": []}

    dates_to_check = (
        [target_date]
        if target_date is not None
        else [today_d - timedelta(days=d) for d in range(max(0, lookback_days) + 1)]
    )
    applied = 0
    touched_pks: list[int] = []

    for check_date in dates_to_check:
        open_records = list(
            AttendanceRecord.objects.select_related("employee", "department").filter(
                attendance_date=check_date,
                is_admin_overridden=False,
                missed_in_punch=False,
                verified_checkout=False,
            )
        )
        for rec in open_records:
            in_mins = parse_clock_minutes(rec.actual_in)
            if in_mins is None:
                continue
            # Already auto-checked out -> idempotent skip
            if rec.checkout_source == AttendanceRecord.CHECKOUT_AUTO:
                continue
            # Must lack valid physical checkout
            out_mins = parse_clock_minutes(rec.actual_out)
            if (
                not rec.missed_out_punch
                and not rec.is_system_entry_out
                and out_mins is not None
                and rec.checkout_source == AttendanceRecord.CHECKOUT_PHYSICAL
            ):
                continue

            rules, rv = resolve_effective_rules(rec.employee, check_date, policy)
            if not rules.auto_checkout_enabled:
                continue
            auto_mins = parse_clock_minutes(rules.auto_checkout_time)
            if auto_mins is None:
                auto_mins = 18 * 60

            # Wait until auto_checkout_time on today's date
            now_mins = now_dt.hour * 60 + now_dt.minute
            if check_date == now_dt.date() and now_mins < auto_mins:
                continue
            if auto_mins <= in_mins:
                continue

            est_minutes = auto_mins - in_mins
            auto_hh = auto_mins // 60
            auto_mm = auto_mins % 60
            auto_out_str = f"{auto_hh:02d}:{auto_mm:02d}:00"
            auto_ts = timezone.make_aware(datetime.combine(check_date, time(auto_hh, auto_mm)))

            rec.actual_out = auto_out_str
            rec.checkout_source = AttendanceRecord.CHECKOUT_AUTO
            rec.verified_checkout = False
            rec.auto_checkout_at = auto_ts
            rec.auto_checkout_reason = f"Missing physical checkout (Auto Checkout {rules.auto_checkout_time})"
            rec.is_system_entry_out = False
            rec.missed_out_punch = True
            rec.estimated_work_minutes = est_minutes
            rec.verified_work_minutes = 0
            rec.work_duration_minutes = est_minutes
            rec.total_duration_minutes = est_minutes
            rec.overtime_minutes = 0  # Auto checkout never creates overtime
            rec.is_half_day = False
            rec.half_day_reason = ""
            rec.status_code = (
                AttendanceRecord.STATUS_WEEKLY_OFF_PRESENT
                if rec.is_weekly_off
                else AttendanceRecord.STATUS_PRESENT
            )
            rec.detailed_status = f"Present (Auto Checkout @ {rules.auto_checkout_time})"
            rec.rule_version = rv or rec.rule_version
            rec.last_calculated_at = timezone.now()
            rec.sync_version = (rec.sync_version or 1) + 1
            rec.save()
            applied += 1
            touched_pks.append(rec.pk)

    return {"applied": applied, "touched_pks": touched_pks, "dates_checked": [str(d) for d in dates_to_check]}


def _snapshot_record(rec: AttendanceRecord) -> dict:
    return {
        "actual_in": rec.actual_in,
        "actual_out": rec.actual_out,
        "status_code": rec.status_code,
        "punctuality_status": rec.punctuality_status,
        "checkout_source": rec.checkout_source,
        "verified_checkout": rec.verified_checkout,
        "work_duration_minutes": rec.work_duration_minutes,
        "is_late": rec.is_late,
        "school_late_minutes": rec.school_late_minutes,
        "is_early_departure": rec.is_early_departure,
        "school_early_minutes": rec.school_early_minutes,
        "is_half_day": rec.is_half_day,
    }


def _recalc_queryset(
    start_date: date | None = None,
    end_date: date | None = None,
    employee_id: int | None = None,
    department_id: int | None = None,
    include_overridden: bool = False,
):
    qs = AttendanceRecord.objects.select_related("employee", "department").all()
    if start_date:
        qs = qs.filter(attendance_date__gte=start_date)
    if end_date:
        qs = qs.filter(attendance_date__lte=end_date)
    if employee_id:
        qs = qs.filter(employee_id=employee_id)
    if department_id:
        qs = qs.filter(department_id=department_id)
    if not include_overridden:
        qs = qs.filter(is_admin_overridden=False)
    return qs.order_by("attendance_date", "employee__full_name")


def preview_recalculation(
    policy: AttendancePolicy | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    employee_id: int | None = None,
    department_id: int | None = None,
    include_overridden: bool = False,
    rule_version: AttendanceRuleVersion | None = None,
    max_samples: int = 50,
) -> dict:
    """Dry-run attendance recalculation returning diff counts and sample changes."""
    policy = policy or AttendancePolicy.get_solo()
    qs = _recalc_queryset(start_date, end_date, employee_id, department_id, include_overridden)
    holiday_dates = set(Holiday.objects.values_list("holiday_date", flat=True))
    leave_map = {
        (lr.employee_id, lr.leave_date): lr
        for lr in LeaveRecord.objects.filter(status=LeaveRecord.STATUS_APPROVED)
    }
    emp_ids = [employee_id] if employee_id else None
    punch_map = build_raw_punch_map(start_date=start_date, end_date=end_date, employee_ids=emp_ids, include_objects=True)

    total_scanned = 0
    changed_count = 0
    samples: list[dict] = []

    for rec in qs.iterator():
        total_scanned += 1
        before = _snapshot_record(rec)
        was_overridden = rec.is_admin_overridden
        if include_overridden:
            rec.is_admin_overridden = False
        apply_policy_to_record(
            rec,
            policy,
            holiday_dates=holiday_dates,
            approved_leave=leave_map.get((rec.employee_id, rec.attendance_date)),
            raw_times=punch_map.get((rec.employee_id, rec.attendance_date)),
            rule_version_override=rule_version,
        )
        rec.is_admin_overridden = was_overridden
        after = _snapshot_record(rec)
        if before != after:
            changed_count += 1
            if len(samples) < max_samples:
                samples.append(
                    {
                        "id": rec.id,
                        "employee_code": rec.employee.employee_code,
                        "employee_name": rec.employee.full_name,
                        "attendance_date": rec.attendance_date.isoformat(),
                        "before": before,
                        "after": after,
                    }
                )

    return {
        "total_scanned": total_scanned,
        "changed_count": changed_count,
        "unchanged_count": total_scanned - changed_count,
        "samples": samples,
    }


def apply_recalculation(
    policy: AttendancePolicy | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    employee_id: int | None = None,
    department_id: int | None = None,
    include_overridden: bool = False,
    rule_version: AttendanceRuleVersion | None = None,
    actor=None,
    reason: str = "Administrator recalculation",
) -> dict:
    """Persist historical recalculation from RawPunchLog and write AttendanceCorrection history."""
    policy = policy or AttendancePolicy.get_solo()
    qs = list(_recalc_queryset(start_date, end_date, employee_id, department_id, include_overridden))
    holiday_dates = set(Holiday.objects.values_list("holiday_date", flat=True))
    leave_map = {
        (lr.employee_id, lr.leave_date): lr
        for lr in LeaveRecord.objects.filter(status=LeaveRecord.STATUS_APPROVED)
    }
    emp_ids = [employee_id] if employee_id else None
    punch_map = build_raw_punch_map(start_date=start_date, end_date=end_date, employee_ids=emp_ids, include_objects=True)

    changed_ids: list[int] = []
    with transaction.atomic():
        for rec in qs:
            before = _snapshot_record(rec)
            if include_overridden and rec.is_admin_overridden:
                rec.is_admin_overridden = False
            apply_policy_to_record(
                rec,
                policy,
                holiday_dates=holiday_dates,
                approved_leave=leave_map.get((rec.employee_id, rec.attendance_date)),
                raw_times=punch_map.get((rec.employee_id, rec.attendance_date)),
                rule_version_override=rule_version,
            )
            after = _snapshot_record(rec)
            if before != after:
                rec.sync_version = (rec.sync_version or 1) + 1
                rec.save()
                changed_ids.append(rec.id)
                AttendanceCorrection.objects.create(
                    attendance_record=rec,
                    correction_type=AttendanceCorrection.TYPE_RECALCULATION,
                    before_json=before,
                    after_json=after,
                    reason=reason[:255],
                    source="LOCAL",
                    actor=actor if (actor and getattr(actor, "is_authenticated", False)) else None,
                    actor_username=getattr(actor, "username", "system") or "system",
                )

    return {
        "total_scanned": len(qs),
        "updated_count": len(changed_ids),
        "updated_record_ids": changed_ids,
    }


def recalculate_records_for_policy(policy: AttendancePolicy) -> int:
    """Re-evaluate non-overridden AttendanceRecords using raw punches and current policy."""
    res = apply_recalculation(policy=policy, include_overridden=False, reason="Policy update recalculation")
    return res["updated_count"]
