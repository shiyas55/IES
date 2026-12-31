# IES Student Attendance — Mobile PWA & Local Auto-WhatsApp System

Standalone mobile-first student attendance project located at `student_attendance/`.

## Features
- **Teacher Mobile PWA (`frontend/`)**:
  - Class teachers log in (`kga`, `lkgb`, `1a`..`10a`, or `admin`) and land straight on **Today's Class Attendance**.
  - Locked no-zoom mobile viewport, thumb-sized **`Present`**, **`Absent`**, **`Leave`** buttons with optional Leave reason.
  - **Instant Live Save**: Every tap saves immediately to Cloud DB (PostgreSQL or AWS DynamoDB) with offline queue retry if signal drops.
  - Lifetime login persistence + Installable PWA home-screen app icon.
- **AWS Free Tier Ready (`aws/`, `backend/`)**:
  - Zero-bloat Python API runs both locally (`0.0.0.0:8770`) and serverless on **AWS Lambda** (`lambda_handler.py` + `aws/template.yaml`).
  - Supports **AWS DynamoDB (25 GB Always Free)**, **Supabase Postgres (500 MB Free)**, or **Local SQLite**.
- **School PC Full Local Backup & Auto Parent WhatsApp (`local_pc/`)**:
  - Mirrors Cloud DB to `local_pc/student_attendance_local.db`.
  - Automatically sends WhatsApp notifications to parents via your local QR Bridge (`http://127.0.0.1:8787`) whenever a teacher marks a student **ABSENT** or **LEAVE**.

See [AWS_FREE_HOSTING_AND_STORAGE_GUIDE.md](aws/AWS_FREE_HOSTING_AND_STORAGE_GUIDE.md) for free-tier cloud setup.
