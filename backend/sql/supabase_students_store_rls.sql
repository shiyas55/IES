-- IES Central Student Database & School Store: PostgreSQL RLS Policies & Helper Functions
-- Run in Supabase SQL Editor after applying Django migrations (`python manage.py migrate`).
-- Note: Django server-side queries connect as the database owner/service role, while direct
-- Supabase client queries are protected by the Row Level Security policies below.

-- Helper function to inspect current application role mapped from auth.uid() or JWT claims
CREATE OR REPLACE FUNCTION public.ies_current_role()
RETURNS text
LANGUAGE sql
STABLE
AS $$
  SELECT COALESCE(
    current_setting('request.jwt.claims', true)::jsonb ->> 'app_role',
    (
      SELECT p.role
      FROM attendance_userprofile p
      JOIN auth_user u ON u.id = p.user_id
      WHERE u.email = (current_setting('request.jwt.claims', true)::jsonb ->> 'email')
      LIMIT 1
    ),
    'ANON'
  );
$$;

-- Enable Row Level Security on all Central Student tables
ALTER TABLE academic_years ENABLE ROW LEVEL SECURITY;
ALTER TABLE classes ENABLE ROW LEVEL SECURITY;
ALTER TABLE divisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE students ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_guardians ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_additional_details ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_transport ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_enrollments ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_import_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_attendance ENABLE ROW LEVEL SECURITY;

-- Enable Row Level Security on all School Store tables
ALTER TABLE store_categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_products ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_product_variants ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_suppliers ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_purchases ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_purchase_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_stock_movements ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_book_packages ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_book_package_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_sales ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_sale_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_returns ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_return_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_audit_logs ENABLE ROW LEVEL SECURITY;

-- Student Directory: Storekeepers/Accountants/Principals/Admins can read billing-level student data;
-- Teachers can read assigned divisions only; only Admins/Storekeepers can insert.
DROP POLICY IF EXISTS students_select_policy ON students;
CREATE POLICY students_select_policy ON students
  FOR SELECT USING (
    public.ies_current_role() IN ('ADMIN', 'PRINCIPAL', 'STOREKEEPER', 'ACCOUNTANT')
    OR (
      public.ies_current_role() = 'TEACHER'
      AND division_id IN (
        SELECT d.id FROM divisions d
        JOIN auth_user u ON u.id = d.class_teacher_id
        WHERE u.email = (current_setting('request.jwt.claims', true)::jsonb ->> 'email')
      )
    )
  );

DROP POLICY IF EXISTS students_write_policy ON students;
CREATE POLICY students_write_policy ON students
  FOR ALL USING (public.ies_current_role() = 'ADMIN')
  WITH CHECK (public.ies_current_role() IN ('ADMIN', 'STOREKEEPER'));

-- Sensitive Student Additional Details: strictly restricted to ADMIN & PRINCIPAL
DROP POLICY IF EXISTS student_additional_admin_only ON student_additional_details;
CREATE POLICY student_additional_admin_only ON student_additional_details
  FOR ALL USING (public.ies_current_role() IN ('ADMIN', 'PRINCIPAL'))
  WITH CHECK (public.ies_current_role() = 'ADMIN');

-- Guardians & Transport: Admin/Principal full, Storekeeper read-only for parent contact
DROP POLICY IF EXISTS student_guardians_policy ON student_guardians;
CREATE POLICY student_guardians_policy ON student_guardians
  FOR SELECT USING (public.ies_current_role() IN ('ADMIN', 'PRINCIPAL', 'STOREKEEPER', 'TEACHER'));

DROP POLICY IF EXISTS student_transport_policy ON student_transport;
CREATE POLICY student_transport_policy ON student_transport
  FOR SELECT USING (public.ies_current_role() IN ('ADMIN', 'PRINCIPAL'));

-- School Store policies
DROP POLICY IF EXISTS store_read_staff ON store_products;
CREATE POLICY store_read_staff ON store_products
  FOR SELECT USING (public.ies_current_role() IN ('ADMIN', 'STOREKEEPER', 'ACCOUNTANT', 'PRINCIPAL'));

DROP POLICY IF EXISTS store_write_admin ON store_products;
CREATE POLICY store_write_admin ON store_products
  FOR ALL USING (public.ies_current_role() = 'ADMIN')
  WITH CHECK (public.ies_current_role() = 'ADMIN');

DROP POLICY IF EXISTS store_sales_policy ON store_sales;
CREATE POLICY store_sales_policy ON store_sales
  FOR SELECT USING (public.ies_current_role() IN ('ADMIN', 'STOREKEEPER', 'ACCOUNTANT', 'PRINCIPAL'));

DROP POLICY IF EXISTS store_sales_insert_policy ON store_sales;
CREATE POLICY store_sales_insert_policy ON store_sales
  FOR INSERT WITH CHECK (public.ies_current_role() IN ('ADMIN', 'STOREKEEPER'));

DROP POLICY IF EXISTS store_payments_policy ON store_payments;
CREATE POLICY store_payments_policy ON store_payments
  FOR SELECT USING (public.ies_current_role() IN ('ADMIN', 'STOREKEEPER', 'ACCOUNTANT', 'PRINCIPAL'));

DROP POLICY IF EXISTS store_payments_insert_policy ON store_payments;
CREATE POLICY store_payments_insert_policy ON store_payments
  FOR INSERT WITH CHECK (public.ies_current_role() IN ('ADMIN', 'STOREKEEPER', 'ACCOUNTANT'));
