"""URL routing for IES School Store & Billing."""

from django.urls import path

from store import views

urlpatterns = [
    path("dashboard/", views.store_dashboard_view, name="store-dashboard"),
    path("categories/", views.categories_view, name="store-categories"),
    path("categories/<uuid:pk>/", views.category_detail_view, name="store-category-detail"),
    path("products/", views.products_view, name="store-products"),
    path("products/export-excel/", views.products_export_excel_view, name="store-products-export"),
    path("products/import-excel/", views.products_import_excel_view, name="store-products-import"),
    path("products/<uuid:pk>/", views.product_detail_view, name="store-product-detail"),
    path("packages/", views.book_packages_view, name="store-packages"),
    path("packages/<uuid:pk>/", views.book_package_detail_view, name="store-package-detail"),
    path("suppliers/", views.suppliers_view, name="store-suppliers"),
    path("suppliers/<uuid:pk>/", views.supplier_detail_view, name="store-supplier-detail"),
    path("stock/entries/", views.stock_entries_and_purchases_view, name="store-stock-entries"),
    path("stock/verify/", views.stock_verification_view, name="store-stock-verify"),
    path("stock/movements/", views.stock_movements_view, name="store-stock-movements"),
    path("sales/", views.sales_view, name="store-sales"),
    path("sales/<uuid:pk>/", views.sale_detail_view, name="store-sale-detail"),
    path("sales/<uuid:pk>/cancel/", views.sale_cancel_view, name="store-sale-cancel"),
    path("sales/<uuid:pk>/receipt-pdf/", views.sale_receipt_pdf_view, name="store-sale-receipt-pdf"),
    path("sales/<uuid:pk>/send-whatsapp/", views.sale_send_whatsapp_view, name="store-sale-whatsapp"),
    path("pending-payments/", views.pending_payments_view, name="store-pending-payments"),
    path("pending-payments/collect/", views.collect_pending_payment_view, name="store-collect-payment"),
    path("returns/", views.returns_view, name="store-returns"),
    path("reports/", views.store_reports_view, name="store-reports"),
    path("settings/", views.store_settings_view, name="store-settings"),
    path("audit-logs/", views.store_audit_logs_view, name="store-audit-logs"),
]
