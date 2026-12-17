"""Database models for IES School Store & Billing Management System."""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from students.models import AcademicYear, SchoolClass, Student


class StoreCategory(models.Model):
    TYPE_UNIFORM = "UNIFORM"
    TYPE_TEXTBOOK = "TEXTBOOK"
    TYPE_NOTEBOOK = "NOTEBOOK"
    TYPE_ACCESSORY = "ACCESSORY"
    TYPE_STATIONERY = "STATIONERY"
    TYPE_OTHER = "OTHER"
    TYPE_CHOICES = [
        (TYPE_UNIFORM, "Uniform & Textile"),
        (TYPE_TEXTBOOK, "Textbook"),
        (TYPE_NOTEBOOK, "Notebook"),
        (TYPE_ACCESSORY, "School Accessory"),
        (TYPE_STATIONERY, "Stationery"),
        (TYPE_OTHER, "Other"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    category_type = models.CharField(
        max_length=24, choices=TYPE_CHOICES, default=TYPE_OTHER
    )
    description = models.CharField(max_length=255, blank=True, default="")
    display_order = models.IntegerField(default=0, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "store_categories"
        ordering = ["display_order", "name"]

    def __str__(self) -> str:
        return self.name


class StoreSupplier(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    supplier_name = models.CharField(max_length=150)
    company_name = models.CharField(max_length=180, blank=True, default="")
    phone_number = models.CharField(max_length=32, blank=True, default="")
    address = models.TextField(blank=True, default="")
    product_categories = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "store_suppliers"
        ordering = ["supplier_name"]

    def __str__(self) -> str:
        return f"{self.supplier_name} ({self.company_name})" if self.company_name else self.supplier_name


class StoreProduct(models.Model):
    TYPE_GENERAL = "GENERAL"
    TYPE_UNIFORM = "UNIFORM"
    TYPE_TEXTBOOK = "TEXTBOOK"
    TYPE_NOTEBOOK = "NOTEBOOK"
    TYPE_CHOICES = [
        (TYPE_GENERAL, "General"),
        (TYPE_UNIFORM, "Uniform / Textile"),
        (TYPE_TEXTBOOK, "Textbook"),
        (TYPE_NOTEBOOK, "Notebook"),
    ]

    GENDER_ALL = "ALL"
    GENDER_BOYS = "BOYS"
    GENDER_GIRLS = "GIRLS"
    GENDER_UNISEX = "UNISEX"
    GENDER_CHOICES = [
        (GENDER_ALL, "All Students"),
        (GENDER_BOYS, "Boys"),
        (GENDER_GIRLS, "Girls"),
        (GENDER_UNISEX, "Unisex"),
    ]

    RULING_NONE = ""
    RULING_RULED = "RULED"
    RULING_UNRULED = "UNRULED"
    RULING_SQUARE = "SQUARE"
    RULING_FOUR_LINE = "FOUR_LINE"
    RULING_DOUBLE_LINE = "DOUBLE_LINE"
    RULING_CHOICES = [
        (RULING_NONE, "N/A"),
        (RULING_RULED, "Ruled"),
        (RULING_UNRULED, "Unruled"),
        (RULING_SQUARE, "Square"),
        (RULING_FOUR_LINE, "Four Line"),
        (RULING_DOUBLE_LINE, "Double Line"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200, db_index=True)
    product_code = models.CharField(max_length=64, unique=True, db_index=True)
    sku = models.CharField(max_length=80, unique=True, db_index=True)
    barcode = models.CharField(max_length=80, blank=True, null=True, unique=True)
    category = models.ForeignKey(
        StoreCategory, on_delete=models.PROTECT, related_name="products"
    )
    product_type = models.CharField(
        max_length=24, choices=TYPE_CHOICES, default=TYPE_GENERAL, db_index=True
    )
    image_url = models.TextField(blank=True, default="")
    applicable_classes = models.ManyToManyField(
        SchoolClass, blank=True, related_name="store_products"
    )
    gender_applicability = models.CharField(
        max_length=16, choices=GENDER_CHOICES, default=GENDER_ALL
    )
    size = models.CharField(max_length=64, blank=True, default="")
    colour = models.CharField(max_length=64, blank=True, default="")
    unit = models.CharField(max_length=32, default="Piece")
    purchase_rate = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    selling_rate = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    opening_stock = models.IntegerField(default=0)
    available_stock = models.IntegerField(default=0, db_index=True)
    minimum_stock_level = models.IntegerField(default=5)
    supplier = models.ForeignKey(
        StoreSupplier,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="products",
    )
    has_variants = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)

    # Textbook fields
    subject = models.CharField(max_length=120, blank=True, default="")
    publisher = models.CharField(max_length=150, blank=True, default="")
    academic_year = models.ForeignKey(
        AcademicYear,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="store_products",
    )

    # Notebook fields
    notebook_type = models.CharField(max_length=100, blank=True, default="")
    pages_count = models.IntegerField(null=True, blank=True)
    ruling_type = models.CharField(
        max_length=24, choices=RULING_CHOICES, blank=True, default=""
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "store_products"
        ordering = ["category__display_order", "name"]

    def __str__(self) -> str:
        return f"{self.product_code} - {self.name}"


class StoreProductVariant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(
        StoreProduct, on_delete=models.CASCADE, related_name="variants"
    )
    size_label = models.CharField(max_length=40)  # 24, 26, 28, XS, S, M, L, XL, XXL, Custom
    variant_name = models.CharField(max_length=120, blank=True, default="")
    gender = models.CharField(
        max_length=16,
        choices=StoreProduct.GENDER_CHOICES,
        default=StoreProduct.GENDER_ALL,
    )
    colour = models.CharField(max_length=64, blank=True, default="")
    sku = models.CharField(max_length=80, unique=True, db_index=True)
    barcode = models.CharField(max_length=80, blank=True, null=True, unique=True)
    purchase_rate = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    selling_rate = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    opening_stock = models.IntegerField(default=0)
    available_stock = models.IntegerField(default=0, db_index=True)
    minimum_stock_level = models.IntegerField(default=5)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "store_product_variants"
        ordering = ["product__name", "size_label"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "size_label", "gender", "colour"],
                name="uniq_store_variant_size_gender_colour",
            )
        ]

    def __str__(self) -> str:
        return f"{self.product.name} ({self.size_label})"


class StorePurchase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purchase_number = models.CharField(max_length=64, unique=True)
    supplier = models.ForeignKey(
        StoreSupplier, on_delete=models.PROTECT, related_name="purchases"
    )
    supplier_invoice_number = models.CharField(max_length=100, blank=True, default="")
    purchase_date = models.DateField(default=timezone.localdate, db_index=True)
    total_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="store_purchases",
    )
    created_by_username = models.CharField(max_length=150, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "store_purchases"
        ordering = ["-purchase_date", "-created_at"]


class StorePurchaseItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purchase = models.ForeignKey(
        StorePurchase, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(
        StoreProduct, on_delete=models.PROTECT, related_name="purchase_items"
    )
    variant = models.ForeignKey(
        StoreProductVariant,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="purchase_items",
    )
    quantity = models.IntegerField()
    purchase_rate = models.DecimalField(max_digits=12, decimal_places=2)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = "store_purchase_items"


class StoreStockMovement(models.Model):
    TYPE_OPENING = "OPENING_STOCK"
    TYPE_STOCK_ENTRY = "STOCK_ENTRY"
    TYPE_SUPPLIER_PURCHASE = "SUPPLIER_PURCHASE"
    TYPE_SALE = "SALE"
    TYPE_SALES_RETURN = "SALES_RETURN"
    TYPE_EXCHANGE_OUT = "EXCHANGE_OUT"
    TYPE_DAMAGED = "DAMAGED"
    TYPE_MISSING = "MISSING"
    TYPE_MANUAL_ADJUSTMENT = "MANUAL_ADJUSTMENT"
    TYPE_VERIFICATION = "PHYSICAL_VERIFICATION"
    TYPE_BILL_CANCEL = "BILL_CANCELLATION"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(
        StoreProduct, on_delete=models.PROTECT, related_name="stock_movements"
    )
    variant = models.ForeignKey(
        StoreProductVariant,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="stock_movements",
    )
    movement_type = models.CharField(max_length=32, db_index=True)
    quantity_change = models.IntegerField()
    quantity_before = models.IntegerField()
    quantity_after = models.IntegerField()
    reference_type = models.CharField(max_length=40, blank=True, default="")
    reference_number = models.CharField(max_length=80, blank=True, default="", db_index=True)
    reason = models.CharField(max_length=255, blank=True, default="")
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="store_stock_movements",
    )
    performed_by_username = models.CharField(max_length=150, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "store_stock_movements"
        ordering = ["-created_at"]


class StoreBookPackage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.PROTECT, related_name="book_packages"
    )
    academic_year = models.ForeignKey(
        AcademicYear, on_delete=models.PROTECT, related_name="book_packages"
    )
    description = models.TextField(blank=True, default="")
    discount_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    discount_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.00")
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "store_book_packages"
        ordering = ["school_class__display_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "school_class", "academic_year"],
                name="uniq_book_package_name_class_year",
            )
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.school_class.name} - {self.academic_year.name})"


class StoreBookPackageItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(
        StoreBookPackage, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(
        StoreProduct, on_delete=models.PROTECT, related_name="package_items"
    )
    variant = models.ForeignKey(
        StoreProductVariant,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="package_items",
    )
    quantity = models.IntegerField(default=1)
    sort_order = models.IntegerField(default=0)

    class Meta:
        db_table = "store_book_package_items"
        ordering = ["sort_order", "id"]


class StoreSale(models.Model):
    PAY_CASH = "CASH"
    PAY_GPAY = "GPAY"
    PAY_NOT_PAID = "NOT_PAID"
    PAY_PARTIAL = "PARTIAL"
    PAYMENT_MODE_CHOICES = [
        (PAY_CASH, "Cash"),
        (PAY_GPAY, "GPay / UPI"),
        (PAY_NOT_PAID, "Not Paid"),
        (PAY_PARTIAL, "Partial Payment"),
    ]

    PSTATUS_PAID = "PAID"
    PSTATUS_PARTIAL = "PARTIAL"
    PSTATUS_UNPAID = "UNPAID"
    PSTATUS_CANCELLED = "CANCELLED"
    PSTATUS_CHOICES = [
        (PSTATUS_PAID, "Paid"),
        (PSTATUS_PARTIAL, "Partial"),
        (PSTATUS_UNPAID, "Unpaid"),
        (PSTATUS_CANCELLED, "Cancelled"),
    ]

    STATUS_COMPLETED = "COMPLETED"
    STATUS_CANCELLED = "CANCELLED"
    STATUS_CHOICES = [
        (STATUS_COMPLETED, "Completed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    bill_number = models.CharField(max_length=64, unique=True, db_index=True)
    idempotency_key = models.CharField(
        max_length=120, unique=True, null=True, blank=True
    )
    student = models.ForeignKey(
        Student, on_delete=models.PROTECT, related_name="store_sales"
    )
    academic_year = models.ForeignKey(
        AcademicYear,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="store_sales",
    )
    bill_date = models.DateTimeField(default=timezone.now, db_index=True)
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    discount_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    total_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    paid_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    pending_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00"), db_index=True
    )
    payment_mode = models.CharField(
        max_length=20, choices=PAYMENT_MODE_CHOICES, default=PAY_CASH
    )
    payment_status = models.CharField(
        max_length=20, choices=PSTATUS_CHOICES, default=PSTATUS_PAID, db_index=True
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_COMPLETED, db_index=True
    )
    cancellation_reason = models.TextField(blank=True, default="")
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cancelled_store_sales",
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_store_sales",
    )
    created_by_username = models.CharField(max_length=150, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "store_sales"
        ordering = ["-bill_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.bill_number} - {self.student.full_name}"


class StoreSaleItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sale = models.ForeignKey(
        StoreSale, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(
        StoreProduct, on_delete=models.PROTECT, related_name="sale_items"
    )
    variant = models.ForeignKey(
        StoreProductVariant,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="sale_items",
    )
    package = models.ForeignKey(
        StoreBookPackage,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sale_items",
    )
    # Historical snapshots preserved forever
    product_name = models.CharField(max_length=200)
    product_code = models.CharField(max_length=64, blank=True, default="")
    category_name = models.CharField(max_length=120, blank=True, default="")
    variant_label = models.CharField(max_length=80, blank=True, default="")
    unit_rate = models.DecimalField(max_digits=12, decimal_places=2)
    purchase_rate_snapshot = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    quantity = models.IntegerField()
    returned_quantity = models.IntegerField(default=0)
    discount_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = "store_sale_items"


class StorePayment(models.Model):
    METHOD_CASH = "CASH"
    METHOD_GPAY = "GPAY"
    METHOD_CHOICES = [
        (METHOD_CASH, "Cash"),
        (METHOD_GPAY, "GPay / UPI"),
    ]

    TYPE_BILL_PAYMENT = "BILL_PAYMENT"
    TYPE_PENDING_COLLECTION = "PENDING_COLLECTION"
    TYPE_RETURN_REFUND = "RETURN_REFUND"
    TYPE_EXCHANGE_ADJUSTMENT = "EXCHANGE_ADJUSTMENT"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment_number = models.CharField(max_length=64, unique=True)
    sale = models.ForeignKey(
        StoreSale, on_delete=models.PROTECT, related_name="payments"
    )
    student = models.ForeignKey(
        Student, on_delete=models.PROTECT, related_name="store_payments"
    )
    payment_date = models.DateTimeField(default=timezone.now, db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(
        max_length=16, choices=METHOD_CHOICES, default=METHOD_CASH
    )
    tendered_amount = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    change_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    transaction_reference = models.CharField(max_length=120, blank=True, default="")
    payment_type = models.CharField(max_length=32, default=TYPE_BILL_PAYMENT, db_index=True)
    notes = models.CharField(max_length=255, blank=True, default="")
    collected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="collected_store_payments",
    )
    collected_by_username = models.CharField(max_length=150, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "store_payments"
        ordering = ["-payment_date", "-created_at"]


class StoreReturn(models.Model):
    TYPE_RETURN = "RETURN"
    TYPE_EXCHANGE = "EXCHANGE"
    TYPE_CHOICES = [
        (TYPE_RETURN, "Return"),
        (TYPE_EXCHANGE, "Exchange"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    return_number = models.CharField(max_length=64, unique=True)
    sale = models.ForeignKey(
        StoreSale, on_delete=models.PROTECT, related_name="returns"
    )
    student = models.ForeignKey(
        Student, on_delete=models.PROTECT, related_name="store_returns"
    )
    return_type = models.CharField(
        max_length=16, choices=TYPE_CHOICES, default=TYPE_RETURN
    )
    reason = models.TextField()
    return_total = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    replacement_total = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    net_difference = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    settlement_method = models.CharField(max_length=24, default="CASH")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="store_returns",
    )
    created_by_username = models.CharField(max_length=150, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "store_returns"
        ordering = ["-created_at"]


class StoreReturnItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sales_return = models.ForeignKey(
        StoreReturn, on_delete=models.CASCADE, related_name="items"
    )
    sale_item = models.ForeignKey(
        StoreSaleItem, on_delete=models.PROTECT, related_name="return_items"
    )
    returned_product = models.ForeignKey(
        StoreProduct, on_delete=models.PROTECT, related_name="returned_items"
    )
    returned_variant = models.ForeignKey(
        StoreProductVariant,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="returned_items",
    )
    returned_quantity = models.IntegerField()
    is_sellable = models.BooleanField(default=True)
    refund_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    replacement_product = models.ForeignKey(
        StoreProduct,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="replacement_items",
    )
    replacement_variant = models.ForeignKey(
        StoreProductVariant,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="replacement_items",
    )
    replacement_quantity = models.IntegerField(default=0)
    replacement_rate = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    replacement_total = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )

    class Meta:
        db_table = "store_return_items"


class StoreSettings(models.Model):
    PRINTER_80MM = "80MM"
    PRINTER_58MM = "58MM"
    PRINTER_A4 = "A4"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school_name = models.CharField(max_length=160, default="IRSHAD ENGLISH SCHOOL")
    school_subtitle = models.CharField(max_length=160, default="MELATTUR")
    store_title = models.CharField(max_length=120, default="SCHOOL STORE")
    logo_url = models.TextField(blank=True, default="")
    address = models.CharField(max_length=255, default="Melattur, Malappuram, Kerala")
    contact_number = models.CharField(max_length=64, blank=True, default="")
    receipt_footer = models.CharField(max_length=255, default="Thank You")
    bill_prefix = models.CharField(max_length=16, default="IES")
    next_bill_sequence = models.IntegerField(default=1)
    next_payment_sequence = models.IntegerField(default=1)
    next_purchase_sequence = models.IntegerField(default=1)
    next_return_sequence = models.IntegerField(default=1)
    printer_type = models.CharField(max_length=16, default=PRINTER_80MM)
    auto_print_on_save = models.BooleanField(default=False)
    auto_send_whatsapp_bill = models.BooleanField(default=False)
    auto_send_whatsapp_payment = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "store_settings"

    @classmethod
    def get_solo(cls) -> "StoreSettings":
        obj = cls.objects.first()
        if obj:
            return obj
        return cls.objects.create()


class StoreAuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="store_audit_logs",
    )
    actor_username = models.CharField(max_length=150, blank=True, default="system")
    action = models.CharField(max_length=100, db_index=True)
    entity_type = models.CharField(max_length=100, blank=True, default="")
    entity_id = models.CharField(max_length=100, blank=True, default="")
    summary = models.TextField()
    details_json = models.JSONField(default=dict, blank=True)
    ip_address = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "store_audit_logs"
        ordering = ["-created_at"]
