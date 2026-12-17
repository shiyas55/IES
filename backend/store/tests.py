"""Comprehensive tests for IES School Store & Billing covering all 22 scenarios."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from attendance.models import UserProfile, WhatsAppConfig, WhatsAppDeliveryLog
from attendance.services.whatsapp_service import flush_queued_whatsapp_messages
from store.models import (
    StoreBookPackage,
    StoreBookPackageItem,
    StoreCategory,
    StorePayment,
    StoreProduct,
    StoreProductVariant,
    StoreReturn,
    StoreSale,
    StoreSettings,
    StoreStockMovement,
    StoreSupplier,
)
from store.services.billing_service import (
    StoreBusinessError,
    collect_pending_payment_atomic,
    create_bill_atomic,
    create_return_or_exchange_atomic,
    ensure_default_categories,
)
from store.services.excel_export_service import export_products_excel_bytes, import_products_excel_bytes
from students.models import AcademicYear, Division, SchoolClass, Student, StudentGuardian


class SchoolStoreEndToEndTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser("st_admin", "a@ies.local", "StrongPass123!")
        UserProfile.objects.create(user=self.admin, role=UserProfile.ROLE_ADMIN)

        self.storekeeper = User.objects.create_user("st_keeper", "k@ies.local", "StrongPass123!")
        UserProfile.objects.create(user=self.storekeeper, role=UserProfile.ROLE_STOREKEEPER)

        self.accountant = User.objects.create_user("st_acct", "ac@ies.local", "StrongPass123!")
        UserProfile.objects.create(user=self.accountant, role=UserProfile.ROLE_ACCOUNTANT)

        self.principal = User.objects.create_user("st_princ", "p@ies.local", "StrongPass123!")
        UserProfile.objects.create(user=self.principal, role=UserProfile.ROLE_PRINCIPAL)

        self.teacher = User.objects.create_user("st_teacher", "t@ies.local", "StrongPass123!")
        UserProfile.objects.create(user=self.teacher, role=UserProfile.ROLE_TEACHER)

        ensure_default_categories()
        self.cat_uniform = StoreCategory.objects.get(name="Uniform shirts")
        self.cat_textbook = StoreCategory.objects.get(name="Textbooks")
        self.cat_notebook = StoreCategory.objects.get(name="Notebooks")

        self.acad_year = AcademicYear.get_current()
        self.cls5 = SchoolClass.objects.create(name="Class 5", code="Std-V", display_order=7)
        self.div_a = Division.objects.create(school_class=self.cls5, name="A", class_teacher=self.teacher)
        self.div_b = Division.objects.create(school_class=self.cls5, name="B")

        self.student = Student.objects.create(
            admission_number="1025",
            full_name="Muhammed Ameen",
            gender="Boys",
            current_class=self.cls5,
            division=self.div_a,
            academic_year=self.acad_year,
            whatsapp_number="9876543210",
            whatsapp_consent=True,
        )
        StudentGuardian.objects.create(
            student=self.student,
            fathers_name="Abdul Rahman",
            guardian_mobile_no="9876543210",
        )

        # Uniform with sizes 28 and 30
        self.shirt = StoreProduct.objects.create(
            name="Boys Uniform Shirt",
            product_code="UNI-SHIRT-B",
            sku="UNI-SHIRT-B",
            category=self.cat_uniform,
            product_type=StoreProduct.TYPE_UNIFORM,
            gender_applicability=StoreProduct.GENDER_BOYS,
            has_variants=True,
            available_stock=60,
        )
        self.v28 = StoreProductVariant.objects.create(
            product=self.shirt,
            size_label="28",
            variant_name="Size 28",
            gender="BOYS",
            sku="UNI-SHIRT-B-28",
            barcode="890100028",
            purchase_rate=Decimal("230.00"),
            selling_rate=Decimal("350.00"),
            opening_stock=40,
            available_stock=40,
        )
        self.v30 = StoreProductVariant.objects.create(
            product=self.shirt,
            size_label="30",
            variant_name="Size 30",
            gender="BOYS",
            sku="UNI-SHIRT-B-30",
            barcode="890100030",
            purchase_rate=Decimal("250.00"),
            selling_rate=Decimal("380.00"),
            opening_stock=20,
            available_stock=20,
        )

        # Textbooks & Notebook + Class 5 Book Package
        self.eng_book = StoreProduct.objects.create(
            name="Class 5 English Textbook",
            product_code="TB-5-ENG",
            sku="TB-5-ENG",
            category=self.cat_textbook,
            product_type=StoreProduct.TYPE_TEXTBOOK,
            subject="English",
            academic_year=self.acad_year,
            purchase_rate=Decimal("140.00"),
            selling_rate=Decimal("200.00"),
            opening_stock=30,
            available_stock=30,
        )
        self.eng_book.applicable_classes.add(self.cls5)

        self.notebook = StoreProduct.objects.create(
            name="200 Pages Ruled Notebook",
            product_code="NB-200-R",
            sku="NB-200-R",
            category=self.cat_notebook,
            product_type=StoreProduct.TYPE_NOTEBOOK,
            notebook_type="Long",
            pages_count=200,
            ruling_type="RULED",
            purchase_rate=Decimal("35.00"),
            selling_rate=Decimal("50.00"),
            opening_stock=100,
            available_stock=100,
        )

        self.pkg5 = StoreBookPackage.objects.create(
            name="Class 5 Book Package",
            school_class=self.cls5,
            academic_year=self.acad_year,
            discount_amount=Decimal("20.00"),
        )
        StoreBookPackageItem.objects.create(package=self.pkg5, product=self.eng_book, quantity=1, sort_order=1)
        StoreBookPackageItem.objects.create(package=self.pkg5, product=self.notebook, quantity=5, sort_order=2)

    def test_billing_payments_stock_returns_exchanges_and_idempotency(self):
        # 1) Partial payment + Class 5 Book Package + Uniform Size 28 + Historical price preservation
        # Eng book (200) + 5 notebooks (250) + 3 shirts size 28 (1050) = 1500
        res = create_bill_atomic(
            student_id=self.student.id,
            items=[
                {"product_id": self.eng_book.id, "quantity": 1, "package_id": self.pkg5.id},
                {"product_id": self.notebook.id, "quantity": 5, "package_id": self.pkg5.id},
                {"product_id": self.shirt.id, "variant_id": self.v28.id, "quantity": 3},
            ],
            payment_mode=StoreSale.PAY_PARTIAL,
            received_amount="1000.00",
            initial_payment_method="CASH",
            idempotency_key="pos-idem-001",
            send_whatsapp=True,
            actor=self.storekeeper,
        )
        sale = res["sale"]
        self.assertFalse(res["duplicate"])
        self.assertEqual(sale.total_amount, Decimal("1500.00"))
        self.assertEqual(sale.paid_amount, Decimal("1000.00"))
        self.assertEqual(sale.pending_amount, Decimal("500.00"))
        self.assertEqual(sale.payment_status, StoreSale.PSTATUS_PARTIAL)

        # Stock deducted atomically from individual items & variant
        self.eng_book.refresh_from_db()
        self.notebook.refresh_from_db()
        self.v28.refresh_from_db()
        self.assertEqual(self.eng_book.available_stock, 29)
        self.assertEqual(self.notebook.available_stock, 95)
        self.assertEqual(self.v28.available_stock, 37)

        # Duplicate bill prevented via idempotency key
        dup = create_bill_atomic(
            student_id=self.student.id,
            items=[{"product_id": self.eng_book.id, "quantity": 1}],
            payment_mode=StoreSale.PAY_CASH,
            idempotency_key="pos-idem-001",
            actor=self.storekeeper,
        )
        self.assertTrue(dup["duplicate"])
        self.assertEqual(dup["sale"].id, sale.id)
        self.eng_book.refresh_from_db()
        self.assertEqual(self.eng_book.available_stock, 29)

        # 2) Updating selling price does NOT alter past bill item rate
        self.eng_book.selling_rate = Decimal("260.00")
        self.eng_book.save()
        past_line = sale.items.get(product=self.eng_book)
        self.assertEqual(past_line.unit_rate, Decimal("200.00"))

        # 3) Collect remaining ₹500 via GPay (no stock deducted again!)
        col = collect_pending_payment_atomic(
            sale_id=sale.id,
            amount="500.00",
            payment_method="GPAY",
            transaction_reference="UPI-998877",
            actor=self.accountant,
        )
        sale.refresh_from_db()
        self.assertEqual(sale.payment_status, StoreSale.PSTATUS_PAID)
        self.assertEqual(sale.pending_amount, Decimal("0.00"))
        self.assertEqual(col["payment"].transaction_reference, "UPI-998877")
        self.eng_book.refresh_from_db()
        self.assertEqual(self.eng_book.available_stock, 29)

        # 4) Insufficient stock validation prevents negative stock
        with self.assertRaises(StoreBusinessError):
            create_bill_atomic(
                student_id=self.student.id,
                items=[{"product_id": self.shirt.id, "variant_id": self.v30.id, "quantity": 999}],
                payment_mode=StoreSale.PAY_CASH,
                actor=self.storekeeper,
            )

        # 5) Exchange Uniform Size 28 (₹350) -> Size 30 (₹380), net diff +₹30
        shirt_line = sale.items.get(variant=self.v28)
        ret = create_return_or_exchange_atomic(
            sale_id=sale.id,
            return_type=StoreReturn.TYPE_EXCHANGE,
            reason="Size 28 tight, exchanged for Size 30",
            settlement_method="CASH",
            items=[
                {
                    "sale_item_id": shirt_line.id,
                    "returned_quantity": 1,
                    "is_sellable": True,
                    "replacement_product_id": self.shirt.id,
                    "replacement_variant_id": self.v30.id,
                    "replacement_quantity": 1,
                }
            ],
            actor=self.admin,
        )
        self.assertEqual(ret.net_difference, Decimal("30.00"))
        self.v28.refresh_from_db()
        self.v30.refresh_from_db()
        self.assertEqual(self.v28.available_stock, 38)  # 37 + 1 restored
        self.assertEqual(self.v30.available_stock, 19)  # 20 - 1 deducted

        # 6) Unpaid bill + cancellation never deletes bill and never reuses bill number
        unpaid = create_bill_atomic(
            student_id=self.student.id,
            items=[{"product_id": self.notebook.id, "quantity": 2}],
            payment_mode=StoreSale.PAY_NOT_PAID,
            actor=self.storekeeper,
        )["sale"]
        self.assertEqual(unpaid.payment_status, StoreSale.PSTATUS_UNPAID)
        self.assertEqual(unpaid.pending_amount, Decimal("100.00"))

        self.client.force_authenticate(user=self.admin)
        cancel_resp = self.client.post(
            f"/api/store/sales/{unpaid.id}/cancel/",
            {"reason": "Wrong student selected"},
            format="json",
        )
        self.assertEqual(cancel_resp.status_code, 200)
        unpaid.refresh_from_db()
        self.assertEqual(unpaid.status, StoreSale.STATUS_CANCELLED)
        self.notebook.refresh_from_db()
        self.assertEqual(self.notebook.available_stock, 95)  # restored 2 back to 95

        next_bill = create_bill_atomic(
            student_id=self.student.id,
            items=[{"product_id": self.notebook.id, "quantity": 1}],
            payment_mode=StoreSale.PAY_CASH,
            tendered_amount="100.00",
            actor=self.storekeeper,
        )["sale"]
        self.assertNotEqual(next_bill.bill_number, unpaid.bill_number)

    def test_whatsapp_offline_queue_and_recovery_and_exports_and_rbac(self):
        # Simulate local PC offline when bill created -> queued in DB
        with patch("attendance.services.whatsapp_service._send_via_qr_bridge", return_value=(False, "", "Connection refused")):
            create_bill_atomic(
                student_id=self.student.id,
                items=[{"product_id": self.notebook.id, "quantity": 1}],
                payment_mode=StoreSale.PAY_CASH,
                send_whatsapp=True,
                actor=self.storekeeper,
            )
        self.assertEqual(WhatsAppDeliveryLog.objects.filter(status="QUEUED", source_module="STORE").count(), 1)

        # Simulate local PC reconnecting -> run_sync_worker flushes queue via QR bridge
        with (
            patch("attendance.services.whatsapp_service.get_whatsapp_bridge_status", return_value={"connected": True}),
            patch("attendance.services.whatsapp_service._send_via_qr_bridge", return_value=(True, "wa.msg.99", "")),
        ):
            flush_res = flush_queued_whatsapp_messages()
        self.assertEqual(flush_res["sent"], 1)
        self.assertEqual(WhatsAppDeliveryLog.objects.filter(status="QUEUED", source_module="STORE").count(), 0)

        # Excel product export & re-import
        xlsx = export_products_excel_bytes(StoreProduct.objects.all())
        self.assertTrue(xlsx.startswith(b"PK"))
        imp = import_products_excel_bytes(xlsx, actor=self.admin)
        self.assertEqual(imp["errors"], [])

        # RBAC: Storekeeper cannot edit settings or cancel bills; Principal read-only; Accountant can view reports
        self.client.force_authenticate(user=self.storekeeper)
        self.assertEqual(self.client.patch("/api/store/settings/", {"bill_prefix": "HACK"}, format="json").status_code, 403)
        self.assertEqual(self.client.get("/api/store/dashboard/").status_code, 200)

        self.client.force_authenticate(user=self.principal)
        self.assertEqual(self.client.get("/api/store/reports/?report_type=daily_closing").status_code, 200)
        self.assertEqual(self.client.get("/api/store/reports/?report_type=daily_closing&format=xlsx").status_code, 200)
        self.assertEqual(self.client.get("/api/store/reports/?report_type=daily_closing&format=pdf").status_code, 200)
        self.assertEqual(
            self.client.post(
                "/api/store/sales/",
                {"student_id": str(self.student.id), "items": [{"product_id": str(self.notebook.id), "quantity": 1}], "payment_mode": "CASH"},
                format="json",
            ).status_code,
            403,
        )

        # Receipt PDF (58mm, 80mm, A4)
        sale = StoreSale.objects.first()
        for fmt in ("58MM", "80MM", "A4"):
            pdf = self.client.get(f"/api/store/sales/{sale.id}/receipt-pdf/?format={fmt}")
            self.assertEqual(pdf.status_code, 200)
            self.assertTrue(pdf.content.startswith(b"%PDF"))

        # Teacher can ONLY bill their assigned class (Class 5 A) and get receipt PDF, NOT other class (Class 5 B)
        other_stu = Student.objects.create(
            admission_number="1099",
            full_name="Other Div Student",
            current_class=self.cls5,
            division=self.div_b,
            academic_year=self.acad_year,
        )
        self.client.force_authenticate(user=self.teacher)
        self.assertEqual(
            self.client.post(
                "/api/store/sales/",
                {"student_id": str(other_stu.id), "items": [{"product_id": str(self.notebook.id), "quantity": 1}], "payment_mode": "CASH"},
                format="json",
            ).status_code,
            403,
        )
        own_bill = self.client.post(
            "/api/store/sales/",
            {"student_id": str(self.student.id), "items": [{"product_id": str(self.notebook.id), "quantity": 1}], "payment_mode": "CASH"},
            format="json",
        )
        self.assertEqual(own_bill.status_code, 201)
        own_sale_id = own_bill.json()["sale"]["id"]
        self.assertEqual(self.client.get(f"/api/store/sales/{own_sale_id}/receipt-pdf/?format=80MM").status_code, 200)
