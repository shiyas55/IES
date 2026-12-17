"""Store reporting engine covering all 18 operational, stock, and financial reports."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from django.db.models import F, Q, Sum
from django.utils import timezone

from store.models import (
    StoreCategory,
    StorePayment,
    StoreProduct,
    StoreProductVariant,
    StorePurchase,
    StoreReturn,
    StoreSale,
    StoreSaleItem,
    StoreStockMovement,
)


def _date_bounds(start_date: date | None, end_date: date | None):
    tz = timezone.get_current_timezone()
    s_dt = timezone.make_aware(datetime.combine(start_date, datetime.min.time()), tz) if start_date else None
    e_dt = timezone.make_aware(datetime.combine(end_date, datetime.max.time()), tz) if end_date else None
    return s_dt, e_dt


def generate_store_report(
    report_type: str,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    search: str = "",
    academic_year_id: str | None = None,
    class_id: str | None = None,
) -> dict[str, Any]:
    today = timezone.localdate()
    s_date = start_date or today
    e_date = end_date or today
    s_dt, e_dt = _date_bounds(s_date, e_date)
    q = (search or "").strip().lower()

    sales_qs = (
        StoreSale.objects.filter(status=StoreSale.STATUS_COMPLETED)
        .select_related("student", "student__current_class", "student__division", "academic_year")
        .order_by("-bill_date")
    )
    if s_dt and e_dt and report_type not in {"academic_year_sales", "pending_payments", "uniform_size_stock", "textbook_stock", "low_stock"}:
        sales_qs = sales_qs.filter(bill_date__gte=s_dt, bill_date__lte=e_dt)
    if academic_year_id:
        sales_qs = sales_qs.filter(academic_year_id=academic_year_id)
    if class_id:
        sales_qs = sales_qs.filter(student__current_class_id=class_id)

    payments_qs = StorePayment.objects.select_related("sale", "student").order_by("-payment_date")
    if s_dt and e_dt:
        payments_qs = payments_qs.filter(payment_date__gte=s_dt, payment_date__lte=e_dt)

    if report_type in {"daily_sales", "monthly_sales", "academic_year_sales"}:
        title_map = {
            "daily_sales": f"Daily Sales Report ({s_date} to {e_date})",
            "monthly_sales": f"Monthly Sales Report ({s_date} to {e_date})",
            "academic_year_sales": "Academic Year Sales Report",
        }
        headers = ["Bill No", "Date", "Adm No", "Student", "Class", "Mode", "Status", "Total (₹)", "Paid (₹)", "Pending (₹)"]
        rows = []
        tot_sales = Decimal("0.00")
        tot_paid = Decimal("0.00")
        tot_pend = Decimal("0.00")
        for s in sales_qs:
            cls = f"{s.student.current_class.name if s.student.current_class else ''} {s.student.division.name if s.student.division else ''}".strip()
            if q and q not in f"{s.bill_number} {s.student.admission_number} {s.student.full_name} {cls}".lower():
                continue
            rows.append([
                s.bill_number,
                timezone.localtime(s.bill_date).strftime("%d/%m/%Y %H:%M"),
                s.student.admission_number,
                s.student.full_name,
                cls,
                s.payment_mode,
                s.payment_status,
                str(s.total_amount),
                str(s.paid_amount),
                str(s.pending_amount),
            ])
            tot_sales += s.total_amount
            tot_paid += s.paid_amount
            tot_pend += s.pending_amount
        return {
            "title": title_map[report_type],
            "headers": headers,
            "rows": rows,
            "summary": {
                "bills_count": len(rows),
                "total_sales": str(tot_sales),
                "total_paid": str(tot_paid),
                "total_pending": str(tot_pend),
            },
        }

    if report_type in {"cash_collection", "gpay_collection"}:
        method = StorePayment.METHOD_CASH if report_type == "cash_collection" else StorePayment.METHOD_GPAY
        pqs = payments_qs.filter(payment_method=method, amount__gt=0)
        headers = ["Payment No", "Date", "Bill No", "Adm No", "Student", "Type", "Reference", "Amount (₹)", "Collected By"]
        rows = []
        total = Decimal("0.00")
        for p in pqs:
            if q and q not in f"{p.payment_number} {p.sale.bill_number} {p.student.full_name} {p.transaction_reference}".lower():
                continue
            rows.append([
                p.payment_number,
                timezone.localtime(p.payment_date).strftime("%d/%m/%Y %H:%M"),
                p.sale.bill_number,
                p.student.admission_number,
                p.student.full_name,
                p.payment_type,
                p.transaction_reference or "—",
                str(p.amount),
                p.collected_by_username,
            ])
            total += p.amount
        return {
            "title": f"{'Cash' if method == 'CASH' else 'GPay / UPI'} Collection Report ({s_date} to {e_date})",
            "headers": headers,
            "rows": rows,
            "summary": {"transactions": len(rows), "total_collected": str(total)},
        }

    if report_type == "pending_payments":
        pqs = (
            StoreSale.objects.filter(status=StoreSale.STATUS_COMPLETED, pending_amount__gt=0)
            .select_related("student", "student__current_class", "student__division", "student__guardian")
            .order_by("-pending_amount")
        )
        if class_id:
            pqs = pqs.filter(student__current_class_id=class_id)
        if start_date and end_date:
            pqs = pqs.filter(bill_date__gte=s_dt, bill_date__lte=e_dt)
        headers = ["Bill No", "Bill Date", "Adm No", "Student", "Class", "Parent Contact", "Total (₹)", "Paid (₹)", "Pending (₹)"]
        rows = []
        total_pending = Decimal("0.00")
        for s in pqs:
            cls = f"{s.student.current_class.name if s.student.current_class else ''} {s.student.division.name if s.student.division else ''}".strip()
            g = getattr(s.student, "guardian", None)
            phone = g.primary_mobile() if g else ""
            if q and q not in f"{s.bill_number} {s.student.admission_number} {s.student.full_name} {cls}".lower():
                continue
            rows.append([
                s.bill_number,
                timezone.localtime(s.bill_date).strftime("%d/%m/%Y"),
                s.student.admission_number,
                s.student.full_name,
                cls,
                phone,
                str(s.total_amount),
                str(s.paid_amount),
                str(s.pending_amount),
            ])
            total_pending += s.pending_amount
        return {
            "title": "Pending Payment Report",
            "headers": headers,
            "rows": rows,
            "summary": {"pending_bills": len(rows), "total_pending": str(total_pending)},
        }

    if report_type == "student_wise":
        by_stu: dict[str, dict[str, Any]] = {}
        for s in sales_qs:
            sid = str(s.student_id)
            cls = f"{s.student.current_class.name if s.student.current_class else ''} {s.student.division.name if s.student.division else ''}".strip()
            if q and q not in f"{s.student.admission_number} {s.student.full_name} {cls}".lower():
                continue
            row = by_stu.setdefault(sid, {
                "adm": s.student.admission_number,
                "name": s.student.full_name,
                "cls": cls,
                "bills": 0,
                "total": Decimal("0.00"),
                "paid": Decimal("0.00"),
                "pending": Decimal("0.00"),
            })
            row["bills"] += 1
            row["total"] += s.total_amount
            row["paid"] += s.paid_amount
            row["pending"] += s.pending_amount
        headers = ["Adm No", "Student", "Class", "Bills", "Total Purchase (₹)", "Paid (₹)", "Balance (₹)"]
        rows = [
            [v["adm"], v["name"], v["cls"], v["bills"], str(v["total"]), str(v["paid"]), str(v["pending"])]
            for v in by_stu.values()
        ]
        return {
            "title": f"Student-Wise Purchase Report ({s_date} to {e_date})",
            "headers": headers,
            "rows": rows,
            "summary": {"students": len(rows)},
        }

    if report_type == "class_wise":
        by_cls: dict[str, dict[str, Any]] = {}
        for s in sales_qs:
            cls = s.student.current_class.name if s.student.current_class else "Unassigned"
            row = by_cls.setdefault(cls, {"bills": 0, "total": Decimal("0.00"), "paid": Decimal("0.00"), "pending": Decimal("0.00")})
            row["bills"] += 1
            row["total"] += s.total_amount
            row["paid"] += s.paid_amount
            row["pending"] += s.pending_amount
        headers = ["Class", "Bills", "Total Sales (₹)", "Paid (₹)", "Pending (₹)"]
        rows = [[k, v["bills"], str(v["total"]), str(v["paid"]), str(v["pending"])] for k, v in by_cls.items()]
        return {
            "title": f"Class-Wise Sales Report ({s_date} to {e_date})",
            "headers": headers,
            "rows": rows,
            "summary": {"classes": len(rows)},
        }

    if report_type in {"product_wise", "category_wise", "gross_profit"}:
        items_qs = StoreSaleItem.objects.filter(sale__in=sales_qs).select_related("product", "product__category")
        if report_type == "category_wise":
            agg: dict[str, dict[str, Any]] = {}
            for it in items_qs:
                cat = it.category_name or "Uncategorized"
                r = agg.setdefault(cat, {"qty": 0, "sales": Decimal("0.00"), "cost": Decimal("0.00")})
                net_qty = max(0, it.quantity - it.returned_quantity)
                r["qty"] += net_qty
                r["sales"] += it.line_total
                r["cost"] += (it.purchase_rate_snapshot * net_qty)
            headers = ["Category", "Qty Sold", "Sales Value (₹)", "Cost (₹)", "Gross Profit (₹)"]
            rows = [[k, v["qty"], str(v["sales"]), str(v["cost"]), str(v["sales"] - v["cost"])] for k, v in agg.items()]
            return {"title": f"Category-Wise Sales Report ({s_date} to {e_date})", "headers": headers, "rows": rows, "summary": {}}

        agg_p: dict[str, dict[str, Any]] = {}
        for it in items_qs:
            key = f"{it.product_code} | {it.product_name}"
            if q and q not in key.lower():
                continue
            r = agg_p.setdefault(key, {"code": it.product_code, "name": it.product_name, "cat": it.category_name, "qty": 0, "sales": Decimal("0.00"), "cost": Decimal("0.00")})
            net_qty = max(0, it.quantity - it.returned_quantity)
            r["qty"] += net_qty
            r["sales"] += it.line_total
            r["cost"] += (it.purchase_rate_snapshot * net_qty)
        headers = ["Code", "Product", "Category", "Qty Sold", "Sales (₹)", "Cost (₹)", "Gross Profit (₹)"]
        rows = [
            [v["code"], v["name"], v["cat"], v["qty"], str(v["sales"]), str(v["cost"]), str(v["sales"] - v["cost"])]
            for v in agg_p.values()
        ]
        tot_sales = sum((v["sales"] for v in agg_p.values()), Decimal("0.00"))
        tot_cost = sum((v["cost"] for v in agg_p.values()), Decimal("0.00"))
        return {
            "title": f"{'Gross Profit' if report_type == 'gross_profit' else 'Product-Wise Sales'} Report ({s_date} to {e_date})",
            "headers": headers,
            "rows": rows,
            "summary": {"total_sales": str(tot_sales), "total_cost": str(tot_cost), "gross_profit": str(tot_sales - tot_cost)},
        }

    if report_type == "uniform_size_stock":
        vqs = StoreProductVariant.objects.select_related("product", "product__category").filter(is_active=True)
        headers = ["Product Code", "Uniform Item", "Gender", "Size", "SKU", "Purchase Rate (₹)", "Selling Rate (₹)", "Available Stock", "Min Level"]
        rows = []
        for v in vqs:
            if q and q not in f"{v.product.name} {v.size_label} {v.sku}".lower():
                continue
            rows.append([
                v.product.product_code,
                v.product.name,
                v.gender,
                v.size_label,
                v.sku,
                str(v.purchase_rate),
                str(v.selling_rate),
                v.available_stock,
                v.minimum_stock_level,
            ])
        return {"title": "Uniform Size-Wise Stock Report", "headers": headers, "rows": rows, "summary": {"variants": len(rows)}}

    if report_type == "textbook_stock":
        tqs = StoreProduct.objects.filter(product_type=StoreProduct.TYPE_TEXTBOOK, is_active=True).prefetch_related("applicable_classes")
        headers = ["Code", "Book Name", "Subject", "Classes", "Publisher", "Purchase Rate (₹)", "Selling Rate (₹)", "Stock"]
        rows = []
        for p in tqs:
            cls_names = ", ".join(c.name for c in p.applicable_classes.all())
            if q and q not in f"{p.name} {p.subject} {cls_names} {p.publisher}".lower():
                continue
            rows.append([p.product_code, p.name, p.subject, cls_names or "All", p.publisher, str(p.purchase_rate), str(p.selling_rate), p.available_stock])
        return {"title": "Textbook Stock Report", "headers": headers, "rows": rows, "summary": {"books": len(rows)}}

    if report_type == "stock_movement":
        mqs = StoreStockMovement.objects.select_related("product", "variant").filter(created_at__gte=s_dt, created_at__lte=e_dt).order_by("-created_at")
        headers = ["Date", "Product", "Variant", "Type", "Change", "Before", "After", "Reference", "User", "Reason"]
        rows = []
        for m in mqs[:1000]:
            if q and q not in f"{m.product.name} {m.reference_number} {m.movement_type}".lower():
                continue
            rows.append([
                timezone.localtime(m.created_at).strftime("%d/%m/%Y %H:%M"),
                m.product.name,
                m.variant.size_label if m.variant else "—",
                m.movement_type,
                m.quantity_change,
                m.quantity_before,
                m.quantity_after,
                m.reference_number or "—",
                m.performed_by_username,
                m.reason,
            ])
        return {"title": f"Stock Movement Report ({s_date} to {e_date})", "headers": headers, "rows": rows, "summary": {"movements": len(rows)}}

    if report_type == "low_stock":
        headers = ["Code", "Product", "Variant", "Available", "Min Level", "Status"]
        rows = []
        for p in StoreProduct.objects.filter(is_active=True, has_variants=False):
            if p.available_stock <= p.minimum_stock_level:
                rows.append([p.product_code, p.name, "—", p.available_stock, p.minimum_stock_level, "OUT OF STOCK" if p.available_stock <= 0 else "LOW STOCK"])
        for v in StoreProductVariant.objects.select_related("product").filter(is_active=True):
            if v.available_stock <= v.minimum_stock_level:
                rows.append([v.product.product_code, v.product.name, v.size_label, v.available_stock, v.minimum_stock_level, "OUT OF STOCK" if v.available_stock <= 0 else "LOW STOCK"])
        return {"title": "Low-Stock & Out-of-Stock Report", "headers": headers, "rows": rows, "summary": {"alerts": len(rows)}}

    if report_type == "purchases":
        pqs = StorePurchase.objects.select_related("supplier").filter(purchase_date__gte=s_date, purchase_date__lte=e_date)
        headers = ["Purchase No", "Date", "Supplier", "Invoice No", "Total Amount (₹)", "Entered By"]
        rows = [
            [p.purchase_number, p.purchase_date.strftime("%d/%m/%Y"), p.supplier.supplier_name, p.supplier_invoice_number or "—", str(p.total_amount), p.created_by_username]
            for p in pqs
        ]
        tot = sum((p.total_amount for p in pqs), Decimal("0.00"))
        return {"title": f"Supplier Purchase Report ({s_date} to {e_date})", "headers": headers, "rows": rows, "summary": {"purchases": len(rows), "total_purchased": str(tot)}}

    if report_type == "sales_returns":
        rqs = StoreReturn.objects.select_related("sale", "student").filter(created_at__gte=s_dt, created_at__lte=e_dt)
        headers = ["Return No", "Date", "Bill No", "Student", "Type", "Return (₹)", "Replacement (₹)", "Net Diff (₹)", "Reason"]
        rows = [
            [r.return_number, timezone.localtime(r.created_at).strftime("%d/%m/%Y"), r.sale.bill_number, r.student.full_name, r.return_type, str(r.return_total), str(r.replacement_total), str(r.net_difference), r.reason]
            for r in rqs
        ]
        return {"title": f"Sales Return & Exchange Report ({s_date} to {e_date})", "headers": headers, "rows": rows, "summary": {"returns": len(rows)}}

    # Default / daily_closing
    sales_val = sum((s.total_amount for s in sales_qs), Decimal("0.00"))
    new_pending = sum((s.pending_amount for s in sales_qs), Decimal("0.00"))
    cash_received = sum((p.amount for p in payments_qs if p.payment_method == StorePayment.METHOD_CASH and p.amount > 0), Decimal("0.00"))
    gpay_received = sum((p.amount for p in payments_qs if p.payment_method == StorePayment.METHOD_GPAY and p.amount > 0), Decimal("0.00"))
    prev_outstanding_collected = sum(
        (p.amount for p in payments_qs if p.payment_type == StorePayment.TYPE_PENDING_COLLECTION and p.amount > 0),
        Decimal("0.00"),
    )
    refunds = sum((abs(p.amount) for p in payments_qs if p.amount < 0), Decimal("0.00"))
    closing_rows = [
        ["Total Sales Value (Completed Bills)", str(sales_val)],
        ["Cash Received (Bills + Collections)", str(cash_received)],
        ["GPay / UPI Received (Bills + Collections)", str(gpay_received)],
        ["Previous Outstanding Payments Collected", str(prev_outstanding_collected)],
        ["New Outstanding Balances Created", str(new_pending)],
        ["Refunds Issued", str(refunds)],
        ["Net Cash & UPI Collection", str(cash_received + gpay_received - refunds)],
    ]
    return {
        "title": f"Daily Closing Report ({s_date} to {e_date})",
        "headers": ["Closing Metric", "Amount (₹)"],
        "rows": closing_rows,
        "summary": {
            "sales_value": str(sales_val),
            "cash_received": str(cash_received),
            "gpay_received": str(gpay_received),
            "previous_outstanding_collected": str(prev_outstanding_collected),
            "new_outstanding_balances": str(new_pending),
            "refunds": str(refunds),
            "net_collection": str(cash_received + gpay_received - refunds),
        },
    }
