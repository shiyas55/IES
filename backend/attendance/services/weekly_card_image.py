"""Render Irshad English School Melattur branded Weekly Attendance Report PNG cards."""

from __future__ import annotations

import io
import os
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
CREST_PATH = ASSETS_DIR / "ies_crest.png"

SCHOOL_TITLE = "IRSHAD ENGLISH SCHOOL, MELATTUR"
SCHOOL_AFFILIATION = "Affiliated to CBSE, New Delhi; No. 930636"
SCHOOL_ADDRESS = "Melattur - 679 326, Malappuram Dist, Kerala"


def _find_font_path(candidates: list[str]) -> str | None:
    search_dirs = [
        Path(r"C:\Windows\Fonts"),
        Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts/truetype/liberation"),
        Path("/usr/share/fonts"),
    ]
    for name in candidates:
        for directory in search_dirs:
            path = directory / name
            if path.is_file():
                return str(path)
    return None


@lru_cache(maxsize=16)
def _load_font(weight: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates_map = {
        "bold": ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"],
        "semibold": ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
        "regular": ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"],
    }
    path = _find_font_path(candidates_map.get(weight, candidates_map["regular"]))
    if path:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            pass
    return ImageFont.load_default()


@lru_cache(maxsize=4)
def _load_crest(size: int) -> Image.Image | None:
    if not CREST_PATH.is_file():
        return None
    try:
        crest = Image.open(CREST_PATH).convert("RGBA")
        return crest.resize((size, size), Image.Resampling.LANCZOS)
    except Exception:
        return None


def _format_hhmm_parts(raw: str | None) -> tuple[str, str] | None:
    """Convert '08:24:00' or '15:45' into ('08:24', 'AM') / ('03:45', 'PM')."""
    if not raw:
        return None
    cleaned = str(raw).strip()
    if not cleaned or cleaned in {"00:00", "00:00:00", "--"}:
        return None
    parts = cleaned.split(":")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except (ValueError, IndexError):
        return None
    if hour == 0 and minute == 0:
        return None
    suffix = "AM" if hour < 12 else "PM"
    hour_12 = hour % 12
    if hour_12 == 0:
        hour_12 = 12
    return f"{hour_12:02d}:{minute:02d}", suffix


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    box = draw.textbbox((0, 0), text, font=font)
    return int(box[2] - box[0])


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    cx: float,
    y: float,
    text: str,
    font: ImageFont.ImageFont,
    fill: str | tuple[int, int, int],
) -> None:
    w = _text_width(draw, text, font)
    draw.text((cx - w / 2, y), text, font=font, fill=fill)


def _draw_time_pill(
    draw: ImageDraw.ImageDraw,
    cx: float,
    top_y: float,
    parts: tuple[str, str] | None,
    *,
    width: int = 128,
    height: int = 64,
    fill: str = "#1C352B",
    outline: str = "#2C5544",
    text_color: str = "#5CE0A0",
    empty_label: str = "--",
    empty_sub: str = "",
) -> None:
    x0 = cx - width / 2
    x1 = cx + width / 2
    y1 = top_y + height
    draw.rounded_rectangle((x0, top_y, x1, y1), radius=14, fill=fill, outline=outline, width=2)
    font_time = _load_font("bold", 22)
    font_sub = _load_font("bold", 18)
    if parts:
        hhmm, ampm = parts
        _draw_centered_text(draw, cx, top_y + 9, hhmm, font_time, text_color)
        _draw_centered_text(draw, cx, top_y + 34, ampm, font_sub, text_color)
    elif empty_sub:
        _draw_centered_text(draw, cx, top_y + 11, empty_label, _load_font("bold", 18), text_color)
        _draw_centered_text(draw, cx, top_y + 34, empty_sub, _load_font("semibold", 15), text_color)
    else:
        _draw_centered_text(draw, cx, top_y + 18, empty_label, _load_font("bold", 20), text_color)


def _draw_badge_pill(
    draw: ImageDraw.ImageDraw,
    cx: float,
    top_y: float,
    label: str,
    *,
    bg: str = "#C94444",
    fg: str = "#FFFFFF",
    font_size: int = 15,
    pad_x: int = 16,
    height: int = 28,
) -> None:
    font = _load_font("bold", font_size)
    tw = _text_width(draw, label, font)
    pw = max(tw + pad_x * 2, 76)
    x0 = cx - pw / 2
    x1 = cx + pw / 2
    draw.rounded_rectangle((x0, top_y, x1, top_y + height), radius=9, fill=bg)
    _draw_centered_text(draw, cx, top_y + 4, label, font, fg)


def _build_display_rows(week_start: date, week_end: date, rec_map: dict[date, object]) -> list[tuple[date, object | None]]:
    rows: list[tuple[date, object | None]] = []
    total_days = max(1, (week_end - week_start).days + 1)
    for offset in range(total_days):
        day = week_start + timedelta(days=offset)
        rec = rec_map.get(day)
        # Keep Mon-Sat working days always; show Sunday only if an attendance log exists for it.
        if day.weekday() == 6 and (rec is None or getattr(rec, "status_code", "") == "WO"):
            continue
        rows.append((day, rec))
    if not rows:
        for offset in range(total_days):
            day = week_start + timedelta(days=offset)
            rows.append((day, rec_map.get(day)))
    return rows


def render_teacher_weekly_report_png(
    employee,
    week_start: date,
    week_end: date,
    records: Iterable[object],
) -> bytes:
    """Render an Irshad English School dark-themed Weekly Attendance Report PNG card."""
    rec_list = list(records)
    rec_map = {getattr(r, "attendance_date"): r for r in rec_list if getattr(r, "attendance_date", None)}
    display_rows = _build_display_rows(week_start, week_end, rec_map)

    present_count = sum(1 for r in rec_list if getattr(r, "status_code", "") in {"P", "WOP"})
    late_count = sum(1 for r in rec_list if getattr(r, "is_late", False))
    absent_count = sum(1 for r in rec_list if getattr(r, "status_code", "") == "A")
    half_count = sum(1 for r in rec_list if getattr(r, "status_code", "") in {"½P", "½P(WO)"})
    work_mins = sum(int(getattr(r, "work_duration_minutes", 0) or 0) for r in rec_list)
    total_h, total_m = divmod(work_mins, 60)

    # Compute row heights dynamically (rows with LATE or EARLY badge get extra vertical breathing room)
    row_heights: list[int] = []
    for _, rec in display_rows:
        has_sub_badge = bool(
            rec is not None
            and (
                getattr(rec, "is_late", False)
                or getattr(rec, "is_early_departure", False)
                or getattr(rec, "status_code", "") in {"½P", "½P(WO)"}
            )
        )
        row_heights.append(122 if has_sub_badge else 98)

    width = 860
    outer_pad = 36
    card_w = width - outer_pad * 2
    header_h = 200
    intro_h = 195
    table_head_h = 54
    table_rows_h = sum(row_heights)
    footer_h = 138
    card_h = header_h + intro_h + table_head_h + table_rows_h + footer_h
    height = card_h + outer_pad * 2

    img = Image.new("RGB", (width, height), "#06080C")
    draw = ImageDraw.Draw(img)

    # Outer card container
    card_x0 = outer_pad
    card_y0 = outer_pad
    card_x1 = width - outer_pad
    card_y1 = height - outer_pad
    draw.rounded_rectangle((card_x0, card_y0, card_x1, card_y1), radius=24, fill="#0E1117", outline="#232A36", width=2)

    # Indigo school banner at top of card
    banner_color = "#4B56C8"
    draw.rounded_rectangle((card_x0, card_y0, card_x1, card_y0 + header_h), radius=24, fill=banner_color)
    # Square off bottom corners of banner cleanly
    draw.rectangle((card_x0, card_y0 + header_h - 28, card_x1, card_y0 + header_h), fill=banner_color)

    # Crest logo with crisp white backing ring
    crest_size = 96
    crest = _load_crest(crest_size)
    crest_x = card_x0 + 34
    crest_y = card_y0 + 34
    draw.ellipse((crest_x - 4, crest_y - 4, crest_x + crest_size + 4, crest_y + crest_size + 4), fill="#FFFFFF")
    if crest is not None:
        img.paste(crest, (crest_x, crest_y), crest)
    else:
        _draw_centered_text(draw, crest_x + crest_size / 2, crest_y + 34, "IES", _load_font("bold", 26), "#4B56C8")

    # Header titles to the right of crest
    text_x = crest_x + crest_size + 24
    draw.text((text_x, card_y0 + 30), "Weekly Attendance Report", font=_load_font("bold", 34), fill="#FFFFFF")
    draw.text((text_x, card_y0 + 76), SCHOOL_TITLE, font=_load_font("bold", 20), fill="#E0E7FF")
    draw.text((text_x, card_y0 + 106), SCHOOL_AFFILIATION, font=_load_font("regular", 16), fill="#CBD5FF")

    # Period badge pill at bottom of header
    period_label = f"Week: {week_start.strftime('%d %b')} – {week_end.strftime('%d %b %Y')}"
    pw = _text_width(draw, period_label, _load_font("semibold", 16)) + 32
    draw.rounded_rectangle(
        (text_x, card_y0 + 140, text_x + pw, card_y0 + 174),
        radius=17,
        fill="#3942A4",
        outline="#7D88F2",
        width=1,
    )
    draw.text((text_x + 16, card_y0 + 147), period_label, font=_load_font("semibold", 16), fill="#FFFFFF")

    # Greeting + Staff Details section
    body_x = card_x0 + 36
    cur_y = card_y0 + header_h + 28
    draw.text((body_x, cur_y), "Dear Staff Member,", font=_load_font("regular", 24), fill="#D1D5DB")
    cur_y += 42
    draw.text((body_x, cur_y), "Here is the weekly attendance summary for", font=_load_font("regular", 24), fill="#D1D5DB")
    cur_y += 34

    full_name = str(getattr(employee, "full_name", "") or "Staff Member").strip()
    dept_obj = getattr(employee, "department", None)
    dept_name = getattr(dept_obj, "name", "") if dept_obj else ""
    emp_code = str(getattr(employee, "employee_code", "") or "").strip()

    draw.text((body_x, cur_y), f"{full_name}:", font=_load_font("bold", 27), fill="#FFFFFF")
    meta_text = "  •  ".join([part for part in [dept_name, f"ID {emp_code}" if emp_code else ""] if part])
    if meta_text:
        name_w = _text_width(draw, f"{full_name}:", _load_font("bold", 27))
        if body_x + name_w + _text_width(draw, meta_text, _load_font("regular", 17)) < card_x1 - 36:
            draw.text((body_x + name_w + 16, cur_y + 7), meta_text, font=_load_font("regular", 17), fill="#94A3B8")
    cur_y += 46

    # Compact summary stats chips row
    chips = [
        (f"Present {present_count}", "#1B3429", "#5CE0A0"),
        (f"Late {late_count}", "#3B1E22" if late_count else "#1D232E", "#F87171" if late_count else "#94A3B8"),
        (f"Absent {absent_count}", "#3B1E22" if absent_count else "#1D232E", "#F87171" if absent_count else "#94A3B8"),
    ]
    if half_count:
        chips.append((f"Half {half_count}", "#382C16", "#FBBF24"))
    chips.append((f"Hours {total_h}h {total_m:02d}m", "#1E2738", "#93C5FD"))

    chip_x = body_x
    chip_font = _load_font("semibold", 16)
    for label, bg_c, fg_c in chips:
        cw = _text_width(draw, label, chip_font) + 24
        draw.rounded_rectangle((chip_x, cur_y, chip_x + cw, cur_y + 32), radius=10, fill=bg_c)
        draw.text((chip_x + 12, cur_y + 5), label, font=chip_font, fill=fg_c)
        chip_x += cw + 10

    # Table Header
    table_x0 = body_x
    table_x1 = card_x1 - 36
    table_y = card_y0 + header_h + intro_h
    draw.rounded_rectangle((table_x0, table_y, table_x1, table_y + table_head_h), radius=10, fill="#2A2F3A")

    col_day_x = table_x0 + 22
    col_in_cx = table_x0 + (table_x1 - table_x0) * 0.54
    col_out_cx = table_x0 + (table_x1 - table_x0) * 0.83

    th_font = _load_font("bold", 17)
    draw.text((col_day_x, table_y + 16), "DAY & DATE", font=th_font, fill="#CBD5E1")
    _draw_centered_text(draw, col_in_cx, table_y + 16, "CHECK IN", th_font, "#CBD5E1")
    _draw_centered_text(draw, col_out_cx, table_y + 16, "CHECK OUT", th_font, "#CBD5E1")

    # Table Rows
    row_y = table_y + table_head_h
    font_day = _load_font("bold", 22)
    font_date = _load_font("regular", 18)

    for idx, (day, rec) in enumerate(display_rows):
        rh = row_heights[idx]
        # Vertical alignment offsets
        draw.text((col_day_x, row_y + 22), day.strftime("%A"), font=font_day, fill="#F8FAFC")
        draw.text((col_day_x, row_y + 52), day.strftime("%d %b"), font=font_date, fill="#9CA3AF")

        pill_y = row_y + 16
        status = getattr(rec, "status_code", "") if rec is not None else ""
        in_parts = _format_hhmm_parts(getattr(rec, "actual_in", "")) if rec is not None else None
        out_parts = _format_hhmm_parts(getattr(rec, "actual_out", "")) if rec is not None else None
        is_missed_out = bool(
            rec is not None
            and (getattr(rec, "missed_out_punch", False) or getattr(rec, "is_system_entry_out", False))
        )

        if rec is None:
            _draw_time_pill(draw, col_in_cx, pill_y, None, fill="#1B2029", outline="#2E3646", text_color="#64748B")
            _draw_time_pill(draw, col_out_cx, pill_y, None, fill="#1B2029", outline="#2E3646", text_color="#64748B")
        elif status == "A":
            _draw_time_pill(
                draw, col_in_cx, pill_y, None,
                fill="#361B20", outline="#7F2D36", text_color="#FCA5A5", empty_label="ABSENT",
            )
            _draw_time_pill(
                draw, col_out_cx, pill_y, None,
                fill="#1B2029", outline="#2E3646", text_color="#64748B", empty_label="--",
            )
        elif status in {"H", "WO"}:
            lbl = "HOLIDAY" if status == "H" else "OFF"
            _draw_time_pill(
                draw, col_in_cx, pill_y, None,
                fill="#1F2636", outline="#384664", text_color="#93C5FD", empty_label=lbl,
            )
            _draw_time_pill(
                draw, col_out_cx, pill_y, None,
                fill="#1B2029", outline="#2E3646", text_color="#64748B", empty_label="--",
            )
        else:
            # Present / WOP / Half Day
            _draw_time_pill(draw, col_in_cx, pill_y, in_parts)
            if is_missed_out:
                _draw_time_pill(
                    draw, col_out_cx, pill_y, None,
                    fill="#382A16", outline="#785622", text_color="#FCD34D",
                    empty_label="MISSED", empty_sub="OUT",
                )
            else:
                _draw_time_pill(draw, col_out_cx, pill_y, out_parts)

            if getattr(rec, "is_late", False):
                _draw_badge_pill(draw, col_in_cx, pill_y + 70, "LATE", bg="#C94444", fg="#FFFFFF")
            elif status in {"½P", "½P(WO)"}:
                _draw_badge_pill(draw, col_in_cx, pill_y + 70, "HALF DAY", bg="#B45309", fg="#FFFFFF")

            if getattr(rec, "is_early_departure", False) and not is_missed_out:
                _draw_badge_pill(draw, col_out_cx, pill_y + 70, "EARLY OUT", bg="#92400E", fg="#FEF3C7")

        # Subtle divider below row
        draw.line((table_x0, row_y + rh - 1, table_x1, row_y + rh - 1), fill="#222834", width=2)
        row_y += rh

    # Footer matching uploaded design
    foot_y = row_y + 24
    draw.text((table_x0, foot_y), "Thank you,", font=_load_font("regular", 23), fill="#9CA3AF")
    draw.text((table_x0, foot_y + 34), "Irshad English School, Melattur", font=_load_font("bold", 25), fill="#FFFFFF")
    draw.text(
        (table_x0, foot_y + 74),
        f"{SCHOOL_ADDRESS}  •  Automated Attendance System",
        font=_load_font("regular", 15),
        fill="#64748B",
    )

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
