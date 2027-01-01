"""Idempotent read-only student sync from GJ School SQL Server (OFFICE2\\GJ) into local SQLite + Supabase."""

from __future__ import annotations

import logging
import re
import shutil
from datetime import date, datetime
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import transaction

from attendance.services.cloud_sync_service import sync_lightweight_students_to_supabase
from integrations.gjschool_reader import fetch_gjschool_students_snapshot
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
from students.services.csv_import_service import (
    clean_admission_number,
    clean_phone_text,
    clean_text,
    normalize_class_value,
    parse_csv_date,
)
from students.services.photo_service import scan_local_photo_folder

logger = logging.getLogger(__name__)


def _coerce_date(val: Any) -> date | None:
    if val is None or val == "":
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    d, _ = parse_csv_date(str(val))
    return d


def _detect_image_ext(path: Path) -> str | None:
    try:
        with open(path, "rb") as fp:
            hdr = fp.read(16)
        if hdr.startswith(b"\xff\xd8\xff"):
            return ".jpg"
        if hdr.startswith(b"\x89PNG\r\n\x1a\n"):
            return ".png"
        if hdr.startswith(b"RIFF") and b"WEBP" in hdr:
            return ".webp"
    except OSError:
        pass
    return None


def _sync_student_photo(
    student: Student,
    source_id: str,
    linked_files_dir: Path,
    dest_dir: Path,
) -> bool:
    if not linked_files_dir.exists():
        return False

    candidates = []
    for key in [student.admission_number, source_id]:
        k = (key or "").strip()
        if not k:
            continue
        candidates.extend(
            [
                linked_files_dir / k,
                linked_files_dir / f"{k}.jpg",
                linked_files_dir / f"{k}.jpeg",
                linked_files_dir / f"{k}.png",
            ]
        )

    src_file: Path | None = None
    ext: str | None = None
    for cand in candidates:
        if cand.is_file():
            detected = _detect_image_ext(cand)
            if detected:
                src_file = cand
                ext = detected
                break
    if not src_file or not ext:
        return False

    safe_adm = re.sub(r"[^A-Za-z0-9_-]", "_", student.admission_number)
    rel_name = f"{safe_adm}{ext}"
    dest_path = (dest_dir / rel_name).resolve()
    if not str(dest_path).startswith(str(dest_dir.resolve())):
        return False

    try:
        if not dest_path.exists() or dest_path.stat().st_size != src_file.stat().st_size:
            shutil.copy2(src_file, dest_path)
        if student.photo_filename != rel_name:
            student.photo_filename = rel_name
            student.save(update_fields=["photo_filename", "updated_at"])
        return True
    except OSError as exc:
        logger.debug("Skipping photo copy for %s: %s", student.admission_number, exc)
        return False


def sync_students_from_gjschool(
    academic_year_name: str = "2026-27",
    server: str | None = None,
    database: str | None = None,
    user: str | None = None,
    password: str | None = None,
    sync_photos: bool = True,
    actor=None,
) -> dict[str, Any]:
    """Read-only sync from OFFICE2\\GJ (SCHOOL2627) into local SQLite + lightweight Supabase sync."""
    snapshot = fetch_gjschool_students_snapshot(
        server=server,
        database=database,
        user=user,
        password=password,
    )

    photo_cfg = StudentPhotoConfig.get_solo()
    dest_photo_dir = photo_cfg.resolved_dir()
    if sync_photos:
        dest_photo_dir.mkdir(parents=True, exist_ok=True)
    linked_files_dir = Path(
        getattr(settings, "GJSCHOOL_PHOTOS_DIR", r"\\Office2\d\GJSOFTWARES\GJSCHOOL\DATA\linkedFiles")
    )

    created_count = 0
    updated_count = 0
    skipped_count = 0
    photos_synced = 0

    from attendance.models import AuditLog

    deleted_adms = {
        clean_admission_number(x)
        for x in AuditLog.objects.filter(action="DELETE_STUDENT").values_list("target_id", flat=True)
        if x
    }

    with transaction.atomic():
        year_obj, _ = AcademicYear.objects.get_or_create(
            name=academic_year_name or "2026-27",
            defaults={"is_current": True, "is_active": True},
        )
        cls_cache: dict[str, SchoolClass] = {c.name: c for c in SchoolClass.objects.all()}
        div_cache: dict[tuple[str, str], Division] = {
            (str(d.school_class_id), d.name): d for d in Division.objects.all()
        }

        for row in snapshot.students:
            adm_no = clean_admission_number(row.get("admission_number"))
            full_name = clean_text(row.get("full_name"))
            if not adm_no or not full_name or adm_no in deleted_adms:
                skipped_count += 1
                continue

            cls_name, cls_code, disp_order = normalize_class_value(row.get("course_raw") or "")
            cls_obj = None
            if cls_name:
                cls_obj = cls_cache.get(cls_name)
                if cls_obj is None:
                    cls_obj, _ = SchoolClass.objects.get_or_create(
                        name=cls_name,
                        defaults={"code": cls_code, "display_order": disp_order, "is_active": True},
                    )
                    cls_cache[cls_name] = cls_obj

            div_name = clean_text(row.get("division_raw"))
            div_obj = None
            if cls_obj and div_name:
                d_key = (str(cls_obj.id), div_name)
                div_obj = div_cache.get(d_key)
                if div_obj is None:
                    div_obj, _ = Division.objects.get_or_create(
                        school_class=cls_obj,
                        name=div_name,
                        defaults={"is_active": True},
                    )
                    div_cache[d_key] = div_obj

            g_mobile = clean_phone_text(row.get("guardian_mobile_no"))
            f_mobile = clean_phone_text(row.get("father_mobile"))
            m_mobile = clean_phone_text(row.get("mother_mobile"))
            phone = clean_phone_text(row.get("phone"))
            wa_num = g_mobile or f_mobile or m_mobile or phone

            existing = Student.objects.filter(admission_number=adm_no).first()
            stu_defaults = {
                "sl_no": int(row["sl_no"]) if str(row.get("sl_no") or "").isdigit() else None,
                "admission_date": _coerce_date(row.get("admission_date")),
                "admit_course": clean_text(row.get("admit_course"))[:100],
                "full_name": full_name[:200],
                "gender": clean_text(row.get("gender"))[:32],
                "current_class": cls_obj,
                "course_raw": clean_text(row.get("course_raw"))[:100],
                "division": div_obj,
                "division_raw": div_name[:32],
                "roll_number": clean_text(row.get("roll_number"))[:32],
                "academic_year": year_obj,
                "dob": _coerce_date(row.get("dob")),
                "dob_in_words": clean_text(row.get("dob_in_words"))[:200],
                "status": row.get("status") or Student.STATUS_ACTIVE,
            }

            if existing is None:
                stu = Student.objects.create(
                    admission_number=adm_no,
                    whatsapp_number=wa_num[:32],
                    **stu_defaults,
                )
                created_count += 1
            else:
                dirty = False
                for k, v in stu_defaults.items():
                    if getattr(existing, k) != v and v not in (None, ""):
                        setattr(existing, k, v)
                        dirty = True
                if not existing.whatsapp_number and wa_num:
                    existing.whatsapp_number = wa_num[:32]
                    dirty = True
                if dirty:
                    existing.save()
                    updated_count += 1
                else:
                    skipped_count += 1
                stu = existing

            StudentGuardian.objects.update_or_create(
                student=stu,
                defaults={
                    "fathers_name": clean_text(row.get("fathers_name"))[:200],
                    "father_mobile": f_mobile[:32],
                    "father_occupation": clean_text(row.get("father_occupation"))[:120],
                    "mothers_name": clean_text(row.get("mothers_name"))[:200],
                    "mother_mobile": m_mobile[:32],
                    "mother_occupation": clean_text(row.get("mother_occupation"))[:120],
                    "guardian_mobile_no": g_mobile[:32],
                    "phone": phone[:32],
                    "present_guardian": clean_text(row.get("present_guardian"))[:200],
                    "present_guardian_relation": clean_text(row.get("present_guardian_relation"))[:64],
                    "present_address": clean_text(row.get("present_address")),
                },
            )
            StudentAdditionalDetail.objects.update_or_create(
                student=stu,
                defaults={
                    "admit_medium": clean_text(row.get("admit_medium"))[:64],
                    "present_medium": clean_text(row.get("present_medium"))[:64],
                    "area": clean_text(row.get("area"))[:120],
                    "caste": clean_text(row.get("caste"))[:100],
                    "mother_tongue": clean_text(row.get("mother_tongue"))[:64],
                    "nationality": clean_text(row.get("nationality"))[:64],
                    "religion": clean_text(row.get("religion"))[:64],
                },
            )
            StudentTransport.objects.update_or_create(
                student=stu,
                defaults={
                    "bus": clean_text(row.get("bus"))[:100],
                    "bus_route": clean_text(row.get("bus_route"))[:150],
                    "bus_stop": clean_text(row.get("bus_stop"))[:150],
                },
            )
            StudentEnrollment.objects.update_or_create(
                student=stu,
                academic_year=year_obj,
                defaults={
                    "school_class": cls_obj,
                    "division": div_obj,
                    "roll_number": stu.roll_number,
                    "status": StudentEnrollment.STATUS_ENROLLED,
                },
            )

            if sync_photos and _sync_student_photo(
                stu, str(row.get("source_student_id") or ""), linked_files_dir, dest_photo_dir
            ):
                photos_synced += 1

        if sync_photos:
            folder_matched, _ = scan_local_photo_folder(dest_photo_dir, only_missing=True)
            photos_synced += folder_matched

        actor_user = actor if (actor and getattr(actor, "is_authenticated", False)) else None
        StudentImportLog.objects.create(
            file_name=f"GJSCHOOL:{snapshot.server}/{snapshot.database} ({snapshot.student_table})"[:255],
            academic_year_label=academic_year_name,
            total_rows=len(snapshot.students),
            created_count=created_count,
            updated_count=updated_count,
            skipped_count=skipped_count,
            error_count=0,
            imported_by=actor_user,
            imported_by_username=getattr(actor_user, "username", "") if actor_user else "gjschool_auto_sync",
        )

    cloud_res = sync_lightweight_students_to_supabase()
    return {
        "ok": True,
        "server": snapshot.server,
        "database": snapshot.database,
        "student_table": snapshot.student_table,
        "total_fetched": len(snapshot.students),
        "created_count": created_count,
        "updated_count": updated_count,
        "skipped_count": skipped_count,
        "photos_synced": photos_synced,
        "cloud_sync": cloud_res,
    }
