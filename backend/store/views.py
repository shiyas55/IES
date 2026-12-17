"""REST API views for IES School Store & Billing Management System."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from attendance.models import UserProfile, WhatsAppDeliveryLog
from attendance.permissions import get_user_role
from store.models import (
    StoreAuditLog,
    StoreBookPackage,
    StoreBookPackageItem,
    StoreCategory,
    StorePayment,
    StoreProduct,
    StoreProductVariant,
    StorePurchase,
    StoreReturn,
    StoreSale,
    StoreSettings,
    StoreStockMovement,
    StoreSupplier,
)
from store.permissions import (
    StoreAdminOnlyPermission,
    StoreBillingPermission,
    StoreCatalogPermission,
    StoreDashboardOrReportsPermission,
    StorePaymentCollectionPermission,
)
from store.serializers import (
    StoreAuditLogSerializer,
    StoreBookPackageSerializer,
    StoreCategorySerializer,
    StorePaymentSerializer,
    StoreProductSerializer,
    StoreProductVariantSerializer,
    StorePurchaseSerializer,
    StoreReturnSerializer,
    StoreSaleSerializer,
    StoreSettingsSerializer,
    StoreStockMovementSerializer,
    StoreSupplierSerializer,
)
from store.services.billing_service import (
    StoreBusinessError,
    adjust_stock_atomic,
    cancel_sale_atomic,
    collect_pending_payment_atomic,
    compose_store_bill_whatsapp_message,
    create_bill_atomic,
    create_return_or_exchange_atomic,
    ensure_default_categories,
    log_store_audit,
    money,
    queue_store_whatsapp_message,
    record_supplier_purchase_atomic,
)
from store.services.excel_export_service import (
    export_generic_table_excel,
    export_generic_table_pdf,
    export_products_excel_bytes,
    generate_sale_receipt_pdf,
    import_products_excel_bytes,
)
from store.services.report_service import generate_store_report
from students.models import AcademicYear, Division, SchoolClass, Student


def _teacher_div_ids(user):
    return list(Division.objects.filter(class_teacher=user).values_list("id", flat=True))


def _client_ip(request) -> str:
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    return xff.split(",")[0].strip() if xff else request.META.get("REMOTE_ADDR", "")


def _parse_date(raw: str | None, fallback: date | None = None) -> date | None:
    if not raw:
        return fallback
    try:
        return datetime.strptime(raw.strip(), "%Y-%m-%d").date()
    except ValueError:
        return fallback


@api_view(["GET"])
@permission_classes([StoreDashboardOrReportsPermission])
def store_dashboard_view(request):
    ensure_default_categories()
    target_date = _parse_date(request.query_params.get("date"), timezone.localdate())
    tz = timezone.get_current_timezone()
    day_start = timezone.make_aware(datetime.combine(target_date, datetime.min.time()), tz)
    day_end = timezone.make_aware(datetime.combine(target_date, datetime.max.time()), tz)
    month_start = timezone.make_aware(datetime.combine(target_date.replace(day=1), datetime.min.time()), tz)

    day_sales_qs = StoreSale.objects.filter(
        status=StoreSale.STATUS_COMPLETED, bill_date__gte=day_start, bill_date__lte=day_end
    )
    month_sales_qs = StoreSale.objects.filter(
        status=StoreSale.STATUS_COMPLETED, bill_date__gte=month_start, bill_date__lte=day_end
    )
    day_payments = StorePayment.objects.filter(payment_date__gte=day_start, payment_date__lte=day_end, amount__gt=0)

    today_sales = day_sales_qs.aggregate(v=Sum("total_amount"))["v"] or Decimal("0.00")
    today_cash = day_payments.filter(payment_method=StorePayment.METHOD_CASH).aggregate(v=Sum("amount"))["v"] or Decimal("0.00")
    today_gpay = day_payments.filter(payment_method=StorePayment.METHOD_GPAY).aggregate(v=Sum("amount"))["v"] or Decimal("0.00")
    monthly_sales = month_sales_qs.aggregate(v=Sum("total_amount"))["v"] or Decimal("0.00")
    total_pending = StoreSale.objects.filter(
        status=StoreSale.STATUS_COMPLETED, pending_amount__gt=0
    ).aggregate(v=Sum("pending_amount"))["v"] or Decimal("0.00")

    active_products = StoreProduct.objects.filter(is_active=True)
    total_products = active_products.count()

    # Stock & inventory value
    avail_stock = 0
    low_stock_count = 0
    out_of_stock_count = 0
    inventory_value = Decimal("0.00")

    for p in active_products.prefetch_related("variants"):
        if p.has_variants:
            for v in p.variants.filter(is_active=True):
                avail_stock += v.available_stock
                inventory_value += v.purchase_rate * max(0, v.available_stock)
                if v.available_stock <= 0:
                    out_of_stock_count += 1
                elif v.available_stock <= v.minimum_stock_level:
                    low_stock_count += 1
        else:
            avail_stock += p.available_stock
            inventory_value += p.purchase_rate * max(0, p.available_stock)
            if p.available_stock <= 0:
                out_of_stock_count += 1
            elif p.available_stock <= p.minimum_stock_level:
                low_stock_count += 1

    recent_sales = StoreSale.objects.select_related(
        "student", "student__current_class", "student__division"
    ).order_by("-bill_date")[:12]

    return Response({
        "date": target_date.isoformat(),
        "metrics": {
            "today_total_sales": str(today_sales),
            "today_cash_collection": str(today_cash),
            "today_gpay_collection": str(today_gpay),
            "total_pending_payments": str(total_pending),
            "total_products": total_products,
            "available_stock": avail_stock,
            "low_stock_products": low_stock_count,
            "out_of_stock_products": out_of_stock_count,
            "today_bills_count": day_sales_qs.count(),
            "monthly_sales": str(monthly_sales),
            "total_inventory_value": str(inventory_value.quantize(Decimal("0.01"))),
        },
        "recent_transactions": StoreSaleSerializer(recent_sales, many=True).data,
    })


@api_view(["GET", "POST"])
@permission_classes([StoreCatalogPermission])
def categories_view(request):
    ensure_default_categories()
    if request.method == "GET":
        qs = StoreCategory.objects.annotate(product_count=Count("products")).order_by("display_order", "name")
        if request.query_params.get("active_only") in ("1", "true"):
            qs = qs.filter(is_active=True)
        return Response(StoreCategorySerializer(qs, many=True).data)

    data = request.data.copy()
    if not data.get("slug") and data.get("name"):
        data["slug"] = slugify(data["name"])
    ser = StoreCategorySerializer(data=data)
    ser.is_valid(raise_exception=True)
    obj = ser.save()
    return Response(StoreCategorySerializer(obj).data, status=status.HTTP_201_CREATED)


@api_view(["PATCH", "DELETE"])
@permission_classes([StoreCatalogPermission])
def category_detail_view(request, pk):
    cat = get_object_or_404(StoreCategory, pk=pk)
    if request.method == "DELETE":
        cat.is_active = False
        cat.save(update_fields=["is_active", "updated_at"])
        return Response({"ok": True})
    ser = StoreCategorySerializer(cat, data=request.data, partial=True)
    ser.is_valid(raise_exception=True)
    ser.save()
    return Response(ser.data)


@api_view(["GET", "POST"])
@permission_classes([StoreCatalogPermission])
def products_view(request):
    if request.method == "GET":
        qs = (
            StoreProduct.objects.select_related("category", "supplier", "academic_year")
            .prefetch_related("variants", "applicable_classes")
            .all()
        )
        q = (request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(name__icontains=q)
                | Q(product_code__icontains=q)
                | Q(sku__icontains=q)
                | Q(barcode__icontains=q)
                | Q(subject__icontains=q)
                | Q(variants__sku__icontains=q)
                | Q(variants__barcode__icontains=q)
            ).distinct()
        cat_id = request.query_params.get("category_id")
        if cat_id:
            qs = qs.filter(category_id=cat_id)
        ptype = request.query_params.get("product_type")
        if ptype:
            qs = qs.filter(product_type=ptype.upper())
        class_id = request.query_params.get("class_id")
        if class_id:
            qs = qs.filter(Q(applicable_classes__id=class_id) | Q(applicable_classes__isnull=True)).distinct()
        if request.query_params.get("active_only") in ("1", "true"):
            qs = qs.filter(is_active=True)

        return Response(StoreProductSerializer(qs[:500], many=True).data)

    data = request.data
    try:
        with transaction.atomic():
            cat = get_object_or_404(StoreCategory, pk=data["category"])
            sup = StoreSupplier.objects.filter(pk=data.get("supplier")).first() if data.get("supplier") else None
            acad = AcademicYear.objects.filter(pk=data.get("academic_year")).first() if data.get("academic_year") else None
            has_variants = bool(data.get("has_variants", False))
            opening_stock = int(data.get("opening_stock") or 0)

            pcode = str(data.get("product_code") or "").strip()
            sku = str(data.get("sku") or pcode).strip()
            if not pcode or not data.get("name"):
                return Response({"detail": "Product name and product code are required."}, status=400)

            product = StoreProduct.objects.create(
                name=str(data["name"]).strip(),
                product_code=pcode,
                sku=sku,
                barcode=str(data.get("barcode") or "").strip() or None,
                category=cat,
                product_type=(data.get("product_type") or StoreProduct.TYPE_GENERAL).upper(),
                image_url=data.get("image_url") or "",
                gender_applicability=(data.get("gender_applicability") or StoreProduct.GENDER_ALL).upper(),
                size=str(data.get("size") or "").strip(),
                colour=str(data.get("colour") or "").strip(),
                unit=str(data.get("unit") or "Piece").strip(),
                purchase_rate=money(data.get("purchase_rate") or 0),
                selling_rate=money(data.get("selling_rate") or 0),
                opening_stock=0 if has_variants else opening_stock,
                available_stock=0,
                minimum_stock_level=int(data.get("minimum_stock_level") or 5),
                supplier=sup,
                has_variants=has_variants,
                is_active=bool(data.get("is_active", True)),
                subject=str(data.get("subject") or "").strip(),
                publisher=str(data.get("publisher") or "").strip(),
                academic_year=acad,
                notebook_type=str(data.get("notebook_type") or "").strip(),
                pages_count=int(data["pages_count"]) if data.get("pages_count") else None,
                ruling_type=str(data.get("ruling_type") or "").upper(),
            )
            class_ids = data.get("applicable_class_ids") or []
            if class_ids:
                product.applicable_classes.set(SchoolClass.objects.filter(id__in=class_ids))

            if has_variants:
                for v_raw in data.get("variants") or []:
                    v_open = int(v_raw.get("opening_stock") or v_raw.get("available_stock") or 0)
                    v_obj = StoreProductVariant.objects.create(
                        product=product,
                        size_label=str(v_raw["size_label"]).strip(),
                        variant_name=str(v_raw.get("variant_name") or f"Size {v_raw['size_label']}").strip(),
                        gender=(v_raw.get("gender") or product.gender_applicability).upper(),
                        colour=str(v_raw.get("colour") or product.colour).strip(),
                        sku=str(v_raw.get("sku") or f"{pcode}-{v_raw['size_label']}").strip(),
                        barcode=str(v_raw.get("barcode") or "").strip() or None,
                        purchase_rate=money(v_raw.get("purchase_rate") or product.purchase_rate),
                        selling_rate=money(v_raw.get("selling_rate") or product.selling_rate),
                        opening_stock=v_open,
                        available_stock=0,
                        minimum_stock_level=int(v_raw.get("minimum_stock_level") or product.minimum_stock_level),
                        is_active=bool(v_raw.get("is_active", True)),
                    )
                    if v_open > 0:
                        adjust_stock_atomic(
                            product_id=product.id,
                            variant_id=v_obj.id,
                            quantity_delta=v_open,
                            movement_type=StoreStockMovement.TYPE_OPENING,
                            reason="Initial variant opening stock",
                            actor=request.user,
                        )
            elif opening_stock > 0:
                adjust_stock_atomic(
                    product_id=product.id,
                    quantity_delta=opening_stock,
                    movement_type=StoreStockMovement.TYPE_OPENING,
                    reason="Initial opening stock",
                    actor=request.user,
                )

            log_store_audit(
                request.user,
                "CREATE_PRODUCT",
                "StoreProduct",
                str(product.id),
                f"Created product {product.product_code} - {product.name}.",
                ip_address=_client_ip(request),
            )
        product.refresh_from_db()
        return Response(StoreProductSerializer(product).data, status=status.HTTP_201_CREATED)
    except Exception as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([StoreCatalogPermission])
def product_detail_view(request, pk):
    product = get_object_or_404(StoreProduct, pk=pk)
    if request.method == "GET":
        return Response(StoreProductSerializer(product).data)
    if request.method == "DELETE":
        product.is_active = False
        product.save(update_fields=["is_active", "updated_at"])
        return Response({"ok": True})

    data = request.data
    with transaction.atomic():
        for field in (
            "name",
            "product_code",
            "sku",
            "product_type",
            "image_url",
            "gender_applicability",
            "size",
            "colour",
            "unit",
            "minimum_stock_level",
            "has_variants",
            "is_active",
            "subject",
            "publisher",
            "notebook_type",
            "ruling_type",
        ):
            if field in data:
                setattr(product, field, data[field])
        if "barcode" in data:
            product.barcode = str(data.get("barcode") or "").strip() or None
        if "category" in data:
            product.category = get_object_or_404(StoreCategory, pk=data["category"])
        if "supplier" in data:
            product.supplier = StoreSupplier.objects.filter(pk=data["supplier"]).first() if data["supplier"] else None
        if "academic_year" in data:
            product.academic_year = AcademicYear.objects.filter(pk=data["academic_year"]).first() if data["academic_year"] else None
        if "purchase_rate" in data:
            product.purchase_rate = money(data["purchase_rate"])
        if "selling_rate" in data:
            product.selling_rate = money(data["selling_rate"])
        if "pages_count" in data:
            product.pages_count = int(data["pages_count"]) if data["pages_count"] else None
        product.save()

        if "applicable_class_ids" in data:
            product.applicable_classes.set(SchoolClass.objects.filter(id__in=data["applicable_class_ids"] or []))

        if isinstance(data.get("variants"), list):
            for v_raw in data["variants"]:
                vid = v_raw.get("id")
                if vid:
                    v_obj = StoreProductVariant.objects.get(pk=vid, product=product)
                    for vf in ("size_label", "variant_name", "gender", "colour", "sku", "minimum_stock_level", "is_active"):
                        if vf in v_raw:
                            setattr(v_obj, vf, v_raw[vf])
                    if "barcode" in v_raw:
                        v_obj.barcode = str(v_raw.get("barcode") or "").strip() or None
                    if "purchase_rate" in v_raw:
                        v_obj.purchase_rate = money(v_raw["purchase_rate"])
                    if "selling_rate" in v_raw:
                        v_obj.selling_rate = money(v_raw["selling_rate"])
                    v_obj.save()
                else:
                    v_open = int(v_raw.get("opening_stock") or v_raw.get("available_stock") or 0)
                    v_obj = StoreProductVariant.objects.create(
                        product=product,
                        size_label=str(v_raw["size_label"]).strip(),
                        variant_name=str(v_raw.get("variant_name") or f"Size {v_raw['size_label']}").strip(),
                        gender=(v_raw.get("gender") or product.gender_applicability).upper(),
                        colour=str(v_raw.get("colour") or product.colour).strip(),
                        sku=str(v_raw.get("sku") or f"{product.product_code}-{v_raw['size_label']}").strip(),
                        barcode=str(v_raw.get("barcode") or "").strip() or None,
                        purchase_rate=money(v_raw.get("purchase_rate") or product.purchase_rate),
                        selling_rate=money(v_raw.get("selling_rate") or product.selling_rate),
                        opening_stock=v_open,
                        available_stock=0,
                        minimum_stock_level=int(v_raw.get("minimum_stock_level") or product.minimum_stock_level),
                    )
                    if v_open > 0:
                        adjust_stock_atomic(
                            product_id=product.id,
                            variant_id=v_obj.id,
                            quantity_delta=v_open,
                            movement_type=StoreStockMovement.TYPE_OPENING,
                            reason="New uniform size variant opening stock",
                            actor=request.user,
                        )
    product.refresh_from_db()
    return Response(StoreProductSerializer(product).data)


@api_view(["GET"])
@permission_classes([StoreCatalogPermission])
def products_export_excel_view(request):
    qs = StoreProduct.objects.all()
    data = export_products_excel_bytes(qs)
    resp = HttpResponse(data, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = 'attachment; filename="ies_store_products.xlsx"'
    return resp


@api_view(["POST"])
@permission_classes([StoreCatalogPermission])
@parser_classes([MultiPartParser])
def products_import_excel_view(request):
    upload = request.FILES.get("file")
    if not upload:
        return Response({"detail": "Excel file (.xlsx) is required."}, status=400)
    res = import_products_excel_bytes(upload.read(), actor=request.user)
    log_store_audit(
        request.user,
        "IMPORT_PRODUCTS_EXCEL",
        "StoreProduct",
        "",
        f"Excel product import: created={res['created']}, updated={res['updated']}.",
        ip_address=_client_ip(request),
    )
    return Response(res)


@api_view(["GET", "POST"])
@permission_classes([StoreCatalogPermission])
def book_packages_view(request):
    if request.method == "GET":
        qs = StoreBookPackage.objects.select_related("school_class", "academic_year").prefetch_related(
            "items", "items__product", "items__product__category", "items__variant"
        )
        class_id = request.query_params.get("class_id")
        if class_id:
            qs = qs.filter(school_class_id=class_id)
        year_id = request.query_params.get("academic_year_id")
        if year_id:
            qs = qs.filter(academic_year_id=year_id)
        if request.query_params.get("active_only") in ("1", "true"):
            qs = qs.filter(is_active=True)
        return Response(StoreBookPackageSerializer(qs, many=True).data)

    data = request.data
    with transaction.atomic():
        cls = get_object_or_404(SchoolClass, pk=data["school_class"])
        yr = AcademicYear.objects.filter(pk=data.get("academic_year")).first() or AcademicYear.get_current()
        pkg = StoreBookPackage.objects.create(
            name=str(data["name"]).strip(),
            school_class=cls,
            academic_year=yr,
            description=data.get("description") or "",
            discount_amount=money(data.get("discount_amount") or 0),
            discount_percent=money(data.get("discount_percent") or 0),
            is_active=bool(data.get("is_active", True)),
        )
        for idx, it in enumerate(data.get("items") or []):
            prod = get_object_or_404(StoreProduct, pk=it["product_id"])
            var = StoreProductVariant.objects.filter(pk=it.get("variant_id"), product=prod).first() if it.get("variant_id") else None
            StoreBookPackageItem.objects.create(
                package=pkg,
                product=prod,
                variant=var,
                quantity=max(1, int(it.get("quantity") or 1)),
                sort_order=idx,
            )
    return Response(StoreBookPackageSerializer(pkg).data, status=status.HTTP_201_CREATED)


@api_view(["PATCH", "DELETE"])
@permission_classes([StoreCatalogPermission])
def book_package_detail_view(request, pk):
    pkg = get_object_or_404(StoreBookPackage, pk=pk)
    if request.method == "DELETE":
        pkg.is_active = False
        pkg.save(update_fields=["is_active", "updated_at"])
        return Response({"ok": True})
    data = request.data
    with transaction.atomic():
        for f in ("name", "description", "is_active"):
            if f in data:
                setattr(pkg, f, data[f])
        if "school_class" in data:
            pkg.school_class = get_object_or_404(SchoolClass, pk=data["school_class"])
        if "academic_year" in data:
            pkg.academic_year = get_object_or_404(AcademicYear, pk=data["academic_year"])
        if "discount_amount" in data:
            pkg.discount_amount = money(data["discount_amount"])
        if "discount_percent" in data:
            pkg.discount_percent = money(data["discount_percent"])
        pkg.save()
        if isinstance(data.get("items"), list):
            pkg.items.all().delete()
            for idx, it in enumerate(data["items"]):
                prod = get_object_or_404(StoreProduct, pk=it["product_id"])
                var = StoreProductVariant.objects.filter(pk=it.get("variant_id"), product=prod).first() if it.get("variant_id") else None
                StoreBookPackageItem.objects.create(
                    package=pkg,
                    product=prod,
                    variant=var,
                    quantity=max(1, int(it.get("quantity") or 1)),
                    sort_order=idx,
                )
    pkg.refresh_from_db()
    return Response(StoreBookPackageSerializer(pkg).data)


@api_view(["GET", "POST"])
@permission_classes([StoreAdminOnlyPermission])
def suppliers_view(request):
    if request.method == "GET":
        qs = StoreSupplier.objects.annotate(
            purchase_count=Count("purchases"),
            total_purchased=Sum("purchases__total_amount"),
        ).order_by("supplier_name")
        return Response(StoreSupplierSerializer(qs, many=True).data)

    ser = StoreSupplierSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    obj = ser.save()
    return Response(StoreSupplierSerializer(obj).data, status=status.HTTP_201_CREATED)


@api_view(["PATCH", "DELETE"])
@permission_classes([StoreAdminOnlyPermission])
def supplier_detail_view(request, pk):
    sup = get_object_or_404(StoreSupplier, pk=pk)
    if request.method == "DELETE":
        sup.is_active = False
        sup.save(update_fields=["is_active", "updated_at"])
        return Response({"ok": True})
    ser = StoreSupplierSerializer(sup, data=request.data, partial=True)
    ser.is_valid(raise_exception=True)
    ser.save()
    return Response(ser.data)


@api_view(["GET", "POST"])
@permission_classes([StoreAdminOnlyPermission])
def stock_entries_and_purchases_view(request):
    """GET returns purchase history; POST creates a supplier purchase or direct stock entry."""
    if request.method == "GET":
        qs = StorePurchase.objects.select_related("supplier").prefetch_related("items", "items__product", "items__variant")[:100]
        return Response(StorePurchaseSerializer(qs, many=True).data)

    data = request.data
    try:
        if data.get("supplier_id"):
            pdate = _parse_date(data.get("purchase_date"), timezone.localdate())
            pur = record_supplier_purchase_atomic(
                supplier_id=data["supplier_id"],
                supplier_invoice_number=data.get("supplier_invoice_number") or "",
                purchase_date=pdate,
                items=data.get("items") or [],
                notes=data.get("notes") or "",
                actor=request.user,
                ip_address=_client_ip(request),
            )
            return Response(StorePurchaseSerializer(pur).data, status=status.HTTP_201_CREATED)

        # Direct stock entry / adjustment / damaged / missing / verification
        mtype = str(data.get("movement_type") or StoreStockMovement.TYPE_STOCK_ENTRY).upper()
        qty = int(data.get("quantity_change") or 0)
        mv = adjust_stock_atomic(
            product_id=data["product_id"],
            variant_id=data.get("variant_id") or None,
            quantity_delta=qty,
            movement_type=mtype,
            reference_type="MANUAL",
            reference_number=data.get("reference_number") or "",
            reason=data.get("reason") or "Stock adjustment",
            actor=request.user,
        )
        return Response(StoreStockMovementSerializer(mv).data, status=status.HTTP_201_CREATED)
    except StoreBusinessError as exc:
        return Response({"detail": str(exc)}, status=400)


@api_view(["POST"])
@permission_classes([StoreAdminOnlyPermission])
def stock_verification_view(request):
    """Physical stock verification: sets stock to counted physical quantity and logs difference."""
    entries = request.data.get("entries") or []
    reason = (request.data.get("reason") or "Physical stock verification").strip()
    movements = []
    try:
        with transaction.atomic():
            for row in entries:
                pid = row["product_id"]
                vid = row.get("variant_id") or None
                counted = int(row["physical_count"])
                if counted < 0:
                    raise StoreBusinessError("Physical count cannot be negative.")
                if vid:
                    v = StoreProductVariant.objects.get(pk=vid, product_id=pid)
                    diff = counted - v.available_stock
                else:
                    p = StoreProduct.objects.get(pk=pid)
                    diff = counted - p.available_stock
                if diff != 0:
                    mv = adjust_stock_atomic(
                        product_id=pid,
                        variant_id=vid,
                        quantity_delta=diff,
                        movement_type=StoreStockMovement.TYPE_VERIFICATION,
                        reference_type="VERIFICATION",
                        reason=reason,
                        actor=request.user,
                    )
                    movements.append(mv)
        return Response({"adjusted_count": len(movements), "movements": StoreStockMovementSerializer(movements, many=True).data})
    except StoreBusinessError as exc:
        return Response({"detail": str(exc)}, status=400)


@api_view(["GET"])
@permission_classes([StoreDashboardOrReportsPermission])
def stock_movements_view(request):
    qs = StoreStockMovement.objects.select_related("product", "variant").order_by("-created_at")
    pid = request.query_params.get("product_id")
    if pid:
        qs = qs.filter(product_id=pid)
    mtype = request.query_params.get("movement_type")
    if mtype:
        qs = qs.filter(movement_type=mtype.upper())
    return Response(StoreStockMovementSerializer(qs[:300], many=True).data)


@api_view(["GET", "POST"])
@permission_classes([StoreBillingPermission])
def sales_view(request):
    role = get_user_role(request.user)
    if request.method == "GET":
        qs = StoreSale.objects.select_related(
            "student", "student__current_class", "student__division", "student__guardian", "academic_year"
        ).prefetch_related("items", "payments")
        if role == UserProfile.ROLE_TEACHER:
            div_ids = _teacher_div_ids(request.user)
            if not div_ids:
                return Response([])
            qs = qs.filter(student__division_id__in=div_ids)
        q = (request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(bill_number__icontains=q)
                | Q(student__full_name__icontains=q)
                | Q(student__admission_number__icontains=q)
            )
        pstatus = request.query_params.get("payment_status")
        if pstatus:
            qs = qs.filter(payment_status=pstatus.upper())
        s_date = _parse_date(request.query_params.get("start_date"))
        e_date = _parse_date(request.query_params.get("end_date"))
        tz = timezone.get_current_timezone()
        if s_date:
            qs = qs.filter(bill_date__gte=timezone.make_aware(datetime.combine(s_date, datetime.min.time()), tz))
        if e_date:
            qs = qs.filter(bill_date__lte=timezone.make_aware(datetime.combine(e_date, datetime.max.time()), tz))
        return Response(StoreSaleSerializer(qs[:250], many=True).data)

    data = request.data
    if role == UserProfile.ROLE_TEACHER:
        div_ids = _teacher_div_ids(request.user)
        stu = Student.objects.filter(pk=data.get("student_id")).first()
        if not stu or not div_ids or stu.division_id not in div_ids:
            return Response(
                {"detail": "Teachers can only create bills for students in their assigned class."},
                status=status.HTTP_403_FORBIDDEN,
            )
    try:
        res = create_bill_atomic(
            student_id=data["student_id"],
            items=data.get("items") or [],
            payment_mode=data.get("payment_mode") or StoreSale.PAY_CASH,
            received_amount=data.get("received_amount") or 0,
            initial_payment_method=data.get("initial_payment_method") or "CASH",
            tendered_amount=data.get("tendered_amount"),
            transaction_reference=data.get("transaction_reference") or "",
            bill_discount=data.get("discount_amount") or 0,
            notes=data.get("notes") or "",
            idempotency_key=data.get("idempotency_key"),
            send_whatsapp=bool(data.get("send_whatsapp", False)),
            whatsapp_phone_override=data.get("whatsapp_phone_override") or "",
            actor=request.user,
            ip_address=_client_ip(request),
        )
        sale = res["sale"]
        return Response(
            {
                "sale": StoreSaleSerializer(sale).data,
                "duplicate": res["duplicate"],
                "whatsapp_status": res["whatsapp_log"].status if res["whatsapp_log"] else None,
            },
            status=status.HTTP_200_OK if res["duplicate"] else status.HTTP_201_CREATED,
        )
    except (StoreBusinessError, Student.DoesNotExist, KeyError, ValueError) as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
@permission_classes([StoreBillingPermission])
def sale_detail_view(request, pk):
    sale = get_object_or_404(
        StoreSale.objects.select_related(
            "student", "student__current_class", "student__division", "student__guardian", "academic_year"
        ).prefetch_related("items", "payments"),
        pk=pk,
    )
    if get_user_role(request.user) == UserProfile.ROLE_TEACHER:
        div_ids = _teacher_div_ids(request.user)
        if not div_ids or sale.student.division_id not in div_ids:
            return Response({"detail": "Access restricted to your assigned class."}, status=403)
    return Response(StoreSaleSerializer(sale).data)


@api_view(["POST"])
@permission_classes([StoreAdminOnlyPermission])
def sale_cancel_view(request, pk):
    try:
        sale = cancel_sale_atomic(
            sale_id=pk,
            reason=request.data.get("reason") or "",
            actor=request.user,
            ip_address=_client_ip(request),
        )
        return Response(StoreSaleSerializer(sale).data)
    except StoreBusinessError as exc:
        return Response({"detail": str(exc)}, status=400)


@api_view(["GET"])
@permission_classes([StoreBillingPermission])
def sale_receipt_pdf_view(request, pk):
    sale = get_object_or_404(
        StoreSale.objects.select_related("student", "student__current_class", "student__division").prefetch_related("items"),
        pk=pk,
    )
    if get_user_role(request.user) == UserProfile.ROLE_TEACHER:
        div_ids = _teacher_div_ids(request.user)
        if not div_ids or sale.student.division_id not in div_ids:
            return Response({"detail": "Access restricted to your assigned class."}, status=403)
    fmt = request.query_params.get("format") or ""
    pdf_bytes = generate_sale_receipt_pdf(sale, format_type=fmt)
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{sale.bill_number}.pdf"'
    return resp


@api_view(["POST"])
@permission_classes([StoreBillingPermission])
def sale_send_whatsapp_view(request, pk):
    sale = get_object_or_404(
        StoreSale.objects.select_related("student", "student__current_class", "student__division"),
        pk=pk,
    )
    if get_user_role(request.user) == UserProfile.ROLE_TEACHER:
        div_ids = _teacher_div_ids(request.user)
        if not div_ids or sale.student.division_id not in div_ids:
            return Response({"detail": "Access restricted to your assigned class."}, status=403)
    phone_override = (request.data.get("phone") or "").strip()
    is_reminder = bool(request.data.get("is_reminder", False))
    settings_obj = StoreSettings.get_solo()
    if is_reminder:
        cls_label = f"{sale.student.current_class.name if sale.student.current_class else ''} {sale.student.division.name if sale.student.division else ''}".strip()
        msg = (
            f"Dear Parent,\n\n"
            f"Pending Payment Reminder ({settings_obj.school_name}):\n"
            f"Student: {sale.student.full_name} ({sale.student.admission_number})\n"
            f"Class: {cls_label or '—'}\n"
            f"Bill No: {sale.bill_number}\n"
            f"Total Amount: ₹{sale.total_amount}\n"
            f"Paid Amount: ₹{sale.paid_amount}\n"
            f"Pending Balance: ₹{sale.pending_amount}\n\n"
            f"Kindly clear the pending balance at the School Store.\n"
            f"Thank you,\nIrshad English School"
        )
        mtype = "STORE_PAYMENT_REMINDER"
        idem = f"STORE_REMINDER:{sale.bill_number}:{timezone.localdate().isoformat()}"
    else:
        msg = compose_store_bill_whatsapp_message(sale, settings_obj)
        mtype = "STORE_BILL_RECEIPT"
        idem = f"STORE_BILL_MANUAL:{sale.bill_number}:{int(timezone.now().timestamp())}"

    log = queue_store_whatsapp_message(
        student=sale.student,
        message_text=msg,
        message_type=mtype,
        idempotency_key=idem,
        override_phone=phone_override,
        bypass_consent_for_manual=bool(phone_override),
    )
    return Response({
        "status": log.status,
        "recipient_phone": log.recipient_phone,
        "error_message": log.error_message,
    })


@api_view(["GET"])
@permission_classes([StorePaymentCollectionPermission])
def pending_payments_view(request):
    qs = (
        StoreSale.objects.filter(status=StoreSale.STATUS_COMPLETED, pending_amount__gt=0)
        .select_related("student", "student__current_class", "student__division", "student__guardian")
        .order_by("-bill_date")
    )
    q = (request.query_params.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(bill_number__icontains=q)
            | Q(student__full_name__icontains=q)
            | Q(student__admission_number__icontains=q)
        )
    class_id = request.query_params.get("class_id")
    if class_id:
        qs = qs.filter(student__current_class_id=class_id)
    return Response(StoreSaleSerializer(qs[:300], many=True).data)


@api_view(["POST"])
@permission_classes([StorePaymentCollectionPermission])
def collect_pending_payment_view(request):
    data = request.data
    try:
        res = collect_pending_payment_atomic(
            sale_id=data["sale_id"],
            amount=data["amount"],
            payment_method=data.get("payment_method") or StorePayment.METHOD_CASH,
            transaction_reference=data.get("transaction_reference") or "",
            notes=data.get("notes") or "",
            send_whatsapp=bool(data.get("send_whatsapp", False)),
            actor=request.user,
            ip_address=_client_ip(request),
        )
        return Response({
            "sale": StoreSaleSerializer(res["sale"]).data,
            "payment": StorePaymentSerializer(res["payment"]).data,
        })
    except (StoreBusinessError, StoreSale.DoesNotExist, KeyError, ValueError) as exc:
        return Response({"detail": str(exc)}, status=400)


@api_view(["GET", "POST"])
@permission_classes([StoreAdminOnlyPermission])
def returns_view(request):
    if request.method == "GET":
        qs = StoreReturn.objects.select_related("sale", "student").prefetch_related(
            "items",
            "items__returned_product",
            "items__returned_variant",
            "items__replacement_product",
            "items__replacement_variant",
        )[:200]
        return Response(StoreReturnSerializer(qs, many=True).data)

    data = request.data
    try:
        ret = create_return_or_exchange_atomic(
            sale_id=data["sale_id"],
            return_type=data.get("return_type") or StoreReturn.TYPE_RETURN,
            reason=data.get("reason") or "",
            items=data.get("items") or [],
            settlement_method=data.get("settlement_method") or "CASH",
            actor=request.user,
            ip_address=_client_ip(request),
        )
        return Response(StoreReturnSerializer(ret).data, status=status.HTTP_201_CREATED)
    except (StoreBusinessError, StoreSale.DoesNotExist, KeyError, ValueError) as exc:
        return Response({"detail": str(exc)}, status=400)


@api_view(["GET"])
@permission_classes([StoreDashboardOrReportsPermission])
def store_reports_view(request):
    rtype = (request.query_params.get("report_type") or "daily_sales").strip()
    s_date = _parse_date(request.query_params.get("start_date"))
    e_date = _parse_date(request.query_params.get("end_date"))
    search = request.query_params.get("q") or ""
    acad_id = request.query_params.get("academic_year_id") or None
    class_id = request.query_params.get("class_id") or None
    fmt = (request.query_params.get("format") or "json").lower()

    report = generate_store_report(
        rtype,
        start_date=s_date,
        end_date=e_date,
        search=search,
        academic_year_id=acad_id,
        class_id=class_id,
    )
    if fmt == "xlsx":
        data = export_generic_table_excel(report["title"], report["headers"], report["rows"])
        resp = HttpResponse(data, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = f'attachment; filename="ies_store_{rtype}.xlsx"'
        return resp
    if fmt == "pdf":
        data = export_generic_table_pdf(report["title"], report["headers"], report["rows"])
        resp = HttpResponse(data, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="ies_store_{rtype}.pdf"'
        return resp
    return Response(report)


@api_view(["GET", "PATCH"])
@permission_classes([StoreCatalogPermission])
def store_settings_view(request):
    obj = StoreSettings.get_solo()
    if request.method == "GET":
        return Response(StoreSettingsSerializer(obj).data)
    ser = StoreSettingsSerializer(obj, data=request.data, partial=True)
    ser.is_valid(raise_exception=True)
    ser.save()
    log_store_audit(
        request.user,
        "UPDATE_STORE_SETTINGS",
        "StoreSettings",
        str(obj.id),
        "Updated school store receipt and printer settings.",
        ip_address=_client_ip(request),
    )
    return Response(ser.data)


@api_view(["GET"])
@permission_classes([StoreAdminOnlyPermission])
def store_audit_logs_view(request):
    logs = StoreAuditLog.objects.all()[:150]
    return Response(StoreAuditLogSerializer(logs, many=True).data)
