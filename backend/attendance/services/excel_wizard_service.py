"""Structured Excel Import Wizard (templates, column mapping, validation, preview, commit, error report)."""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, time
from typing import Any

import openpyxl
import xlrd
from django.db import transaction
from django.utils import timezone
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from attendance.models import (
    AttendancePolicy,
    AttendanceRecord,
    Department,
    Employee,
    Holiday,
    LeaveRecord,
    Shift,
)
from attendance.services.cloud_sync_service import enqueue_entities
from attendance.services.rules_engine import apply_policy_to_record, parse_clock_minutes

IMPORT_SCHEMAS: dict[str, dict[str, Any]] = {
    "EMPLOYEES": {
        "label": "Employees",
        "required": ["employee_code", "full_name", "department"],
        "columns": [
            "employee_code",
            "full_name",
            "department",
            "device_code",
            "designation",
            "employment_type",
            "gender",
            "phone_number",
            "email",
            "status",
        ],
        "sample": ["105", "Ayesha Rahman", "Teaching", "105", "Teacher", "Permanent", "Female", "9847000000", "", "Working"],
    },
    "BIOMETRIC_MAP": {
        "label": "Employee Biometric ID Mapping",
        "required": ["employee_code", "device_code"],
        "columns": ["employee_code", "device_code", "full_name"],
        "sample": ["105", "105", "Ayesha Rahman"],
    },
    "ATTENDANCE": {
        "label": "Historical Attendance",
        "required": ["employee_code", "attendance_date", "status_code"],
        "columns": ["employee_code", "attendance_date", "actual_in", "actual_out", "status_code", "remarks"],
        "sample": ["2", "2026-12-10", "08:25", "14:05", "P", "Historical import"],
    },
    "HOLIDAYS": {
        "label": "Holidays",
        "required": ["holiday_date", "name"],
        "columns": ["holiday_date", "name", "holiday_type", "description"],
        "sample": ["2026-12-25", "Christmas", "Public Holiday", "School closed"],
    },
    "SHIFTS": {
        "label": "Shifts",
        "required": ["code", "name", "begin_time", "end_time"],
        "columns": ["code", "name", "begin_time", "end_time", "duration_minutes", "grace_minutes"],
        "sample": ["SCH", "School Regular", "08:30", "14:00", "330", "10"],
    },
    "LEAVES": {
        "label": "Leave Records",
        "required": ["employee_code", "leave_date", "leave_type"],
        "columns": ["employee_code", "leave_date", "leave_type", "duration_days", "reason", "status"],
        "sample": ["2", "2026-12-12", "CL", "1.0", "Personal leave", "APPROVED"],
    },
}


def _norm_col(val: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(val or "").strip().lower()).strip("_")


def _parse_date(val: Any) -> date | None:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    text = str(val or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d/%b/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _parse_time_str(val: Any) -> str | None:
    if isinstance(val, datetime):
        return val.strftime("%H:%M:%S")
    if isinstance(val, time):
        return val.strftime("%H:%M:%S")
    text = str(val or "").strip()
    if not text or text in {"-", "--", "00:00", "00:00:00"}:
        return ""
    m = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\s*(AM|PM))?$", text, re.IGNORECASE)
    if not m:
        return None
    hh, mm_v, ss_v, ampm = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0), (m.group(4) or "").upper()
    if ampm == "PM" and hh < 12:
        hh += 12
    elif ampm == "AM" and hh == 12:
        hh = 0
    if hh >= 24 or mm_v >= 60 or ss_v >= 60:
        return None
    return f"{hh:02d}:{mm_v:02d}:{ss_v:02d}"


def generate_import_template_excel(import_type: str) -> bytes:
    key = import_type.upper()
    if key not in IMPORT_SCHEMAS:
        raise ValueError(f"Unsupported import type '{import_type}'.")
    schema = IMPORT_SCHEMAS[key]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"{key} Template"

    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill(start_color="23466D", end_color="23466D", fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")

    ws.append(schema["columns"])
    for idx in range(1, len(schema["columns"]) + 1):
        c = ws.cell(row=1, column=idx)
        c.fill = header_fill
        c.font = header_font
        c.border = border
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(idx)].width = 20

    ws.append(schema["sample"])
    ws.row_dimensions[1].height = 24
    ws.row_dimensions[2].height = 20

    ws_help = wb.create_sheet("Instructions")
    ws_help.append(["Import Type", schema["label"]])
    ws_help.append(["Required Columns", ", ".join(schema["required"])])
    ws_help.append(["Date Formats", "YYYY-MM-DD, DD-MM-YYYY, or DD-MMM-YYYY"])
    ws_help.append(["Time Formats", "HH:MM or HH:MM:SS or hh:mm AM/PM"])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def parse_tabular_upload(file_bytes: bytes, filename: str) -> tuple[list[str], list[list[Any]]]:
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ".xlsx"
    if ext == ".csv":
        text = file_bytes.decode("utf-8-sig", errors="replace")
        rows = list(csv.reader(io.StringIO(text)))
    elif ext == ".xls":
        book = xlrd.open_workbook(file_contents=file_bytes)
        sheet = book.sheet_by_index(0)
        rows = []
        for r in range(sheet.nrows):
            row_vals = []
            for c in range(sheet.ncols):
                cell = sheet.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    row_vals.append(datetime(*xlrd.xldate_as_tuple(cell.value, book.datemode)[:6]).date())
                else:
                    row_vals.append(cell.value)
            rows.append(row_vals)
    else:
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
        ws = wb.active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()

    non_empty = [r for r in rows if any(c not in (None, "") for c in r)]
    if not non_empty:
        return [], []
    headers = [str(c or "").strip() or f"Col_{i+1}" for i, c in enumerate(non_empty[0])]
    return headers, non_empty[1:]


def suggest_column_mapping(import_type: str, headers: list[str]) -> dict[str, int | None]:
    schema = IMPORT_SCHEMAS[import_type.upper()]
    norm_headers = {_norm_col(h): idx for idx, h in enumerate(headers)}
    aliases = {
        "employee_code": ["employee_code", "emp_code", "emp_id", "code", "id"],
        "device_code": ["device_code", "biometric_id", "device_id", "user_code"],
        "full_name": ["full_name", "name", "teacher_name", "employee_name", "staff_name"],
        "department": ["department", "dept"],
        "attendance_date": ["attendance_date", "date"],
        "actual_in": ["actual_in", "in_time", "check_in", "checkin"],
        "actual_out": ["actual_out", "out_time", "check_out", "checkout"],
        "status_code": ["status_code", "status"],
        "holiday_date": ["holiday_date", "date"],
        "leave_date": ["leave_date", "date"],
        "begin_time": ["begin_time", "start_time"],
        "end_time": ["end_time", "stop_time"],
    }
    mapping: dict[str, int | None] = {}
    for col in schema["columns"]:
        idx = norm_headers.get(_norm_col(col))
        if idx is None:
            for alt in aliases.get(col, []):
                if alt in norm_headers:
                    idx = norm_headers[alt]
                    break
        mapping[col] = idx
    return mapping


def _extract_mapped_row(row: list[Any], mapping: dict[str, int | None]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for field, col_idx in mapping.items():
        if col_idx is not None and 0 <= col_idx < len(row):
            val = row[col_idx]
            if isinstance(val, float) and val.is_integer():
                val = int(val)
            out[field] = val.strip() if isinstance(val, str) else val
        else:
            out[field] = ""
    return out


def validate_wizard_rows(
    import_type: str,
    headers: list[str],
    raw_rows: list[list[Any]],
    column_mapping: dict[str, int | None] | None = None,
    overwrite_existing: bool = False,
) -> dict:
    itype = import_type.upper()
    if itype not in IMPORT_SCHEMAS:
        raise ValueError(f"Unsupported import type '{import_type}'.")
    schema = IMPORT_SCHEMAS[itype]
    mapping = column_mapping or suggest_column_mapping(itype, headers)

    emp_by_code = {e.employee_code: e for e in Employee.objects.select_related("department").all()}
    existing_att_keys = set(
        AttendanceRecord.objects.values_list("employee__employee_code", "attendance_date")
    )
    existing_hol_dates = set(Holiday.objects.values_list("holiday_date", flat=True))
    existing_leave_keys = set(
        LeaveRecord.objects.values_list("employee__employee_code", "leave_date")
    )

    seen_in_file: set[tuple] = set()
    valid_rows: list[dict] = []
    errors: list[dict] = []
    duplicate_count = 0

    for row_num, raw_row in enumerate(raw_rows, start=2):
        mapped = _extract_mapped_row(raw_row, mapping)
        row_errors: list[str] = []

        for req in schema["required"]:
            val = mapped.get(req)
            if val is None or str(val).strip() == "":
                row_errors.append(f"Missing required column '{req}'.")

        is_duplicate = False
        if not row_errors:
            if itype == "EMPLOYEES":
                code = str(mapped["employee_code"]).strip()
                key = ("EMP", code)
                if key in seen_in_file:
                    is_duplicate = True
                    row_errors.append(f"Duplicate employee_code '{code}' inside file.")
                seen_in_file.add(key)
            elif itype == "BIOMETRIC_MAP":
                code = str(mapped["employee_code"]).strip()
                if code not in emp_by_code:
                    row_errors.append(f"Unknown employee_code '{code}'.")
                key = ("BM", code)
                if key in seen_in_file:
                    is_duplicate = True
                    row_errors.append(f"Duplicate employee_code '{code}' inside file.")
                seen_in_file.add(key)
            elif itype == "ATTENDANCE":
                code = str(mapped["employee_code"]).strip()
                if code not in emp_by_code:
                    row_errors.append(f"Unknown employee_code '{code}'.")
                att_d = _parse_date(mapped.get("attendance_date"))
                if att_d is None:
                    row_errors.append(f"Invalid attendance_date '{mapped.get('attendance_date')}'.")
                in_s = _parse_time_str(mapped.get("actual_in"))
                out_s = _parse_time_str(mapped.get("actual_out"))
                if in_s is None:
                    row_errors.append(f"Invalid actual_in time '{mapped.get('actual_in')}'.")
                if out_s is None:
                    row_errors.append(f"Invalid actual_out time '{mapped.get('actual_out')}'.")
                if att_d is not None:
                    key = ("ATT", code, att_d)
                    if key in seen_in_file:
                        is_duplicate = True
                        row_errors.append(f"Duplicate attendance row in file for {code} on {att_d}.")
                    elif (code, att_d) in existing_att_keys and not overwrite_existing:
                        is_duplicate = True
                        row_errors.append(f"Attendance already exists for {code} on {att_d} (overwrite disabled).")
                    seen_in_file.add(key)
                    mapped["_parsed_date"] = att_d
                    mapped["_parsed_in"] = in_s or "00:00"
                    mapped["_parsed_out"] = out_s or "00:00"
            elif itype == "HOLIDAYS":
                hd = _parse_date(mapped.get("holiday_date"))
                if hd is None:
                    row_errors.append(f"Invalid holiday_date '{mapped.get('holiday_date')}'.")
                else:
                    if ("HOL", hd) in seen_in_file:
                        is_duplicate = True
                        row_errors.append(f"Duplicate holiday_date {hd} in file.")
                    elif hd in existing_hol_dates and not overwrite_existing:
                        is_duplicate = True
                        row_errors.append(f"Holiday already exists on {hd}.")
                    seen_in_file.add(("HOL", hd))
                    mapped["_parsed_date"] = hd
            elif itype == "SHIFTS":
                bt = _parse_time_str(mapped.get("begin_time"))
                et = _parse_time_str(mapped.get("end_time"))
                if not bt or not et:
                    row_errors.append("Invalid begin_time or end_time.")
                else:
                    mapped["_begin"] = bt[:5]
                    mapped["_end"] = et[:5]
            elif itype == "LEAVES":
                code = str(mapped["employee_code"]).strip()
                if code not in emp_by_code:
                    row_errors.append(f"Unknown employee_code '{code}'.")
                ld = _parse_date(mapped.get("leave_date"))
                if ld is None:
                    row_errors.append(f"Invalid leave_date '{mapped.get('leave_date')}'.")
                else:
                    if ("LV", code, ld) in seen_in_file:
                        is_duplicate = True
                        row_errors.append(f"Duplicate leave in file for {code} on {ld}.")
                    elif (code, ld) in existing_leave_keys and not overwrite_existing:
                        is_duplicate = True
                        row_errors.append(f"Leave already exists for {code} on {ld}.")
                    seen_in_file.add(("LV", code, ld))
                    mapped["_parsed_date"] = ld

        if is_duplicate:
            duplicate_count += 1
        if row_errors:
            errors.append(
                {
                    "row": row_num,
                    "messages": row_errors,
                    "data": {k: str(v) for k, v in mapped.items() if not k.startswith("_")},
                }
            )
        else:
            mapped["_row"] = row_num
            valid_rows.append(mapped)

    return {
        "import_type": itype,
        "headers": headers,
        "suggested_mapping": mapping,
        "schema": schema,
        "total_rows": len(raw_rows),
        "valid_count": len(valid_rows),
        "error_count": len(errors),
        "duplicate_count": duplicate_count,
        "preview_rows": [{k: (v.isoformat() if isinstance(v, date) else v) for k, v in r.items() if not k.startswith("_")} for r in valid_rows[:30]],
        "valid_rows_internal": valid_rows,
        "errors": errors,
    }


def commit_wizard_import(
    import_type: str,
    headers: list[str],
    raw_rows: list[list[Any]],
    column_mapping: dict[str, int | None] | None = None,
    overwrite_existing: bool = False,
) -> dict:
    """Validate and transactionally commit valid rows without silently overwriting attendance."""
    validation = validate_wizard_rows(
        import_type=import_type,
        headers=headers,
        raw_rows=raw_rows,
        column_mapping=column_mapping,
        overwrite_existing=overwrite_existing,
    )
    itype = validation["import_type"]
    valid_rows = validation["valid_rows_internal"]
    policy = AttendancePolicy.get_solo()

    created_count = 0
    updated_count = 0
    touched_ids: dict[str, list[int]] = {}

    with transaction.atomic():
        if itype == "EMPLOYEES":
            for r in valid_rows:
                dept_name = str(r["department"]).strip()
                dept, _ = Department.objects.get_or_create(
                    name=dept_name,
                    defaults={"short_name": dept_name[:50], "is_active": True},
                )
                code = str(r["employee_code"]).strip()
                emp, created = Employee.objects.update_or_create(
                    employee_code=code,
                    defaults={
                        "full_name": str(r["full_name"]).strip()[:150],
                        "department": dept,
                        "device_code": str(r.get("device_code") or code).strip()[:50],
                        "designation": str(r.get("designation") or "").strip()[:100],
                        "employment_type": str(r.get("employment_type") or "").strip()[:100],
                        "gender": str(r.get("gender") or "").strip()[:32],
                        "phone_number": str(r.get("phone_number") or "").strip()[:32],
                        "email": str(r.get("email") or "").strip(),
                        "status": str(r.get("status") or "Working").strip()[:50],
                        "is_active": True,
                    },
                )
                touched_ids.setdefault("DEPARTMENT", []).append(dept.id)
                touched_ids.setdefault("EMPLOYEE", []).append(emp.id)
                if created:
                    created_count += 1
                else:
                    updated_count += 1

        elif itype == "BIOMETRIC_MAP":
            for r in valid_rows:
                emp = Employee.objects.get(employee_code=str(r["employee_code"]).strip())
                emp.device_code = str(r["device_code"]).strip()[:50]
                emp.save(update_fields=["device_code", "updated_at"])
                touched_ids.setdefault("EMPLOYEE", []).append(emp.id)
                updated_count += 1

        elif itype == "ATTENDANCE":
            for r in valid_rows:
                emp = Employee.objects.select_related("department").get(
                    employee_code=str(r["employee_code"]).strip()
                )
                att_d = r["_parsed_date"]
                in_s = r["_parsed_in"]
                out_s = r["_parsed_out"]
                in_m = parse_clock_minutes(in_s)
                out_m = parse_clock_minutes(out_s)
                dur_m = max(0, out_m - in_m) if (in_m is not None and out_m is not None and out_m >= in_m) else 0
                status_val = str(r["status_code"]).strip()
                defaults = {
                    "department": emp.department,
                    "scheduled_in": policy.school_start_time,
                    "scheduled_out": policy.school_end_time,
                    "actual_in": in_s,
                    "actual_out": out_s,
                    "work_duration_minutes": dur_m,
                    "total_duration_minutes": dur_m,
                    "verified_work_minutes": dur_m if out_m is not None else 0,
                    "status_code": status_val,
                    "source_status_code": status_val,
                    "detailed_status": str(r.get("remarks") or "Excel Import")[:150],
                    "checkout_source": AttendanceRecord.CHECKOUT_PHYSICAL if out_m is not None else AttendanceRecord.CHECKOUT_NONE,
                    "verified_checkout": out_m is not None,
                    "source_type": AttendanceRecord.SOURCE_EXCEL,
                    "last_synced_at": timezone.now(),
                }
                rec, created = AttendanceRecord.objects.update_or_create(
                    employee=emp,
                    attendance_date=att_d,
                    defaults=defaults,
                )
                apply_policy_to_record(rec, policy)
                rec.save()
                touched_ids.setdefault("ATTENDANCE_RECORD", []).append(rec.id)
                if created:
                    created_count += 1
                else:
                    updated_count += 1

        elif itype == "HOLIDAYS":
            for r in valid_rows:
                h, created = Holiday.objects.update_or_create(
                    holiday_date=r["_parsed_date"],
                    defaults={
                        "name": str(r["name"]).strip()[:150],
                        "holiday_type": str(r.get("holiday_type") or "Public Holiday").strip()[:64],
                        "description": str(r.get("description") or "").strip()[:255],
                    },
                )
                touched_ids.setdefault("HOLIDAY", []).append(h.id)
                if created:
                    created_count += 1
                else:
                    updated_count += 1

        elif itype == "SHIFTS":
            for r in valid_rows:
                dur = int(r["duration_minutes"]) if str(r.get("duration_minutes") or "").isdigit() else 330
                grace = int(r["grace_minutes"]) if str(r.get("grace_minutes") or "").isdigit() else 10
                sh, created = Shift.objects.update_or_create(
                    code=str(r["code"]).strip()[:30],
                    defaults={
                        "name": str(r["name"]).strip()[:100],
                        "begin_time": r["_begin"],
                        "end_time": r["_end"],
                        "duration_minutes": dur,
                        "grace_minutes": grace,
                        "is_active": True,
                    },
                )
                touched_ids.setdefault("SHIFT", []).append(sh.id)
                if created:
                    created_count += 1
                else:
                    updated_count += 1

        elif itype == "LEAVES":
            for r in valid_rows:
                emp = Employee.objects.get(employee_code=str(r["employee_code"]).strip())
                try:
                    dur_days = float(r.get("duration_days") or 1.0)
                except (TypeError, ValueError):
                    dur_days = 1.0
                lr, created = LeaveRecord.objects.update_or_create(
                    employee=emp,
                    leave_date=r["_parsed_date"],
                    defaults={
                        "leave_type": str(r["leave_type"]).strip()[:32],
                        "duration_days": dur_days,
                        "reason": str(r.get("reason") or "").strip()[:255],
                        "status": str(r.get("status") or LeaveRecord.STATUS_APPROVED).strip()[:20],
                    },
                )
                touched_ids.setdefault("LEAVE_RECORD", []).append(lr.id)
                if created:
                    created_count += 1
                else:
                    updated_count += 1

    for etype, pks in touched_ids.items():
        enqueue_entities(etype, pks)

    return {
        "import_type": itype,
        "total_rows": validation["total_rows"],
        "created_count": created_count,
        "updated_count": updated_count,
        "skipped_count": validation["duplicate_count"],
        "error_count": validation["error_count"],
        "errors": validation["errors"],
    }


def generate_import_error_report_excel(errors: list[dict]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Import Errors"
    ws.append(["Row Number", "Error Messages", "Row Data"])
    header_fill = PatternFill(start_color="991B1B", end_color="991B1B", fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    for c_i in range(1, 4):
        c = ws.cell(row=1, column=c_i)
        c.fill = header_fill
        c.font = header_font
    for err in errors:
        ws.append(
            [
                err.get("row", ""),
                "; ".join(err.get("messages") or []),
                str(err.get("data") or ""),
            ]
        )
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 48
    ws.column_dimensions["C"].width = 55
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
