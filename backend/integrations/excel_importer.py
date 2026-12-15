"""Parser for eSSL Smart Office Suite DailyAttendance_DetailedReport (.xls / .xlsx).

Handles:
- Legacy BIFF8 .xls (via xlrd) and modern .xlsx (via openpyxl)
- Merged layout, blank spacer rows, repeated column header rows
- Date section headings ("Attendance Date-" -> DD-MMM-YYYY)
- Department headings ("Department:-" -> Non Teaching / Teaching)
- Preserving original employee codes and status codes (P, A, ½P, WO, WOP, ½P(WO), etc.)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl
import xlrd


@dataclass
class ParsedAttendanceRow:
    attendance_date: date
    department_name: str
    serial_no: int
    employee_code: str
    employee_name: str
    shift_code: str
    scheduled_in: str
    scheduled_out: str
    actual_in: str
    actual_out: str
    is_system_entry_out: bool
    work_duration_minutes: int
    overtime_minutes: int
    total_duration_minutes: int
    late_by_minutes: int
    early_going_minutes: int
    status_code: str
    punch_records: str


@dataclass
class ExcelParseResult:
    file_name: str
    school_name: str
    report_title: str
    date_range_text: str
    generated_on_text: str
    dates_found: list[date] = field(default_factory=list)
    departments_found: list[str] = field(default_factory=list)
    records: list[ParsedAttendanceRow] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def hhmm_to_minutes(value: Any) -> int:
    """Convert 'HH:MM' or 'HH:MM:SS' string to integer minutes; return 0 for empty/invalid."""
    if value is None:
        return 0
    text = str(value).strip()
    if not text or text in {"-", "--", "00:00", "0:00"}:
        return 0
    match = re.match(r"^(\d{1,3}):(\d{2})(?::(\d{2}))?$", text)
    if not match:
        return 0
    hours = int(match.group(1))
    mins = int(match.group(2))
    return hours * 60 + mins


def parse_report_date(value: Any) -> date | None:
    """Parse date strings like '08-Dec-2026', '2026-12-08', '08/12/2026'."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    for fmt in ("%d-%b-%Y", "%d/%b/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _clean_cell(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


def _load_sheet_rows(file_path: str | Path) -> list[list[str]]:
    path = Path(file_path)
    ext = path.suffix.lower()
    if ext == ".xls":
        book = xlrd.open_workbook(str(path), formatting_info=False)
        sheet = book.sheet_by_index(0)
        rows: list[list[str]] = []
        for r_idx in range(sheet.nrows):
            row_vals = []
            for c_idx in range(sheet.ncols):
                cell = sheet.cell(r_idx, c_idx)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    dt_tuple = xlrd.xldate_as_tuple(cell.value, book.datemode)
                    row_vals.append(datetime(*dt_tuple[:6]).strftime("%d-%b-%Y"))
                else:
                    row_vals.append(_clean_cell(cell.value))
            rows.append(row_vals)
        return rows
    if ext in {".xlsx", ".xlsm"}:
        wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
        ws = wb.active
        rows = [[_clean_cell(c) for c in row] for row in ws.iter_rows(values_only=True)]
        wb.close()
        return rows
    raise ValueError(f"Unsupported Excel extension '{ext}'. Supported: .xls, .xlsx, .xlsm")


def _find_first_non_empty(row: list[str], start_col: int = 0) -> tuple[int, str]:
    for idx in range(start_col, len(row)):
        if row[idx]:
            return idx, row[idx]
    return -1, ""


def _build_column_map(header_row: list[str]) -> dict[str, int]:
    """Map canonical Smart Office column headers to 0-based column indexes."""
    normalized_targets = {
        "s.no": "sno",
        "employee code": "emp_code",
        "employee name": "emp_name",
        "shift": "shift",
        "s. intime": "s_in",
        "s. outtime": "s_out",
        "a. intime": "a_in",
        "a.outtime": "a_out",
        "a. outtime": "a_out",
        "work duration": "work_dur",
        "ot": "ot",
        "t duration": "t_dur",
        "lateby": "late_by",
        "late by": "late_by",
        "earlygoing by": "early_by",
        "early going by": "early_by",
        "status": "status",
        "punch records": "punch_records",
    }
    col_map: dict[str, int] = {}
    for idx, raw_val in enumerate(header_row):
        key = re.sub(r"\s+", " ", raw_val.strip().lower())
        if key in normalized_targets:
            col_map[normalized_targets[key]] = idx
    return col_map


def parse_detailed_attendance_excel(file_path: str | Path) -> ExcelParseResult:
    """Parse Smart Office DailyAttendance_DetailedReport (.xls or .xlsx) safely."""
    path = Path(file_path)
    rows = _load_sheet_rows(path)

    result = ExcelParseResult(
        file_name=path.name,
        school_name="",
        report_title="",
        date_range_text="",
        generated_on_text="",
    )

    current_date: date | None = None
    current_department: str = ""
    col_map: dict[str, int] = {}

    for row_idx, row in enumerate(rows, start=1):
        non_empty = [(idx, val) for idx, val in enumerate(row) if val]
        if not non_empty:
            continue

        joined_lower = " ".join(val.lower() for _, val in non_empty)

        # Capture top-of-sheet report metadata before first date section
        if current_date is None:
            if "daily detailed attendance report" in joined_lower:
                result.report_title = non_empty[0][1]
                continue
            if "generated on:" in joined_lower:
                result.generated_on_text = non_empty[0][1]
                continue
            if " to " in joined_lower and re.search(r"\d{2}-[A-Za-z]{3}-\d{4}", non_empty[0][1]):
                result.date_range_text = non_empty[0][1]
                continue

        # Detect Attendance Date heading
        date_marker_idx = next(
            (idx for idx, val in non_empty if val.lower().startswith("attendance date")),
            None,
        )
        if date_marker_idx is not None:
            _, val_after = _find_first_non_empty(row, date_marker_idx + 1)
            parsed_d = parse_report_date(val_after)
            if parsed_d is None:
                result.warnings.append(f"Row {row_idx}: could not parse Attendance Date '{val_after}'.")
            else:
                current_date = parsed_d
                if parsed_d not in result.dates_found:
                    result.dates_found.append(parsed_d)
            continue

        # Detect Department heading
        dept_marker_idx = next(
            (idx for idx, val in non_empty if val.lower().startswith("department:")),
            None,
        )
        if dept_marker_idx is not None:
            _, dept_val = _find_first_non_empty(row, dept_marker_idx + 1)
            current_department = dept_val or "General"
            if current_department not in result.departments_found:
                result.departments_found.append(current_department)
            continue

        # Detect repeated column header row
        if any(val.lower() == "employee code" for _, val in non_empty):
            col_map = _build_column_map(row)
            continue

        # Capture school title on early header rows if not yet captured
        if current_date is None and not result.school_name and len(non_empty) == 1:
            result.school_name = non_empty[0][1]
            continue

        # Data row validation: must have active date, department, column map, and integer S.No
        if current_date is None or not col_map:
            continue

        sno_idx = col_map.get("sno", 1)
        sno_text = row[sno_idx] if sno_idx < len(row) else ""
        if not re.fullmatch(r"\d+", sno_text):
            continue

        def get_col(key: str) -> str:
            idx = col_map.get(key)
            if idx is None or idx >= len(row):
                return ""
            return row[idx].strip()

        emp_code = get_col("emp_code")
        emp_name = get_col("emp_name")
        if not emp_code or not emp_name:
            result.warnings.append(f"Row {row_idx}: skipped row with missing Employee Code or Name.")
            continue

        actual_out = get_col("a_out")
        is_se = "(SE)" in actual_out.upper()

        result.records.append(
            ParsedAttendanceRow(
                attendance_date=current_date,
                department_name=current_department or "Teaching",
                serial_no=int(sno_text),
                employee_code=emp_code,
                employee_name=emp_name,
                shift_code=get_col("shift") or "NA",
                scheduled_in=get_col("s_in") or "00:00",
                scheduled_out=get_col("s_out") or "00:00",
                actual_in=get_col("a_in") or "00:00",
                actual_out=actual_out or "00:00",
                is_system_entry_out=is_se,
                work_duration_minutes=hhmm_to_minutes(get_col("work_dur")),
                overtime_minutes=hhmm_to_minutes(get_col("ot")),
                total_duration_minutes=hhmm_to_minutes(get_col("t_dur")),
                late_by_minutes=hhmm_to_minutes(get_col("late_by")),
                early_going_minutes=hhmm_to_minutes(get_col("early_by")),
                status_code=get_col("status") or "A",
                punch_records=get_col("punch_records"),
            )
        )

    return result
