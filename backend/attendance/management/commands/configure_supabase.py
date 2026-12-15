"""Configure Supabase Postgres indexes, RLS policies, and Realtime publication."""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import connections


RLS_LOCKED_TABLES = [
    "auth_user",
    "auth_group",
    "auth_permission",
    "auth_user_groups",
    "auth_user_user_permissions",
    "auth_group_permissions",
    "authtoken_token",
    "django_admin_log",
    "django_content_type",
    "django_migrations",
    "django_session",
    "attendance_userprofile",
    "attendance_whatsappconfig",
    "attendance_whatsappdeliverylog",
    "attendance_auditlog",
    "attendance_syncqueueitem",
    "attendance_synclog",
    "attendance_ignoredpunchlog",
    "attendance_attendancecorrection",
    "attendance_employee",
    "attendance_department",
    "attendance_shift",
    "attendance_device",
    "attendance_holiday",
    "attendance_leaverecord",
    "attendance_attendancepolicy",
    "attendance_attendanceruleversion",
]

# Non-PII operational / realtime signal tables safe for authenticated / realtime channels
REALTIME_SIGNAL_TABLES = [
    "attendance_attendancerecord",
    "attendance_rawpunchlog",
    "attendance_serviceheartbeat",
    "attendance_devicehealth",
]


class Command(BaseCommand):
    help = "Configure Supabase PostgreSQL indexes, RLS security, and Realtime publications."

    def handle(self, *args, **options):
        alias = "supabase" if "supabase" in connections.databases else "default"
        engine = connections.databases.get(alias, {}).get("ENGINE", "")
        if "postgresql" not in engine:
            self.stderr.write("No PostgreSQL / Supabase connection configured.")
            return

        with connections[alias].cursor() as cur:
            # 1) Ensure composite & query indexes exist
            index_stmts = [
                "CREATE INDEX IF NOT EXISTS idx_att_rec_date_status ON attendance_attendancerecord (attendance_date DESC, status_code);",
                "CREATE INDEX IF NOT EXISTS idx_att_rec_dept_date ON attendance_attendancerecord (department_id, attendance_date DESC);",
                "CREATE INDEX IF NOT EXISTS idx_raw_punch_time_desc ON attendance_rawpunchlog (punch_time DESC);",
                "CREATE INDEX IF NOT EXISTS idx_raw_punch_event_uid ON attendance_rawpunchlog (event_uid);",
                "CREATE INDEX IF NOT EXISTS idx_raw_punch_sync_status ON attendance_rawpunchlog (sync_status);",
            ]
            for stmt in index_stmts:
                cur.execute(stmt)

            # 2) Enable Row-Level Security on all public tables without breaking Django `postgres` owner
            for tbl in RLS_LOCKED_TABLES:
                cur.execute(f"ALTER TABLE IF EXISTS public.{tbl} ENABLE ROW LEVEL SECURITY;")
                cur.execute(f"DROP POLICY IF EXISTS allow_authenticated_read ON public.{tbl};")

            # For realtime signal tables: enable RLS and allow SELECT only to authenticated JWT users;
            # heartbeat/health status can also be read by authenticated/anon if Realtime ping needed.
            for tbl in REALTIME_SIGNAL_TABLES:
                cur.execute(f"ALTER TABLE IF EXISTS public.{tbl} ENABLE ROW LEVEL SECURITY;")
                cur.execute(f"DROP POLICY IF EXISTS allow_authenticated_select ON public.{tbl};")
                cur.execute(
                    f"CREATE POLICY allow_authenticated_select ON public.{tbl} "
                    f"FOR SELECT TO authenticated USING (true);"
                )

            # Restrict anon read ONLY to lightweight heartbeat & device health ping tables (no PII)
            for tbl in ["attendance_serviceheartbeat", "attendance_devicehealth"]:
                cur.execute(f"DROP POLICY IF EXISTS allow_anon_health_select ON public.{tbl};")
                cur.execute(
                    f"CREATE POLICY allow_anon_health_select ON public.{tbl} "
                    f"FOR SELECT TO anon USING (true);"
                )

            # Ensure attendance_attendancerecord emits minimal realtime change notifications
            # without exposing PII via REST anon endpoint (keep anon denied on employee/attendance tables).
            cur.execute("SELECT pubname FROM pg_publication WHERE pubname = 'supabase_realtime';")
            has_pub = cur.fetchone() is not None
            if has_pub:
                cur.execute(
                    "SELECT tablename FROM pg_publication_tables WHERE pubname = 'supabase_realtime';"
                )
                existing_pub_tables = {r[0] for r in cur.fetchall()}
                for tbl in REALTIME_SIGNAL_TABLES:
                    if tbl not in existing_pub_tables:
                        cur.execute(f"ALTER PUBLICATION supabase_realtime ADD TABLE public.{tbl};")
                cur.execute(
                    "ALTER TABLE IF EXISTS public.attendance_attendancerecord REPLICA IDENTITY FULL;"
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Configured Supabase indexes, RLS on {len(RLS_LOCKED_TABLES) + len(REALTIME_SIGNAL_TABLES)} tables, and Realtime publication ({alias})."
            )
        )
