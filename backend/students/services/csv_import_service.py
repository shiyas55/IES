"""CSV import/export & normalization service for IES 41-column student master CSV."""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from typing import Any

from django.db import transaction

from students.models import (
    AcademicYear,
    Division,
    SchoolClass,
    Student,
    StudentAdditionalDetail,
    StudentEnrollment,
    StudentGuardian,
    StudentImportLog,
    StudentPhotoConfig,
    StudentTransport,
)
from students.services.photo_service import scan_local_photo_folder

# Canonical 41 CSV headers from Dec 07 - students data - Data.csv
EXPECTED_CSV_HEADERS = [
    "Sl.No.",
    "Adm. No",
    "Adm. Date",
    "Admit Course",
    "Name",
    "Gender",
    "Course",
    "Division",
    "DOB",
    "Fathers Name",
    "Mothers Name",
    "Guardian MobileNo",
    "Phone",
    "Present Address",
    "Admit Medium",
    "Age As 0n 30/Nov/2026",
    "Area",
    "Bus",
    "Bus Route",
    "Bus Stop",
    "Caste",
    "Class No",
    "DOB In Words",
    "Father Mobile",
    "Father Occupation",
    "Guardian From Admission Register",
    "Guardian Occupation",
    "Guardian Relation",
    "Mother Mobile",
    "Mother Occupation",
    "Mother Tongue",
    "Nationality",
    "No of Years",
    "Place of Birth",
    "Present Guardian",
    "Present Guardian Occupation",
    "Present Guardian Relation",
    "Present Medium",
    "Prev School Details",
    "Religion",
    "Reservation",
]

CLASS_NORMALIZATION_MAP = {
    "STD-LKG": ("LKG", "Std-LKG", 1),
    "LKG": ("LKG", "Std-LKG", 1),
    "STD-UKG": ("UKG", "Std-UKG", 2),
    "UKG": ("UKG", "Std-UKG", 2),
    "STD-I": ("Class 1", "Std-I", 3),
    "STD-1": ("Class 1", "Std-I", 3),
    "CLASS 1": ("Class 1", "Std-I", 3),
    "STD-II": ("Class 2", "Std-II", 4),
    "STD-2": ("Class 2", "Std-II", 4),
    "CLASS 2": ("Class 2", "Std-II", 4),
    "STD-III": ("Class 3", "Std-III", 5),
    "STD-3": ("Class 3", "Std-III", 5),
    "CLASS 3": ("Class 3", "Std-III", 5),
    "STD-IV": ("Class 4", "Std-IV", 6),
    "STD-4": ("Class 4", "Std-IV", 6),
    "CLASS 4": ("Class 4", "Std-IV", 6),
    "STD-V": ("Class 5", "Std-V", 7),
    "STD-5": ("Class 5", "Std-V", 7),
    "CLASS 5": ("Class 5", "Std-V", 7),
    "STD-VI": ("Class 6", "Std-VI", 8),
    "STD-6": ("Class 6", "Std-VI", 8),
    "CLASS 6": ("Class 6", "Std-VI", 8),
    "STD-VII": ("Class 7", "Std-VII", 9),
    "STD-7": ("Class 7", "Std-VII", 9),
    "CLASS 7": ("Class 7", "Std-VII", 9),
    "STD-VIII": ("Class 8", "Std-VIII", 10),
    "STD-8": ("Class 8", "Std-VIII", 10),
    "CLASS 8": ("Class 8", "Std-VIII", 10),
    "STD-IX": ("Class 9", "Std-IX", 11),
    "STD-9": ("Class 9", "Std-IX", 11),
    "CLASS 9": ("Class 9", "Std-IX", 11),
    "STD-X": ("Class 10", "Std-X", 12),
    "STD-10": ("Class 10", "Std-X", 12),
    "CLASS 10": ("Class 10", "Std-X", 12),
}


def normalize_header_key(raw: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (raw or "").strip().lower())


def normalize_class_value(raw_course: str) -> tuple[str, str, int]:
    """Normalize CSV Course such as 'Std-V' -> ('Class 5', 'Std-V', 7)."""
    cleaned = re.sub(r"\s+", " ", (raw_course or "").strip())
    if not cleaned:
        return ("", "", 99)
    key = cleaned.upper().replace("STD ", "STD-").replace("CLASS-", "CLASS ")
    if key in CLASS_NORMALIZATION_MAP:
        return CLASS_NORMALIZATION_MAP[key]
    # Fallback for custom/extra classes
    return (cleaned, cleaned, 50)


def parse_csv_date(raw: str) -> tuple[date | None, str | None]:
    """Parse '09/May/2022', '09-05-2022', '2022-05-09', etc. Never invents fake dates."""
    val = (raw or "").strip()
    if not val or val.lower() in {"null", "none", "na", "n/a", "-", "--"}:
        return None, None
    formats = [
        "%d/%b/%Y",
        "%d-%b-%Y",
        "%d/%B/%Y",
        "%d-%B-%Y",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m-%d",
        "%d/%m/%y",
        "%d-%m-%y",
        "%m/%d/%Y",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(val, fmt).date(), None
        except ValueError:
            continue
    return None, f"Invalid date format: '{val}'"


def clean_text(raw: Any) -> str:
    if raw is None:
        return ""
    s = str(raw).strip()
    if s.lower() in {"null", "none", "nan"}:
        return ""
    return s


def clean_phone_text(raw: Any) -> str:
    """Preserve mobile/phone values strictly as text without scientific notation."""
    s = clean_text(raw)
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s


def clean_admission_number(raw: Any) -> str:
    s = clean_text(raw)
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s


def _format_cell_value(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


def _grid_to_headers_and_rows(raw_grid: list[list[Any]]) -> tuple[list[str], list[dict[str, str]]]:
    """Extract header row and normalized row dicts from an Excel worksheet grid."""
    str_rows = [[_format_cell_value(cell) for cell in row] for row in raw_grid]
    str_rows = [r for r in str_rows if any(r)]
    if not str_rows:
        raise ValueError("Spreadsheet is empty.")

    header_idx = 0
    for idx, row in enumerate(str_rows[:15]):
        norms = {normalize_header_key(c) for c in row if c}
        if norms & {"admno", "admissionno", "admissionnumber", "admnno"} and norms & {"name", "studentname", "fullname"}:
            header_idx = idx
            break
        if len([c for c in row if c]) >= 3 and header_idx == 0:
            header_idx = idx

    raw_headers = str_rows[header_idx]
    headers: list[str] = []
    for i, h in enumerate(raw_headers):
        headers.append(h.strip() if h and h.strip() else f"Column_{i + 1}")

    rows: list[dict[str, str]] = []
    for row in str_rows[header_idx + 1:]:
        cleaned = {
            headers[i]: (row[i].strip() if i < len(row) else "")
            for i in range(len(headers))
            if not headers[i].startswith("Column_")
        }
        if any(cleaned.values()):
            rows.append(cleaned)
    return [h for h in headers if not h.startswith("Column_")], rows


def _parse_excel_bytes(file_bytes: bytes) -> tuple[list[str], list[dict[str, str]]]:
    """Parse .xlsx (zip) or .xls (OLE) student files into headers + row dicts."""
    if file_bytes.startswith(b"PK\x03\x04"):
        try:
            import openpyxl
        except ImportError as exc:
            raise ValueError(f"openpyxl is required to read .xlsx files: {exc}") from exc
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        try:
            for ws in wb.worksheets:
                grid = [list(r) for r in ws.iter_rows(values_only=True)]
                if any(any(cell is not None and str(cell).strip() != "" for cell in r) for r in grid):
                    return _grid_to_headers_and_rows(grid)
        finally:
            wb.close()
        raise ValueError("Excel workbook contains no data rows.")

    if file_bytes.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        try:
            import xlrd
        except ImportError as exc:
            raise ValueError(f"xlrd is required to read .xls files: {exc}") from exc
        wb = xlrd.open_workbook(file_contents=file_bytes)
        for sheet in wb.sheets():
            if sheet.nrows > 0:
                grid = []
                for rx in range(sheet.nrows):
                    row_vals = []
                    for cx in range(sheet.ncols):
                        cell = sheet.cell(rx, cx)
                        if cell.ctype == xlrd.XL_CELL_DATE:
                            dt = xlrd.xldate_as_datetime(cell.value, wb.datemode)
                            row_vals.append(dt.strftime("%Y-%m-%d"))
                        else:
                            row_vals.append(cell.value)
                    grid.append(row_vals)
                return _grid_to_headers_and_rows(grid)
        raise ValueError("Excel .xls workbook contains no data rows.")

    raise ValueError("Unsupported Excel format.")


def parse_students_csv_bytes(file_bytes: bytes) -> tuple[list[str], list[dict[str, str]]]:
    """Decode CSV or Excel (.xlsx / .xls) bytes safely and return headers + row dicts."""
    if not file_bytes:
        raise ValueError("Uploaded file is empty.")

    if file_bytes.startswith(b"PK\x03\x04") or file_bytes.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return _parse_excel_bytes(file_bytes)

    text = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = file_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if not text:
        raise ValueError("Unable to decode file. Save it as UTF-8 CSV or Excel (.xlsx) and retry.")

    # Normalize bare CR / CRLF line endings and open StringIO with newline="" so csv handles embedded newlines cleanly
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    try:
        stream = io.StringIO(normalized, newline="")
        sample = normalized[:4096]
        dialect = csv.excel
        try:
            if sample.strip():
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(stream, dialect=dialect)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row.")
        headers = [h.strip() for h in reader.fieldnames if h is not None]
        rows: list[dict[str, str]] = []
        for raw_row in reader:
            if not raw_row:
                continue
            cleaned = {(k or "").strip(): (v or "").strip() for k, v in raw_row.items() if k is not None}
            if any(cleaned.values()):
                rows.append(cleaned)
        return headers, rows
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV formatting ({exc}). Try saving as UTF-8 CSV or .xlsx Excel and re-uploading.") from exc


def _extract_mapped_row(row: dict[str, str]) -> dict[str, str]:
    """Map raw CSV row by flexible header matching across all 41 fields."""
    by_norm = {normalize_header_key(k): v for k, v in row.items()}

    def get(*candidates: str) -> str:
        for cand in candidates:
            val = by_norm.get(normalize_header_key(cand))
            if val is not None:
                return val.strip()
        return ""

    return {
        "sl_no": get("Sl.No.", "Sl No", "SlNo"),
        "admission_number": clean_admission_number(get("Adm. No", "Adm No", "Admission No", "Admission Number")),
        "adm_date": get("Adm. Date", "Adm Date", "Admission Date"),
        "admit_course": get("Admit Course"),
        "name": get("Name", "Student Name", "Full Name"),
        "gender": get("Gender"),
        "course": get("Course", "Class", "Std"),
        "division": get("Division", "Div", "Section"),
        "dob": get("DOB", "Date of Birth"),
        "fathers_name": get("Fathers Name", "Father Name", "Father's Name"),
        "mothers_name": get("Mothers Name", "Mother Name", "Mother's Name"),
        "guardian_mobile_no": clean_phone_text(get("Guardian MobileNo", "Guardian Mobile No", "Guardian Mobile")),
        "phone": clean_phone_text(get("Phone", "Phone No")),
        "present_address": get("Present Address", "Address"),
        "admit_medium": get("Admit Medium"),
        "age_as_on_ref": get("Age As 0n 30/Nov/2026", "Age As On 30/Nov/2026", "Age"),
        "area": get("Area"),
        "bus": get("Bus"),
        "bus_route": get("Bus Route"),
        "bus_stop": get("Bus Stop"),
        "caste": get("Caste"),
        "class_no": get("Class No", "Roll No", "Roll Number"),
        "dob_in_words": get("DOB In Words"),
        "father_mobile": clean_phone_text(get("Father Mobile", "Father MobileNo")),
        "father_occupation": get("Father Occupation"),
        "guardian_from_admission_register": get("Guardian From Admission Register"),
        "guardian_occupation": get("Guardian Occupation"),
        "guardian_relation": get("Guardian Relation"),
        "mother_mobile": clean_phone_text(get("Mother Mobile", "Mother MobileNo")),
        "mother_occupation": get("Mother Occupation"),
        "mother_tongue": get("Mother Tongue"),
        "nationality": get("Nationality"),
        "no_of_years": get("No of Years"),
        "place_of_birth": get("Place of Birth"),
        "present_guardian": get("Present Guardian"),
        "present_guardian_occupation": get("Present Guardian Occupation"),
        "present_guardian_relation": get("Present Guardian Relation"),
        "present_medium": get("Present Medium"),
        "prev_school_details": get("Prev School Details"),
        "religion": get("Religion"),
        "reservation": get("Reservation"),
    }


def validate_and_prepare_students_csv(
    file_bytes: bytes,
    academic_year_name: str = "2026-27",
) -> dict[str, Any]:
    """Validate CSV rows without mutating the database, returning preview & error details."""
    headers, raw_rows = parse_students_csv_bytes(file_bytes)
    existing_adm = set(Student.objects.values_list("admission_number", flat=True))
    seen_in_file: set[str] = set()

    preview_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    classes_detected: set[str] = set()
    divisions_detected: set[str] = set()
    valid_records: list[dict[str, Any]] = []

    create_count = 0
    update_count = 0

    for idx, raw_row in enumerate(raw_rows, start=2):
        mapped = _extract_mapped_row(raw_row)
        adm_no = mapped["admission_number"]
        name = mapped["name"]

        if not adm_no:
            errors.append({"row": idx, "admission_number": "", "name": name, "error": "Missing Adm. No"})
            continue
        if not name:
            errors.append({"row": idx, "admission_number": adm_no, "name": "", "error": "Missing student Name"})
            continue
        if adm_no in seen_in_file:
            errors.append({"row": idx, "admission_number": adm_no, "name": name, "error": f"Duplicate Adm. No '{adm_no}' inside CSV"})
            continue
        seen_in_file.add(adm_no)

        adm_date, adm_err = parse_csv_date(mapped["adm_date"])
        dob_date, dob_err = parse_csv_date(mapped["dob"])
        if adm_err:
            warnings.append({"row": idx, "admission_number": adm_no, "warning": f"Adm. Date: {adm_err}"})
        if dob_err:
            warnings.append({"row": idx, "admission_number": adm_no, "warning": f"DOB: {dob_err}"})

        norm_class, class_code, class_order = normalize_class_value(mapped["course"])
        div_name = mapped["division"].upper()
        if norm_class:
            classes_detected.add(norm_class)
            if div_name:
                divisions_detected.add(f"{norm_class} - {div_name}")

        sl_no_int = None
        if mapped["sl_no"]:
            try:
                sl_no_int = int(float(mapped["sl_no"]))
            except ValueError:
                sl_no_int = None

        action = "UPDATE" if adm_no in existing_adm else "CREATE"
        if action == "UPDATE":
            update_count += 1
        else:
            create_count += 1

        prepared = {
            "row": idx,
            "action": action,
            "sl_no": sl_no_int,
            "admission_number": adm_no,
            "admission_date": adm_date,
            "dob": dob_date,
            "norm_class": norm_class,
            "class_code": class_code,
            "class_order": class_order,
            "division_name": div_name,
            "mapped": mapped,
        }
        valid_records.append(prepared)
        if len(preview_rows) < 50:
            preview_rows.append(
                {
                    "row": idx,
                    "action": action,
                    "admission_number": adm_no,
                    "name": name,
                    "course_raw": mapped["course"],
                    "normalized_class": norm_class,
                    "division": div_name,
                    "gender": mapped["gender"],
                    "guardian_mobile_no": mapped["guardian_mobile_no"],
                    "fathers_name": mapped["fathers_name"],
                    "admission_date": adm_date.isoformat() if adm_date else None,
                    "dob": dob_date.isoformat() if dob_date else None,
                }
            )

    norm_headers = {normalize_header_key(h) for h in headers}
    missing_expected_headers = [
        h for h in EXPECTED_CSV_HEADERS if normalize_header_key(h) not in norm_headers
    ]

    return {
        "academic_year": academic_year_name,
        "headers_count": len(headers),
        "headers": headers,
        "missing_expected_headers": missing_expected_headers,
        "total_rows": len(raw_rows),
        "valid_count": len(valid_records),
        "create_count": create_count,
        "update_count": update_count,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "classes_detected": sorted(classes_detected),
        "divisions_detected": sorted(divisions_detected),
        "preview_rows": preview_rows,
        "errors": errors[:200],
        "warnings": warnings[:200],
        "valid_records_internal": valid_records,
    }


def commit_students_csv_import(
    file_bytes: bytes,
    file_name: str,
    academic_year_name: str = "2026-27",
    update_existing: bool = True,
    actor=None,
) -> dict[str, Any]:
    """Import validated student CSV into normalized PostgreSQL tables atomically."""
    validation = validate_and_prepare_students_csv(file_bytes, academic_year_name=academic_year_name)
    valid_records = validation.pop("valid_records_internal")
    errors = list(validation["errors"])

    created_count = 0
    updated_count = 0
    skipped_count = 0

    with transaction.atomic():
        acad_year, _ = AcademicYear.objects.get_or_create(
            name=academic_year_name,
            defaults={"is_current": True, "is_active": True},
        )
        class_cache: dict[str, SchoolClass] = {c.name: c for c in SchoolClass.objects.all()}
        div_cache: dict[tuple[str, str], Division] = {
            (str(d.school_class_id), d.name.upper()): d
            for d in Division.objects.select_related("school_class").all()
        }

        for item in valid_records:
            m = item["mapped"]
            adm_no = item["admission_number"]

            school_cls = None
            if item["norm_class"]:
                school_cls = class_cache.get(item["norm_class"])
                if not school_cls:
                    school_cls = SchoolClass.objects.create(
                        name=item["norm_class"],
                        code=item["class_code"],
                        display_order=item["class_order"],
                    )
                    class_cache[school_cls.name] = school_cls

            division_obj = None
            if school_cls and item["division_name"]:
                div_key = (str(school_cls.id), item["division_name"])
                division_obj = div_cache.get(div_key)
                if not division_obj:
                    division_obj = Division.objects.create(
                        school_class=school_cls,
                        name=item["division_name"],
                    )
                    div_cache[div_key] = division_obj

            existing = Student.objects.filter(admission_number=adm_no).first()
            if existing and not update_existing:
                skipped_count += 1
                continue

            student_defaults = {
                "sl_no": item["sl_no"],
                "admission_date": item["admission_date"],
                "admit_course": m["admit_course"],
                "full_name": m["name"],
                "gender": m["gender"],
                "current_class": school_cls,
                "course_raw": m["course"],
                "division": division_obj,
                "division_raw": m["division"],
                "roll_number": m["class_no"],
                "academic_year": acad_year,
                "dob": item["dob"],
                "dob_in_words": m["dob_in_words"],
                "age_as_on_ref": m["age_as_on_ref"],
            }

            wa_from_guardian = m["guardian_mobile_no"] or m["father_mobile"] or m["mother_mobile"] or m["phone"]
            if existing:
                for k, v in student_defaults.items():
                    setattr(existing, k, v)
                if not existing.whatsapp_number and wa_from_guardian:
                    existing.whatsapp_number = wa_from_guardian
                    existing.whatsapp_consent = True
                existing.save()
                student_obj = existing
                updated_count += 1
            else:
                student_obj = Student.objects.create(
                    admission_number=adm_no,
                    status=Student.STATUS_ACTIVE,
                    whatsapp_number=wa_from_guardian,
                    whatsapp_consent=bool(wa_from_guardian),
                    **student_defaults,
                )
                created_count += 1

            StudentGuardian.objects.update_or_create(
                student=student_obj,
                defaults={
                    "fathers_name": m["fathers_name"],
                    "father_mobile": m["father_mobile"],
                    "father_occupation": m["father_occupation"],
                    "mothers_name": m["mothers_name"],
                    "mother_mobile": m["mother_mobile"],
                    "mother_occupation": m["mother_occupation"],
                    "guardian_mobile_no": m["guardian_mobile_no"],
                    "phone": m["phone"],
                    "guardian_from_admission_register": m["guardian_from_admission_register"],
                    "guardian_occupation": m["guardian_occupation"],
                    "guardian_relation": m["guardian_relation"],
                    "present_guardian": m["present_guardian"],
                    "present_guardian_occupation": m["present_guardian_occupation"],
                    "present_guardian_relation": m["present_guardian_relation"],
                    "present_address": m["present_address"],
                },
            )

            StudentAdditionalDetail.objects.update_or_create(
                student=student_obj,
                defaults={
                    "admit_medium": m["admit_medium"],
                    "present_medium": m["present_medium"],
                    "area": m["area"],
                    "caste": m["caste"],
                    "mother_tongue": m["mother_tongue"],
                    "nationality": m["nationality"],
                    "no_of_years": m["no_of_years"],
                    "place_of_birth": m["place_of_birth"],
                    "prev_school_details": m["prev_school_details"],
                    "religion": m["religion"],
                    "reservation": m["reservation"],
                },
            )

            StudentTransport.objects.update_or_create(
                student=student_obj,
                defaults={
                    "bus": m["bus"],
                    "bus_route": m["bus_route"],
                    "bus_stop": m["bus_stop"],
                },
            )

            StudentEnrollment.objects.update_or_create(
                student=student_obj,
                academic_year=acad_year,
                defaults={
                    "school_class": school_cls,
                    "division": division_obj,
                    "roll_number": m["class_no"],
                    "status": StudentEnrollment.STATUS_ENROLLED,
                    "is_current": True,
                },
            )

        import_log = StudentImportLog.objects.create(
            file_name=file_name[:255],
            academic_year_label=academic_year_name,
            total_rows=validation["total_rows"],
            created_count=created_count,
            updated_count=updated_count,
            skipped_count=skipped_count,
            error_count=len(errors),
            errors_json=errors[:200],
            imported_by=actor if getattr(actor, "is_authenticated", False) else None,
            imported_by_username=actor.username if getattr(actor, "is_authenticated", False) else "cli",
        )

        photos_matched = 0
        try:
            photo_dir = StudentPhotoConfig.get_solo().resolved_dir()
            photos_matched, _ = scan_local_photo_folder(photo_dir, only_missing=True)
        except Exception:
            photos_matched = 0

    return {
        "import_log_id": str(import_log.id),
        "academic_year": academic_year_name,
        "total_rows": validation["total_rows"],
        "created_count": created_count,
        "updated_count": updated_count,
        "skipped_count": skipped_count,
        "error_count": len(errors),
        "warning_count": validation["warning_count"],
        "photos_matched": photos_matched,
        "classes_detected": validation["classes_detected"],
        "divisions_detected": validation["divisions_detected"],
        "errors": errors,
        "warnings": validation["warnings"],
    }


def export_students_csv_bytes(students_qs) -> bytes:
    """Export students preserving all 41 original columns."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(EXPECTED_CSV_HEADERS + ["Status", "WhatsApp Number", "WhatsApp Consent"])

    for s in students_qs.select_related(
        "current_class", "division", "academic_year", "guardian", "additional_detail", "transport"
    ):
        g = getattr(s, "guardian", None)
        a = getattr(s, "additional_detail", None)
        t = getattr(s, "transport", None)
        writer.writerow([
            s.sl_no or "",
            s.admission_number,
            s.admission_date.strftime("%d/%b/%Y") if s.admission_date else "",
            s.admit_course,
            s.full_name,
            s.gender,
            s.course_raw or (s.current_class.code if s.current_class else ""),
            s.division_raw or (s.division.name if s.division else ""),
            s.dob.strftime("%d/%b/%Y") if s.dob else "",
            g.fathers_name if g else "",
            g.mothers_name if g else "",
            g.guardian_mobile_no if g else "",
            g.phone if g else "",
            g.present_address if g else "",
            a.admit_medium if a else "",
            s.age_as_on_ref,
            a.area if a else "",
            t.bus if t else "",
            t.bus_route if t else "",
            t.bus_stop if t else "",
            a.caste if a else "",
            s.roll_number,
            s.dob_in_words,
            g.father_mobile if g else "",
            g.father_occupation if g else "",
            g.guardian_from_admission_register if g else "",
            g.guardian_occupation if g else "",
            g.guardian_relation if g else "",
            g.mother_mobile if g else "",
            g.mother_occupation if g else "",
            a.mother_tongue if a else "",
            a.nationality if a else "",
            a.no_of_years if a else "",
            a.place_of_birth if a else "",
            g.present_guardian if g else "",
            g.present_guardian_occupation if g else "",
            g.present_guardian_relation if g else "",
            a.present_medium if a else "",
            a.prev_school_details if a else "",
            a.religion if a else "",
            a.reservation if a else "",
            s.status,
            s.whatsapp_number,
            "Yes" if s.whatsapp_consent else "No",
        ])
    return buf.getvalue().encode("utf-8-sig")
