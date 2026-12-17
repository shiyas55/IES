"""Atomic billing, stock movement, payment collection, returns, and WhatsApp services."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.text import slugify

from attendance.models import WhatsAppConfig, WhatsAppDeliveryLog
from attendance.services.whatsapp_service import normalize_whatsapp_phone
from store.models import (
    StoreAuditLog,
    StoreCategory,
    StorePayment,
    StoreProduct,
    StoreProductVariant,
    StorePurchase,
    StorePurchaseItem,
    StoreReturn,
    StoreReturnItem,
    StoreSale,
    StoreSaleItem,
    StoreSettings,
    StoreStockMovement,
    StoreSupplier,
)
from students.models import AcademicYear, Student

DEFAULT_CATEGORIES = [
    ("School uniforms", StoreCategory.TYPE_UNIFORM, 1),
    ("Uniform shirts", StoreCategory.TYPE_UNIFORM, 2),
    ("Uniform pants", StoreCategory.TYPE_UNIFORM, 3),
    ("Uniform skirts", StoreCategory.TYPE_UNIFORM, 4),
    ("Textbooks", StoreCategory.TYPE_TEXTBOOK, 5),
    ("Notebooks", StoreCategory.TYPE_NOTEBOOK, 6),
    ("School belts", StoreCategory.TYPE_ACCESSORY, 7),
    ("School ties", StoreCategory.TYPE_ACCESSORY, 8),
    ("School bags", StoreCategory.TYPE_ACCESSORY, 9),
    ("Stationery", StoreCategory.TYPE_STATIONERY, 10),
    ("Other school items", StoreCategory.TYPE_OTHER, 11),
]


class StoreBusinessError(ValueError):
    """Domain validation error for store billing and stock operations."""


def money(val: Any) -> Decimal:
    if val is None or val == "":
        return Decimal("0.00")
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def ensure_default_categories() -> list[StoreCategory]:
    created = []
    for name, ctype, order in DEFAULT_CATEGORIES:
        slug = slugify(name)
        obj, _ = StoreCategory.objects.get_or_create(
            slug=slug,
            defaults={
                "name": name,
                "category_type": ctype,
                "display_order": order,
                "is_active": True,
            },
        )
        created.append(obj)
    return created


def log_store_audit(
    actor,
    action: str,
    entity_type: str = "",
    entity_id: str = "",
    summary: str = "",
    details: dict | None = None,
    ip_address: str = "",
) -> StoreAuditLog:
    return StoreAuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        actor_username=actor.username if getattr(actor, "is_authenticated", False) else "system",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        summary=summary,
        details_json=details or {},
        ip_address=ip_address,
    )


def _sync_parent_variant_stock(product: StoreProduct) -> int:
    total = (
        StoreProductVariant.objects.filter(product=product, is_active=True).aggregate(
            total=Sum("available_stock")
        )["total"]
        or 0
    )
    product.available_stock = int(total)
    product.save(update_fields=["available_stock", "updated_at"])
    return int(total)


def adjust_stock_atomic(
    *,
    product_id,
    variant_id=None,
    quantity_delta: int,
    movement_type: str,
    reference_type: str = "",
    reference_number: str = "",
    reason: str = "",
    actor=None,
) -> StoreStockMovement:
    """Atomically adjust product/variant stock with row locks and negative-stock guard."""
    if quantity_delta == 0:
        raise StoreBusinessError("Stock quantity change cannot be zero.")

    with transaction.atomic():
        product = StoreProduct.objects.select_for_update().get(pk=product_id)

        if product.has_variants and not variant_id:
            raise StoreBusinessError(
                f"Product '{product.name}' uses size/variant stock; please select a size variant."
            )

        variant = None
        if variant_id:
            variant = StoreProductVariant.objects.select_for_update().get(
                pk=variant_id, product=product
            )
            qty_before = variant.available_stock
            qty_after = qty_before + quantity_delta
            if qty_after < 0:
                raise StoreBusinessError(
                    f"Insufficient stock for {product.name} ({variant.size_label}). Available: {qty_before}, requested change: {quantity_delta}."
                )
            variant.available_stock = qty_after
            variant.save(update_fields=["available_stock", "updated_at"])
            _sync_parent_variant_stock(product)
        else:
            qty_before = product.available_stock
            qty_after = qty_before + quantity_delta
            if qty_after < 0:
                raise StoreBusinessError(
                    f"Insufficient stock for {product.name}. Available: {qty_before}, requested change: {quantity_delta}."
                )
            product.available_stock = qty_after
            product.save(update_fields=["available_stock", "updated_at"])

        return StoreStockMovement.objects.create(
            product=product,
            variant=variant,
            movement_type=movement_type,
            quantity_change=quantity_delta,
            quantity_before=qty_before,
            quantity_after=qty_after,
            reference_type=reference_type,
            reference_number=reference_number,
            reason=reason,
            performed_by=actor if getattr(actor, "is_authenticated", False) else None,
            performed_by_username=actor.username if getattr(actor, "is_authenticated", False) else "system",
        )


def _next_sequence_number(settings_obj: StoreSettings, field: str, prefix: str) -> str:
    year = timezone.localtime().year
    seq = int(getattr(settings_obj, field, 1) or 1)
    setattr(settings_obj, field, seq + 1)
    settings_obj.save(update_fields=[field, "updated_at"])
    return f"{prefix}-{year}-{seq:06d}"


def _resolve_student_whatsapp_target(student: Student, require_consent: bool = True) -> tuple[str, str]:
    """Resolve WhatsApp target from student.whatsapp_number, falling back to Guardian MobileNo."""
    g = getattr(student, "guardian", None)
    raw = (student.whatsapp_number or (g.primary_mobile() if g else "") or "").strip()
    if not raw:
        return "", "No WhatsApp or Guardian mobile number saved on student profile."
    if require_consent and student.whatsapp_number and not student.whatsapp_consent:
        return "", "Parent WhatsApp consent is not enabled."
    digits = normalize_whatsapp_phone(raw)
    if not digits:
        return "", "Invalid WhatsApp number."
    return digits, ""


def compose_store_bill_whatsapp_message(sale: StoreSale, settings_obj: StoreSettings | None = None) -> str:
    settings_obj = settings_obj or StoreSettings.get_solo()
    cls_label = ""
    if sale.student.current_class:
        cls_label = sale.student.current_class.name
        if sale.student.division:
            cls_label = f"{cls_label} {sale.student.division.name}"
    lines = [
        "Dear Parent,",
        "",
        "Your school store purchase details:",
        "",
        f"Student: {sale.student.full_name}",
        f"Admission No: {sale.student.admission_number}",
        f"Class: {cls_label or '—'}",
        f"Bill No: {sale.bill_number}",
        "",
        f"Total Amount: ₹{sale.total_amount:,.2f}".replace(".00", ""),
        f"Paid Amount: ₹{sale.paid_amount:,.2f}".replace(".00", ""),
        f"Pending Amount: ₹{sale.pending_amount:,.2f}".replace(".00", ""),
        "",
        "Thank you,",
        f"{settings_obj.school_name.title()}",
    ]
    return "\n".join(lines)


def queue_store_whatsapp_message(
    *,
    student: Student,
    message_text: str,
    message_type: str,
    idempotency_key: str,
    override_phone: str = "",
    bypass_consent_for_manual: bool = False,
    try_immediate_send: bool = True,
) -> WhatsAppDeliveryLog:
    """Queue a store WhatsApp notification in the shared Supabase WhatsApp queue."""
    existing = WhatsAppDeliveryLog.objects.filter(idempotency_key=idempotency_key).first()
    if existing and existing.status in {WhatsAppDeliveryLog.STATUS_QUEUED, WhatsAppDeliveryLog.STATUS_SENT}:
        return existing

    if override_phone:
        clean_phone = normalize_whatsapp_phone(override_phone)
        err_reason = "" if clean_phone else "Invalid phone number."
    else:
        clean_phone, err_reason = _resolve_student_whatsapp_target(
            student, require_consent=not bypass_consent_for_manual
        )

    if err_reason or not clean_phone:
        return WhatsAppDeliveryLog.objects.create(
            report_date=timezone.localdate(),
            recipient_name=student.full_name,
            recipient_phone=clean_phone or "",
            message_type=message_type,
            source_module="STORE",
            idempotency_key=idempotency_key,
            status=WhatsAppDeliveryLog.STATUS_SKIPPED,
            error_message=err_reason or "Missing WhatsApp number.",
            payload_preview=message_text[:1000],
            full_message=message_text,
        )

    log = WhatsAppDeliveryLog.objects.create(
        report_date=timezone.localdate(),
        recipient_name=student.full_name,
        recipient_phone=clean_phone,
        message_type=message_type,
        source_module="STORE",
        idempotency_key=idempotency_key,
        status=WhatsAppDeliveryLog.STATUS_QUEUED,
        payload_preview=message_text[:1000],
        full_message=message_text,
    )

    # Attempt immediate send if local PC QR bridge is active; otherwise keep QUEUED for local worker
    if try_immediate_send:
        import os
        from attendance.services.whatsapp_service import _send_via_qr_bridge

        if not os.getenv("VERCEL"):
            cfg = WhatsAppConfig.get_solo()
            if getattr(cfg, "provider", "") == WhatsAppConfig.PROVIDER_BRIDGE or True:
                ok, msg_id, err = _send_via_qr_bridge(cfg, clean_phone, message_text)
                if ok:
                    log.status = WhatsAppDeliveryLog.STATUS_SENT
                    log.provider_message_id = msg_id
                    log.sent_at = timezone.now()
                    log.save(update_fields=["status", "provider_message_id", "sent_at"])
                else:
                    # Retain as QUEUED so local PC worker delivers when bridge reconnects
                    log.error_message = err[:400]
                    log.save(update_fields=["error_message"])
    return log


def create_bill_atomic(
    *,
    student_id,
    items: list[dict[str, Any]],
    payment_mode: str,
    received_amount: Any = 0,
    initial_payment_method: str = "CASH",
    tendered_amount: Any = None,
    transaction_reference: str = "",
    bill_discount: Any = 0,
    notes: str = "",
    idempotency_key: str | None = None,
    send_whatsapp: bool = False,
    whatsapp_phone_override: str = "",
    actor=None,
    ip_address: str = "",
) -> dict[str, Any]:
    """Atomically create a StoreSale, deduct stock, create StorePayment, and optionally queue WhatsApp."""
    if idempotency_key:
        existing = StoreSale.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return {"sale": existing, "duplicate": True, "whatsapp_log": None}

    if not items:
        raise StoreBusinessError("At least one product item is required to create a bill.")

    payment_mode = str(payment_mode or "").upper()
    if payment_mode not in {
        StoreSale.PAY_CASH,
        StoreSale.PAY_GPAY,
        StoreSale.PAY_NOT_PAID,
        StoreSale.PAY_PARTIAL,
    }:
        raise StoreBusinessError(f"Unsupported payment mode: {payment_mode}")

    bill_disc = money(bill_discount)
    if bill_disc < Decimal("0.00"):
        raise StoreBusinessError("Discount cannot be negative.")

    with transaction.atomic():
        student = Student.objects.select_related("current_class", "division", "academic_year").get(
            pk=student_id
        )
        # Lock settings row to prevent duplicate bill numbers under concurrent billing
        settings_row = StoreSettings.objects.select_for_update().first()
        if not settings_row:
            settings_row = StoreSettings.objects.create()
        bill_number = _next_sequence_number(
            settings_row, "next_bill_sequence", settings_row.bill_prefix or "IES"
        )

        subtotal = Decimal("0.00")
        prepared_lines: list[dict[str, Any]] = []

        for raw_item in items:
            product_id = raw_item.get("product_id")
            variant_id = raw_item.get("variant_id") or None
            package_id = raw_item.get("package_id") or None
            qty = int(raw_item.get("quantity") or 0)
            item_disc = money(raw_item.get("discount_amount") or 0)

            if qty <= 0:
                raise StoreBusinessError("Item quantity must be greater than zero.")
            if item_disc < Decimal("0.00"):
                raise StoreBusinessError("Item discount cannot be negative.")

            product = StoreProduct.objects.select_related("category").get(pk=product_id)
            if not product.is_active:
                raise StoreBusinessError(f"Product '{product.name}' is inactive.")

            variant = None
            if variant_id:
                variant = StoreProductVariant.objects.get(pk=variant_id, product=product)
                if not variant.is_active:
                    raise StoreBusinessError(f"Variant '{variant.size_label}' of '{product.name}' is inactive.")
                unit_rate = money(variant.selling_rate)
                purch_rate = money(variant.purchase_rate)
                variant_label = variant.size_label
            else:
                if product.has_variants:
                    raise StoreBusinessError(f"Please select a uniform size variant for '{product.name}'.")
                unit_rate = money(product.selling_rate)
                purch_rate = money(product.purchase_rate)
                variant_label = product.size or ""

            if "unit_rate" in raw_item and raw_item["unit_rate"] is not None and raw_item["unit_rate"] != "":
                # Allow price override only if explicitly provided, else catalog rate
                custom_rate = money(raw_item["unit_rate"])
                if custom_rate >= Decimal("0.00"):
                    unit_rate = custom_rate

            line_gross = (unit_rate * qty).quantize(Decimal("0.01"))
            line_total = max(Decimal("0.00"), line_gross - item_disc)
            subtotal += line_total

            prepared_lines.append({
                "product": product,
                "variant": variant,
                "package_id": package_id,
                "product_name": product.name,
                "product_code": product.product_code,
                "category_name": product.category.name if product.category_id else "",
                "variant_label": variant_label,
                "unit_rate": unit_rate,
                "purchase_rate_snapshot": purch_rate,
                "quantity": qty,
                "discount_amount": item_disc,
                "line_total": line_total,
            })

        total_amount = max(Decimal("0.00"), subtotal - bill_disc)

        # Compute payment split strictly per Section 10
        tendered_dec = money(tendered_amount) if tendered_amount not in (None, "") else None
        change_dec = Decimal("0.00")
        payment_method_used = StorePayment.METHOD_CASH

        if payment_mode == StoreSale.PAY_CASH:
            paid_amount = total_amount
            pending_amount = Decimal("0.00")
            payment_status = StoreSale.PSTATUS_PAID
            payment_method_used = StorePayment.METHOD_CASH
            if tendered_dec is not None and tendered_dec >= total_amount:
                change_dec = tendered_dec - total_amount
        elif payment_mode == StoreSale.PAY_GPAY:
            paid_amount = total_amount
            pending_amount = Decimal("0.00")
            payment_status = StoreSale.PSTATUS_PAID
            payment_method_used = StorePayment.METHOD_GPAY
        elif payment_mode == StoreSale.PAY_NOT_PAID:
            paid_amount = Decimal("0.00")
            pending_amount = total_amount
            payment_status = StoreSale.PSTATUS_UNPAID
        else:  # PARTIAL
            rec_dec = money(received_amount)
            if rec_dec <= Decimal("0.00") or rec_dec >= total_amount:
                raise StoreBusinessError(
                    "For Partial Payment, received amount must be greater than 0 and less than the grand total."
                )
            paid_amount = rec_dec
            pending_amount = total_amount - rec_dec
            payment_status = StoreSale.PSTATUS_PARTIAL
            payment_method_used = (
                StorePayment.METHOD_GPAY
                if str(initial_payment_method).upper() == StorePayment.METHOD_GPAY
                else StorePayment.METHOD_CASH
            )
            if payment_method_used == StorePayment.METHOD_CASH and tendered_dec is not None and tendered_dec >= rec_dec:
                change_dec = tendered_dec - rec_dec

        sale = StoreSale.objects.create(
            bill_number=bill_number,
            idempotency_key=idempotency_key or None,
            student=student,
            academic_year=student.academic_year or AcademicYear.get_current(),
            subtotal=subtotal,
            discount_amount=bill_disc,
            total_amount=total_amount,
            paid_amount=paid_amount,
            pending_amount=pending_amount,
            payment_mode=payment_mode,
            payment_status=payment_status,
            status=StoreSale.STATUS_COMPLETED,
            notes=notes or "",
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
            created_by_username=actor.username if getattr(actor, "is_authenticated", False) else "system",
        )

        # Create sale items and deduct stock atomically
        for line in prepared_lines:
            StoreSaleItem.objects.create(
                sale=sale,
                product=line["product"],
                variant=line["variant"],
                package_id=line["package_id"],
                product_name=line["product_name"],
                product_code=line["product_code"],
                category_name=line["category_name"],
                variant_label=line["variant_label"],
                unit_rate=line["unit_rate"],
                purchase_rate_snapshot=line["purchase_rate_snapshot"],
                quantity=line["quantity"],
                discount_amount=line["discount_amount"],
                line_total=line["line_total"],
            )
            adjust_stock_atomic(
                product_id=line["product"].id,
                variant_id=line["variant"].id if line["variant"] else None,
                quantity_delta=-line["quantity"],
                movement_type=StoreStockMovement.TYPE_SALE,
                reference_type="SALE",
                reference_number=bill_number,
                reason=f"Sale to {student.admission_number} ({student.full_name})",
                actor=actor,
            )

        if paid_amount > Decimal("0.00"):
            pay_number = _next_sequence_number(settings_row, "next_payment_sequence", "PAY")
            StorePayment.objects.create(
                payment_number=pay_number,
                sale=sale,
                student=student,
                amount=paid_amount,
                payment_method=payment_method_used,
                tendered_amount=tendered_dec,
                change_amount=change_dec,
                transaction_reference=(transaction_reference or "").strip(),
                payment_type=StorePayment.TYPE_BILL_PAYMENT,
                notes=f"Initial payment for {bill_number}",
                collected_by=actor if getattr(actor, "is_authenticated", False) else None,
                collected_by_username=actor.username if getattr(actor, "is_authenticated", False) else "system",
            )

        log_store_audit(
            actor,
            "CREATE_BILL",
            "StoreSale",
            str(sale.id),
            f"Created bill {bill_number} for {student.full_name} ({student.admission_number}) Total ₹{total_amount}, Paid ₹{paid_amount}, Pending ₹{pending_amount}.",
            ip_address=ip_address,
        )

    wa_log = None
    if send_whatsapp or settings_row.auto_send_whatsapp_bill:
        msg = compose_store_bill_whatsapp_message(sale, settings_row)
        wa_log = queue_store_whatsapp_message(
            student=sale.student,
            message_text=msg,
            message_type="STORE_BILL_RECEIPT",
            idempotency_key=f"STORE_BILL:{sale.bill_number}",
            override_phone=whatsapp_phone_override,
            bypass_consent_for_manual=bool(send_whatsapp and whatsapp_phone_override),
        )

    return {"sale": sale, "duplicate": False, "whatsapp_log": wa_log}


def collect_pending_payment_atomic(
    *,
    sale_id,
    amount: Any,
    payment_method: str,
    transaction_reference: str = "",
    notes: str = "",
    send_whatsapp: bool = False,
    actor=None,
    ip_address: str = "",
) -> dict[str, Any]:
    """Collect subsequent payment on an unpaid/partial bill WITHOUT deducting stock again."""
    amt = money(amount)
    if amt <= Decimal("0.00"):
        raise StoreBusinessError("Collection amount must be greater than zero.")
    method = str(payment_method or "").upper()
    if method not in {StorePayment.METHOD_CASH, StorePayment.METHOD_GPAY}:
        raise StoreBusinessError("Subsequent payment collection supports only CASH or GPAY.")

    with transaction.atomic():
        sale = StoreSale.objects.select_for_update().select_related("student").get(pk=sale_id)
        if sale.status == StoreSale.STATUS_CANCELLED:
            raise StoreBusinessError("Cannot collect payment for a cancelled bill.")
        if amt > sale.pending_amount:
            raise StoreBusinessError(
                f"Amount ₹{amt} exceeds pending balance ₹{sale.pending_amount}."
            )

        settings_row = StoreSettings.objects.select_for_update().first() or StoreSettings.objects.create()
        pay_number = _next_sequence_number(settings_row, "next_payment_sequence", "PAY")

        payment = StorePayment.objects.create(
            payment_number=pay_number,
            sale=sale,
            student=sale.student,
            amount=amt,
            payment_method=method,
            transaction_reference=(transaction_reference or "").strip(),
            payment_type=StorePayment.TYPE_PENDING_COLLECTION,
            notes=notes or f"Pending collection for {sale.bill_number}",
            collected_by=actor if getattr(actor, "is_authenticated", False) else None,
            collected_by_username=actor.username if getattr(actor, "is_authenticated", False) else "system",
        )

        sale.paid_amount = (sale.paid_amount + amt).quantize(Decimal("0.01"))
        sale.pending_amount = max(Decimal("0.00"), (sale.pending_amount - amt).quantize(Decimal("0.01")))
        sale.payment_status = (
            StoreSale.PSTATUS_PAID if sale.pending_amount == Decimal("0.00") else StoreSale.PSTATUS_PARTIAL
        )
        sale.save(update_fields=["paid_amount", "pending_amount", "payment_status", "updated_at"])

        log_store_audit(
            actor,
            "COLLECT_PENDING_PAYMENT",
            "StorePayment",
            str(payment.id),
            f"Collected ₹{amt} via {method} for {sale.bill_number}. Remaining balance: ₹{sale.pending_amount}.",
            ip_address=ip_address,
        )

    wa_log = None
    if send_whatsapp or settings_row.auto_send_whatsapp_payment:
        msg = (
            f"Dear Parent,\n\n"
            f"Payment Confirmation ({settings_row.school_name}):\n"
            f"Student: {sale.student.full_name} ({sale.student.admission_number})\n"
            f"Bill No: {sale.bill_number}\n"
            f"Paid Now: ₹{amt} ({method})\n"
            f"Total Paid: ₹{sale.paid_amount}\n"
            f"Remaining Balance: ₹{sale.pending_amount}\n\n"
            f"Thank you,\nIrshad English School"
        )
        wa_log = queue_store_whatsapp_message(
            student=sale.student,
            message_text=msg,
            message_type="STORE_PAYMENT_CONFIRMATION",
            idempotency_key=f"STORE_PAY:{payment.payment_number}",
        )

    return {"sale": sale, "payment": payment, "whatsapp_log": wa_log}


def create_return_or_exchange_atomic(
    *,
    sale_id,
    return_type: str,
    reason: str,
    items: list[dict[str, Any]],
    settlement_method: str = "CASH",
    actor=None,
    ip_address: str = "",
) -> StoreReturn:
    """Process a product return or uniform size exchange atomically."""
    reason_clean = (reason or "").strip()
    if not reason_clean:
        raise StoreBusinessError("A reason is required for sales returns and exchanges.")
    if not items:
        raise StoreBusinessError("At least one return item is required.")

    rtype = str(return_type or StoreReturn.TYPE_RETURN).upper()
    if rtype not in {StoreReturn.TYPE_RETURN, StoreReturn.TYPE_EXCHANGE}:
        raise StoreBusinessError("Invalid return type.")

    with transaction.atomic():
        sale = StoreSale.objects.select_for_update().select_related("student").get(pk=sale_id)
        if sale.status == StoreSale.STATUS_CANCELLED:
            raise StoreBusinessError("Cannot return items from a cancelled bill.")

        settings_row = StoreSettings.objects.select_for_update().first() or StoreSettings.objects.create()
        ret_number = _next_sequence_number(settings_row, "next_return_sequence", "RET")

        ret = StoreReturn.objects.create(
            return_number=ret_number,
            sale=sale,
            student=sale.student,
            return_type=rtype,
            reason=reason_clean,
            settlement_method=settlement_method,
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
            created_by_username=actor.username if getattr(actor, "is_authenticated", False) else "system",
        )

        total_return_val = Decimal("0.00")
        total_replacement_val = Decimal("0.00")

        for line in items:
            sale_item = StoreSaleItem.objects.select_for_update().select_related(
                "product", "variant"
            ).get(pk=line["sale_item_id"], sale=sale)
            ret_qty = int(line.get("returned_quantity") or 0)
            is_sellable = bool(line.get("is_sellable", True))
            available_to_return = sale_item.quantity - sale_item.returned_quantity
            if ret_qty <= 0 or ret_qty > available_to_return:
                raise StoreBusinessError(
                    f"Invalid return quantity {ret_qty} for '{sale_item.product_name}'. Returnable: {available_to_return}."
                )

            per_unit_net = (sale_item.line_total / sale_item.quantity).quantize(Decimal("0.01"))
            refund_amt = (per_unit_net * ret_qty).quantize(Decimal("0.01"))
            total_return_val += refund_amt

            sale_item.returned_quantity += ret_qty
            sale_item.save(update_fields=["returned_quantity"])

            if is_sellable:
                adjust_stock_atomic(
                    product_id=sale_item.product_id,
                    variant_id=sale_item.variant_id,
                    quantity_delta=ret_qty,
                    movement_type=StoreStockMovement.TYPE_SALES_RETURN,
                    reference_type="RETURN",
                    reference_number=ret_number,
                    reason=f"Returned ({reason_clean})",
                    actor=actor,
                )
            else:
                # Non-sellable damaged return recorded in movement log with 0 sellable restoration
                StoreStockMovement.objects.create(
                    product=sale_item.product,
                    variant=sale_item.variant,
                    movement_type=StoreStockMovement.TYPE_DAMAGED,
                    quantity_change=0,
                    quantity_before=(
                        sale_item.variant.available_stock
                        if sale_item.variant
                        else sale_item.product.available_stock
                    ),
                    quantity_after=(
                        sale_item.variant.available_stock
                        if sale_item.variant
                        else sale_item.product.available_stock
                    ),
                    reference_type="RETURN_DAMAGED",
                    reference_number=ret_number,
                    reason=f"Damaged return not restored to sellable stock: {reason_clean}",
                    performed_by=actor if getattr(actor, "is_authenticated", False) else None,
                    performed_by_username=actor.username if getattr(actor, "is_authenticated", False) else "system",
                )

            rep_product = None
            rep_variant = None
            rep_qty = int(line.get("replacement_quantity") or 0)
            rep_rate = Decimal("0.00")
            rep_total = Decimal("0.00")

            if rtype == StoreReturn.TYPE_EXCHANGE and line.get("replacement_product_id") and rep_qty > 0:
                rep_product = StoreProduct.objects.get(pk=line["replacement_product_id"])
                if line.get("replacement_variant_id"):
                    rep_variant = StoreProductVariant.objects.get(
                        pk=line["replacement_variant_id"], product=rep_product
                    )
                    rep_rate = money(rep_variant.selling_rate)
                else:
                    rep_rate = money(rep_product.selling_rate)
                rep_total = (rep_rate * rep_qty).quantize(Decimal("0.01"))
                total_replacement_val += rep_total

                adjust_stock_atomic(
                    product_id=rep_product.id,
                    variant_id=rep_variant.id if rep_variant else None,
                    quantity_delta=-rep_qty,
                    movement_type=StoreStockMovement.TYPE_EXCHANGE_OUT,
                    reference_type="EXCHANGE",
                    reference_number=ret_number,
                    reason=f"Exchange for {sale.bill_number} ({reason_clean})",
                    actor=actor,
                )

            StoreReturnItem.objects.create(
                sales_return=ret,
                sale_item=sale_item,
                returned_product=sale_item.product,
                returned_variant=sale_item.variant,
                returned_quantity=ret_qty,
                is_sellable=is_sellable,
                refund_amount=refund_amt,
                replacement_product=rep_product,
                replacement_variant=rep_variant,
                replacement_quantity=rep_qty,
                replacement_rate=rep_rate,
                replacement_total=rep_total,
            )

        net_diff = (total_replacement_val - total_return_val).quantize(Decimal("0.01"))
        ret.return_total = total_return_val
        ret.replacement_total = total_replacement_val
        ret.net_difference = net_diff
        ret.save(update_fields=["return_total", "replacement_total", "net_difference"])

        # Reconcile sale pending/paid balance & refund/payment records
        if net_diff < Decimal("0.00"):
            refund_due = abs(net_diff)
            if sale.pending_amount > Decimal("0.00"):
                offset = min(sale.pending_amount, refund_due)
                sale.pending_amount -= offset
                refund_due -= offset
            if refund_due > Decimal("0.00"):
                pay_num = _next_sequence_number(settings_row, "next_payment_sequence", "PAY")
                StorePayment.objects.create(
                    payment_number=pay_num,
                    sale=sale,
                    student=sale.student,
                    amount=-refund_due,
                    payment_method=(
                        StorePayment.METHOD_GPAY
                        if str(settlement_method).upper() == StorePayment.METHOD_GPAY
                        else StorePayment.METHOD_CASH
                    ),
                    payment_type=StorePayment.TYPE_RETURN_REFUND,
                    notes=f"Refund for {ret_number}: {reason_clean}",
                    collected_by=actor if getattr(actor, "is_authenticated", False) else None,
                    collected_by_username=actor.username if getattr(actor, "is_authenticated", False) else "system",
                )
                sale.paid_amount = max(Decimal("0.00"), sale.paid_amount - refund_due)
            sale.total_amount = max(Decimal("0.00"), sale.total_amount - abs(net_diff))
        elif net_diff > Decimal("0.00"):
            sale.total_amount += net_diff
            if str(settlement_method).upper() in {StorePayment.METHOD_CASH, StorePayment.METHOD_GPAY}:
                pay_num = _next_sequence_number(settings_row, "next_payment_sequence", "PAY")
                StorePayment.objects.create(
                    payment_number=pay_num,
                    sale=sale,
                    student=sale.student,
                    amount=net_diff,
                    payment_method=str(settlement_method).upper(),
                    payment_type=StorePayment.TYPE_EXCHANGE_ADJUSTMENT,
                    notes=f"Exchange difference for {ret_number}",
                    collected_by=actor if getattr(actor, "is_authenticated", False) else None,
                    collected_by_username=actor.username if getattr(actor, "is_authenticated", False) else "system",
                )
                sale.paid_amount += net_diff
            else:
                sale.pending_amount += net_diff

        sale.payment_status = (
            StoreSale.PSTATUS_PAID
            if sale.pending_amount == Decimal("0.00")
            else (StoreSale.PSTATUS_PARTIAL if sale.paid_amount > Decimal("0.00") else StoreSale.PSTATUS_UNPAID)
        )
        sale.save(update_fields=["total_amount", "paid_amount", "pending_amount", "payment_status", "updated_at"])

        log_store_audit(
            actor,
            f"SALES_{rtype}",
            "StoreReturn",
            str(ret.id),
            f"{rtype} {ret_number} on {sale.bill_number}: return=₹{total_return_val}, replacement=₹{total_replacement_val}, net=₹{net_diff}. Reason: {reason_clean}",
            ip_address=ip_address,
        )
        return ret


def cancel_sale_atomic(*, sale_id, reason: str, actor=None, ip_address: str = "") -> StoreSale:
    """Cancel a completed bill without deleting it or reusing its bill number, restoring unreturned stock."""
    reason_clean = (reason or "").strip()
    if not reason_clean:
        raise StoreBusinessError("Cancellation reason is required.")

    with transaction.atomic():
        sale = StoreSale.objects.select_for_update().prefetch_related("items").get(pk=sale_id)
        if sale.status == StoreSale.STATUS_CANCELLED:
            raise StoreBusinessError("This bill is already cancelled.")

        for item in sale.items.all():
            rem_qty = item.quantity - item.returned_quantity
            if rem_qty > 0:
                adjust_stock_atomic(
                    product_id=item.product_id,
                    variant_id=item.variant_id,
                    quantity_delta=rem_qty,
                    movement_type=StoreStockMovement.TYPE_BILL_CANCEL,
                    reference_type="CANCEL",
                    reference_number=sale.bill_number,
                    reason=f"Bill cancelled: {reason_clean}",
                    actor=actor,
                )

        sale.status = StoreSale.STATUS_CANCELLED
        sale.payment_status = StoreSale.PSTATUS_CANCELLED
        sale.pending_amount = Decimal("0.00")
        sale.cancellation_reason = reason_clean
        sale.cancelled_by = actor if getattr(actor, "is_authenticated", False) else None
        sale.cancelled_at = timezone.now()
        sale.save(
            update_fields=[
                "status",
                "payment_status",
                "pending_amount",
                "cancellation_reason",
                "cancelled_by",
                "cancelled_at",
                "updated_at",
            ]
        )
        log_store_audit(
            actor,
            "CANCEL_BILL",
            "StoreSale",
            str(sale.id),
            f"Cancelled bill {sale.bill_number}. Reason: {reason_clean}",
            ip_address=ip_address,
        )
        return sale


def record_supplier_purchase_atomic(
    *,
    supplier_id,
    supplier_invoice_number: str,
    purchase_date,
    items: list[dict[str, Any]],
    notes: str = "",
    actor=None,
    ip_address: str = "",
) -> StorePurchase:
    """Record a supplier stock purchase and increment inventory atomically."""
    if not items:
        raise StoreBusinessError("At least one purchase item is required.")

    with transaction.atomic():
        supplier = StoreSupplier.objects.get(pk=supplier_id)
        settings_row = StoreSettings.objects.select_for_update().first() or StoreSettings.objects.create()
        pur_number = _next_sequence_number(settings_row, "next_purchase_sequence", "PUR")

        purchase = StorePurchase.objects.create(
            purchase_number=pur_number,
            supplier=supplier,
            supplier_invoice_number=(supplier_invoice_number or "").strip(),
            purchase_date=purchase_date or timezone.localdate(),
            notes=notes or "",
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
            created_by_username=actor.username if getattr(actor, "is_authenticated", False) else "system",
        )

        total_amount = Decimal("0.00")
        for line in items:
            product = StoreProduct.objects.get(pk=line["product_id"])
            variant = (
                StoreProductVariant.objects.get(pk=line["variant_id"], product=product)
                if line.get("variant_id")
                else None
            )
            qty = int(line.get("quantity") or 0)
            rate = money(line.get("purchase_rate") or (variant.purchase_rate if variant else product.purchase_rate))
            if qty <= 0:
                raise StoreBusinessError("Purchase quantity must be positive.")
            line_total = (rate * qty).quantize(Decimal("0.01"))
            total_amount += line_total

            StorePurchaseItem.objects.create(
                purchase=purchase,
                product=product,
                variant=variant,
                quantity=qty,
                purchase_rate=rate,
                total_amount=line_total,
            )

            # Update latest purchase rate if supplied
            if variant:
                variant.purchase_rate = rate
                variant.save(update_fields=["purchase_rate", "updated_at"])
            else:
                product.purchase_rate = rate
                product.save(update_fields=["purchase_rate", "updated_at"])

            adjust_stock_atomic(
                product_id=product.id,
                variant_id=variant.id if variant else None,
                quantity_delta=qty,
                movement_type=StoreStockMovement.TYPE_SUPPLIER_PURCHASE,
                reference_type="PURCHASE",
                reference_number=pur_number,
                reason=f"Supplier: {supplier.supplier_name} (Inv: {purchase.supplier_invoice_number or 'N/A'})",
                actor=actor,
            )

        purchase.total_amount = total_amount
        purchase.save(update_fields=["total_amount"])

        log_store_audit(
            actor,
            "SUPPLIER_PURCHASE",
            "StorePurchase",
            str(purchase.id),
            f"Recorded supplier purchase {pur_number} from {supplier.supplier_name} total ₹{total_amount}.",
            ip_address=ip_address,
        )
        return purchase
