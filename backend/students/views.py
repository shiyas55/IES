"""API views for IES Central Student Database, CSV Import, and Student Attendance."""

from __future__ import annotations

import csv
import io
import mimetypes
import os
import re
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Max, Q
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from attendance.models import AuditLog, Employee, UserProfile, WhatsAppDeliveryLog
from attendance.permissions import get_user_role, is_super_admin
from attendance.services.whatsapp_service import normalize_whatsapp_phone
from students.models import (
    AcademicYear,
    Division,
    SchoolClass,
    Student,
    StudentAdditionalDetail,
    StudentAttendance,
    StudentEnrollment,
    StudentGuardian,
    StudentImportLog,
    StudentPhotoConfig,
    StudentTransport,
    TeacherLoginLog,
)
from students.permissions import (
    CanAccessStudentsBilling,
    CanMarkStudentAttendance,
    IsStudentAdmin,
)
from students.serializers import (
    AcademicYearSerializer,
    DivisionSerializer,
    SchoolClassSerializer,
    StudentAdditionalDetailSerializer,
    StudentAttendanceSerializer,
    StudentBillingSerializer,
    StudentEnrollmentSerializer,
    StudentGuardianSerializer,
    StudentImportLogSerializer,
    StudentMinimalTeacherSerializer,
    StudentTransportSerializer,
)
from students.services.csv_import_service import (
    commit_students_csv_import,
    export_students_csv_bytes,
    normalize_class_value,
    validate_and_prepare_students_csv,
)


def _audit(request, action: str, target_model: str, target_id: str, summary: str) -> None:
    user = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
    AuditLog.objects.create(
        actor=user,
        actor_username=user.username if user else "system",
        action=action,
        target_model=target_model,
        target_id=str(target_id),
        summary=summary,
    )


def _teacher_assigned_division_ids(user) -> list:
    return list(Division.objects.filter(class_teacher=user).values_list("id", flat=True))


@api_view(["GET", "POST"])
@permission_classes([CanAccessStudentsBilling])
def academic_years_view(request):
    if request.method == "GET":
        qs = AcademicYear.objects.all()
        if not qs.exists():
            AcademicYear.get_current()
            qs = AcademicYear.objects.all()
        return Response(AcademicYearSerializer(qs, many=True).data)

    if get_user_role(request.user) != UserProfile.ROLE_ADMIN:
        return Response({"detail": "Only administrators can manage academic years."}, status=403)
    ser = AcademicYearSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    with transaction.atomic():
        if ser.validated_data.get("is_current"):
            AcademicYear.objects.update(is_current=False)
        obj = ser.save()
    return Response(AcademicYearSerializer(obj).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([CanAccessStudentsBilling])
def classes_and_divisions_view(request):
    qs = SchoolClass.objects.prefetch_related("divisions__class_teacher__profile").filter(is_active=True)
    if get_user_role(request.user) == UserProfile.ROLE_TEACHER:
        div_ids = _teacher_assigned_division_ids(request.user)
        if not div_ids:
            return Response([])
        qs = qs.filter(divisions__id__in=div_ids).distinct()
        data = []
        for cls in qs:
            divs = [d for d in cls.divisions.all() if d.id in div_ids]
            c_ser = SchoolClassSerializer(cls).data
            c_ser["divisions"] = DivisionSerializer(divs, many=True).data
            data.append(c_ser)
        return Response(data)
    return Response(SchoolClassSerializer(qs, many=True).data)


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
def create_class_or_division_view(request):
    kind = (request.data.get("kind") or "CLASS").upper()
    if kind == "CLASS_DIVISION":
        raw_cls = (request.data.get("class_name") or "").strip()
        div_name = (request.data.get("division_name") or "A").strip() or "A"
        if not raw_cls:
            return Response({"detail": "Class name is required."}, status=400)
        norm_name, norm_code, order = normalize_class_value(raw_cls)
        cls_obj, _ = SchoolClass.objects.get_or_create(
            name=norm_name or raw_cls,
            defaults={"code": norm_code or raw_cls, "display_order": order},
        )
        div_obj, _ = Division.objects.get_or_create(school_class=cls_obj, name=div_name.upper())
        _schedule_students_cloud_sync()
        return Response(
            {
                "class": SchoolClassSerializer(cls_obj).data,
                "division": DivisionSerializer(div_obj).data,
            },
            status=201,
        )
    if kind == "DIVISION":
        ser = DivisionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        obj = ser.save()
        _schedule_students_cloud_sync()
        return Response(DivisionSerializer(obj).data, status=201)
    ser = SchoolClassSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    obj = ser.save()
    _schedule_students_cloud_sync()
    return Response(SchoolClassSerializer(obj).data, status=201)


@api_view(["GET"])
@permission_classes([CanAccessStudentsBilling])
def students_list_view(request):
    qs = Student.objects.select_related(
        "current_class", "division", "academic_year", "guardian"
    ).all()

    role = get_user_role(request.user)
    if role == UserProfile.ROLE_TEACHER:
        div_ids = _teacher_assigned_division_ids(request.user)
        if not div_ids:
            return Response({"total": 0, "results": []})
        qs = qs.filter(division_id__in=div_ids)

    q = (request.query_params.get("q") or "").strip()
    if q:
        if role == UserProfile.ROLE_TEACHER:
            qs = qs.filter(
                Q(full_name__icontains=q)
                | Q(admission_number__icontains=q)
                | Q(roll_number__icontains=q)
            )
        else:
            qs = qs.filter(
                Q(full_name__icontains=q)
                | Q(admission_number__icontains=q)
                | Q(guardian__guardian_mobile_no__icontains=q)
                | Q(guardian__father_mobile__icontains=q)
                | Q(guardian__mother_mobile__icontains=q)
                | Q(guardian__phone__icontains=q)
                | Q(whatsapp_number__icontains=q)
                | Q(current_class__name__icontains=q)
                | Q(division__name__icontains=q)
            )

    class_id = request.query_params.get("class_id")
    if class_id:
        qs = qs.filter(current_class_id=class_id)
    division_id = request.query_params.get("division_id")
    if division_id:
        qs = qs.filter(division_id=division_id)
    status_filter = request.query_params.get("status")
    if status_filter:
        qs = qs.filter(status=status_filter.upper())

    try:
        limit = max(1, min(int(request.query_params.get("limit", 150) or 150), 1000))
    except ValueError:
        limit = 150
    try:
        offset = max(0, int(request.query_params.get("offset", 0) or 0))
    except ValueError:
        offset = 0
    total = qs.count()
    items = qs[offset : offset + limit]
    serializer_cls = StudentMinimalTeacherSerializer if role == UserProfile.ROLE_TEACHER else StudentBillingSerializer
    return Response({
        "total": total,
        "offset": offset,
        "limit": limit,
        "results": serializer_cls(items, many=True).data,
    })


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
def quick_register_student_view(request):
    """Super Admin ONLY: register a student without duplicate admission numbers."""
    data = request.data
    adm_no = str(data.get("admission_number") or "").strip()
    full_name = str(data.get("full_name") or "").strip()
    if not adm_no or not full_name:
        return Response(
            {"detail": "Admission number and student name are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if Student.objects.filter(admission_number=adm_no).exists():
        return Response(
            {"detail": f"Student with admission number '{adm_no}' already exists."},
            status=status.HTTP_409_CONFLICT,
        )

    class_id = data.get("class_id")
    division_id = data.get("division_id")
    acad_id = data.get("academic_year_id")
    school_cls = SchoolClass.objects.filter(pk=class_id).first() if class_id else None
    division = Division.objects.filter(pk=division_id).first() if division_id else None
    acad_year = (
        AcademicYear.objects.filter(pk=acad_id).first()
        if acad_id
        else AcademicYear.get_current()
    )

    guardian_mob = str(data.get("mobile_number") or data.get("guardian_mobile_no") or "").strip()
    wa_num = str(data.get("whatsapp_number") or "").strip() or guardian_mob
    wa_consent = bool(data.get("whatsapp_consent")) if "whatsapp_consent" in data else bool(wa_num)

    with transaction.atomic():
        student = Student.objects.create(
            admission_number=adm_no,
            full_name=full_name,
            gender=str(data.get("gender") or "").strip(),
            current_class=school_cls,
            division=division,
            roll_number=str(data.get("roll_number") or "").strip(),
            academic_year=acad_year,
            whatsapp_number=wa_num,
            whatsapp_consent=wa_consent,
            status=Student.STATUS_ACTIVE,
        )
        StudentGuardian.objects.create(
            student=student,
            fathers_name=str(data.get("parent_name") or data.get("fathers_name") or "").strip(),
            guardian_mobile_no=guardian_mob,
            present_address=str(data.get("present_address") or "").strip(),
        )
        StudentAdditionalDetail.objects.create(student=student)
        StudentTransport.objects.create(student=student)
        StudentEnrollment.objects.create(
            student=student,
            academic_year=acad_year,
            school_class=school_cls,
            division=division,
            roll_number=student.roll_number,
            status=StudentEnrollment.STATUS_ENROLLED,
            is_current=True,
        )
        _audit(
            request,
            "QUICK_REGISTER_STUDENT",
            "Student",
            str(student.id),
            f"Registered student {student.admission_number} - {student.full_name}.",
        )

    _schedule_students_cloud_sync()
    return Response(StudentBillingSerializer(student).data, status=status.HTTP_201_CREATED)


@api_view(["GET", "PATCH"])
@permission_classes([CanAccessStudentsBilling])
def student_detail_view(request, pk):
    student = get_object_or_404(
        Student.objects.select_related(
            "current_class",
            "division",
            "academic_year",
            "guardian",
            "additional_detail",
            "transport",
        ),
        pk=pk,
    )
    role = get_user_role(request.user)
    if role == UserProfile.ROLE_TEACHER:
        div_ids = _teacher_assigned_division_ids(request.user)
        if not div_ids or student.division_id not in div_ids:
            return Response({"detail": "Access restricted to your assigned division."}, status=403)

    if request.method == "GET":
        from store.models import StorePayment, StoreSale, StoreSaleItem
        from decimal import Decimal

        can_sensitive = is_super_admin(request.user) or role == UserProfile.ROLE_PRINCIPAL
        is_teacher = role == UserProfile.ROLE_TEACHER
        sales_qs = StoreSale.objects.filter(student=student).order_by("-bill_date")
        active_sales = sales_qs.exclude(status=StoreSale.STATUS_CANCELLED)
        total_purchase = sum((s.total_amount for s in active_sales), Decimal("0.00"))
        total_paid = sum((s.paid_amount for s in active_sales), Decimal("0.00"))
        outstanding = sum((s.pending_amount for s in active_sales), Decimal("0.00"))

        purchase_history = [
            {
                "id": str(s.id),
                "bill_number": s.bill_number,
                "bill_date": s.bill_date.isoformat(),
                "total_amount": str(s.total_amount),
                "paid_amount": str(s.paid_amount),
                "pending_amount": str(s.pending_amount),
                "payment_mode": s.payment_mode,
                "payment_status": s.payment_status,
                "status": s.status,
                "items": [
                    {
                        "product_name": it.product_name,
                        "variant_label": it.variant_label,
                        "quantity": it.quantity,
                        "unit_rate": str(it.unit_rate),
                        "line_total": str(it.line_total),
                    }
                    for it in s.items.all()
                ],
            }
            for s in sales_qs[:100]
        ]

        payments_qs = StorePayment.objects.filter(student=student).order_by("-payment_date")[:100]
        payment_history = [
            {
                "id": str(p.id),
                "payment_number": p.payment_number,
                "bill_number": p.sale.bill_number if p.sale_id else "",
                "payment_date": p.payment_date.isoformat(),
                "amount": str(p.amount),
                "payment_method": p.payment_method,
                "transaction_reference": p.transaction_reference,
                "payment_type": p.payment_type,
            }
            for p in payments_qs
        ]

        att_qs = StudentAttendance.objects.filter(student=student).order_by("-attendance_date")[:60]

        guardian = getattr(student, "guardian", None)
        transport = getattr(student, "transport", None)
        additional = getattr(student, "additional_detail", None)

        payload = {
            "basic": (
                StudentMinimalTeacherSerializer(student).data
                if is_teacher
                else {
                    **StudentBillingSerializer(student).data,
                    "sl_no": student.sl_no,
                    "admission_date": student.admission_date.isoformat() if student.admission_date else None,
                    "admit_course": student.admit_course,
                    "course_raw": student.course_raw,
                    "division_raw": student.division_raw,
                    "dob": student.dob.isoformat() if student.dob else None,
                    "dob_in_words": student.dob_in_words,
                    "age_as_on_ref": student.age_as_on_ref,
                    "created_at": student.created_at.isoformat(),
                }
            ),
            "guardian": {} if is_teacher else (StudentGuardianSerializer(guardian).data if guardian else {}),
            "enrollments": StudentEnrollmentSerializer(
                student.enrollments.select_related("academic_year", "school_class", "division"),
                many=True,
            ).data,
            "transport": {} if is_teacher else (StudentTransportSerializer(transport).data if transport else {}),
            "attendance_history": StudentAttendanceSerializer(att_qs, many=True).data,
            "store_summary": {
                "total_bills": active_sales.count(),
                "total_purchase_amount": str(total_purchase),
                "total_paid_amount": str(total_paid),
                "outstanding_balance": str(outstanding),
                "purchase_history": purchase_history,
                "payment_history": payment_history,
            },
            "additional": (
                StudentAdditionalDetailSerializer(additional).data
                if (can_sensitive and additional)
                else None
            ),
        }
        return Response(payload)

    # PATCH update: Strictly Super Admin ONLY
    if not is_super_admin(request.user):
        return Response({"detail": "Only Super Admin can edit student records."}, status=403)

    data = request.data
    with transaction.atomic():
        # Storekeepers may update WhatsApp number/consent & basic contact; full edit for ADMIN
        if "whatsapp_number" in data:
            student.whatsapp_number = str(data.get("whatsapp_number") or "").strip()
        if "whatsapp_consent" in data:
            student.whatsapp_consent = bool(data.get("whatsapp_consent"))

        if role == UserProfile.ROLE_ADMIN:
            for field in (
                "full_name",
                "gender",
                "roll_number",
                "status",
                "dob_in_words",
                "age_as_on_ref",
                "admit_course",
            ):
                if field in data:
                    setattr(student, field, data[field] or "")
            if "class_id" in data:
                student.current_class = (
                    SchoolClass.objects.filter(pk=data["class_id"]).first()
                    if data["class_id"]
                    else None
                )
            if "division_id" in data:
                student.division = (
                    Division.objects.filter(pk=data["division_id"]).first()
                    if data["division_id"]
                    else None
                )
            if "dob" in data:
                student.dob = data["dob"] or None
            if "admission_date" in data:
                student.admission_date = data["admission_date"] or None

            if isinstance(data.get("guardian"), dict):
                g_obj, _ = StudentGuardian.objects.get_or_create(student=student)
                for k, v in data["guardian"].items():
                    if hasattr(g_obj, k) and k not in {"id", "student"}:
                        setattr(g_obj, k, v or "")
                g_obj.save()

            if isinstance(data.get("transport"), dict):
                t_obj, _ = StudentTransport.objects.get_or_create(student=student)
                for k, v in data["transport"].items():
                    if hasattr(t_obj, k) and k not in {"id", "student"}:
                        setattr(t_obj, k, v or "")
                t_obj.save()

            if isinstance(data.get("additional"), dict):
                a_obj, _ = StudentAdditionalDetail.objects.get_or_create(student=student)
                for k, v in data["additional"].items():
                    if hasattr(a_obj, k) and k not in {"id", "student"}:
                        setattr(a_obj, k, v or "")
                a_obj.save()

        student.save()
        _audit(
            request,
            "UPDATE_STUDENT",
            "Student",
            str(student.id),
            f"Updated student {student.admission_number} - {student.full_name}.",
        )
    _schedule_students_cloud_sync()
    return Response(StudentBillingSerializer(student).data)


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
def promote_students_view(request):
    """Promote/transfer selected students to a target class/division/academic year."""
    student_ids = request.data.get("student_ids") or []
    target_class_id = request.data.get("target_class_id")
    target_division_id = request.data.get("target_division_id")
    target_year_id = request.data.get("target_academic_year_id")
    new_status = request.data.get("status")

    target_cls = SchoolClass.objects.filter(pk=target_class_id).first() if target_class_id else None
    target_div = Division.objects.filter(pk=target_division_id).first() if target_division_id else None
    target_yr = (
        AcademicYear.objects.filter(pk=target_year_id).first()
        if target_year_id
        else AcademicYear.get_current()
    )

    updated = 0
    with transaction.atomic():
        for stu in Student.objects.filter(id__in=student_ids):
            if target_cls:
                stu.current_class = target_cls
            if target_division_id is not None:
                stu.division = target_div
            if target_yr:
                stu.academic_year = target_yr
            if new_status in {
                Student.STATUS_ACTIVE,
                Student.STATUS_INACTIVE,
                Student.STATUS_TRANSFERRED,
                Student.STATUS_PASSED_OUT,
            }:
                stu.status = new_status
            stu.save()

            StudentEnrollment.objects.filter(student=stu, is_current=True).update(is_current=False)
            StudentEnrollment.objects.update_or_create(
                student=stu,
                academic_year=target_yr,
                defaults={
                    "school_class": stu.current_class,
                    "division": stu.division,
                    "roll_number": stu.roll_number,
                    "status": (
                        StudentEnrollment.STATUS_TRANSFERRED
                        if stu.status == Student.STATUS_TRANSFERRED
                        else StudentEnrollment.STATUS_PROMOTED
                    ),
                    "is_current": True,
                },
            )
            updated += 1

        _audit(
            request,
            "PROMOTE_STUDENTS",
            "Student",
            "",
            f"Updated/promoted {updated} students.",
        )
    _schedule_students_cloud_sync()
    return Response({"updated_count": updated})


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
@parser_classes([MultiPartParser])
def students_csv_preview_view(request):
    upload = request.FILES.get("file")
    academic_year = (request.data.get("academic_year") or "2026-27").strip()
    if not upload:
        return Response({"detail": "CSV file is required."}, status=400)
    try:
        res = validate_and_prepare_students_csv(upload.read(), academic_year_name=academic_year)
        res.pop("valid_records_internal", None)
        return Response(res)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=400)


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
@parser_classes([MultiPartParser])
def students_csv_commit_view(request):
    upload = request.FILES.get("file")
    academic_year = (request.data.get("academic_year") or "2026-27").strip()
    update_existing = str(request.data.get("update_existing", "true")).lower() in ("1", "true", "yes")
    if not upload:
        return Response({"detail": "CSV file is required."}, status=400)
    try:
        res = commit_students_csv_import(
            upload.read(),
            upload.name,
            academic_year_name=academic_year,
            update_existing=update_existing,
            actor=request.user,
        )
        _audit(
            request,
            "IMPORT_STUDENTS_CSV",
            "StudentImportLog",
            res["import_log_id"],
            f"Imported CSV '{upload.name}': created={res['created_count']}, updated={res['updated_count']}, errors={res['error_count']}.",
        )
        _schedule_students_cloud_sync()
        return Response(res)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=400)


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
def students_import_errors_csv_view(request):
    errors = request.data.get("errors") or []
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Row", "Admission Number", "Student Name", "Error"])
    for err in errors:
        writer.writerow([
            err.get("row", ""),
            err.get("admission_number", ""),
            err.get("name", ""),
            err.get("error", ""),
        ])
    resp = HttpResponse(buf.getvalue().encode("utf-8-sig"), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="student_import_errors.csv"'
    return resp


@api_view(["GET"])
@permission_classes([IsStudentAdmin])
def students_import_logs_view(request):
    logs = StudentImportLog.objects.all()[:50]
    return Response(StudentImportLogSerializer(logs, many=True).data)


@api_view(["GET"])
@permission_classes([IsStudentAdmin])
def students_export_csv_view(request):
    qs = Student.objects.all()
    class_id = request.query_params.get("class_id")
    if class_id:
        qs = qs.filter(current_class_id=class_id)
    csv_bytes = export_students_csv_bytes(qs)
    resp = HttpResponse(csv_bytes, content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="ies_students_export.csv"'
    return resp


@api_view(["GET"])
@permission_classes([CanMarkStudentAttendance])
def student_attendance_list_view(request):
    role = get_user_role(request.user)
    is_teacher = role == UserProfile.ROLE_TEACHER
    if is_teacher:
        target_date = timezone.localdate()
    else:
        target_date_raw = request.query_params.get("date")
        try:
            target_date = datetime.strptime(target_date_raw, "%Y-%m-%d").date() if target_date_raw else timezone.localdate()
        except ValueError:
            target_date = timezone.localdate()

    class_id = (request.query_params.get("class_id") or "").strip()
    if class_id.upper() == "ALL":
        class_id = ""
    division_id = (request.query_params.get("division_id") or "").strip()

    students_qs = Student.objects.filter(status=Student.STATUS_ACTIVE).select_related(
        "current_class", "division", "guardian"
    )
    if is_teacher:
        div_ids = _teacher_assigned_division_ids(request.user)
        if not div_ids:
            return Response({"date": target_date.isoformat(), "rows": []})
        students_qs = students_qs.filter(division_id__in=div_ids)
    if class_id:
        students_qs = students_qs.filter(current_class_id=class_id)
    if division_id:
        students_qs = students_qs.filter(division_id=division_id)

    students = list(
        students_qs.order_by("current_class__display_order", "division__name", "full_name", "admission_number")[:1500]
    )
    existing_map = {
        str(rec.student_id): rec
        for rec in StudentAttendance.objects.filter(
            attendance_date=target_date,
            student_id__in=[s.id for s in students],
        )
    }

    rows = []
    for stu in students:
        rec = existing_map.get(str(stu.id))
        g = getattr(stu, "guardian", None)
        rows.append({
            "student_id": str(stu.id),
            "admission_number": "" if is_teacher else stu.admission_number,
            "full_name": stu.full_name,
            "roll_number": "" if is_teacher else stu.roll_number,
            "class_id": str(stu.current_class_id) if stu.current_class_id else None,
            "class_name": stu.current_class.name if stu.current_class else "",
            "division_id": str(stu.division_id) if stu.division_id else None,
            "division_name": stu.division.name if stu.division else "",
            "whatsapp_number": "" if is_teacher else stu.whatsapp_number,
            "whatsapp_consent": False if is_teacher else stu.whatsapp_consent,
            "guardian_mobile": "" if is_teacher else (g.primary_mobile() if g else ""),
            "has_photo": False if is_teacher else ((not os.getenv("VERCEL")) and bool(stu.photo_filename)),
            "attendance_date": target_date.isoformat(),
            "status": rec.status if rec else "UNMARKED",
            "remarks": "" if is_teacher else (rec.remarks if rec else ""),
            "whatsapp_queued": rec.whatsapp_queued if rec else False,
        })
    return Response({"date": target_date.isoformat(), "rows": rows})


def _build_student_absent_whatsapp_message(stu: Student, target_date: date, status_label: str = "ABSENT") -> str:
    cls_label = f"{stu.current_class.name if stu.current_class else ''} {stu.division.name if stu.division else ''}".strip()
    div_obj = getattr(stu, "division", None)
    tr_user = getattr(div_obj, "class_teacher", None) if div_obj else None
    tr_name = ""
    tr_phone = ""
    if tr_user:
        tr_name = f"{tr_user.first_name} {tr_user.last_name}".strip() or tr_user.username
        tr_phone = _safe_user_phone(tr_user)
    tr_line = ""
    if tr_name or tr_phone:
        ph_txt = f" ({tr_phone})" if tr_phone else ""
        tr_line = f"Class Teacher: {tr_name}{ph_txt}\n"
    return (
        f"Dear Parent,\n\n"
        f"Your child *{stu.full_name}* ({cls_label}) is marked *{status_label}* today ({target_date.strftime('%d/%m/%Y')}).\n\n"
        f"If your child is NOT absent, please inform the School Office or Class Teacher.\n"
        f"{tr_line}\n"
        f"Irshad English School, Melattur"
    )


def _student_wa_phone(stu: Student) -> tuple[str, str]:
    g = getattr(stu, "guardian", None)
    raw = (stu.whatsapp_number or (g.primary_mobile() if g else "")).strip()
    return raw, normalize_whatsapp_phone(raw)


def _try_sync_student_attendance_cloud(days_back: int = 2) -> dict:
    try:
        from attendance.services.cloud_sync_service import sync_student_attendance_bidirectional

        return sync_student_attendance_bidirectional(days_back=days_back)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _try_sync_students_cloud() -> dict:
    try:
        from attendance.services.cloud_sync_service import (
            sync_standalone_student_supabase,
            sync_students_bidirectional,
        )

        res = sync_students_bidirectional()
        standalone = sync_standalone_student_supabase(days_back=7)
        res["standalone_synced"] = standalone
        return res
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _schedule_students_cloud_sync() -> None:
    if os.getenv("VERCEL"):
        return
    import sys
    import threading

    if "test" in sys.argv:
        _try_sync_students_cloud()
        return
    threading.Thread(target=_try_sync_students_cloud, daemon=True).start()


@api_view(["POST"])
@permission_classes([CanMarkStudentAttendance])
def mark_student_attendance_view(request):
    role = get_user_role(request.user)
    is_teacher = role == UserProfile.ROLE_TEACHER
    today = timezone.localdate()
    target_date_raw = request.data.get("date")
    try:
        target_date = datetime.strptime(target_date_raw, "%Y-%m-%d").date() if target_date_raw else today
    except ValueError:
        target_date = today

    if is_teacher and target_date != today:
        return Response({"detail": "Teachers can only mark today's attendance (past/future dates are locked)."}, status=403)

    entries = request.data.get("entries") or []
    queue_absent_whatsapp = bool(request.data.get("queue_absent_whatsapp", False))
    if not entries:
        return Response({"detail": "Attendance entries are required."}, status=400)

    allowed_statuses = (
        {
            StudentAttendance.STATUS_PRESENT,
            StudentAttendance.STATUS_ABSENT,
            StudentAttendance.STATUS_LATE,
        }
        if is_teacher
        else {
            StudentAttendance.STATUS_PRESENT,
            StudentAttendance.STATUS_ABSENT,
            StudentAttendance.STATUS_LEAVE,
            StudentAttendance.STATUS_LATE,
        }
    )

    teacher_div_ids = set(_teacher_assigned_division_ids(request.user)) if is_teacher else None
    valid_items: list[tuple[str, str, str]] = []
    for item in entries:
        sid = str(item.get("student_id") or "").strip()
        st_code = str(item.get("status") or "").upper()
        if not sid or st_code not in allowed_statuses:
            continue
        rem_txt = "" if is_teacher else str(item.get("remarks") or "").strip()
        valid_items.append((sid, st_code, rem_txt))

    if not valid_items:
        return Response({"saved_count": 0, "whatsapp_queued_count": 0, "cloud_sync": {"skipped": True}})

    candidate_ids = list({sid for sid, _, _ in valid_items})
    students_map = {
        str(s.id): s
        for s in Student.objects.select_related("current_class", "division", "guardian").filter(pk__in=candidate_ids)
    }
    existing_att = {
        str(rec.student_id): rec
        for rec in StudentAttendance.objects.filter(attendance_date=target_date, student_id__in=list(students_map.keys()))
    }

    now_ts = timezone.now()
    to_create: list[StudentAttendance] = []
    to_update: list[StudentAttendance] = []
    wa_candidates: list[tuple[Student, StudentAttendance]] = []

    for sid, st_code, rem_txt in valid_items:
        stu = students_map.get(sid)
        if not stu:
            continue
        if is_teacher and (not teacher_div_ids or stu.division_id not in teacher_div_ids):
            continue

        rec = existing_att.get(sid)
        if rec is None:
            rec = StudentAttendance(
                student=stu,
                attendance_date=target_date,
                school_class=stu.current_class,
                division=stu.division,
                status=st_code,
                remarks=rem_txt,
                marked_by=request.user,
                marked_by_username=request.user.username,
            )
            to_create.append(rec)
            existing_att[sid] = rec
        else:
            rec.school_class = stu.current_class
            rec.division = stu.division
            rec.status = st_code
            rec.remarks = rem_txt
            rec.marked_by = request.user
            rec.marked_by_username = request.user.username
            rec.updated_at = now_ts
            to_update.append(rec)

        if queue_absent_whatsapp and st_code == StudentAttendance.STATUS_ABSENT and not rec.whatsapp_queued:
            wa_candidates.append((stu, rec))

    saved = len(to_create) + len(to_update)
    queued_wa = 0
    wa_logs_to_create: list[WhatsAppDeliveryLog] = []
    wa_att_to_flag: list[StudentAttendance] = []

    if wa_candidates:
        cand_keys = [f"STU_ABSENT:{stu.id}:{target_date.isoformat()}" for stu, _ in wa_candidates]
        existing_keys = set(
            WhatsAppDeliveryLog.objects.filter(idempotency_key__in=cand_keys).values_list("idempotency_key", flat=True)
        )
        seen_keys: set[str] = set()
        for stu, rec in wa_candidates:
            idem_key = f"STU_ABSENT:{stu.id}:{target_date.isoformat()}"
            if idem_key in existing_keys or idem_key in seen_keys:
                continue
            wa_raw, wa_phone = _student_wa_phone(stu)
            if not ((stu.whatsapp_consent or wa_raw) and wa_phone):
                continue
            msg = _build_student_absent_whatsapp_message(stu, target_date)
            wa_logs_to_create.append(
                WhatsAppDeliveryLog(
                    report_date=target_date,
                    recipient_name=stu.full_name,
                    recipient_phone=wa_phone,
                    message_type="STUDENT_ABSENT",
                    source_module="STUDENTS",
                    idempotency_key=idem_key,
                    status=WhatsAppDeliveryLog.STATUS_QUEUED,
                    payload_preview=msg[:1000],
                    full_message=msg,
                )
            )
            rec.whatsapp_queued = True
            seen_keys.add(idem_key)
            if rec.pk and rec not in to_update:
                wa_att_to_flag.append(rec)
            queued_wa += 1

    with transaction.atomic():
        if to_create:
            StudentAttendance.objects.bulk_create(to_create, batch_size=250)
        if to_update:
            StudentAttendance.objects.bulk_update(
                to_update,
                [
                    "school_class",
                    "division",
                    "status",
                    "remarks",
                    "marked_by",
                    "marked_by_username",
                    "whatsapp_queued",
                    "updated_at",
                ],
                batch_size=250,
            )
        if wa_logs_to_create:
            WhatsAppDeliveryLog.objects.bulk_create(wa_logs_to_create, batch_size=250)
        if wa_att_to_flag:
            StudentAttendance.objects.bulk_update(wa_att_to_flag, ["whatsapp_queued"], batch_size=250)

    cloud_sync = {"skipped": True}
    if saved > 0 and not os.getenv("VERCEL"):
        import sys
        import threading

        if "test" in sys.argv:
            cloud_sync = _try_sync_student_attendance_cloud(days_back=2)
        else:
            threading.Thread(
                target=_try_sync_student_attendance_cloud,
                kwargs={"days_back": 2},
                daemon=True,
            ).start()
            cloud_sync = {"queued": True}

    return Response({"saved_count": saved, "whatsapp_queued_count": queued_wa, "cloud_sync": cloud_sync})


@api_view(["GET"])
@permission_classes([CanMarkStudentAttendance])
def student_absentees_list_view(request):
    """List absent students for the date (synced live with Supabase) for local Admin manual WhatsApp."""
    if get_user_role(request.user) == UserProfile.ROLE_TEACHER:
        return Response({"detail": "Absentee review & WhatsApp sending is restricted to School Admin."}, status=403)

    target_date_raw = request.query_params.get("date")
    try:
        target_date = datetime.strptime(target_date_raw, "%Y-%m-%d").date() if target_date_raw else timezone.localdate()
    except ValueError:
        target_date = timezone.localdate()

    cloud_sync = None
    if str(request.query_params.get("sync", "")).lower() in ("1", "true", "yes"):
        cloud_sync = _try_sync_student_attendance_cloud(days_back=7)

    qs = (
        StudentAttendance.objects.select_related(
            "student",
            "school_class",
            "division",
            "division__class_teacher",
            "student__division",
            "student__division__class_teacher",
            "student__guardian",
        )
        .filter(attendance_date=target_date, status=StudentAttendance.STATUS_ABSENT, student__status=Student.STATUS_ACTIVE)
        .order_by("school_class__display_order", "division__name", "student__full_name")
    )
    class_id = request.query_params.get("class_id")
    if class_id:
        qs = qs.filter(school_class_id=class_id)
    division_id = request.query_params.get("division_id")
    if division_id:
        qs = qs.filter(division_id=division_id)

    records = list(qs)
    idem_keys = [f"STU_ABSENT:{r.student_id}:{target_date.isoformat()}" for r in records]
    logs_by_key = {
        log.idempotency_key: log
        for log in WhatsAppDeliveryLog.objects.filter(idempotency_key__in=idem_keys)
    }

    rows = []
    for rec in records:
        stu = rec.student
        wa_raw, wa_phone = _student_wa_phone(stu)
        idem_key = f"STU_ABSENT:{stu.id}:{target_date.isoformat()}"
        log = logs_by_key.get(idem_key)
        wa_status = log.status if log else ("QUEUED" if rec.whatsapp_queued else "PENDING")
        div_obj = rec.division or stu.division
        tr_user = getattr(div_obj, "class_teacher", None) if div_obj else None
        tr_name = ""
        tr_phone = ""
        if tr_user:
            tr_name = f"{tr_user.first_name} {tr_user.last_name}".strip() or tr_user.username
            tr_phone = _safe_user_phone(tr_user)
        rows.append({
            "attendance_id": str(rec.id),
            "student_id": str(stu.id),
            "admission_number": stu.admission_number,
            "full_name": stu.full_name,
            "class_name": rec.school_class.name if rec.school_class else (stu.current_class.name if stu.current_class else ""),
            "division_name": rec.division.name if rec.division else (stu.division.name if stu.division else ""),
            "teacher_name": tr_name,
            "teacher_phone": tr_phone,
            "guardian_phone": wa_raw,
            "whatsapp_phone": wa_phone,
            "marked_by": rec.marked_by_username or "teacher",
            "updated_at": rec.updated_at.isoformat() if rec.updated_at else "",
            "wa_status": wa_status,
            "wa_error": log.error_message if (log and log.status == WhatsAppDeliveryLog.STATUS_FAILED) else "",
            "message_preview": _build_student_absent_whatsapp_message(stu, target_date),
        })

    return Response({
        "date": target_date.isoformat(),
        "total_absent": len(rows),
        "rows": rows,
        "cloud_sync": cloud_sync,
    })


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
def send_student_absent_whatsapp_view(request):
    """Manually send WhatsApp absence messages from the local school PC for selected/pending absent students."""
    if os.getenv("VERCEL"):
        return Response(
            {"detail": "WhatsApp messages can only be sent from the local school PC."},
            status=400,
        )

    from attendance.models import WhatsAppConfig
    from attendance.services.whatsapp_service import _send_via_qr_bridge, get_whatsapp_bridge_status

    target_date_raw = request.data.get("date")
    try:
        target_date = datetime.strptime(target_date_raw, "%Y-%m-%d").date() if target_date_raw else timezone.localdate()
    except ValueError:
        target_date = timezone.localdate()

    # Pull latest status from Supabase first so students updated to PRESENT are never messaged as ABSENT
    _try_sync_student_attendance_cloud(days_back=2)

    cfg = WhatsAppConfig.get_solo()
    bridge = get_whatsapp_bridge_status(cfg)
    if not bridge.get("connected"):
        return Response(
            {"detail": "WhatsApp QR Bridge is disconnected. Connect WhatsApp in Automation first."},
            status=400,
        )

    student_ids = request.data.get("student_ids") or []
    force = bool(request.data.get("force", False))

    qs = (
        StudentAttendance.objects.select_related(
            "student",
            "school_class",
            "division",
            "student__division",
            "student__division__class_teacher",
            "student__guardian",
        )
        .filter(attendance_date=target_date, status=StudentAttendance.STATUS_ABSENT, student__status=Student.STATUS_ACTIVE)
    )
    if student_ids:
        qs = qs.filter(student_id__in=student_ids)

    sent_count = 0
    failed_count = 0
    skipped_count = 0
    results = []

    for rec in qs:
        stu = rec.student
        idem_key = f"STU_ABSENT:{stu.id}:{target_date.isoformat()}"
        existing_log = WhatsAppDeliveryLog.objects.filter(idempotency_key=idem_key).first()
        if existing_log and existing_log.status == WhatsAppDeliveryLog.STATUS_SENT and not force:
            skipped_count += 1
            results.append({"student_id": str(stu.id), "full_name": stu.full_name, "status": "SKIPPED_ALREADY_SENT"})
            continue

        _raw, wa_phone = _student_wa_phone(stu)
        if not wa_phone:
            skipped_count += 1
            results.append({"student_id": str(stu.id), "full_name": stu.full_name, "status": "SKIPPED_NO_PHONE"})
            continue

        msg = _build_student_absent_whatsapp_message(stu, target_date)
        ok, msg_id, err = _send_via_qr_bridge(cfg, wa_phone, msg)
        log_status = WhatsAppDeliveryLog.STATUS_SENT if ok else WhatsAppDeliveryLog.STATUS_FAILED
        if existing_log:
            existing_log.recipient_phone = wa_phone
            existing_log.status = log_status
            existing_log.provider_message_id = msg_id
            existing_log.error_message = "" if ok else err[:400]
            existing_log.payload_preview = msg[:1000]
            existing_log.full_message = msg
            existing_log.sent_at = timezone.now()
            existing_log.save()
        else:
            WhatsAppDeliveryLog.objects.create(
                report_date=target_date,
                recipient_name=stu.full_name,
                recipient_phone=wa_phone,
                message_type="STUDENT_ABSENT",
                source_module="STUDENTS",
                idempotency_key=idem_key,
                status=log_status,
                provider_message_id=msg_id,
                error_message="" if ok else err[:400],
                payload_preview=msg[:1000],
                full_message=msg,
            )

        if ok:
            rec.whatsapp_queued = True
            rec.save(update_fields=["whatsapp_queued"])
            sent_count += 1
            results.append({"student_id": str(stu.id), "full_name": stu.full_name, "status": "SENT"})
        else:
            failed_count += 1
            results.append({"student_id": str(stu.id), "full_name": stu.full_name, "status": "FAILED", "error": err})

    _try_sync_student_attendance_cloud(days_back=2)
    _audit(
        request,
        "SEND_STUDENT_ABSENT_WHATSAPP",
        "StudentAttendance",
        target_date.isoformat(),
        f"Manual student absent WhatsApp: sent={sent_count}, failed={failed_count}, skipped={skipped_count}.",
    )
    return Response({
        "ok": True,
        "sent_count": sent_count,
        "failed_count": failed_count,
        "skipped_count": skipped_count,
        "results": results,
    })


def _safe_user_phone(user) -> str:
    if not user:
        return ""
    try:
        prof = user.profile
        return (prof.phone_number or "").strip()
    except Exception:
        return ""


def _format_class_label(cls_obj, div_obj) -> str:
    if div_obj and div_obj.name:
        if cls_obj and cls_obj.name and not div_obj.name.upper().startswith(cls_obj.name.upper()):
            return f"{cls_obj.name} - {div_obj.name}"
        return div_obj.name
    return cls_obj.name if cls_obj else "Unassigned"


@api_view(["GET"])
@permission_classes([CanMarkStudentAttendance])
def student_teacher_confirm_list_view(request):
    """Return today's absentees grouped by class/division with ready-to-confirm WhatsApp messages for Class Teachers."""
    if get_user_role(request.user) == UserProfile.ROLE_TEACHER:
        return Response({"detail": "Absentee confirmation list is restricted to School Admin / Staff."}, status=403)

    target_date_raw = request.query_params.get("date")
    try:
        target_date = datetime.strptime(target_date_raw, "%Y-%m-%d").date() if target_date_raw else timezone.localdate()
    except ValueError:
        target_date = timezone.localdate()

    include_leave = str(request.query_params.get("include_leave", "0")).lower() in ("1", "true", "yes")
    statuses = [StudentAttendance.STATUS_ABSENT]
    if include_leave:
        statuses.append(StudentAttendance.STATUS_LEAVE)

    qs = (
        StudentAttendance.objects.select_related(
            "student",
            "school_class",
            "division",
            "division__class_teacher",
            "student__guardian",
        )
        .filter(attendance_date=target_date, status__in=statuses, student__status=Student.STATUS_ACTIVE)
        .order_by("school_class__display_order", "division__name", "student__full_name")
    )
    class_id = request.query_params.get("class_id")
    if class_id and class_id != "ALL":
        qs = qs.filter(school_class_id=class_id)
    division_id = request.query_params.get("division_id")
    if division_id:
        qs = qs.filter(division_id=division_id)

    date_display = target_date.strftime("%d/%m/%Y")
    grouped: dict[str, dict] = {}
    for rec in qs:
        stu = rec.student
        cls_obj = rec.school_class or stu.current_class
        div_obj = rec.division or stu.division
        key = str(div_obj.id) if div_obj else f"cls:{cls_obj.id if cls_obj else 'none'}"
        if key not in grouped:
            teacher_user = div_obj.class_teacher if div_obj else None
            teacher_name = ""
            if teacher_user:
                teacher_name = (f"{teacher_user.first_name} {teacher_user.last_name}".strip() or teacher_user.username)
            teacher_phone = _safe_user_phone(teacher_user)
            grouped[key] = {
                "group_key": key,
                "class_id": str(cls_obj.id) if cls_obj else "",
                "division_id": str(div_obj.id) if div_obj else "",
                "class_label": _format_class_label(cls_obj, div_obj),
                "teacher_username": teacher_user.username if teacher_user else "",
                "teacher_name": teacher_name,
                "teacher_phone": teacher_phone,
                "teacher_wa_phone": normalize_whatsapp_phone(teacher_phone) if teacher_phone else "",
                "absent_count": 0,
                "leave_count": 0,
                "students": [],
            }
        g_entry = grouped[key]
        raw_phone, wa_phone = _student_wa_phone(stu)
        if rec.status == StudentAttendance.STATUS_LEAVE:
            g_entry["leave_count"] += 1
        else:
            g_entry["absent_count"] += 1
        g_entry["students"].append({
            "student_id": str(stu.id),
            "admission_number": stu.admission_number,
            "full_name": stu.full_name,
            "status": rec.status,
            "guardian_phone": raw_phone,
            "whatsapp_phone": wa_phone,
            "marked_by": rec.marked_by_username or "teacher",
        })

    groups = []
    combined_sections = []
    total_absent = 0
    total_leave = 0
    for grp in grouped.values():
        total_absent += grp["absent_count"]
        total_leave += grp["leave_count"]
        lines = [
            f"*Absent List Confirmation - {grp['class_label']}*",
            f"Date: {date_display}",
            f"Total Absent: {grp['absent_count']}" + (f" · Leave: {grp['leave_count']}" if grp["leave_count"] else ""),
            "",
        ]
        sec_lines = [f"*{grp['class_label']} ({len(grp['students'])})*"]
        for idx, s in enumerate(grp["students"], start=1):
            st_tag = " [LEAVE]" if s["status"] == StudentAttendance.STATUS_LEAVE else ""
            ph_txt = s["guardian_phone"] or "No WA"
            lines.append(f"{idx}. {s['full_name']} ({s['admission_number']}){st_tag} - {ph_txt}")
            sec_lines.append(f"{idx}. {s['full_name']} ({s['admission_number']}){st_tag} - {ph_txt}")
        lines.extend([
            "",
            "Please confirm if any student is present before Parent WhatsApp alerts are sent.",
            "- Irshad English School, Melattur",
        ])
        grp["message"] = "\n".join(lines)
        combined_sections.append("\n".join(sec_lines))
        groups.append(grp)

    if groups:
        combined_message = (
            f"*IES Daily Absent Confirmation List*\n"
            f"Date: {date_display}\n"
            f"Total Absent: {total_absent}"
            + (f" · Leave: {total_leave}" if total_leave else "")
            + "\n\n"
            + "\n\n".join(combined_sections)
            + "\n\nClass Teachers: please reply if any student is present before Parent WhatsApp alerts are sent.\n"
            "- Irshad English School, Melattur"
        )
    else:
        combined_message = f"No absent students recorded for {date_display}."

    staff_phones = []
    for emp in Employee.objects.filter(is_active=True).exclude(phone_number="").order_by("full_name"):
        wa_ph = normalize_whatsapp_phone(emp.phone_number)
        if wa_ph:
            staff_phones.append({
                "id": emp.id,
                "employee_code": emp.employee_code,
                "full_name": emp.full_name,
                "designation": emp.designation or "",
                "phone_number": emp.phone_number,
                "wa_phone": wa_ph,
            })

    # Per-division submission tracking: Entered (Marked / Partial) vs Not Entered (Not Marked)
    all_divs_qs = (
        Division.objects.filter(is_active=True, school_class__is_active=True)
        .select_related("school_class", "class_teacher")
        .order_by("school_class__display_order", "name")
    )
    all_divisions_list = list(all_divs_qs)
    all_div_ids = [d.id for d in all_divisions_list]

    stu_counts = dict(
        Student.objects.filter(division_id__in=all_div_ids, status=Student.STATUS_ACTIVE)
        .values_list("division_id")
        .annotate(cnt=Count("id"))
    )
    att_stats = {
        row["division_id"]: row
        for row in StudentAttendance.objects.filter(
            division_id__in=all_div_ids,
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
            last_marked_at=Max("updated_at"),
            marked_by=Max("marked_by_username"),
        )
    }
    today_local = timezone.localdate()
    login_logs_list = list(TeacherLoginLog.objects.all().order_by("-logged_in_at"))
    login_by_uid = {str(l.teacher_id): l for l in login_logs_list if l.teacher_id}
    login_by_uname = {l.username.lower(): l for l in login_logs_list if l.username}

    all_classes = []
    entered_classes = []
    not_entered_classes = []
    filter_cid = str(class_id or "").strip()
    filter_did = str(division_id or "").strip()

    for div_obj in all_divisions_list:
        total_stu = int(stu_counts.get(div_obj.id, 0) or 0)
        if total_stu == 0:
            continue
        stat = att_stats.get(div_obj.id) or {}
        marked_cnt = int(stat.get("marked", 0) or 0)
        unmarked_cnt = max(0, total_stu - marked_cnt)
        teacher_user = div_obj.class_teacher
        teacher_name = ""
        if teacher_user:
            teacher_name = f"{teacher_user.first_name} {teacher_user.last_name}".strip() or teacher_user.username
        teacher_phone = _safe_user_phone(teacher_user)
        teacher_wa = normalize_whatsapp_phone(teacher_phone) if teacher_phone else ""
        t_log = None
        if teacher_user:
            t_log = login_by_uid.get(str(teacher_user.id)) or login_by_uname.get(teacher_user.username.lower())
        if t_log and t_log.logged_in_at:
            log_local_dt = timezone.localtime(t_log.logged_in_at)
            if t_log.status == TeacherLoginLog.STATUS_LOGGED_OUT:
                t_login_status = "LOGGED_OUT"
            elif log_local_dt.date() == today_local:
                t_login_status = "LOGGED_IN_TODAY"
            else:
                t_login_status = "LOGGED_IN"
            t_last_login_iso = log_local_dt.isoformat()
        else:
            t_login_status = "NEVER"
            t_last_login_iso = ""
        cls_lbl = _format_class_label(div_obj.school_class, div_obj)
        last_dt = stat.get("last_marked_at")
        entry_state = (
            "NOT_MARKED"
            if marked_cnt == 0
            else ("MARKED" if marked_cnt >= total_stu else "PARTIAL")
        )
        reminder_msg = (
            f"*Student Attendance Reminder - {cls_lbl}*\n"
            f"Date: {date_display}\n\n"
            f"Today's attendance has not been entered yet ({total_stu} students).\n"
            f"Please mark Present/Absent at https://ies-attendance.vercel.app/teacher-login\n\n"
            f"- Irshad English School, Melattur"
        )
        entry = {
            "group_key": str(div_obj.id),
            "division_id": str(div_obj.id),
            "class_id": str(div_obj.school_class_id),
            "class_label": cls_lbl,
            "total_students": total_stu,
            "marked_count": marked_cnt,
            "unmarked_count": unmarked_cnt,
            "present_count": int(stat.get("present", 0) or 0),
            "absent_count": int(stat.get("absent", 0) or 0),
            "leave_count": int(stat.get("leave", 0) or 0),
            "late_count": int(stat.get("late", 0) or 0),
            "entry_state": entry_state,
            "marked_by": stat.get("marked_by") or "",
            "last_marked_at": last_dt.isoformat() if last_dt else "",
            "teacher_name": teacher_name,
            "teacher_username": teacher_user.username if teacher_user else "",
            "teacher_phone": teacher_phone,
            "teacher_wa_phone": teacher_wa,
            "teacher_login_status": t_login_status,
            "teacher_last_login_at": t_last_login_iso,
            "teacher_login_portal": t_log.portal if t_log else "",
            "teacher_login_device": t_log.device_label if t_log else "",
            "teacher_login_source": t_log.source if t_log else "",
            "teacher_login_ip": t_log.ip_address if t_log else "",
            "reminder_message": reminder_msg,
        }
        all_classes.append(entry)
        matches_filter = (
            (not filter_cid or filter_cid == "ALL" or str(div_obj.school_class_id) == filter_cid)
            and (not filter_did or str(div_obj.id) == filter_did)
        )
        if matches_filter:
            if marked_cnt == 0:
                not_entered_classes.append(entry)
            else:
                entered_classes.append(entry)

    serialized_login_logs = [
        {
            "id": str(l.id),
            "username": l.username,
            "teacher_name": l.teacher_name,
            "class_label": l.class_label,
            "portal": l.portal,
            "status": l.status,
            "device_label": l.device_label,
            "ip_address": l.ip_address,
            "source": l.source,
            "logged_in_at": timezone.localtime(l.logged_in_at).isoformat() if l.logged_in_at else "",
            "logged_in_today": bool(
                l.logged_in_at
                and timezone.localtime(l.logged_in_at).date() == today_local
                and l.status != TeacherLoginLog.STATUS_LOGGED_OUT
            ),
        }
        for l in login_logs_list
    ]

    return Response({
        "date": target_date.isoformat(),
        "date_display": date_display,
        "total_absent": total_absent,
        "total_leave": total_leave,
        "class_count": len(groups),
        "groups": groups,
        "combined_message": combined_message,
        "staff_phones": staff_phones,
        "all_classes": all_classes,
        "entered_classes": entered_classes,
        "not_entered_classes": not_entered_classes,
        "entered_count": len(entered_classes),
        "not_entered_count": len(not_entered_classes),
        "all_marked_count": sum(1 for c in all_classes if c["marked_count"] > 0),
        "all_not_marked_count": sum(1 for c in all_classes if c["marked_count"] == 0),
        "all_logged_in_today_count": sum(1 for c in all_classes if c["teacher_login_status"] == "LOGGED_IN_TODAY"),
        "teacher_login_logs": serialized_login_logs,
    })


@api_view(["GET", "DELETE"])
@permission_classes([IsStudentAdmin])
def student_teacher_login_logs_view(request):
    """View or clear temporary Class Teacher last login logs."""
    if request.method == "DELETE":
        deleted_count, _ = TeacherLoginLog.objects.all().delete()
        from attendance.services.cloud_sync_service import is_supabase_target_available

        if is_supabase_target_available():
            try:
                TeacherLoginLog.objects.using("supabase").all().delete()
            except Exception:
                pass
        _audit(
            request,
            "CLEAR_TEACHER_LOGIN_LOGS",
            "TeacherLoginLog",
            "all",
            f"Cleared {deleted_count} temporary teacher login log(s).",
        )
        return Response({"ok": True, "deleted_count": deleted_count})

    today_local = timezone.localdate()
    logs = list(TeacherLoginLog.objects.all().order_by("-logged_in_at"))
    return Response({
        "count": len(logs),
        "results": [
            {
                "id": str(l.id),
                "username": l.username,
                "teacher_name": l.teacher_name,
                "class_label": l.class_label,
                "portal": l.portal,
                "status": l.status,
                "device_label": l.device_label,
                "ip_address": l.ip_address,
                "source": l.source,
                "logged_in_at": timezone.localtime(l.logged_in_at).isoformat() if l.logged_in_at else "",
                "logged_in_today": bool(
                    l.logged_in_at
                    and timezone.localtime(l.logged_in_at).date() == today_local
                    and l.status != TeacherLoginLog.STATUS_LOGGED_OUT
                ),
            }
            for l in logs
        ],
    })


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
def send_teacher_confirm_whatsapp_view(request):
    """Send class/all-class absent confirmation list via local WhatsApp QR Bridge to a Class Teacher or staff number."""
    if os.getenv("VERCEL"):
        return Response(
            {"detail": "WhatsApp messages can only be sent from the local school PC."},
            status=400,
        )

    from attendance.models import WhatsAppConfig
    from attendance.services.whatsapp_service import _send_via_qr_bridge, get_whatsapp_bridge_status

    target_date_raw = request.data.get("date")
    try:
        target_date = datetime.strptime(target_date_raw, "%Y-%m-%d").date() if target_date_raw else timezone.localdate()
    except ValueError:
        target_date = timezone.localdate()

    raw_phone = str(request.data.get("phone") or "").strip()
    wa_phone = normalize_whatsapp_phone(raw_phone)
    if not wa_phone:
        return Response({"detail": "Please enter a valid 10-digit teacher WhatsApp number."}, status=400)

    message = str(request.data.get("message") or "").strip()
    if not message:
        return Response({"detail": "Confirmation message cannot be empty."}, status=400)

    division_id = str(request.data.get("division_id") or "").strip()
    recipient_name = str(request.data.get("recipient_name") or "Class Teacher").strip()
    save_teacher_phone = bool(request.data.get("save_teacher_phone", True))

    if save_teacher_phone and division_id:
        div = Division.objects.select_related("class_teacher").filter(id=division_id).first()
        if div and div.class_teacher:
            prof, _ = UserProfile.objects.get_or_create(
                user=div.class_teacher,
                defaults={"role": UserProfile.ROLE_TEACHER},
            )
            if prof.phone_number != raw_phone:
                prof.phone_number = raw_phone
                prof.save(update_fields=["phone_number"])

    cfg = WhatsAppConfig.get_solo()
    bridge = get_whatsapp_bridge_status(cfg)
    if not bridge.get("connected"):
        return Response(
            {"detail": "WhatsApp QR Bridge is disconnected. Connect WhatsApp in Automation first."},
            status=400,
        )

    ok, msg_id, err = _send_via_qr_bridge(cfg, wa_phone, message)
    log_status = WhatsAppDeliveryLog.STATUS_SENT if ok else WhatsAppDeliveryLog.STATUS_FAILED
    idem_key = f"TEACHER_CONFIRM:{target_date.isoformat()}:{division_id or 'ALL'}:{wa_phone}:{int(timezone.now().timestamp())}"
    WhatsAppDeliveryLog.objects.create(
        report_date=target_date,
        recipient_name=recipient_name[:120],
        recipient_phone=wa_phone,
        message_type="TEACHER_ABSENT_CONFIRM",
        source_module="STUDENTS",
        idempotency_key=idem_key[:160],
        status=log_status,
        provider_message_id=msg_id,
        error_message="" if ok else (err or "")[:400],
        payload_preview=message[:1000],
        full_message=message,
    )

    if not ok:
        return Response({"ok": False, "detail": err or "WhatsApp send failed.", "error": err}, status=400)

    _audit(
        request,
        "SEND_TEACHER_CONFIRM_WHATSAPP",
        "Division",
        division_id or "ALL",
        f"Sent absent confirmation list to {recipient_name} ({wa_phone}) for {target_date.isoformat()}.",
    )
    return Response({
        "ok": True,
        "recipient_name": recipient_name,
        "wa_phone": wa_phone,
        "message_id": msg_id,
    })


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
def clear_student_attendance_view(request):
    """Reset attendance marks back to UNMARKED (Not Entered) for a date and optional class/division."""
    target_date_raw = request.data.get("date")
    try:
        target_date = datetime.strptime(target_date_raw, "%Y-%m-%d").date() if target_date_raw else timezone.localdate()
    except ValueError:
        target_date = timezone.localdate()

    class_id = str(request.data.get("class_id") or "").strip()
    division_id = str(request.data.get("division_id") or "").strip()

    qs = StudentAttendance.objects.select_related("student").filter(attendance_date=target_date)
    if division_id:
        qs = qs.filter(division_id=division_id)
    elif class_id and class_id != "ALL":
        qs = qs.filter(school_class_id=class_id)

    adm_nums = list(qs.values_list("student__admission_number", flat=True))
    deleted_count, _ = qs.delete()

    cloud_deleted = 0
    if not os.getenv("VERCEL") and adm_nums:
        try:
            from attendance.services.cloud_sync_service import is_supabase_target_available

            if is_supabase_target_available():
                cloud_deleted, _ = (
                    StudentAttendance.objects.using("supabase")
                    .filter(attendance_date=target_date, student__admission_number__in=adm_nums)
                    .delete()
                )
        except Exception:
            pass

    _audit(
        request,
        "CLEAR_STUDENT_ATTENDANCE",
        "StudentAttendance",
        target_date.isoformat(),
        f"Reset {deleted_count} attendance mark(s) back to Not Entered (cloud={cloud_deleted}).",
    )
    return Response({
        "ok": True,
        "date": target_date.isoformat(),
        "cleared_count": deleted_count,
        "cloud_cleared_count": cloud_deleted,
    })


@api_view(["POST"])
@permission_classes([CanMarkStudentAttendance])
def sync_student_attendance_now_view(request):
    """Trigger immediate bidirectional StudentAttendance sync between local SQLite and Supabase."""
    res = _try_sync_student_attendance_cloud(days_back=7)
    return Response(res)


@api_view(["GET"])
@permission_classes([IsStudentAdmin])
def check_student_whatsapp_numbers_view(request):
    """Audit all active students' WhatsApp numbers for format issues and optional live WhatsApp registration."""
    import requests as _requests
    from attendance.models import WhatsAppConfig
    from attendance.services.whatsapp_service import resolve_bridge_url

    verify_bridge = str(request.query_params.get("verify_bridge") or "").lower() in {"1", "true", "yes"}
    stus = list(
        Student.objects.filter(status=Student.STATUS_ACTIVE)
        .select_related("current_class", "division", "division__class_teacher", "guardian")
        .order_by("current_class__display_order", "division__name", "full_name")
    )

    valid_indian = 0
    international_count = 0
    missing_count = 0
    invalid_count = 0
    issues: list[dict] = []
    normalized_map: list[tuple[Student, str, str]] = []

    for s in stus:
        raw, wa_phone = _student_wa_phone(s)
        cls_label = f"{s.current_class.name if s.current_class else ''} {s.division.name if s.division else ''}".strip()
        if not raw:
            missing_count += 1
            issues.append({
                "student_id": str(s.id),
                "admission_number": s.admission_number,
                "full_name": s.full_name,
                "class_label": cls_label,
                "raw_phone": "",
                "wa_phone": "",
                "issue": "MISSING",
                "detail": "No parent phone number stored",
            })
            continue

        if len(wa_phone) == 12 and wa_phone.startswith("91") and wa_phone[2] in "6789":
            valid_indian += 1
            normalized_map.append((s, raw, wa_phone))
        elif 11 <= len(wa_phone) <= 15 and not wa_phone.startswith("91"):
            international_count += 1
            normalized_map.append((s, raw, wa_phone))
        else:
            invalid_count += 1
            issues.append({
                "student_id": str(s.id),
                "admission_number": s.admission_number,
                "full_name": s.full_name,
                "class_label": cls_label,
                "raw_phone": raw,
                "wa_phone": wa_phone,
                "issue": "INVALID_FORMAT",
                "detail": f"Unexpected length ({len(wa_phone)} digits: {raw})",
            })

    bridge_checked = False
    bridge_error = ""
    not_on_whatsapp_count = 0
    if verify_bridge and not os.getenv("VERCEL") and normalized_map:
        try:
            cfg = WhatsAppConfig.get_solo()
            url = f"{resolve_bridge_url(cfg)}/check-numbers"
            phones = [w for _, _, w in normalized_map]
            resp = _requests.post(url, json={"phones": phones}, timeout=30)
            data = resp.json() if resp.content else {}
            if resp.status_code == 200 and data.get("ok"):
                bridge_checked = True
                res_map = data.get("results") or {}
                for s, raw, wa_phone in normalized_map:
                    if res_map.get(wa_phone) is False:
                        not_on_whatsapp_count += 1
                        cls_label = f"{s.current_class.name if s.current_class else ''} {s.division.name if s.division else ''}".strip()
                        issues.append({
                            "student_id": str(s.id),
                            "admission_number": s.admission_number,
                            "full_name": s.full_name,
                            "class_label": cls_label,
                            "raw_phone": raw,
                            "wa_phone": wa_phone,
                            "issue": "NOT_ON_WHATSAPP",
                            "detail": f"+{wa_phone} is not registered on WhatsApp",
                        })
            else:
                bridge_error = str(data.get("error") or f"Bridge HTTP {resp.status_code}")
        except Exception as exc:
            bridge_error = str(exc)

    stu_by_id = {str(s.id): s for s in stus}
    grouped_map: dict[str, dict] = {}
    issue_short = {
        "MISSING": "No Number",
        "INVALID_FORMAT": "Invalid Number",
        "NOT_ON_WHATSAPP": "Not on WhatsApp",
    }
    for iss in issues:
        stu = stu_by_id.get(iss["student_id"])
        div_obj = stu.division if stu else None
        cls_obj = stu.current_class if stu else None
        gkey = str(div_obj.id) if div_obj else (iss["class_label"] or "Unassigned")
        if gkey not in grouped_map:
            tr_user = div_obj.class_teacher if div_obj else None
            tr_name = ""
            if tr_user:
                tr_name = f"{tr_user.first_name} {tr_user.last_name}".strip() or tr_user.username
            tr_phone = _safe_user_phone(tr_user)
            grouped_map[gkey] = {
                "group_key": gkey,
                "division_id": str(div_obj.id) if div_obj else "",
                "class_label": iss["class_label"] or "Unassigned",
                "order": (cls_obj.display_order if cls_obj else 999, div_obj.name if div_obj else ""),
                "teacher_name": tr_name,
                "teacher_phone": tr_phone,
                "issues": [],
            }
        grouped_map[gkey]["issues"].append(iss)

    class_groups = []
    combined_sections = []
    for grp in sorted(grouped_map.values(), key=lambda x: x["order"]):
        grp.pop("order", None)
        greeting = f"Dear {grp['teacher_name']}," if grp["teacher_name"] else "Dear Class Teacher,"
        lines = [
            f"*Student WhatsApp Number Correction - {grp['class_label']}*",
            greeting,
            f"Please check and reply with corrected parent WhatsApp numbers for {len(grp['issues'])} student(s):",
            "",
        ]
        sec = [f"*{grp['class_label']} ({grp['teacher_name'] or 'Class Teacher'})*"]
        for i, item in enumerate(grp["issues"], start=1):
            reason = issue_short.get(item["issue"], item["issue"])
            num_txt = item["raw_phone"] or "None"
            row_line = f"{i}. {item['full_name']} ({item['admission_number']}) - {num_txt} ({reason})"
            lines.append(row_line)
            sec.append(row_line)
        lines.extend([
            "",
            "Please reply with the correct 10-digit WhatsApp number for each student.",
            "- Irshad English School, Melattur",
        ])
        grp["message"] = "\n".join(lines)
        combined_sections.append("\n".join(sec))
        class_groups.append(grp)

    combined_message = (
        "*IES Student WhatsApp Number Correction List*\n\n"
        + "\n\n".join(combined_sections)
        + "\n\nClass Teachers: please reply with the corrected 10-digit parent WhatsApp numbers.\n"
        "- Irshad English School, Melattur"
        if class_groups
        else ""
    )

    return Response({
        "total": len(stus),
        "valid_format_count": valid_indian + international_count,
        "valid_indian_count": valid_indian,
        "international_count": international_count,
        "missing_count": missing_count,
        "invalid_count": invalid_count,
        "bridge_checked": bridge_checked,
        "bridge_error": bridge_error,
        "not_on_whatsapp_count": not_on_whatsapp_count,
        "issues": issues,
        "class_groups": class_groups,
        "combined_message": combined_message,
    })


from students.services.photo_service import (
    IMAGE_EXTS,
    build_student_photo_lookup as _build_student_photo_lookup,
    match_student_photo_stem as _match_student_photo_stem,
    scan_local_photo_folder,
)


@api_view(["GET", "PATCH"])
@permission_classes([CanAccessStudentsBilling])
def student_photo_config_view(request):
    """Local-only folder location for student photos (never synced to Supabase)."""
    if os.getenv("VERCEL"):
        return Response({
            "local_only": True,
            "available": False,
            "folder_path": "",
            "resolved_path": "",
            "detail": "Student photos are stored locally on the school LAN server only.",
        })
    cfg = StudentPhotoConfig.get_solo()
    if request.method == "GET":
        rdir = cfg.resolved_dir()
        return Response({
            "local_only": True,
            "available": True,
            "folder_path": cfg.folder_path,
            "resolved_path": str(rdir),
            "exists": rdir.exists(),
        })
    if not is_super_admin(request.user):
        return Response({"detail": "Only Super Admin can update photo folder location."}, status=403)
    new_path = str(request.data.get("folder_path") or "").strip()
    cfg.folder_path = new_path
    cfg.save(update_fields=["folder_path", "updated_at"])
    rdir = cfg.resolved_dir()
    rdir.mkdir(parents=True, exist_ok=True)
    _audit(request, "UPDATE_PHOTO_FOLDER", "StudentPhotoConfig", str(cfg.id), f"Set local photo folder: {rdir}")
    return Response({
        "local_only": True,
        "available": True,
        "folder_path": cfg.folder_path,
        "resolved_path": str(rdir),
        "exists": rdir.exists(),
    })


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
def student_photo_scan_view(request):
    """Scan local photo folder and match files named by Admission Number or Student Name."""
    if os.getenv("VERCEL"):
        return Response({"detail": "Local-only feature unavailable on Vercel."}, status=400)
    cfg = StudentPhotoConfig.get_solo()
    if "folder_path" in request.data:
        cfg.folder_path = str(request.data.get("folder_path") or "").strip()
        cfg.save(update_fields=["folder_path", "updated_at"])
    base_dir = cfg.resolved_dir()
    if not base_dir.exists() or not base_dir.is_dir():
        return Response({"detail": f"Folder does not exist: {base_dir}"}, status=400)

    matched, total_files = scan_local_photo_folder(base_dir)
    _audit(request, "SCAN_STUDENT_PHOTOS", "StudentPhotoConfig", str(cfg.id), f"Scanned {base_dir}: matched {matched}/{total_files} photos.")
    return Response({
        "folder_path": str(base_dir),
        "total_image_files": total_files,
        "matched_students": matched,
    })


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
def student_photo_browse_view(request):
    """Open native folder picker on local host machine (macOS/Windows) and return chosen path."""
    if os.getenv("VERCEL"):
        return Response({"supported": False, "detail": "Local-only feature."}, status=400)
    import platform
    import subprocess

    chosen = ""
    sys_name = platform.system()
    try:
        if sys_name == "Darwin":
            res = subprocess.run(
                [
                    "osascript",
                    "-e",
                    'POSIX path of (choose folder with prompt "Select Student Photos Folder")',
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if res.returncode == 0:
                chosen = res.stdout.strip().rstrip("/")
        elif sys_name == "Windows":
            ps_script = (
                "Add-Type -AssemblyName System.Windows.Forms;"
                "$f = New-Object System.Windows.Forms.FolderBrowserDialog;"
                "if($f.ShowDialog() -eq 'OK'){Write-Output $f.SelectedPath}"
            )
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if res.returncode == 0:
                chosen = res.stdout.strip()
        else:
            return Response({"supported": False, "folder_path": ""})
    except Exception:
        return Response({"supported": False, "folder_path": ""})

    if not chosen:
        return Response({"supported": True, "cancelled": True, "folder_path": ""})

    cfg = StudentPhotoConfig.get_solo()
    cfg.folder_path = chosen
    cfg.save(update_fields=["folder_path", "updated_at"])
    return Response({"supported": True, "cancelled": False, "folder_path": chosen})


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
@parser_classes([MultiPartParser])
def student_photo_bulk_upload_view(request):
    """Accept multiple image files from a browser folder picker and match by Admission Number or Student Name locally."""
    if os.getenv("VERCEL"):
        return Response({"detail": "Local-only feature unavailable on Vercel."}, status=400)
    files = request.FILES.getlist("photos") or request.FILES.getlist("files")
    if not files:
        return Response({"detail": "No image files received."}, status=400)

    cfg = StudentPhotoConfig.get_solo()
    base_dir = cfg.resolved_dir().resolve()
    base_dir.mkdir(parents=True, exist_ok=True)

    by_adm, by_name, by_compact = _build_student_photo_lookup()
    saved_files = 0
    matched = 0
    for f in files:
        ext = Path(f.name).suffix.lower()
        if ext not in IMAGE_EXTS or f.size > 5 * 1024 * 1024:
            continue
        stu = _match_student_photo_stem(Path(f.name).stem, by_adm, by_name, by_compact)
        if not stu:
            continue
        safe_adm = re.sub(r"[^A-Za-z0-9_-]", "_", stu.admission_number)
        rel_name = f"{safe_adm}{ext}"
        dest = (base_dir / rel_name).resolve()
        if not str(dest).startswith(str(base_dir)):
            continue
        with open(dest, "wb") as fp:
            for chunk in f.chunks():
                fp.write(chunk)
        saved_files += 1
        if stu.photo_filename != rel_name:
            stu.photo_filename = rel_name
            stu.save(update_fields=["photo_filename", "updated_at"])
        matched += 1

    _audit(
        request,
        "UPLOAD_STUDENT_PHOTOS_FOLDER",
        "StudentPhotoConfig",
        str(cfg.id),
        f"Uploaded & matched {matched} student photos into {base_dir}.",
    )
    return Response({
        "folder_path": str(base_dir),
        "saved_files": saved_files,
        "matched_students": matched,
    })


@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser])
def student_photo_view(request, pk):
    """Serve or upload a student's local photo (blocked on Vercel)."""
    if os.getenv("VERCEL"):
        return Response({"detail": "Local-only student photos are not stored in cloud."}, status=404)

    # Authenticate via header user OR ?t=<token> for native <img> loading
    user = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
    if user is None:
        tok_key = (request.query_params.get("t") or "").strip()
        if tok_key:
            tok = Token.objects.select_related("user").filter(key=tok_key, user__is_active=True).first()
            user = tok.user if tok else None
    if user is None:
        return Response({"detail": "Authentication required."}, status=401)

    role = get_user_role(user)
    if role in {UserProfile.ROLE_REPORT_VIEWER, UserProfile.ROLE_OFFICIAL}:
        return Response({"detail": "Permission denied."}, status=403)

    student = get_object_or_404(Student, pk=pk)
    if role == UserProfile.ROLE_TEACHER:
        div_ids = _teacher_assigned_division_ids(user)
        if not div_ids or student.division_id not in div_ids:
            return Response({"detail": "Access restricted to your assigned class."}, status=403)

    cfg = StudentPhotoConfig.get_solo()
    base_dir = cfg.resolved_dir().resolve()

    if request.method == "POST":
        if not is_super_admin(user):
            return Response({"detail": "Only Super Admin can upload student photos."}, status=403)
        upload = request.FILES.get("photo") or request.FILES.get("file")
        if not upload:
            return Response({"detail": "Photo file is required."}, status=400)
        ext = Path(upload.name).suffix.lower()
        if ext not in IMAGE_EXTS:
            return Response({"detail": "Unsupported image format. Use JPG, PNG, or WEBP."}, status=400)
        if upload.size > 5 * 1024 * 1024:
            return Response({"detail": "Photo size must be under 5 MB."}, status=400)

        base_dir.mkdir(parents=True, exist_ok=True)
        safe_adm = re.sub(r"[^A-Za-z0-9_-]", "_", student.admission_number)
        rel_name = f"{safe_adm}{ext}"
        dest = (base_dir / rel_name).resolve()
        if not str(dest).startswith(str(base_dir)):
            return Response({"detail": "Invalid path."}, status=400)

        with open(dest, "wb") as fp:
            for chunk in upload.chunks():
                fp.write(chunk)
        student.photo_filename = rel_name
        student.save(update_fields=["photo_filename", "updated_at"])
        return Response({"has_photo": True, "photo_filename": rel_name})

    if not student.photo_filename:
        return Response({"detail": "No photo."}, status=404)
    target_file = (base_dir / student.photo_filename).resolve()
    if not str(target_file).startswith(str(base_dir)) or not target_file.is_file():
        return Response({"detail": "Photo file missing on local disk."}, status=404)
    ctype, _ = mimetypes.guess_type(str(target_file))
    return FileResponse(open(target_file, "rb"), content_type=ctype or "image/jpeg")


def _update_local_env_vars(updates: dict[str, str]) -> None:
    env_path = Path(settings.PROJECT_ROOT) / ".env"
    existing_lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    remaining = dict(updates)
    out_lines: list[str] = []
    for line in existing_lines:
        if "=" in line and not line.lstrip().startswith("#"):
            k = line.split("=", 1)[0].strip()
            if k in remaining:
                out_lines.append(f"{k}={remaining.pop(k)}")
                continue
        out_lines.append(line)
    for k, v in remaining.items():
        out_lines.append(f"{k}={v}")
    env_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")


@api_view(["GET", "POST"])
@permission_classes([IsStudentAdmin])
def gjschool_sync_config_view(request):
    """Inspect, test, or save read-only e-School SQL Server (OFFICE2\\GJ) sync settings."""
    if os.getenv("VERCEL"):
        return Response({"supported": False, "detail": "Local school PC network connector only."}, status=400)

    from integrations.gjschool_reader import probe_gjschool_connection

    if request.method == "GET":
        last_log = (
            StudentImportLog.objects.filter(file_name__startswith="GJSCHOOL:")
            .order_by("-created_at")
            .first()
        )
        return Response(
            {
                "supported": True,
                "enabled": bool(getattr(settings, "GJSCHOOL_SYNC_ENABLED", False)),
                "server": getattr(settings, "GJSCHOOL_SQL_SERVER", r"192.168.1.140,49721"),
                "database": getattr(settings, "GJSCHOOL_SQL_DATABASE", "SCHOOL2627"),
                "user": getattr(settings, "GJSCHOOL_SQL_USER", ""),
                "has_password": bool(getattr(settings, "GJSCHOOL_SQL_PASSWORD", "")),
                "photos_dir": getattr(settings, "GJSCHOOL_PHOTOS_DIR", r"\\Office2\d\GJSOFTWARES\GJSCHOOL\DATA\linkedFiles"),
                "interval_minutes": int(getattr(settings, "GJSCHOOL_SYNC_INTERVAL_MINUTES", 10) or 10),
                "last_import": StudentImportLogSerializer(last_log).data if last_log else None,
            }
        )

    action = (request.data.get("action") or "save").lower()
    server = str(request.data.get("server") or getattr(settings, "GJSCHOOL_SQL_SERVER", r"192.168.1.140,49721")).strip()
    database = str(request.data.get("database") or getattr(settings, "GJSCHOOL_SQL_DATABASE", "SCHOOL2627")).strip()
    user = str(request.data.get("user") if "user" in request.data else getattr(settings, "GJSCHOOL_SQL_USER", "")).strip()
    raw_pwd = request.data.get("password")
    password = str(raw_pwd) if (raw_pwd is not None and str(raw_pwd) != "") else getattr(settings, "GJSCHOOL_SQL_PASSWORD", "")
    photos_dir = str(request.data.get("photos_dir") or getattr(settings, "GJSCHOOL_PHOTOS_DIR", r"\\Office2\d\GJSOFTWARES\GJSCHOOL\DATA\linkedFiles")).strip()
    enabled = bool(request.data.get("enabled", getattr(settings, "GJSCHOOL_SYNC_ENABLED", False)))
    interval_minutes = max(1, min(1440, int(request.data.get("interval_minutes") or getattr(settings, "GJSCHOOL_SYNC_INTERVAL_MINUTES", 10) or 10)))

    if action == "test":
        res = probe_gjschool_connection(server=server, database=database, user=user, password=password)
        return Response(res)

    updates = {
        "GJSCHOOL_SYNC_ENABLED": "True" if enabled else "False",
        "GJSCHOOL_SQL_SERVER": server,
        "GJSCHOOL_SQL_DATABASE": database,
        "GJSCHOOL_SQL_USER": user,
        "GJSCHOOL_PHOTOS_DIR": photos_dir,
        "GJSCHOOL_SYNC_INTERVAL_MINUTES": str(interval_minutes),
    }
    if raw_pwd is not None and str(raw_pwd) != "":
        updates["GJSCHOOL_SQL_PASSWORD"] = str(raw_pwd)
    _update_local_env_vars(updates)

    settings.GJSCHOOL_SYNC_ENABLED = enabled
    settings.GJSCHOOL_SQL_SERVER = server
    settings.GJSCHOOL_SQL_DATABASE = database
    settings.GJSCHOOL_SQL_USER = user
    settings.GJSCHOOL_SQL_PASSWORD = password
    settings.GJSCHOOL_PHOTOS_DIR = photos_dir
    settings.GJSCHOOL_SYNC_INTERVAL_MINUTES = interval_minutes

    _audit(
        request,
        "UPDATE_GJSCHOOL_CONFIG",
        "GJSchoolSync",
        database,
        f"Updated e-School read-only sync config (server={server}, db={database}, enabled={enabled}).",
    )
    return Response(
        {
            "ok": True,
            "enabled": enabled,
            "server": server,
            "database": database,
            "user": user,
            "has_password": bool(password),
            "photos_dir": photos_dir,
            "interval_minutes": interval_minutes,
        }
    )


@api_view(["POST"])
@permission_classes([IsStudentAdmin])
def gjschool_sync_now_view(request):
    """Trigger immediate read-only student sync from OFFICE2\\GJ (SCHOOL2627)."""
    if os.getenv("VERCEL"):
        return Response({"ok": False, "detail": "Local school PC network connector only."}, status=400)

    from students.services.gjschool_sync_service import sync_students_from_gjschool

    year_name = str(request.data.get("academic_year") or "2026-27").strip()
    sync_photos = bool(request.data.get("sync_photos", True))
    server = str(request.data.get("server") or getattr(settings, "GJSCHOOL_SQL_SERVER", "")).strip() or None
    database = str(request.data.get("database") or getattr(settings, "GJSCHOOL_SQL_DATABASE", "")).strip() or None
    user = str(request.data.get("user") or getattr(settings, "GJSCHOOL_SQL_USER", "")).strip() or None
    raw_pwd = request.data.get("password")
    password = str(raw_pwd) if (raw_pwd is not None and str(raw_pwd) != "") else None

    try:
        res = sync_students_from_gjschool(
            academic_year_name=year_name,
            server=server,
            database=database,
            user=user,
            password=password,
            sync_photos=sync_photos,
            actor=request.user,
        )
        _audit(
            request,
            "GJSCHOOL_LIVE_SYNC",
            "Student",
            database or "SCHOOL2627",
            f"Synced students from e-School: fetched={res['total_fetched']}, created={res['created_count']}, updated={res['updated_count']}, photos={res['photos_synced']}.",
        )
        _schedule_students_cloud_sync()
        return Response(res)
    except Exception as exc:
        msg = str(exc)
        return Response({"ok": False, "detail": msg, "error": msg}, status=400)
