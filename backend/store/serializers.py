"""DRF serializers for IES School Store & Billing."""

from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from store.models import (
    StoreAuditLog,
    StoreBookPackage,
    StoreBookPackageItem,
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


class StoreCategorySerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = StoreCategory
        fields = [
            "id",
            "name",
            "slug",
            "category_type",
            "description",
            "display_order",
            "is_active",
            "product_count",
        ]


class StoreSupplierSerializer(serializers.ModelSerializer):
    purchase_count = serializers.IntegerField(read_only=True, default=0)
    total_purchased = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True, default=Decimal("0.00")
    )

    class Meta:
        model = StoreSupplier
        fields = [
            "id",
            "supplier_name",
            "company_name",
            "phone_number",
            "address",
            "product_categories",
            "is_active",
            "purchase_count",
            "total_purchased",
            "created_at",
        ]


class StoreProductVariantSerializer(serializers.ModelSerializer):
    class Meta:
        model = StoreProductVariant
        fields = [
            "id",
            "product",
            "size_label",
            "variant_name",
            "gender",
            "colour",
            "sku",
            "barcode",
            "purchase_rate",
            "selling_rate",
            "opening_stock",
            "available_stock",
            "minimum_stock_level",
            "is_active",
        ]


class StoreProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    supplier_name = serializers.CharField(source="supplier.supplier_name", read_only=True, default="")
    academic_year_name = serializers.CharField(
        source="academic_year.name", read_only=True, default=""
    )
    variants = StoreProductVariantSerializer(many=True, read_only=True)
    applicable_class_ids = serializers.PrimaryKeyRelatedField(
        source="applicable_classes", many=True, read_only=True
    )
    applicable_class_names = serializers.SerializerMethodField()

    class Meta:
        model = StoreProduct
        fields = [
            "id",
            "name",
            "product_code",
            "sku",
            "barcode",
            "category",
            "category_name",
            "product_type",
            "image_url",
            "applicable_class_ids",
            "applicable_class_names",
            "gender_applicability",
            "size",
            "colour",
            "unit",
            "purchase_rate",
            "selling_rate",
            "opening_stock",
            "available_stock",
            "minimum_stock_level",
            "supplier",
            "supplier_name",
            "has_variants",
            "is_active",
            "subject",
            "publisher",
            "academic_year",
            "academic_year_name",
            "notebook_type",
            "pages_count",
            "ruling_type",
            "variants",
            "created_at",
            "updated_at",
        ]

    def get_applicable_class_names(self, obj: StoreProduct) -> list[str]:
        return [c.name for c in obj.applicable_classes.all()]


class StoreBookPackageItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_code = serializers.CharField(source="product.product_code", read_only=True)
    category_name = serializers.CharField(source="product.category.name", read_only=True)
    variant_label = serializers.CharField(source="variant.size_label", read_only=True, default="")
    unit_rate = serializers.SerializerMethodField()
    available_stock = serializers.SerializerMethodField()

    class Meta:
        model = StoreBookPackageItem
        fields = [
            "id",
            "product",
            "product_name",
            "product_code",
            "category_name",
            "variant",
            "variant_label",
            "quantity",
            "sort_order",
            "unit_rate",
            "available_stock",
        ]

    def get_unit_rate(self, obj: StoreBookPackageItem) -> str:
        return str(obj.variant.selling_rate if obj.variant_id else obj.product.selling_rate)

    def get_available_stock(self, obj: StoreBookPackageItem) -> int:
        return int(obj.variant.available_stock if obj.variant_id else obj.product.available_stock)


class StoreBookPackageSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source="school_class.name", read_only=True)
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    items = StoreBookPackageItemSerializer(many=True, read_only=True)
    gross_price = serializers.SerializerMethodField()
    net_price = serializers.SerializerMethodField()

    class Meta:
        model = StoreBookPackage
        fields = [
            "id",
            "name",
            "school_class",
            "class_name",
            "academic_year",
            "academic_year_name",
            "description",
            "discount_amount",
            "discount_percent",
            "is_active",
            "items",
            "gross_price",
            "net_price",
            "created_at",
        ]

    def get_gross_price(self, obj: StoreBookPackage) -> str:
        total = Decimal("0.00")
        for it in obj.items.all():
            rate = it.variant.selling_rate if it.variant_id else it.product.selling_rate
            total += rate * it.quantity
        return str(total.quantize(Decimal("0.01")))

    def get_net_price(self, obj: StoreBookPackage) -> str:
        gross = Decimal(self.get_gross_price(obj))
        disc = obj.discount_amount or Decimal("0.00")
        if obj.discount_percent and obj.discount_percent > 0:
            disc += (gross * obj.discount_percent / Decimal("100")).quantize(Decimal("0.01"))
        return str(max(Decimal("0.00"), gross - disc).quantize(Decimal("0.01")))


class StoreSaleItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = StoreSaleItem
        fields = [
            "id",
            "product",
            "variant",
            "package",
            "product_name",
            "product_code",
            "category_name",
            "variant_label",
            "unit_rate",
            "purchase_rate_snapshot",
            "quantity",
            "returned_quantity",
            "discount_amount",
            "line_total",
        ]


class StorePaymentSerializer(serializers.ModelSerializer):
    bill_number = serializers.CharField(source="sale.bill_number", read_only=True)
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    admission_number = serializers.CharField(source="student.admission_number", read_only=True)

    class Meta:
        model = StorePayment
        fields = [
            "id",
            "payment_number",
            "sale",
            "bill_number",
            "student",
            "student_name",
            "admission_number",
            "payment_date",
            "amount",
            "payment_method",
            "tendered_amount",
            "change_amount",
            "transaction_reference",
            "payment_type",
            "notes",
            "collected_by_username",
        ]


class StoreSaleSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    admission_number = serializers.CharField(source="student.admission_number", read_only=True)
    class_name = serializers.CharField(
        source="student.current_class.name", read_only=True, default=""
    )
    division_name = serializers.CharField(
        source="student.division.name", read_only=True, default=""
    )
    parent_contact = serializers.SerializerMethodField()
    whatsapp_number = serializers.CharField(source="student.whatsapp_number", read_only=True)
    whatsapp_consent = serializers.BooleanField(source="student.whatsapp_consent", read_only=True)
    academic_year_name = serializers.CharField(
        source="academic_year.name", read_only=True, default=""
    )
    items = StoreSaleItemSerializer(many=True, read_only=True)
    payments = StorePaymentSerializer(many=True, read_only=True)

    class Meta:
        model = StoreSale
        fields = [
            "id",
            "bill_number",
            "student",
            "student_name",
            "admission_number",
            "class_name",
            "division_name",
            "parent_contact",
            "whatsapp_number",
            "whatsapp_consent",
            "academic_year",
            "academic_year_name",
            "bill_date",
            "subtotal",
            "discount_amount",
            "total_amount",
            "paid_amount",
            "pending_amount",
            "payment_mode",
            "payment_status",
            "status",
            "cancellation_reason",
            "notes",
            "created_by_username",
            "items",
            "payments",
        ]

    def get_parent_contact(self, obj: StoreSale) -> str:
        g = getattr(obj.student, "guardian", None)
        return g.primary_mobile() if g else ""


class StoreStockMovementSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_code = serializers.CharField(source="product.product_code", read_only=True)
    variant_label = serializers.CharField(source="variant.size_label", read_only=True, default="")

    class Meta:
        model = StoreStockMovement
        fields = [
            "id",
            "product",
            "product_name",
            "product_code",
            "variant",
            "variant_label",
            "movement_type",
            "quantity_change",
            "quantity_before",
            "quantity_after",
            "reference_type",
            "reference_number",
            "reason",
            "performed_by_username",
            "created_at",
        ]


class StorePurchaseItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    variant_label = serializers.CharField(source="variant.size_label", read_only=True, default="")

    class Meta:
        model = StorePurchaseItem
        fields = [
            "id",
            "product",
            "product_name",
            "variant",
            "variant_label",
            "quantity",
            "purchase_rate",
            "total_amount",
        ]


class StorePurchaseSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.supplier_name", read_only=True)
    company_name = serializers.CharField(source="supplier.company_name", read_only=True)
    items = StorePurchaseItemSerializer(many=True, read_only=True)

    class Meta:
        model = StorePurchase
        fields = [
            "id",
            "purchase_number",
            "supplier",
            "supplier_name",
            "company_name",
            "supplier_invoice_number",
            "purchase_date",
            "total_amount",
            "notes",
            "created_by_username",
            "items",
            "created_at",
        ]


class StoreReturnItemSerializer(serializers.ModelSerializer):
    returned_product_name = serializers.CharField(source="returned_product.name", read_only=True)
    returned_variant_label = serializers.CharField(
        source="returned_variant.size_label", read_only=True, default=""
    )
    replacement_product_name = serializers.CharField(
        source="replacement_product.name", read_only=True, default=""
    )
    replacement_variant_label = serializers.CharField(
        source="replacement_variant.size_label", read_only=True, default=""
    )

    class Meta:
        model = StoreReturnItem
        fields = [
            "id",
            "sale_item",
            "returned_product",
            "returned_product_name",
            "returned_variant",
            "returned_variant_label",
            "returned_quantity",
            "is_sellable",
            "refund_amount",
            "replacement_product",
            "replacement_product_name",
            "replacement_variant",
            "replacement_variant_label",
            "replacement_quantity",
            "replacement_rate",
            "replacement_total",
        ]


class StoreReturnSerializer(serializers.ModelSerializer):
    bill_number = serializers.CharField(source="sale.bill_number", read_only=True)
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    admission_number = serializers.CharField(source="student.admission_number", read_only=True)
    items = StoreReturnItemSerializer(many=True, read_only=True)

    class Meta:
        model = StoreReturn
        fields = [
            "id",
            "return_number",
            "sale",
            "bill_number",
            "student",
            "student_name",
            "admission_number",
            "return_type",
            "reason",
            "return_total",
            "replacement_total",
            "net_difference",
            "settlement_method",
            "created_by_username",
            "items",
            "created_at",
        ]


class StoreSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = StoreSettings
        fields = [
            "id",
            "school_name",
            "school_subtitle",
            "store_title",
            "logo_url",
            "address",
            "contact_number",
            "receipt_footer",
            "bill_prefix",
            "next_bill_sequence",
            "printer_type",
            "auto_print_on_save",
            "auto_send_whatsapp_bill",
            "auto_send_whatsapp_payment",
            "updated_at",
        ]


class StoreAuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = StoreAuditLog
        fields = "__all__"
