"""Configuration loader for IES Standalone Student Attendance Mobile PWA & Local PC Sync."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
ROOT_ATTENDANCE_DIR = PROJECT_DIR.parent

try:
    from dotenv import load_dotenv

    if (PROJECT_DIR / ".env").is_file():
        load_dotenv(PROJECT_DIR / ".env")
    elif (ROOT_ATTENDANCE_DIR / ".env").is_file():
        load_dotenv(ROOT_ATTENDANCE_DIR / ".env", override=False)
except Exception:
    pass


def get_db_backend() -> str:
    """Return active backend: 'postgres', 'dynamodb', or 'sqlite'."""
    explicit = os.getenv("SA_DB_BACKEND", "").strip().lower()
    if explicit in {"postgres", "dynamodb", "sqlite"}:
        return explicit
    if os.getenv("SA_DYNAMODB_TABLE_PREFIX") and os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        return "dynamodb"
    if get_postgres_dsn():
        return "postgres"
    return "sqlite"


def get_postgres_dsn() -> str:
    return (
        os.getenv("SA_DATABASE_URL")
        or os.getenv("SUPABASE_DB_URL")
        or os.getenv("DATABASE_URL")
        or ""
    ).strip()


def get_sqlite_path() -> Path:
    raw = os.getenv("SA_LOCAL_SQLITE_PATH", "").strip()
    if raw:
        return Path(raw).expanduser()
    return PROJECT_DIR / "local_pc" / "student_attendance_local.db"


def get_auth_secret() -> str:
    return (
        os.getenv("SA_AUTH_SECRET")
        or os.getenv("DJANGO_SECRET_KEY")
        or "ies-student-attendance-change-in-production"
    )


def get_whatsapp_bridge_url() -> str:
    return (os.getenv("WHATSAPP_BRIDGE_URL") or "http://127.0.0.1:8787").strip().rstrip("/")
