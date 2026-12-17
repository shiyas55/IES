"""Excel & PDF export/import services for IES School Store products, receipts, and reports."""

from __future__ import annotations

import io
from decimal import Decimal
from typing import Any

import openpyxl
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet

from store.models import (
    StoreCategory,
    StoreProduct,
    StoreProductVariant,
    StoreSale,
    StoreSettings,
    StoreStockMovement,
    StoreSupplier,
)
from store.services.billing_service import adjust_stock_atomic, ensure_default_categories, money
from students.models import SchoolClass


PRODUCT_EXCEL_HEADERS = [
    "Product Code",
    "SKU",
    "Barcode",
    "Product Name",
    "Category",
    "Product Type",
    "Size",
    "Colour",
    "Gender",
    "Unit",
    "Purchase Rate",
    "Selling Rate",
    "Available Stock",
    "Minimum Stock Level",
    "Supplier",
    "Subject",
    "Publisher",
    "Notebook Type",
    "Pages",
    "Ruling Type",
    "Active",
]


def export_products_excel_bytes(queryset) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Products"
    ws.append(PRODUCT_EXCEL_HEADERS)

    header_fill = PatternFill("solid", fgColor="1E293B")
    header_font = Font(bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font

    for p in queryset.select_related("category", "supplier").prefetch_related("variants"):
        if p.has_variants and p.variants.exists():
            for v in p.variants.all():
                ws.append([
                    p.product_code,
                    v.sku,
                    v.barcode or "",
                    p.name,
                    p.category.name if p.category_id else "",
                    p.product_type,
                    v.size_label,
                    v.colour or p.colour,
                    v.gender,
                    p.unit,
                    float(v.purchase_rate),
                    float(v.selling_rate),
                    v.available_stock,
                    v.minimum_stock_level,
                    p.supplier.supplier_name if p.supplier_id else "",
                    p.subject,
                    p.publisher,
                    p.notebook_type,
                    p.pages_count or "",
                    p.ruling_type,
                    "Yes" if v.is_active else "No",
                ])
        else:
            ws.append([
                p.product_code,
                p.sku,
                p.barcode or "",
                p.name,
                p.category.name if p.category_id else "",
                p.product_type,
                p.size,
                p.colour,
                p.gender_applicability,
                p.unit,
                float(p.purchase_rate),
                float(p.selling_rate),
                p.available_stock,
                p.minimum_stock_level,
                p.supplier.supplier_name if p.supplier_id else "",
                p.subject,
                p.publisher,
                p.notebook_type,
                p.pages_count or "",
                p.ruling_type,
                "Yes" if p.is_active else "No",
            ])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def import_products_excel_bytes(file_bytes: bytes, actor=None) -> dict[str, Any]:
    ensure_default_categories()
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    ws = wb.active
    rows_iter = list(ws.iter_rows(values_only=True))
    if not rows_iter:
        return {"created": 0, "updated": 0, "errors": ["Empty workbook."]}

    headers = [str(h or "").strip().lower() for h in rows_iter[0]]
    col_idx = {h: i for i, h in enumerate(headers)}

    def cell(row, *names):
        for n in names:
            idx = col_idx.get(n.lower())
            if idx is not None and idx < len(row):
                val = row[idx]
                return "" if val is None else str(val).strip()
        return ""

    created = 0
    updated = 0
    errors: list[str] = []

    for r_num, row in enumerate(rows_iter[1:], start=2):
        if not any(row):
            continue
        pcode = cell(row, "product code", "code")
        sku = cell(row, "sku") or pcode
        name = cell(row, "product name", "name")
        cat_name = cell(row, "category") or "Other school items"
        if not pcode or not name:
            errors.append(f"Row {r_num}: Product Code and Product Name are required.")
            continue

        cat = StoreCategory.objects.filter(name__iexact=cat_name).first()
        if not cat:
            from django.utils.text import slugify
            cat = StoreCategory.objects.create(name=cat_name, slug=slugify(cat_name) or f"cat-{r_num}")

        sup_name = cell(row, "supplier")
        sup = StoreSupplier.objects.filter(supplier_name__iexact=sup_name).first() if sup_name else None

        ptype = (cell(row, "product type") or StoreProduct.TYPE_GENERAL).upper()
        if ptype not in {
            StoreProduct.TYPE_GENERAL,
            StoreProduct.TYPE_UNIFORM,
            StoreProduct.TYPE_TEXTBOOK,
            StoreProduct.TYPE_NOTEBOOK,
        }:
            ptype = StoreProduct.TYPE_GENERAL

        size_val = cell(row, "size")
        purch_rate = money(cell(row, "purchase rate") or 0)
        sell_rate = money(cell(row, "selling rate") or 0)
        stock_qty = int(float(cell(row, "available stock", "opening stock") or 0))
        min_stock = int(float(cell(row, "minimum stock level") or 5))
        barcode = cell(row, "barcode") or None
        gender = (cell(row, "gender") or StoreProduct.GENDER_ALL).upper()
        if gender not in {StoreProduct.GENDER_ALL, StoreProduct.GENDER_BOYS, StoreProduct.GENDER_GIRLS, StoreProduct.GENDER_UNISEX}:
            gender = StoreProduct.GENDER_ALL

        prod = StoreProduct.objects.filter(product_code=pcode).first()
        if prod is None:
            prod = StoreProduct.objects.create(
                product_code=pcode,
                sku=sku if not size_val else pcode,
                barcode=None if size_val else barcode,
                name=name,
                category=cat,
                product_type=ptype,
                size="" if size_val else size_val,
                colour=cell(row, "colour"),
                gender_applicability=gender,
                unit=cell(row, "unit") or "Piece",
                purchase_rate=purch_rate,
                selling_rate=sell_rate,
                opening_stock=0 if size_val else stock_qty,
                available_stock=0,
                minimum_stock_level=min_stock,
                supplier=sup,
                has_variants=bool(size_val and ptype == StoreProduct.TYPE_UNIFORM),
                subject=cell(row, "subject"),
                publisher=cell(row, "publisher"),
                notebook_type=cell(row, "notebook type"),
                ruling_type=cell(row, "ruling type").upper() if cell(row, "ruling type") else "",
            )
            created += 1
        else:
            prod.name = name
            prod.category = cat
            prod.selling_rate = sell_rate
            prod.purchase_rate = purch_rate
            prod.minimum_stock_level = min_stock
            prod.save()
            updated += 1

        if prod.has_variants and size_val:
            var = StoreProductVariant.objects.filter(
                product=prod, size_label=size_val, gender=gender
            ).first()
            if var is None:
                var = StoreProductVariant.objects.create(
                    product=prod,
                    size_label=size_val,
                    variant_name=f"Size {size_val}",
                    gender=gender,
                    colour=cell(row, "colour"),
                    sku=sku or f"{pcode}-{size_val}",
                    barcode=barcode,
                    purchase_rate=purch_rate,
                    selling_rate=sell_rate,
                    opening_stock=stock_qty,
                    available_stock=0,
                    minimum_stock_level=min_stock,
                )
            if stock_qty > 0 and var.available_stock == 0:
                adjust_stock_atomic(
                    product_id=prod.id,
                    variant_id=var.id,
                    quantity_delta=stock_qty,
                    movement_type=StoreStockMovement.TYPE_OPENING,
                    reason="Excel bulk import",
                    actor=actor,
                )
        elif not prod.has_variants and stock_qty > 0 and prod.available_stock == 0:
            adjust_stock_atomic(
                product_id=prod.id,
                quantity_delta=stock_qty,
                movement_type=StoreStockMovement.TYPE_OPENING,
                reason="Excel bulk import",
                actor=actor,
            )

    return {"created": created, "updated": updated, "errors": errors}


def export_generic_table_excel(title: str, headers: list[str], rows: list[list[Any]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title[:31] or "Report"
    ws.append([title])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    ws.append(headers)

    header_fill = PatternFill("solid", fgColor="1E293B")
    header_font = Font(bold=True, color="FFFFFF")
    for cell in ws[3]:
        cell.fill = header_fill
        cell.font = header_font

    for r in rows:
        ws.append(r)

    ws.freeze_panes = "A4"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_generic_table_pdf(title: str, headers: list[str], rows: list[list[Any]]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"<b>IRSHAD ENGLISH SCHOOL, MELATTUR — SCHOOL STORE</b>", styles["Normal"]),
        Paragraph(f"<b>{title}</b>", styles["Heading3"]),
        Spacer(1, 6),
    ]
    data = [headers] + [[str(c) for c in r] for r in rows[:500]]
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(table)
    doc.build(story)
    return buf.getvalue()


def generate_sale_receipt_pdf(sale: StoreSale, format_type: str = "A4") -> bytes:
    """Generate clean A4 or 80mm/58mm PDF invoice/receipt."""
    settings_obj = StoreSettings.get_solo()
    fmt = (format_type or settings_obj.printer_type or "A4").upper()
    if fmt == "58MM":
        pagesize = (58 * mm, 210 * mm)
        margins = (3 * mm, 3 * mm, 4 * mm, 4 * mm)
        font_sz = 7
    elif fmt == "80MM":
        pagesize = (80 * mm, 220 * mm)
        margins = (4 * mm, 4 * mm, 5 * mm, 5 * mm)
        font_sz = 8
    else:
        pagesize = A4
        margins = (16 * mm, 16 * mm, 16 * mm, 16 * mm)
        font_sz = 9

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        leftMargin=margins[0],
        rightMargin=margins[1],
        topMargin=margins[2],
        bottomMargin=margins[3],
    )
    styles = getSampleStyleSheet()
    cls_str = ""
    if sale.student.current_class:
        cls_str = sale.student.current_class.name
        if sale.student.division:
            cls_str = f"{cls_str} {sale.student.division.name}"

    story = [
        Paragraph(f"<b>{settings_obj.school_name}</b>", styles["Normal"]),
        Paragraph(f"{settings_obj.school_subtitle} — {settings_obj.store_title}", styles["Normal"]),
        Spacer(1, 4),
        Paragraph(
            f"Bill No: <b>{sale.bill_number}</b><br/>"
            f"Date: {sale.bill_date.strftime('%d/%m/%Y %I:%M %p')}<br/>"
            f"Student: <b>{sale.student.full_name}</b><br/>"
            f"Admission No: {sale.student.admission_number} | Class: {cls_str or '—'}",
            styles["Normal"],
        ),
        Spacer(1, 6),
    ]

    item_rows = [["Item", "Qty", "Rate", "Amount"]]
    for it in sale.items.all():
        label = it.product_name
        if it.variant_label:
            label = f"{label} ({it.variant_label})"
        item_rows.append([label, str(it.quantity), f"Rs.{it.unit_rate}", f"Rs.{it.line_total}"])

    tbl = Table(item_rows, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), font_sz),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 6))
    story.append(
        Paragraph(
            f"Subtotal: Rs.{sale.subtotal}<br/>"
            f"Discount: Rs.{sale.discount_amount}<br/>"
            f"<b>Total: Rs.{sale.total_amount}</b><br/>"
            f"Paid: Rs.{sale.paid_amount} | Balance: Rs.{sale.pending_amount}<br/>"
            f"Payment: {sale.payment_mode} ({sale.payment_status})<br/><br/>"
            f"{settings_obj.receipt_footer}",
            styles["Normal"],
        )
    )
    doc.build(story)
    return buf.getvalue()
