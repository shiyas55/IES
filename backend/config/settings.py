"""Django settings for Irshad English School Smart Attendance Automation."""

from __future__ import annotations

import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")

SECRET_KEY = os.getenv(
    "DJANGO_SECRET_KEY",
    "dev-local-only-change-in-env-ies-melattur-attendance-key",
)

DEBUG = os.getenv("DJANGO_DEBUG", "True").lower() in ("1", "true", "yes")

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,.vercel.app,*").split(",")
    if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework.authtoken",
    "attendance",
    "students",
    "store",
    "campus",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [FRONTEND_DIST_DIR] if FRONTEND_DIST_DIR.exists() else [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DB_ENGINE = os.getenv("DB_ENGINE", "sqlite").lower()
LOCAL_SQLITE_PRIMARY = os.getenv("LOCAL_SQLITE_PRIMARY", "False").lower() in ("1", "true", "yes") and not os.getenv("VERCEL")
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL", "").strip()
if not SUPABASE_DB_URL and DATABASE_URL and "supabase" in DATABASE_URL:
    SUPABASE_DB_URL = DATABASE_URL

if not LOCAL_SQLITE_PRIMARY and DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=0 if os.getenv("VERCEL") else 600,
            ssl_require=os.getenv("DB_SSL_REQUIRE", "True").lower() in ("1", "true", "yes"),
        )
    }
elif not LOCAL_SQLITE_PRIMARY and DB_ENGINE == "postgresql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB", "postgres"),
            "USER": os.getenv("POSTGRES_USER", "postgres"),
            "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
            "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1"),
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
            "OPTIONS": {
                "sslmode": os.getenv("POSTGRES_SSLMODE", "require"),
            },
        }
    }
else:
    sqlite_rel = os.getenv("SQLITE_PATH", "backend/db.sqlite3")
    sqlite_path = Path(sqlite_rel)
    if not sqlite_path.is_absolute():
        sqlite_path = PROJECT_ROOT / sqlite_path
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(sqlite_path),
            "OPTIONS": {
                "timeout": 20,
            },
        }
    }

if SUPABASE_DB_URL and DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    DATABASES["supabase"] = dj_database_url.parse(
        SUPABASE_DB_URL,
        conn_max_age=120,
        ssl_require=os.getenv("DB_SSL_REQUIRE", "True").lower() in ("1", "true", "yes"),
    )

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/assets/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [FRONTEND_DIST_DIR / "assets"] if (FRONTEND_DIST_DIR / "assets").exists() else []

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8765,http://localhost:8765",
    ).split(",")
    if origin.strip()
]
CORS_ALLOWED_ORIGIN_REGEXES = [
    r"^http://192\.168\.\d+\.\d+(:\d+)?$",
    r"^http://10\.\d+\.\d+\.\d+(:\d+)?$",
    r"^http://172\.(1[6-9]|2\d|3[01])\.\d+\.\d+(:\d+)?$",
    r"^http://[a-zA-Z0-9-]+\.local(:\d+)?$",
    r"^http://[a-zA-Z0-9-]+(:\d+)?$",
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
CORS_ALLOW_CREDENTIALS = True

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 200,
    "URL_FORMAT_OVERRIDE": None,
}

# Security headers for local deployment
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False
X_FRAME_OPTIONS = "SAMEORIGIN"

# Smart Office & eSSL Biometric integration defaults
SMARTOFFICE_MDB_PATH = os.getenv(
    "SMARTOFFICE_MDB_PATH",
    r"C:\Program Files (x86)\SmartOffice\Smart Office Suite\SmartOffice.mdb",
)
SMARTOFFICE_SYNC_INTERVAL_SECONDS = int(os.getenv("SMARTOFFICE_SYNC_INTERVAL_SECONDS", "30"))
ESSL_DEVICE_IP = os.getenv("ESSL_DEVICE_IP", "192.168.1.22")
ESSL_DEVICE_PORT = int(os.getenv("ESSL_DEVICE_PORT", "4370"))
ESSL_DEVICE_SERIAL = os.getenv("ESSL_DEVICE_SERIAL", "JNP2240200879")
GJSCHOOL_SYNC_ENABLED = os.getenv("GJSCHOOL_SYNC_ENABLED", "False").lower() in ("1", "true", "yes")
GJSCHOOL_SQL_SERVER = os.getenv("GJSCHOOL_SQL_SERVER", r"192.168.1.140,49721").strip()
GJSCHOOL_SQL_DATABASE = os.getenv("GJSCHOOL_SQL_DATABASE", "SCHOOL2627").strip()
GJSCHOOL_SQL_USER = os.getenv("GJSCHOOL_SQL_USER", "").strip()
GJSCHOOL_SQL_PASSWORD = os.getenv("GJSCHOOL_SQL_PASSWORD", "")
GJSCHOOL_PHOTOS_DIR = os.getenv(
    "GJSCHOOL_PHOTOS_DIR",
    r"\\Office2\d\GJSOFTWARES\GJSCHOOL\DATA\linkedFiles",
).strip()
GJSCHOOL_SYNC_INTERVAL_MINUTES = int(os.getenv("GJSCHOOL_SYNC_INTERVAL_MINUTES", "10"))
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://omvzeiixpzexlivmukph.supabase.co").strip()
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "").strip()

# WhatsApp Cloud API defaults (never hardcode secrets)
WHATSAPP_API_VERSION = os.getenv("WHATSAPP_API_VERSION", "v21.0")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")

# Application logging (console-only on read-only serverless platforms like Vercel)
_handlers = {
    "console": {
        "level": "INFO",
        "class": "logging.StreamHandler",
        "formatter": "standard",
    },
}
_root_handlers = ["console"]
if not os.getenv("VERCEL"):
    try:
        LOGS_DIR = BASE_DIR / "logs"
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        _handlers["file"] = {
            "level": "INFO",
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOGS_DIR / "attendance_app.log"),
            "maxBytes": 3 * 1024 * 1024,
            "backupCount": 5,
            "formatter": "standard",
        }
        _root_handlers.append("file")
    except OSError:
        pass

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "[{asctime}] {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": _handlers,
    "root": {
        "handlers": _root_handlers,
        "level": "INFO",
    },
}
