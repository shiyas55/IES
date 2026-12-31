"""Render Irshad English School Melattur Full Monthly Attendance Report PNG cards.

Provides selectable card templates ('dark', 'light', 'emerald') suitable for sending
directly as WhatsApp images to individual teachers or downloading from Admin Reports.
"""

from __future__ import annotations

import calendar
import io
from datetime import date
from typing import Iterable

from PIL import Image, ImageDraw

from attendance.services.weekly_card_image import (
    SCHOOL_ADDRESS,
    SCHOOL_AFFILIATION,
    SCHOOL_TITLE,
    _draw_centered_text,
    _load_crest,
    _load_font,
    _text_width,
)

MONTHLY_TEMPLATES: dict[str, dict[str, str]] = {
    "dark": {
        "label": "Midnight Indigo (Dark)",
        "outer_bg": "#06080C",
        "card_bg": "#0E1117",
        "card_border": "#232A36",
        "banner_bg": "#4B56C8",
        "banner_badge_bg": "#3942A4",
        "banner_badge_border": "#7D88F2",
        "banner_title": "#FFFFFF",
        "banner_sub": "#E0E7FF",
        "banner_muted": "#CBD5FF",
        "text_primary": "#F8FAFC",
        "text_secondary": "#D1D5DB",
        "text_muted": "#94A3B8",
        "kpi_bg": "#151A23",
        "kpi_border": "#252D3B",
        "thead_bg": "#242A35",
        "thead_text": "#CBD5E1",
        "row_alt": "#12161F",
        "row_line": "#1F2633",
        "pill_ok_bg": "#1A3329",
        "pill_ok_border": "#2B5342",
        "pill_ok_fg": "#5CE0A0",
        "pill_late_bg": "#C94444",
        "pill_late_fg": "#FFFFFF",
        "pill_half_bg": "#B45309",
        "pill_half_fg": "#FFFFFF",
        "pill_abs_bg": "#421B22",
        "pill_abs_border": "#7F2D36",
        "pill_abs_fg": "#FCA5A5",
        "pill_hol_bg": "#1E283B",
        "pill_hol_border": "#334466",
        "pill_hol_fg": "#93C5FD",
        "pill_off_bg": "#181C24",
        "pill_off_border": "#293040",
        "pill_off_fg": "#64748B",
        "pill_warn_bg": "#3B2B14",
        "pill_warn_border": "#785622",
        "pill_warn_fg": "#FCD34D",
        "accent_hours": "#93C5FD",
    },
    "light": {
        "label": "IES Maroon Letterhead (Light)",
        "outer_bg": "#E2E8F0",
        "card_bg": "#FFFFFF",
        "card_border": "#CBD5E1",
        "banner_bg": "#7F1D3A",
        "banner_badge_bg": "#63142C",
        "banner_badge_border": "#F59E0B",
        "banner_title": "#FFFFFF",
        "banner_sub": "#FEF3C7",
        "banner_muted": "#FDE68A",
        "text_primary": "#0F172A",
        "text_secondary": "#334155",
        "text_muted": "#64748B",
        "kpi_bg": "#F8FAFC",
        "kpi_border": "#E2E8F0",
        "thead_bg": "#1E293B",
        "thead_text": "#F8FAFC",
        "row_alt": "#F8FAFC",
        "row_line": "#E2E8F0",
        "pill_ok_bg": "#ECFDF5",
        "pill_ok_border": "#A7F3D0",
        "pill_ok_fg": "#047857",
        "pill_late_bg": "#DC2626",
        "pill_late_fg": "#FFFFFF",
        "pill_half_bg": "#D97706",
        "pill_half_fg": "#FFFFFF",
        "pill_abs_bg": "#FEF2F2",
        "pill_abs_border": "#FECACA",
        "pill_abs_fg": "#B91C1C",
        "pill_hol_bg": "#EFF6FF",
        "pill_hol_border": "#BFDBFE",
        "pill_hol_fg": "#1D4ED8",
        "pill_off_bg": "#F1F5F9",
        "pill_off_border": "#CBD5E1",
        "pill_off_fg": "#64748B",
        "pill_warn_bg": "#FFFBEB",
        "pill_warn_border": "#FDE68A",
        "pill_warn_fg": "#B45309",
        "accent_hours": "#1D4ED8",
    },
    "emerald": {
        "label": "Emerald Clean (Light)",
        "outer_bg": "#ECFDF5",
        "card_bg": "#FFFFFF",
        "card_border": "#A7F3D0",
        "banner_bg": "#065F46",
        "banner_badge_bg": "#044E3A",
        "banner_badge_border": "#6EE7B7",
        "banner_title": "#FFFFFF",
        "banner_sub": "#D1FAE5",
        "banner_muted": "#A7F3D0",
        "text_primary": "#0F172A",
        "text_secondary": "#334155",
        "text_muted": "#64748B",
        "kpi_bg": "#F0FDF4",
        "kpi_border": "#BBF7D0",
        "thead_bg": "#064E3B",
        "thead_text": "#ECFDF5",
        "row_alt": "#F8FAFC",
        "row_line": "#E2E8F0",
        "pill_ok_bg": "#DCFCE7",
        "pill_ok_border": "#86EFAC",
        "pill_ok_fg": "#15803D",
        "pill_late_bg": "#DC2626",
        "pill_late_fg": "#FFFFFF",
        "pill_half_bg": "#D97706",
        "pill_half_fg": "#FFFFFF",
        "pill_abs_bg": "#FEE2E2",
        "pill_abs_border": "#FCA5A5",
        "pill_abs_fg": "#B91C1C",
        "pill_hol_bg": "#EFF6FF",
        "pill_hol_border": "#BFDBFE",
        "pill_hol_fg": "#1D4ED8",
        "pill_off_bg": "#F1F5F9",
        "pill_off_border": "#CBD5E1",
        "pill_off_fg": "#64748B",
        "pill_warn_bg": "#FEF3C7",
        "pill_warn_border": "#FCD34D",
        "pill_warn_fg": "#92400E",
        "accent_hours": "#0369A1",
    },
}


def _short_12h(raw: str | None) -> str:
    """Format '08:24:00' -> '8:24a' or '15:45:00' -> '3:45p' compactly for monthly grid."""
    if not raw:
        return "--"
    cleaned = str(raw).strip()
    if not cleaned or cleaned in {"00:00", "00:00:00", "--"}:
        return "--"
    parts = cleaned.split(":")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except (ValueError, IndexError):
        return "--"
    if hour == 0 and minute == 0:
        return "--"
    suffix = "a" if hour < 12 else "p"
    hour_12 = hour % 12 or 12
    return f"{hour_12}:{minute:02d}{suffix}"


def _draw_small_badge(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    label: str,
    bg: str,
    fg: str,
    border: str | None = None,
    width: int = 74,
    height: int = 24,
) -> None:
    x0 = cx - width / 2
    y0 = cy - height / 2
    draw.rounded_rectangle(
        (x0, y0, x0 + width, y0 + height),
        radius=7,
        fill=bg,
        outline=border or bg,
        width=1,
    )
    font = _load_font("bold", 12)
    tw = _text_width(draw, label, font)
    draw.text((cx - tw / 2, y0 + 4), label, font=font, fill=fg)


def render_teacher_monthly_report_png(
    employee,
    year: int,
    month: int,
    records: Iterable[object],
    template_style: str = "dark",
) -> bytes:
    """Render an Irshad English School Full Monthly Attendance Report PNG card."""
    pal = MONTHLY_TEMPLATES.get(template_style, MONTHLY_TEMPLATES["dark"])
    rec_list = list(records)
    rec_map = {getattr(r, "attendance_date"): r for r in rec_list if getattr(r, "attendance_date", None)}

    days_in_month = calendar.monthrange(year, month)[1]
    month_label = date(year, month, 1).strftime("%B %Y")

    present_count = sum(1 for r in rec_list if getattr(r, "status_code", "") in {"P", "WOP"})
    half_count = sum(1 for r in rec_list if getattr(r, "status_code", "") in {"½P", "½P(WO)"})
    absent_count = sum(1 for r in rec_list if getattr(r, "status_code", "") == "A")
    late_count = sum(1 for r in rec_list if getattr(r, "is_late", False))
    work_mins = sum(int(getattr(r, "work_duration_minutes", 0) or 0) for r in rec_list)
    total_h, total_m = divmod(work_mins, 60)

    working_days = present_count + half_count + absent_count
    att_pct = round(((present_count + 0.5 * half_count) / working_days) * 100) if working_days else 0

    left_days = [date(year, month, d) for d in range(1, min(16, days_in_month) + 1)]
    right_days = [date(year, month, d) for d in range(17, days_in_month + 1)]
    max_rows = max(len(left_days), len(right_days))

    width = 960
    outer_pad = 28
    card_x0 = outer_pad
    card_x1 = width - outer_pad
    inner_x0 = card_x0 + 30
    inner_x1 = card_x1 - 30
    inner_w = inner_x1 - inner_x0

    banner_h = 176
    info_h = 174
    thead_h = 40
    row_h = 40
    table_h = thead_h + max_rows * row_h
    footer_h = 108
    card_h = banner_h + info_h + table_h + footer_h
    height = card_h + outer_pad * 2

    img = Image.new("RGB", (width, height), pal["outer_bg"])
    draw = ImageDraw.Draw(img)

    card_y0 = outer_pad
    card_y1 = height - outer_pad
    draw.rounded_rectangle(
        (card_x0, card_y0, card_x1, card_y1),
        radius=22,
        fill=pal["card_bg"],
        outline=pal["card_border"],
        width=2,
    )

    # Top school banner
    draw.rounded_rectangle(
        (card_x0, card_y0, card_x1, card_y0 + banner_h),
        radius=22,
        fill=pal["banner_bg"],
    )
    draw.rectangle(
        (card_x0, card_y0 + banner_h - 24, card_x1, card_y0 + banner_h),
        fill=pal["banner_bg"],
    )

    # Crest
    crest_size = 90
    crest = _load_crest(crest_size)
    crest_x = inner_x0
    crest_y = card_y0 + 26
    draw.ellipse(
        (crest_x - 4, crest_y - 4, crest_x + crest_size + 4, crest_y + crest_size + 4),
        fill="#FFFFFF",
    )
    if crest is not None:
        img.paste(crest, (crest_x, crest_y), crest)
    else:
        _draw_centered_text(draw, crest_x + crest_size / 2, crest_y + 30, "IES", _load_font("bold", 24), pal["banner_bg"])

    text_x = crest_x + crest_size + 22
    draw.text((text_x, card_y0 + 22), "Monthly Attendance Report", font=_load_font("bold", 32), fill=pal["banner_title"])
    draw.text((text_x, card_y0 + 64), SCHOOL_TITLE, font=_load_font("bold", 19), fill=pal["banner_sub"])
    draw.text((text_x, card_y0 + 91), SCHOOL_AFFILIATION, font=_load_font("regular", 15), fill=pal["banner_muted"])

    period_label = f"Full Month: {month_label}  (01 – {days_in_month:02d})"
    pw = _text_width(draw, period_label, _load_font("semibold", 15)) + 28
    draw.rounded_rectangle(
        (text_x, card_y0 + 123, text_x + pw, card_y0 + 154),
        radius=15,
        fill=pal["banner_badge_bg"],
        outline=pal["banner_badge_border"],
        width=1,
    )
    draw.text((text_x + 14, card_y0 + 129), period_label, font=_load_font("semibold", 15), fill="#FFFFFF")

    # Greeting & Staff info
    cur_y = card_y0 + banner_h + 20
    full_name = str(getattr(employee, "full_name", "") or "Staff Member").strip()
    dept_obj = getattr(employee, "department", None)
    dept_name = getattr(dept_obj, "name", "") if dept_obj else ""
    emp_code = str(getattr(employee, "employee_code", "") or "").strip()

    draw.text((inner_x0, cur_y), "Monthly attendance summary for", font=_load_font("regular", 19), fill=pal["text_secondary"])
    cur_y += 28
    draw.text((inner_x0, cur_y), full_name, font=_load_font("bold", 26), fill=pal["text_primary"])
    meta_parts = [p for p in (dept_name, f"Staff ID {emp_code}" if emp_code else "") if p]
    if meta_parts:
        name_w = _text_width(draw, full_name, _load_font("bold", 26))
        meta_str = "  •  ".join(meta_parts)
        if inner_x0 + name_w + 18 + _text_width(draw, meta_str, _load_font("regular", 16)) < inner_x1:
            draw.text((inner_x0 + name_w + 16, cur_y + 7), meta_str, font=_load_font("regular", 16), fill=pal["text_muted"])
    cur_y += 44

    # 6 Monthly KPI Boxes
    kpi_items = [
        ("PRESENT", str(present_count), pal["pill_ok_fg"]),
        ("LATE (>08:30)", str(late_count), "#EF4444" if late_count else pal["text_muted"]),
        ("HALF DAY", str(half_count), "#F59E0B" if half_count else pal["text_muted"]),
        ("ABSENT", str(absent_count), "#EF4444" if absent_count else pal["text_muted"]),
        ("WORK HOURS", f"{total_h}h {total_m:02d}m", pal["accent_hours"]),
        ("ATTENDANCE", f"{att_pct}%", pal["pill_ok_fg"] if att_pct >= 85 else "#F59E0B"),
    ]
    gap = 10
    box_w = (inner_w - gap * (len(kpi_items) - 1)) / len(kpi_items)
    for idx, (k_lbl, k_val, k_color) in enumerate(kpi_items):
        bx0 = inner_x0 + idx * (box_w + gap)
        bx1 = bx0 + box_w
        draw.rounded_rectangle(
            (bx0, cur_y, bx1, cur_y + 62),
            radius=11,
            fill=pal["kpi_bg"],
            outline=pal["kpi_border"],
            width=1,
        )
        _draw_centered_text(draw, (bx0 + bx1) / 2, cur_y + 10, k_lbl, _load_font("bold", 11), pal["text_muted"])
        _draw_centered_text(draw, (bx0 + bx1) / 2, cur_y + 28, k_val, _load_font("bold", 21), k_color)

    # Two-Column Full-Month Table (Days 1-16 | Days 17-31)
    table_top = card_y0 + banner_h + info_h
    col_gap = 18
    col_w = (inner_w - col_gap) / 2
    col_specs = [
        (inner_x0, inner_x0 + col_w, left_days),
        (inner_x0 + col_w + col_gap, inner_x1, right_days),
    ]

    th_font = _load_font("bold", 12)
    day_font = _load_font("bold", 14)
    wday_font = _load_font("regular", 13)
    time_font = _load_font("semibold", 13)

    for cx0, cx1, day_list in col_specs:
        # Column header
        draw.rounded_rectangle((cx0, table_top, cx1, table_top + thead_h), radius=9, fill=pal["thead_bg"])
        draw.text((cx0 + 12, table_top + 12), "DAY", font=th_font, fill=pal["thead_text"])
        _draw_centered_text(draw, cx0 + col_w * 0.50, table_top + 12, "IN – OUT", th_font, pal["thead_text"])
        _draw_centered_text(draw, cx0 + col_w * 0.85, table_top + 12, "STATUS", th_font, pal["thead_text"])

        for row_idx, day in enumerate(day_list):
            ry0 = table_top + thead_h + row_idx * row_h
            ry1 = ry0 + row_h
            if row_idx % 2 == 1:
                draw.rectangle((cx0, ry0, cx1, ry1), fill=pal["row_alt"])
            draw.line((cx0, ry1 - 1, cx1, ry1 - 1), fill=pal["row_line"], width=1)

            rec = rec_map.get(day)
            is_sunday = day.weekday() == 6
            day_color = pal["text_muted"] if (is_sunday and rec is None) else pal["text_primary"]

            draw.text((cx0 + 12, ry0 + 11), f"{day.day:02d}", font=day_font, fill=day_color)
            draw.text((cx0 + 36, ry0 + 12), day.strftime("%a"), font=wday_font, fill=pal["text_muted"])

            time_cx = cx0 + col_w * 0.50
            stat_cx = cx0 + col_w * 0.85
            cy_mid = ry0 + row_h / 2

            if rec is None:
                _draw_centered_text(draw, time_cx, ry0 + 11, "--", time_font, pal["text_muted"])
                if is_sunday:
                    _draw_small_badge(
                        draw, stat_cx, cy_mid, "SUNDAY",
                        pal["pill_off_bg"], pal["pill_off_fg"], pal["pill_off_border"],
                    )
                else:
                    _draw_centered_text(draw, stat_cx, ry0 + 11, "--", time_font, pal["text_muted"])
                continue

            status = getattr(rec, "status_code", "")
            in_str = _short_12h(getattr(rec, "actual_in", ""))
            out_str = _short_12h(getattr(rec, "actual_out", ""))
            missed_out = bool(getattr(rec, "missed_out_punch", False) or getattr(rec, "is_system_entry_out", False))

            if status == "A":
                _draw_centered_text(draw, time_cx, ry0 + 11, "--  /  --", time_font, pal["text_muted"])
                _draw_small_badge(
                    draw, stat_cx, cy_mid, "ABSENT",
                    pal["pill_abs_bg"], pal["pill_abs_fg"], pal["pill_abs_border"],
                )
            elif status in {"H", "WO"}:
                _draw_centered_text(draw, time_cx, ry0 + 11, "--  /  --", time_font, pal["text_muted"])
                lbl = "HOLIDAY" if status == "H" else "OFF"
                _draw_small_badge(
                    draw, stat_cx, cy_mid, lbl,
                    pal["pill_hol_bg"], pal["pill_hol_fg"], pal["pill_hol_border"],
                )
            else:
                out_disp = "MISS" if missed_out else out_str
                time_range = f"{in_str} – {out_disp}"
                _draw_centered_text(draw, time_cx, ry0 + 11, time_range, time_font, pal["text_primary"])

                if getattr(rec, "is_late", False):
                    _draw_small_badge(draw, stat_cx, cy_mid, "LATE", pal["pill_late_bg"], pal["pill_late_fg"])
                elif status in {"½P", "½P(WO)"}:
                    _draw_small_badge(draw, stat_cx, cy_mid, "HALF", pal["pill_half_bg"], pal["pill_half_fg"])
                elif missed_out:
                    _draw_small_badge(
                        draw, stat_cx, cy_mid, "NO OUT",
                        pal["pill_warn_bg"], pal["pill_warn_fg"], pal["pill_warn_border"],
                    )
                elif getattr(rec, "is_early_departure", False):
                    _draw_small_badge(
                        draw, stat_cx, cy_mid, "EARLY",
                        pal["pill_warn_bg"], pal["pill_warn_fg"], pal["pill_warn_border"],
                    )
                else:
                    _draw_small_badge(
                        draw, stat_cx, cy_mid, "PRESENT",
                        pal["pill_ok_bg"], pal["pill_ok_fg"], pal["pill_ok_border"],
                    )

    # Footer
    foot_y = table_top + table_h + 20
    draw.text((inner_x0, foot_y), "Thank you,", font=_load_font("regular", 18), fill=pal["text_muted"])
    draw.text((inner_x0, foot_y + 24), "Irshad English School, Melattur", font=_load_font("bold", 20), fill=pal["text_primary"])
    draw.text(
        (inner_x0, foot_y + 52),
        f"{SCHOOL_ADDRESS}  •  Automated Monthly Attendance System",
        font=_load_font("regular", 13),
        fill=pal["text_muted"],
    )

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
