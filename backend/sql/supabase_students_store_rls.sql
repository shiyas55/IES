-- IES Central Student Database & School Store: PostgreSQL RLS Policies & Helper Functions
-- Run against Supabase PostgreSQL after applying Django migrations (`python manage.py migrate`).
-- Note: Django server-side queries connect as the database owner/service role, while direct
-- Supabase PostgREST Data API access is locked down by Row Level Security policies below.

-- Helper function to inspect current application role mapped from Supabase Auth JWT claims
CREATE OR REPLACE FUNCTION public.ies_current_role()
RETURNS text
LANGUAGE sql
STABLE
SET search_path = public
AS $$
  SELECT COALESCE(
    NULLIF((SELECT auth.jwt() -> 'app_metadata' ->> 'app_role'), ''),
    (
      SELECT p.role
      FROM public.attendance_userprofile p
      JOIN public.auth_user u ON u.id = p.user_id
      WHERE u.email = (SELECT auth.jwt() ->> 'email')
      LIMIT 1
    ),
    'ANON'
  );
$$;

-- Enable Row Level Security on all Central Student tables
ALTER TABLE public.academic_years ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.classes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.divisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.students ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_guardians ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_additional_details ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_transport ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_enrollments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_import_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_attendance ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_photo_config ENABLE ROW LEVEL SECURITY;

-- Enable Row Level Security on all School Store tables
ALTER TABLE public.store_categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_products ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_products_applicable_classes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_product_variants ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_suppliers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_purchases ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_purchase_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_stock_movements ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_book_packages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_book_package_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_sales ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_sale_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_returns ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_return_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_audit_logs ENABLE ROW LEVEL SECURITY;

-- Student Directory: Storekeepers/Accountants/Principals/Admins can read billing-level student data;
-- Teachers can read assigned divisions only; only Admins/Storekeepers can write.
DROP POLICY IF EXISTS students_select_policy ON public.students;
CREATE POLICY students_select_policy ON public.students
  FOR SELECT TO authenticated
  USING (
    (SELECT public.ies_current_role()) IN ('ADMIN', 'PRINCIPAL', 'STOREKEEPER', 'ACCOUNTANT')
    OR (
      (SELECT public.ies_current_role()) = 'TEACHER'
      AND division_id IN (
        SELECT d.id FROM public.divisions d
        JOIN public.auth_user u ON u.id = d.class_teacher_id
        WHERE u.email = (SELECT auth.jwt() ->> 'email')
      )
    )
  );

DROP POLICY IF EXISTS students_write_policy ON public.students;
CREATE POLICY students_write_policy ON public.students
  FOR ALL TO authenticated
  USING ((SELECT public.ies_current_role()) = 'ADMIN')
  WITH CHECK ((SELECT public.ies_current_role()) IN ('ADMIN', 'STOREKEEPER'));

-- Sensitive Student Additional Details: strictly restricted to ADMIN & PRINCIPAL
DROP POLICY IF EXISTS student_additional_admin_only ON public.student_additional_details;
CREATE POLICY student_additional_admin_only ON public.student_additional_details
  FOR ALL TO authenticated
  USING ((SELECT public.ies_current_role()) IN ('ADMIN', 'PRINCIPAL'))
  WITH CHECK ((SELECT public.ies_current_role()) = 'ADMIN');

-- Guardians & Transport: Admin/Principal/Storekeeper/Teacher select-scoped
DROP POLICY IF EXISTS student_guardians_policy ON public.student_guardians;
CREATE POLICY student_guardians_policy ON public.student_guardians
  FOR SELECT TO authenticated
  USING ((SELECT public.ies_current_role()) IN ('ADMIN', 'PRINCIPAL', 'STOREKEEPER', 'TEACHER'));

DROP POLICY IF EXISTS student_transport_policy ON public.student_transport;
CREATE POLICY student_transport_policy ON public.student_transport
  FOR SELECT TO authenticated
  USING ((SELECT public.ies_current_role()) IN ('ADMIN', 'PRINCIPAL'));

-- School Store policies
DROP POLICY IF EXISTS store_read_staff ON public.store_products;
CREATE POLICY store_read_staff ON public.store_products
  FOR SELECT TO authenticated
  USING ((SELECT public.ies_current_role()) IN ('ADMIN', 'STOREKEEPER', 'ACCOUNTANT', 'PRINCIPAL'));

DROP POLICY IF EXISTS store_write_admin ON public.store_products;
CREATE POLICY store_write_admin ON public.store_products
  FOR ALL TO authenticated
  USING ((SELECT public.ies_current_role()) = 'ADMIN')
  WITH CHECK ((SELECT public.ies_current_role()) = 'ADMIN');

DROP POLICY IF EXISTS store_sales_policy ON public.store_sales;
CREATE POLICY store_sales_policy ON public.store_sales
  FOR SELECT TO authenticated
  USING ((SELECT public.ies_current_role()) IN ('ADMIN', 'STOREKEEPER', 'ACCOUNTANT', 'PRINCIPAL'));

DROP POLICY IF EXISTS store_sales_insert_policy ON public.store_sales;
CREATE POLICY store_sales_insert_policy ON public.store_sales
  FOR INSERT TO authenticated
  WITH CHECK ((SELECT public.ies_current_role()) IN ('ADMIN', 'STOREKEEPER'));

DROP POLICY IF EXISTS store_payments_policy ON public.store_payments;
CREATE POLICY store_payments_policy ON public.store_payments
  FOR SELECT TO authenticated
  USING ((SELECT public.ies_current_role()) IN ('ADMIN', 'STOREKEEPER', 'ACCOUNTANT', 'PRINCIPAL'));

DROP POLICY IF EXISTS store_payments_insert_policy ON public.store_payments;
CREATE POLICY store_payments_insert_policy ON public.store_payments
  FOR INSERT TO authenticated
  WITH CHECK ((SELECT public.ies_current_role()) IN ('ADMIN', 'STOREKEEPER', 'ACCOUNTANT'));

-- Temporary Class Teacher Last Login Logs (1 row per teacher)
ALTER TABLE public.teacher_login_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS teacher_login_logs_select_policy ON public.teacher_login_logs;
CREATE POLICY teacher_login_logs_select_policy ON public.teacher_login_logs
  FOR SELECT TO authenticated
  USING (
    (SELECT public.ies_current_role()) IN ('ADMIN', 'PRINCIPAL')
    OR (
      (SELECT public.ies_current_role()) = 'TEACHER'
      AND teacher_id IN (
        SELECT u.id FROM public.auth_user u
        WHERE u.email = (SELECT auth.jwt() ->> 'email')
      )
    )
  );
