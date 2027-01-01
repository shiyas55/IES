-- Standalone IES Student Attendance Supabase Schema (with strict RLS enabled)

CREATE TABLE IF NOT EXISTS public.auth_user (
    id integer PRIMARY KEY,
    username varchar(150) UNIQUE NOT NULL,
    password varchar(255) NOT NULL,
    first_name varchar(150) NOT NULL DEFAULT '',
    last_name varchar(150) NOT NULL DEFAULT '',
    email varchar(254) NOT NULL DEFAULT '',
    is_superuser boolean NOT NULL DEFAULT false,
    is_active boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS public.attendance_userprofile (
    id bigserial PRIMARY KEY,
    user_id integer UNIQUE NOT NULL REFERENCES public.auth_user(id) ON DELETE CASCADE,
    role varchar(32) NOT NULL DEFAULT 'TEACHER',
    phone_number varchar(32) NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS public.classes (
    id uuid PRIMARY KEY,
    name varchar(40) UNIQUE NOT NULL,
    code varchar(40) NOT NULL DEFAULT '',
    display_order integer NOT NULL DEFAULT 0,
    is_active boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS public.divisions (
    id uuid PRIMARY KEY,
    school_class_id uuid NOT NULL REFERENCES public.classes(id) ON DELETE CASCADE,
    name varchar(24) NOT NULL,
    class_teacher_id integer REFERENCES public.auth_user(id) ON DELETE SET NULL,
    is_active boolean NOT NULL DEFAULT true,
    CONSTRAINT uniq_division_class_name UNIQUE (school_class_id, name)
);

CREATE TABLE IF NOT EXISTS public.students (
    id uuid PRIMARY KEY,
    admission_number varchar(64) UNIQUE NOT NULL,
    full_name varchar(200) NOT NULL,
    roll_number varchar(32) NOT NULL DEFAULT '',
    current_class_id uuid REFERENCES public.classes(id) ON DELETE RESTRICT,
    division_id uuid REFERENCES public.divisions(id) ON DELETE SET NULL,
    whatsapp_number varchar(32) NOT NULL DEFAULT '',
    status varchar(20) NOT NULL DEFAULT 'ACTIVE',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.student_guardians (
    id uuid PRIMARY KEY,
    student_id uuid UNIQUE NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
    fathers_name varchar(200) NOT NULL DEFAULT '',
    father_mobile varchar(32) NOT NULL DEFAULT '',
    mothers_name varchar(200) NOT NULL DEFAULT '',
    mother_mobile varchar(32) NOT NULL DEFAULT '',
    guardian_mobile_no varchar(32) NOT NULL DEFAULT '',
    phone varchar(32) NOT NULL DEFAULT '',
    present_guardian varchar(200) NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.student_attendance (
    id uuid PRIMARY KEY,
    student_id uuid NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
    attendance_date date NOT NULL,
    school_class_id uuid REFERENCES public.classes(id) ON DELETE SET NULL,
    division_id uuid REFERENCES public.divisions(id) ON DELETE SET NULL,
    status varchar(16) NOT NULL DEFAULT 'PRESENT',
    remarks varchar(255) NOT NULL DEFAULT '',
    marked_by_id integer REFERENCES public.auth_user(id) ON DELETE SET NULL,
    marked_by_username varchar(150) NOT NULL DEFAULT '',
    whatsapp_queued boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uniq_student_attendance_date UNIQUE (student_id, attendance_date)
);

CREATE TABLE IF NOT EXISTS public.teacher_login_logs (
    id uuid PRIMARY KEY,
    teacher_id integer NOT NULL REFERENCES public.auth_user(id) ON DELETE CASCADE,
    username varchar(150) NOT NULL,
    teacher_name varchar(150) NOT NULL DEFAULT '',
    class_label varchar(120) NOT NULL DEFAULT '',
    portal varchar(32) NOT NULL DEFAULT 'TEACHER',
    status varchar(32) NOT NULL DEFAULT 'LOGGED_IN',
    device_label varchar(120) NOT NULL DEFAULT '',
    ip_address varchar(64) NOT NULL DEFAULT '',
    source varchar(32) NOT NULL DEFAULT 'VERCEL_CLOUD',
    logged_in_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_sa_students_div ON public.students(division_id);
CREATE INDEX IF NOT EXISTS idx_sa_students_status ON public.students(status);
CREATE INDEX IF NOT EXISTS idx_sa_att_date_div ON public.student_attendance(attendance_date, division_id);
CREATE INDEX IF NOT EXISTS idx_sa_att_status_date ON public.student_attendance(status, attendance_date);
CREATE INDEX IF NOT EXISTS idx_teacher_login_logs_username ON public.teacher_login_logs(username);

ALTER TABLE public.auth_user ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.attendance_userprofile ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.classes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.divisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.students ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_guardians ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_attendance ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.teacher_login_logs ENABLE ROW LEVEL SECURITY;

