"""Professional Excel, Monthly Register, PDF, and CSV report generators."""

from __future__ import annotations

import calendar
import csv
import io
import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Iterable

import openpyxl
from django.conf import settings
from django.utils import timezone
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from attendance.models import (
    AttendancePolicy,
    AttendanceRecord,
    Employee,
    Holiday,
    LeaveRecord,
    RawPunchLog,
)

STATUS_LABELS = {
    "P": "Present",
    "WOP": "Present (WO)",
    "A": "Absent",
    "½P": "Half Day",
    "½P(WO)": "Half Day (WO)",
    "WO": "Weekly Off",
    "HO": "Holiday",
    "L": "On Leave",
}

HEADERS = [
    "S.No",
    "Employee ID",
    "Teacher Name",
    "Department",
    "Attendance Date",
    "Check-in Time",
    "Checkout Time",
    "Working Hours",
    "Late (Min)",
    "Attendance Status",
    "Checkout Source",
    "Remarks",
]

NAVY_HEADER_HEX = "23466D"
BORDER_GREY_HEX = "CBD5E1"

PALETTE = {
    "PRESENT": ("DCFCE7", "166534"),
    "LATE": ("FEF3C7", "92400E"),
    "HALF_DAY": ("FFEDD5", "9A3412"),
    "ABSENT": ("FEE2E2", "991B1B"),
    "AUTO_OUT": ("DBEAFE", "1E40AF"),
    "LEAVE": ("F3E8FF", "6B21A8"),
    "HOLIDAY": ("F1F5F9", "475569"),
    "ZEBRA": ("F8FAFC", "0F172A"),
}


def _thin_border(color: str = BORDER_GREY_HEX) -> Border:
    side = Side(style="thin", color=color)
    return Border(left=side, right=side, top=side, bottom=side)


def _find_logo_path() -> Path | None:
    root = Path(getattr(settings, "PROJECT_ROOT", Path(__file__).resolve().parent.parent.parent.parent))
    candidates = [
        root / "frontend" / "public" / "icons" / "icon-192.png",
        root / "frontend" / "dist" / "icons" / "icon-192.png",
        root / "assets" / "logo.png",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def _attach_logo(ws, cell_anchor: str = "A1", size_px: int = 52) -> None:
    logo_path = _find_logo_path()
    if not logo_path:
        return
    try:
        img = XLImage(str(logo_path))
        img.width = size_px
        img.height = size_px
        ws.add_image(img, cell_anchor)
    except Exception:
        pass


def format_duration_human(mins: int) -> str:
    if not mins or mins <= 0:
        return "-"
    h, m = divmod(int(mins), 60)
    if h == 0:
        return f"{m}m"
    return f"{h}h {m:02d}m"


def format_clock_12h(time_str: str | None) -> str:
    if not time_str:
        return "-"
    cleaned = re.sub(r"\(.*?\)", "", str(time_str)).strip()
    if not cleaned or cleaned in {"00:00", "00:00:00", "0:00", "--"}:
        return "-"
    match = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", cleaned)
    if not match:
        return cleaned
    hh = int(match.group(1))
    mm_str = match.group(2)
    if hh >= 24:
        return cleaned
    suffix = "PM" if hh >= 12 else "AM"
    hh_12 = hh % 12 or 12
    return f"{hh_12:02d}:{mm_str} {suffix}"


def _parse_time_obj(time_str: str | None) -> time | None:
    if not time_str:
        return None
    cleaned = re.sub(r"\(.*?\)", "", str(time_str)).strip()
    if not cleaned or cleaned in {"00:00", "00:00:00", "0:00", "--"}:
        return None
    m = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", cleaned)
    if not m:
        return None
    hh, mm_v, ss_v = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if hh >= 24 or mm_v >= 60 or ss_v >= 60:
        return None
    return time(hh, mm_v, ss_v)


def format_status_label(rec: AttendanceRecord) -> str:
    label = STATUS_LABELS.get(rec.status_code, rec.status_code)
    if rec.status_code in {"P", "WOP"}:
        if rec.checkout_source == AttendanceRecord.CHECKOUT_AUTO:
            return f"{label} (Auto Out)"
        if rec.missed_out_punch:
            return f"{label} (Missing Out)"
        if rec.is_late and (rec.school_late_minutes or rec.late_by_minutes):
            mins = rec.school_late_minutes or rec.late_by_minutes
            return f"{label} (Late +{mins}m)"
    return label


def compute_summary_stats(records: list[AttendanceRecord]) -> dict[str, object]:
    total = len(records)
    present = sum(1 for r in records if r.status_code in ("P", "WOP"))
    absent = sum(1 for r in records if r.status_code == "A")
    half_day = sum(1 for r in records if r.status_code in ("½P", "½P(WO)"))
    late = sum(1 for r in records if r.is_late)
    weekly_off = sum(1 for r in records if r.status_code == "WO")
    auto_out = sum(1 for r in records if r.checkout_source == AttendanceRecord.CHECKOUT_AUTO)
    den = present + absent + half_day
    pct = round(((present + 0.5 * half_day) / den) * 100, 1) if den > 0 else 0.0
    return {
        "total": total,
        "present": present,
        "absent": absent,
        "half_day": half_day,
        "late": late,
        "weekly_off": weekly_off,
        "auto_out": auto_out,
        "percentage": pct,
    }


def build_report_rows(records: Iterable[AttendanceRecord]) -> list[tuple[list[str], str]]:
    """Build CSV/PDF friendly rows matching 12-column schema."""
    rows: list[tuple[list[str], str]] = []
    for idx, rec in enumerate(records, start=1):
        out_label = "-" if rec.is_system_entry_out or rec.missed_out_punch and rec.checkout_source != AttendanceRecord.CHECKOUT_AUTO else format_clock_12h(rec.actual_out)
        if rec.checkout_source == AttendanceRecord.CHECKOUT_AUTO:
            out_label = f"{format_clock_12h(rec.actual_out)} (AUTO)"
        late_val = str(rec.school_late_minutes or rec.late_by_minutes or 0)
        rows.append(
            (
                [
                    str(idx),
                    rec.employee.employee_code,
                    rec.employee.full_name,
                    rec.department.name,
                    rec.attendance_date.strftime("%d-%b-%Y"),
                    format_clock_12h(rec.actual_in),
                    out_label,
                    format_duration_human(rec.work_duration_minutes),
                    late_val,
                    format_status_label(rec),
                    rec.checkout_source or "NONE",
                    rec.detailed_status or rec.override_reason or "-",
                ],
                rec.status_code,
            )
        )
    return rows


def _configure_print_setup(
    ws,
    orientation: str = "landscape",
    repeat_row: int = 6,
) -> None:
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = (
        ws.ORIENTATION_PORTRAIT
        if str(orientation).lower() == "portrait"
        else ws.ORIENTATION_LANDSCAPE
    )
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_margins.left = 0.35
    ws.page_margins.right = 0.35
    ws.page_margins.top = 0.45
    ws.page_margins.bottom = 0.45
    ws.page_margins.header = 0.2
    ws.page_margins.footer = 0.25
    ws.print_title_rows = f"{repeat_row}:{repeat_row}"
    ws.oddFooter.right.text = "Page &P of &N"
    ws.oddFooter.left.text = "Irshad English School - Official Attendance Register"


def _add_signature_block(ws, start_row: int) -> None:
    ws.cell(row=start_row, column=2, value="Prepared By (Administrator)").font = Font(
        name="Calibri", size=10, bold=True, color="334155"
    )
    ws.cell(row=start_row, column=9, value="Verified & Approved By (Principal)").font = Font(
        name="Calibri", size=10, bold=True, color="334155"
    )
    ws.cell(row=start_row + 2, column=2, value="____________________________").font = Font(
        name="Calibri", size=10, color="64748B"
    )
    ws.cell(row=start_row + 2, column=9, value="____________________________").font = Font(
        name="Calibri", size=10, color="64748B"
    )
    ws.cell(row=start_row + 3, column=2, value="Date: __________________").font = Font(
        name="Calibri", size=9, color="64748B"
    )
    ws.cell(row=start_row + 3, column=9, value="School Seal & Date").font = Font(
        name="Calibri", size=9, color="64748B"
    )


def _palette_fill_font(key: str, monochrome: bool = False) -> tuple[PatternFill, Font]:
    if monochrome:
        shade = "F1F5F9" if key in {"HOLIDAY", "ABSENT", "HALF_DAY"} else "FFFFFF"
        return (
            PatternFill(start_color=shade, end_color=shade, fill_type="solid"),
            Font(name="Calibri", size=10, bold=(key in {"ABSENT", "HALF_DAY"}), color="0F172A"),
        )
    bg, fg = PALETTE[key]
    return (
        PatternFill(start_color=bg, end_color=bg, fill_type="solid"),
        Font(name="Calibri", size=10, bold=True, color=fg),
    )


def _build_staff_summary_sheet(wb: openpyxl.Workbook, records: list[AttendanceRecord], monochrome: bool) -> None:
    ws = wb.create_sheet("Staff Summary")
    border = _thin_border()

    by_emp: dict[tuple[str, str, str], list[AttendanceRecord]] = defaultdict(list)
    for rec in records:
        by_emp[(rec.employee.employee_code, rec.employee.full_name, rec.department.name)].append(rec)

    headers = ["S.No", "Employee ID", "Teacher Name", "Department", "Present", "Half Day", "Absent", "Late", "Auto Out", "Verified Hours", "Attendance %"]
    ws.merge_cells("A1:K1")
    ws["A1"] = "Staff-wise Attendance Summary"
    ws["A1"].font = Font(name="Calibri", size=13, bold=True, color=NAVY_HEADER_HEX)
    ws.row_dimensions[1].height = 24

    ws.append([])
    ws.append(headers)
    header_row = 3
    ws.row_dimensions[header_row].height = 24
    h_fill = PatternFill(
        start_color="334155" if monochrome else NAVY_HEADER_HEX,
        end_color="334155" if monochrome else NAVY_HEADER_HEX,
        fill_type="solid",
    )
    h_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    for col_idx in range(1, len(headers) + 1):
        c = ws.cell(row=header_row, column=col_idx)
        c.fill = h_fill
        c.font = h_font
        c.border = border
        c.alignment = Alignment(horizontal="center", vertical="center")

    sorted_staff = sorted(by_emp.items(), key=lambda kv: (kv[0][2], kv[0][1]))
    for idx, ((code, name, dept), emp_recs) in enumerate(sorted_staff, start=1):
        stats = compute_summary_stats(emp_recs)
        verified_mins = sum(
            (r.verified_work_minutes or (r.work_duration_minutes if r.checkout_source != AttendanceRecord.CHECKOUT_AUTO else 0))
            for r in emp_recs
        )
        r_idx = ws.max_row + 1
        ws.append(
            [
                idx,
                code,
                name,
                dept,
                stats["present"],
                stats["half_day"],
                stats["absent"],
                stats["late"],
                stats["auto_out"],
                verified_mins / 1440.0,
                stats["percentage"] / 100.0,
            ]
        )
        ws.row_dimensions[r_idx].height = 20
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=col_idx)
            cell.border = border
            cell.font = Font(name="Calibri", size=10, color="0F172A")
            cell.alignment = Alignment(horizontal="left" if col_idx in (3, 4) else "center", vertical="center")
            if col_idx == 10:
                cell.number_format = "[h]:mm"
            elif col_idx == 11:
                cell.number_format = "0.0%"

    ws.freeze_panes = "A4"
    widths = [7, 13, 26, 16, 10, 10, 10, 9, 10, 14, 14]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    _configure_print_setup(ws, orientation="landscape", repeat_row=3)


def export_attendance_excel(
    records: Iterable[AttendanceRecord],
    title: str = "Daily Attendance Report",
    subtitle: str = "",
    color_mode: str | None = None,
    orientation: str = "landscape",
    time_format: str = "12h",
) -> bytes:
    """Generate a professionally formatted A4 Excel report with formulas, dates, times, and signatures."""
    rec_list = list(records)
    policy = AttendancePolicy.get_solo()
    effective_color_mode = (color_mode or getattr(policy, "report_color_mode", "STATUS_CELL") or "STATUS_CELL").upper()
    monochrome = effective_color_mode == "MONOCHROME"
    full_row_mode = effective_color_mode == "FULL_ROW"

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Attendance Report"
    border = _thin_border()

    _attach_logo(ws, "A1", size_px=54)

    # Banner & metadata (Rows 1..4)
    ws.merge_cells("B1:L1")
    ws["B1"] = policy.school_name
    ws["B1"].font = Font(name="Calibri", size=16, bold=True, color="0F172A" if monochrome else NAVY_HEADER_HEX)
    ws["B1"].alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 24

    ws.merge_cells("B2:L2")
    dates = sorted({r.attendance_date for r in rec_list})
    range_str = f"{dates[0].strftime('%d-%b-%Y')} to {dates[-1].strftime('%d-%b-%Y')}" if dates else "No records"
    ws["B2"] = f"{title} {f'— {subtitle}' if subtitle else ''} | Period: {range_str}"
    ws["B2"].font = Font(name="Calibri", size=11, bold=True, color="334155")
    ws.row_dimensions[2].height = 19

    ws.merge_cells("B3:L3")
    ws["B3"] = (
        f"School Working Hours: {format_clock_12h(policy.school_start_time)} – {format_clock_12h(policy.school_end_time)} "
        f"| Generated: {timezone.localtime().strftime('%d-%b-%Y %I:%M %p')}"
    )
    ws["B3"].font = Font(name="Calibri", size=9.5, color="475569")
    ws.row_dimensions[3].height = 18

    # Row 4: Dynamic Summary Formula Strip (updated after data rows written)
    ws.row_dimensions[4].height = 22
    ws.row_dimensions[5].height = 8

    # Row 6: Table Header
    header_row = 6
    header_fill = PatternFill(
        start_color="1E293B" if monochrome else NAVY_HEADER_HEX,
        end_color="1E293B" if monochrome else NAVY_HEADER_HEX,
        fill_type="solid",
    )
    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    for col_idx, heading in enumerate(HEADERS, start=1):
        c = ws.cell(row=header_row, column=col_idx, value=heading)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border
    ws.row_dimensions[header_row].height = 26

    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    data_start = header_row + 1
    time_fmt = "hh:mm" if time_format == "24h" else "hh:mm AM/PM"

    for idx, rec in enumerate(rec_list, start=1):
        r_idx = data_start + idx - 1
        in_time_obj = _parse_time_obj(rec.actual_in)
        is_se_missing = rec.is_system_entry_out or (rec.missed_out_punch and rec.checkout_source != AttendanceRecord.CHECKOUT_AUTO)
        out_time_obj = None if is_se_missing else _parse_time_obj(rec.actual_out)
        work_days_fraction = (rec.work_duration_minutes / 1440.0) if rec.work_duration_minutes > 0 else 0.0
        late_val = int(rec.school_late_minutes or rec.late_by_minutes or 0)
        remarks = rec.detailed_status or rec.override_reason or ("Auto Checkout @ " + policy.auto_checkout_time if rec.checkout_source == AttendanceRecord.CHECKOUT_AUTO else "")

        values = [
            idx,
            rec.employee.employee_code,
            rec.employee.full_name,
            rec.department.name,
            rec.attendance_date,
            in_time_obj if in_time_obj is not None else "-",
            out_time_obj if out_time_obj is not None else "-",
            work_days_fraction if rec.work_duration_minutes > 0 else 0.0,
            late_val,
            format_status_label(rec),
            rec.checkout_source or "NONE",
            remarks or "-",
        ]
        for col_idx, val in enumerate(values, start=1):
            cell = ws.cell(row=r_idx, column=col_idx, value=val)
            cell.border = border
            cell.font = Font(name="Calibri", size=10, color="0F172A")
            cell.alignment = Alignment(
                horizontal="left" if col_idx in (3, 4, 12) else "center",
                vertical="center",
            )
            if r_idx % 2 == 0 and not full_row_mode:
                cell.fill = zebra_fill
            if col_idx == 5:
                cell.number_format = "dd-mmm-yyyy"
            elif col_idx in (6, 7) and isinstance(val, time):
                cell.number_format = time_fmt
            elif col_idx == 8:
                cell.number_format = "[h]:mm"

        ws.row_dimensions[r_idx].height = 20

        # Determine semantic row/cell color
        status_key = None
        if rec.status_code in {"P", "WOP"}:
            status_key = "PRESENT"
        elif rec.status_code in {"½P", "½P(WO)"}:
            status_key = "HALF_DAY"
        elif rec.status_code == "A":
            status_key = "ABSENT"
        elif rec.status_code == "L":
            status_key = "LEAVE"
        elif rec.status_code in {"HO", "WO"}:
            status_key = "HOLIDAY"

        if status_key:
            s_fill, s_font = _palette_fill_font(status_key, monochrome=monochrome)
            if full_row_mode:
                for col_idx in range(1, len(HEADERS) + 1):
                    ws.cell(row=r_idx, column=col_idx).fill = s_fill
                ws.cell(row=r_idx, column=10).font = s_font
            else:
                st_cell = ws.cell(row=r_idx, column=10)
                st_cell.fill = s_fill
                st_cell.font = s_font

        # Highlight late check-in separately (amber FEF3C7) without overriding Present status
        if rec.is_late and rec.status_code in {"P", "WOP"}:
            l_fill, l_font = _palette_fill_font("LATE", monochrome=monochrome)
            for c_i in (6, 9):
                ws.cell(row=r_idx, column=c_i).fill = l_fill
                ws.cell(row=r_idx, column=c_i).font = l_font

        # Highlight automatic checkout separately (blue DBEAFE)
        if rec.checkout_source == AttendanceRecord.CHECKOUT_AUTO:
            a_fill, a_font = _palette_fill_font("AUTO_OUT", monochrome=monochrome)
            for c_i in (7, 11):
                ws.cell(row=r_idx, column=c_i).fill = a_fill
                ws.cell(row=r_idx, column=c_i).font = a_font

    data_end = max(data_start, ws.max_row)
    has_rows = len(rec_list) > 0

    # Row 4: Live Excel summary formulas
    if has_rows:
        summary_formulas = [
            (2, "Total Records:", None),
            (3, f"=COUNTA(B{data_start}:B{data_end})", None),
            (4, "Present:", f'=COUNTIF(J{data_start}:J{data_end},"Present*")'),
            (6, "Half Day:", f'=COUNTIF(J{data_start}:J{data_end},"Half Day*")'),
            (8, "Absent:", f'=COUNTIF(J{data_start}:J{data_end},"Absent*")'),
            (10, "Auto Out:", f'=COUNTIF(K{data_start}:K{data_end},"AUTO")'),
        ]
        summary_fill = PatternFill(start_color="EFF6FF" if not monochrome else "F1F5F9", end_color="EFF6FF" if not monochrome else "F1F5F9", fill_type="solid")
        for col_i in range(2, 13):
            c = ws.cell(row=4, column=col_i)
            c.fill = summary_fill
            c.border = border
        ws.cell(row=4, column=2, value="Summary Total:").font = Font(name="Calibri", size=10, bold=True)
        ws.cell(row=4, column=3, value=f"=COUNTA(B{data_start}:B{data_end})").font = Font(name="Calibri", size=10, bold=True)
        ws.cell(row=4, column=4, value="Present:").font = Font(name="Calibri", size=10, bold=True)
        ws.cell(row=4, column=5, value=f'=COUNTIF(J{data_start}:J{data_end},"Present*")').font = Font(name="Calibri", size=10, bold=True, color="166534")
        ws.cell(row=4, column=6, value="Late (>0m):").font = Font(name="Calibri", size=10, bold=True)
        ws.cell(row=4, column=7, value=f'=COUNTIF(I{data_start}:I{data_end},">0")').font = Font(name="Calibri", size=10, bold=True, color="92400E")
        ws.cell(row=4, column=8, value="Half Day:").font = Font(name="Calibri", size=10, bold=True)
        ws.cell(row=4, column=9, value=f'=COUNTIF(J{data_start}:J{data_end},"Half Day*")').font = Font(name="Calibri", size=10, bold=True, color="9A3412")
        ws.cell(row=4, column=10, value="Absent:").font = Font(name="Calibri", size=10, bold=True)
        ws.cell(row=4, column=11, value=f'=COUNTIF(J{data_start}:J{data_end},"Absent*")').font = Font(name="Calibri", size=10, bold=True, color="991B1B")
        ws.cell(row=4, column=12, value=f'=SUM(H{data_start}:H{data_end})').number_format = "[h]:mm"
        ws.cell(row=4, column=12).font = Font(name="Calibri", size=10, bold=True)

    ws.freeze_panes = f"A{data_start}"
    if has_rows:
        ws.auto_filter.ref = f"A{header_row}:L{data_end}"

    # Signature fields cleanly below data
    _add_signature_block(ws, data_end + 3)

    # Auto-adjust column widths cleanly with sensible min/max bounds
    base_widths = [7, 13, 24, 16, 15, 13, 13, 14, 11, 22, 16, 30]
    for col_idx, min_w in enumerate(base_widths, start=1):
        max_len = min_w
        if has_rows:
            for r in range(data_start, min(data_end + 1, data_start + 250)):
                val = ws.cell(row=r, column=col_idx).value
                if val is not None and not isinstance(val, (date, time, float)):
                    max_len = max(max_len, min(42, len(str(val)) + 3))
        ws.column_dimensions[get_column_letter(col_idx)].width = max_len

    _configure_print_setup(ws, orientation=orientation, repeat_row=header_row)
    _build_staff_summary_sheet(wb, rec_list, monochrome=monochrome)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _register_day_code(rec: AttendanceRecord | None, is_hol: bool, is_wo: bool) -> str:
    if rec is None:
        if is_hol:
            return "H"
        return "WO" if is_wo else ""
    sc = rec.status_code
    if sc == AttendanceRecord.STATUS_HOLIDAY or rec.is_holiday:
        return "H"
    if sc == AttendanceRecord.STATUS_LEAVE or rec.is_on_leave:
        return "LV"
    if sc == AttendanceRecord.STATUS_ABSENT:
        return "A"
    if sc in {AttendanceRecord.STATUS_HALF_DAY, AttendanceRecord.STATUS_HALF_WEEKLY_OFF}:
        return "HD"
    if sc == AttendanceRecord.STATUS_WEEKLY_OFF:
        return "WO"
    if rec.checkout_source == AttendanceRecord.CHECKOUT_AUTO:
        return "AO"
    if rec.missed_out_punch and rec.checkout_source == AttendanceRecord.CHECKOUT_NONE:
        return "MP"
    if rec.is_late:
        return "L"
    return "P"


def export_monthly_register_excel(
    year: int,
    month: int,
    department_id: int | None = None,
    color_mode: str | None = None,
    orientation: str = "landscape",
) -> bytes:
    """Create Monthly Excel Attendance Register (P/L/A/HD/LV/H/WO/AO/MP + formulas + 4 sheets)."""
    policy = AttendancePolicy.get_solo()
    effective_color_mode = (color_mode or getattr(policy, "report_color_mode", "STATUS_CELL") or "STATUS_CELL").upper()
    monochrome = effective_color_mode == "MONOCHROME"
    border = _thin_border()

    days_in_month = calendar.monthrange(year, month)[1]
    start_d = date(year, month, 1)
    end_d = date(year, month, days_in_month)
    month_label = start_d.strftime("%B %Y")

    emp_qs = Employee.objects.select_related("department").filter(is_active=True)
    if department_id:
        emp_qs = emp_qs.filter(department_id=department_id)
    employees = list(emp_qs.order_by("department__name", "full_name"))

    rec_map: dict[tuple[int, date], AttendanceRecord] = {}
    rec_qs = AttendanceRecord.objects.filter(
        attendance_date__gte=start_d,
        attendance_date__lte=end_d,
        employee__in=employees,
    )
    for rec in rec_qs:
        rec_map[(rec.employee_id, rec.attendance_date)] = rec

    holiday_dates = set(
        Holiday.objects.filter(holiday_date__gte=start_d, holiday_date__lte=end_d).values_list(
            "holiday_date", flat=True
        )
    )
    wo_days = {d.strip().lower() for d in (policy.weekly_off_days or "").split(",") if d.strip()}

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Monthly Register"
    _attach_logo(ws, "A1", size_px=50)

    ws.merge_cells("B1:P1")
    ws["B1"] = f"{policy.school_name} — Monthly Attendance Register ({month_label})"
    ws["B1"].font = Font(name="Calibri", size=14, bold=True, color=NAVY_HEADER_HEX if not monochrome else "0F172A")
    ws.row_dimensions[1].height = 24

    ws.merge_cells("B2:P2")
    ws["B2"] = (
        f"Legend: P=Present | L=Late (Present) | A=Absent | HD=Half Day | LV=Leave | "
        f"H=Holiday | WO=Weekly Off | AO=Auto Checkout | MP=Missing Punch"
    )
    ws["B2"].font = Font(name="Calibri", size=9.5, bold=True, color="334155")
    ws.row_dimensions[2].height = 18

    # Legend color swatch strip on row 3
    legend_codes = [
        ("P", "PRESENT"),
        ("L", "LATE"),
        ("A", "ABSENT"),
        ("HD", "HALF_DAY"),
        ("LV", "LEAVE"),
        ("H", "HOLIDAY"),
        ("WO", "HOLIDAY"),
        ("AO", "AUTO_OUT"),
        ("MP", "LATE"),
    ]
    for idx, (code, pkey) in enumerate(legend_codes, start=2):
        c = ws.cell(row=3, column=idx, value=code)
        fill, font = _palette_fill_font(pkey, monochrome=monochrome)
        c.fill = fill
        c.font = font
        c.border = border
        c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[3].height = 18

    # Header row 5
    header_row = 5
    fixed_cols = ["S.No", "Emp ID", "Teacher Name", "Department"]
    day_cols = [str(d) for d in range(1, days_in_month + 1)]
    total_cols = ["Present", "Late", "Half Day", "Absent", "Leave", "Auto Out", "Work Hrs"]
    all_headers = fixed_cols + day_cols + total_cols

    h_fill = PatternFill(start_color=NAVY_HEADER_HEX if not monochrome else "1E293B", end_color=NAVY_HEADER_HEX if not monochrome else "1E293B", fill_type="solid")
    h_font = Font(name="Calibri", size=9.5, bold=True, color="FFFFFF")
    for c_i, text in enumerate(all_headers, start=1):
        c = ws.cell(row=header_row, column=c_i, value=text)
        c.fill = h_fill
        c.font = h_font
        c.border = border
        c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[header_row].height = 24

    code_palette_map = {
        "P": "PRESENT",
        "L": "LATE",
        "A": "ABSENT",
        "HD": "HALF_DAY",
        "LV": "LEAVE",
        "H": "HOLIDAY",
        "WO": "HOLIDAY",
        "AO": "AUTO_OUT",
        "MP": "LATE",
    }

    first_day_col = len(fixed_cols) + 1
    last_day_col = len(fixed_cols) + days_in_month
    first_day_letter = get_column_letter(first_day_col)
    last_day_letter = get_column_letter(last_day_col)

    data_start = header_row + 1
    for idx, emp in enumerate(employees, start=1):
        r_idx = data_start + idx - 1
        row_vals: list[object] = [idx, emp.employee_code, emp.full_name, emp.department.name]
        day_codes: list[str] = []
        total_work_mins = 0
        for d in range(1, days_in_month + 1):
            cur_d = date(year, month, d)
            rec = rec_map.get((emp.id, cur_d))
            if rec:
                total_work_mins += rec.work_duration_minutes or 0
            code = _register_day_code(
                rec,
                is_hol=cur_d in holiday_dates,
                is_wo=cur_d.strftime("%A").lower() in wo_days,
            )
            day_codes.append(code)
            row_vals.append(code)

        # Monthly totals using Excel formulas (note: Present includes P + L + AO + MP; L NOT double-counted!)
        day_rng = f"{first_day_letter}{r_idx}:{last_day_letter}{r_idx}"
        row_vals.extend(
            [
                f'=COUNTIF({day_rng},"P")+COUNTIF({day_rng},"L")+COUNTIF({day_rng},"AO")+COUNTIF({day_rng},"MP")',
                f'=COUNTIF({day_rng},"L")',
                f'=COUNTIF({day_rng},"HD")',
                f'=COUNTIF({day_rng},"A")',
                f'=COUNTIF({day_rng},"LV")',
                f'=COUNTIF({day_rng},"AO")',
                total_work_mins / 1440.0,
            ]
        )

        for col_i, val in enumerate(row_vals, start=1):
            c = ws.cell(row=r_idx, column=col_i, value=val)
            c.border = border
            c.font = Font(name="Calibri", size=9.5, color="0F172A")
            c.alignment = Alignment(
                horizontal="left" if col_i in (3, 4) else "center",
                vertical="center",
            )
            if first_day_col <= col_i <= last_day_col and isinstance(val, str) and val in code_palette_map:
                fill, font = _palette_fill_font(code_palette_map[val], monochrome=monochrome)
                c.fill = fill
                c.font = font
            if col_i == len(all_headers):
                c.number_format = "[h]:mm"
        ws.row_dimensions[r_idx].height = 19

    _add_signature_block(ws, ws.max_row + 3)

    ws.freeze_panes = f"{first_day_letter}{data_start}"
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 10
    ws.column_dimensions["C"].width = 24
    ws.column_dimensions["D"].width = 15
    for d_col in range(first_day_col, last_day_col + 1):
        ws.column_dimensions[get_column_letter(d_col)].width = 4.2
    for t_col in range(last_day_col + 1, len(all_headers) + 1):
        ws.column_dimensions[get_column_letter(t_col)].width = 9.5
    _configure_print_setup(ws, orientation=orientation, repeat_row=header_row)

    # Sheet 2: In-Out Times
    ws_times = wb.create_sheet("In-Out Times")
    ws_times.append(["S.No", "Emp ID", "Teacher Name", "Department"] + day_cols)
    for col_i in range(1, 5 + days_in_month):
        c = ws_times.cell(row=1, column=col_i)
        c.fill = h_fill
        c.font = h_font
        c.border = border
        c.alignment = Alignment(horizontal="center", vertical="center")
    for idx, emp in enumerate(employees, start=1):
        row_t = [idx, emp.employee_code, emp.full_name, emp.department.name]
        for d in range(1, days_in_month + 1):
            rec = rec_map.get((emp.id, date(year, month, d)))
            if not rec or not rec.actual_in or rec.actual_in in {"00:00", "00:00:00"}:
                row_t.append("-")
            else:
                in_s = rec.actual_in[:5]
                out_s = "AUTO" if rec.checkout_source == AttendanceRecord.CHECKOUT_AUTO else (
                    "--" if rec.missed_out_punch or rec.is_system_entry_out else (rec.actual_out[:5] if rec.actual_out else "--")
                )
                row_t.append(f"{in_s}\n{out_s}")
        ws_times.append(row_t)
        ws_times.row_dimensions[ws_times.max_row].height = 24
    ws_times.freeze_panes = "E2"
    ws_times.column_dimensions["C"].width = 24
    _configure_print_setup(ws_times, orientation="landscape", repeat_row=1)

    # Sheet 3: Raw Punches
    ws_raw = wb.create_sheet("Raw Punches")
    ws_raw.append(["User Code", "Employee Name", "Timestamp", "Device", "Punch State", "Ignored?", "Ignore Reason"])
    for c_i in range(1, 8):
        c = ws_raw.cell(row=1, column=c_i)
        c.fill = h_fill
        c.font = h_font
        c.border = border
    raw_qs = RawPunchLog.objects.select_related("employee", "device").filter(
        punch_time__date__gte=start_d,
        punch_time__date__lte=end_d,
    ).order_by("punch_time")
    for rp in raw_qs.iterator():
        ws_raw.append(
            [
                rp.user_code,
                rp.employee.full_name if rp.employee else "UNMAPPED",
                timezone.localtime(rp.punch_time).strftime("%Y-%m-%d %H:%M:%S"),
                rp.device.name if rp.device else "-",
                rp.punch_state or "0",
                "Yes" if rp.is_ignored else "No",
                rp.ignore_reason or "-",
            ]
        )
    ws_raw.freeze_panes = "A2"
    _configure_print_setup(ws_raw, orientation="landscape", repeat_row=1)

    # Sheet 4: Exceptions
    ws_exc = wb.create_sheet("Exceptions")
    ws_exc.append(["Date", "Emp ID", "Teacher Name", "Status", "Exception Type", "In", "Out", "Late Min", "Details"])
    for c_i in range(1, 10):
        c = ws_exc.cell(row=1, column=c_i)
        c.fill = h_fill
        c.font = h_font
        c.border = border
    for rec in sorted(rec_map.values(), key=lambda r: (r.attendance_date, r.employee.full_name)):
        exc_types = []
        if rec.is_late:
            exc_types.append("Late")
        if rec.is_early_departure:
            exc_types.append("Early Out")
        if rec.checkout_source == AttendanceRecord.CHECKOUT_AUTO:
            exc_types.append("Auto Checkout")
        if rec.missed_out_punch and rec.checkout_source == AttendanceRecord.CHECKOUT_NONE:
            exc_types.append("Missing Out")
        if rec.ambiguous_punch:
            exc_types.append("Ambiguous")
        if rec.is_admin_overridden:
            exc_types.append("Manual Override")
        if not exc_types:
            continue
        ws_exc.append(
            [
                rec.attendance_date.strftime("%d-%b-%Y"),
                rec.employee.employee_code,
                rec.employee.full_name,
                rec.status_code,
                ", ".join(exc_types),
                format_clock_12h(rec.actual_in),
                format_clock_12h(rec.actual_out),
                rec.school_late_minutes or rec.late_by_minutes or 0,
                rec.review_note or rec.override_reason or rec.detailed_status or "-",
            ]
        )
    ws_exc.freeze_panes = "A2"
    _configure_print_setup(ws_exc, orientation="landscape", repeat_row=1)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_attendance_csv(records: Iterable[AttendanceRecord]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(HEADERS)
    for row_values, _ in build_report_rows(records):
        writer.writerow(row_values)
    return buf.getvalue().encode("utf-8-sig")


def export_attendance_pdf(
    records: Iterable[AttendanceRecord],
    title: str = "Daily Attendance Report",
    subtitle: str = "",
) -> bytes:
    rec_list = list(records)
    policy = AttendancePolicy.get_solo()
    stats = compute_summary_stats(rec_list)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=10 * mm,
        rightMargin=10 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
    )
    styles = getSampleStyleSheet()
    summary_line = (
        f"Records: <b>{stats['total']}</b> &nbsp;|&nbsp; "
        f"Present: <b>{stats['present']}</b> &nbsp;|&nbsp; "
        f"Half Day: <b>{stats['half_day']}</b> &nbsp;|&nbsp; "
        f"Absent: <b>{stats['absent']}</b> &nbsp;|&nbsp; "
        f"Late: <b>{stats['late']}</b> &nbsp;|&nbsp; "
        f"Auto Out: <b>{stats['auto_out']}</b> &nbsp;|&nbsp; "
        f"Attendance: <b>{stats['percentage']}%</b>"
    )
    story = [
        Paragraph(f"<b>{policy.school_name}</b>", styles["Title"]),
        Paragraph(f"{title} {f'— {subtitle}' if subtitle else ''}", styles["Heading3"]),
        Paragraph(summary_line, styles["Normal"]),
        Spacer(1, 4 * mm),
    ]

    pdf_headers = ["S.No", "Code", "Teacher Name", "Department", "Date", "In", "Out", "Work", "Status", "Src"]
    pdf_rows = [pdf_headers]
    for idx, rec in enumerate(rec_list, start=1):
        out_s = "-" if (rec.is_system_entry_out or (rec.missed_out_punch and rec.checkout_source != AttendanceRecord.CHECKOUT_AUTO)) else format_clock_12h(rec.actual_out)
        pdf_rows.append(
            [
                str(idx),
                rec.employee.employee_code,
                rec.employee.full_name,
                rec.department.name,
                rec.attendance_date.strftime("%d-%b"),
                format_clock_12h(rec.actual_in),
                out_s,
                format_duration_human(rec.work_duration_minutes),
                format_status_label(rec),
                rec.checkout_source or "NONE",
            ]
        )

    col_widths = [10 * mm, 14 * mm, 52 * mm, 28 * mm, 18 * mm, 22 * mm, 22 * mm, 18 * mm, 48 * mm, 22 * mm]
    table = Table(pdf_rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{NAVY_HEADER_HEX}")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("ALIGN", (2, 1), (3, -1), "LEFT"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(f"#{BORDER_GREY_HEX}")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(table)
    doc.build(story)
    return buf.getvalue()
