# Irshad English School — Smart Attendance Automation

A local-first School Attendance Management System built for **Irshad English School, Melattur**, integrating safely in **read-only snapshot mode** with the existing **eSSL Smart Office Suite 20.61** (`SmartOffice.mdb`) and `DailyAttendance_DetailedReport.xls` exports without interrupting or modifying Smart Office Suite.

---

## Architecture

- **Backend:** Python 3.14, Django, Django REST Framework, SQLite (`backend/db.sqlite3`, PostgreSQL-upgradeable via `.env`)
- **Frontend:** React, Vite, Tailwind CSS, Recharts (production bundle served directly by Django on `http://127.0.0.1:8765/`)
- **Read-Only Integration:** Shared-read snapshot copy of `C:\Program Files (x86)\SmartOffice\Smart Office Suite\SmartOffice.mdb` queried via `Microsoft.ACE.OLEDB.16.0` (`Mode=Read;`)
- **Excel Importer:** Supports both Smart Office legacy `.xls` (`xlrd`) and `.xlsx` (`openpyxl`)
- **Exports:** OpenPyXL (`.xlsx`), ReportLab (`.pdf`), and CSV (`.csv`)
- **WhatsApp Automation:** Official Meta WhatsApp Business Cloud API (disabled by default until configured and enabled by an administrator)

---

## Quick Start on This Windows PC

1. **Create `.env` from `.env.example`** (if not already present) and set a strong `DJANGO_SECRET_KEY` and `ADMIN_INITIAL_PASSWORD` (or run `seed_admin` interactively):
   ```bat
   setup_windows.bat
   ```
2. **Start the application & background sync worker (hidden, no terminal windows):**
   - Double-click **IES Attendance** on your Desktop, or run:
   ```bat
   start_application.bat
   ```
   This starts silently in the background via `pythonw.exe` + `service_runner.py` (with zero visible terminal windows):
   - Django web server & dashboard at `http://127.0.0.1:8765/` (`backend\logs\server.log`)
   - Background sync worker (`backend\logs\worker.log`) polling SmartOffice every 3 minutes (configurable 1–5 minutes in Settings)
   - Opens the portal as a standalone PWA app window
3. **Windows Auto-Start (Hidden on PC Boot/Login):**
   - [create_desktop_shortcut.bat](create_desktop_shortcut.bat) automatically installs `IES Attendance AutoStart.lnk` into your Windows Startup folder (`shell:startup`), launching `start_hidden.vbs` completely hidden whenever Windows signs in.
3. **Stop services:**
   ```bat
   stop_application.bat
   ```
4. **Backup the application database safely:**
   ```bat
   backup_database.bat
   ```

---

## Windows Startup & Restart Recovery

To auto-start the portal and sync worker whenever Windows restarts:

1. Press `Win + R`, type `taskschd.msc`, and press Enter.
2. Click **Create Task...**
   - **Name:** `IES Smart Attendance Automation`
   - **Security options:** Run whether user is logged on or not (or Run only when user is logged on).
   - **Trigger:** `At startup` (delay 30 seconds so Smart Office / network initialize first).
   - **Action:** Start a program → `cmd.exe` with arguments:
     `/c "c:\Users\irsha\OneDrive\Documents\attendance\start_application.bat"`
   - **Settings:** Uncheck "Stop the task if it runs longer than 3 days"; check "If the task fails, restart every 1 minute".
3. Alternatively, place a shortcut to `start_application.bat` inside `shell:startup`.
4. All sync operations are idempotent (`(employee, attendance_date)` and `(user_code, punch_time, device)` unique constraints), so unexpected restarts never duplicate records.

---

## WhatsApp Business Cloud API Setup

1. Create a Meta App with WhatsApp Business Cloud API enabled and obtain your **Phone Number ID** and **Permanent Access Token**.
2. Either store `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_ACCESS_TOKEN` in `.env`, or enter them in **WhatsApp Automation** in the dashboard.
3. Add authorized Principal / Administrator recipient phone numbers (with country code, e.g., `9198XXXXXXXX`), verify the preview, send a test message, and toggle **Enable Daily Automation**.

---

## Important Safety Guarantees

- **Smart Office Suite 20.61 is never modified, stopped, or locked.**
- All reads from `SmartOffice.mdb` happen against a temporary shared-read snapshot copy (`Mode=Read`).
- Original `AttendanceLogs` status codes (`P`, `A`, `½P`, `WO`, `WOP`, `½P(WO)`) are preserved as the source of truth unless an administrator explicitly overrides a record with an audit-logged reason.
- **Upgrading to PostgreSQL:** Set `DB_ENGINE=postgresql` and `POSTGRES_*` variables in `.env`, then run `python backend\manage.py migrate`.

---

## Key Documentation

- [DATABASE_INSPECTION_REPORT.md](DATABASE_INSPECTION_REPORT.md) — Phase 1 environment & schema discovery
- [DATA_VALIDATION_REPORT.md](DATA_VALIDATION_REPORT.md) — Phase 2 cross-source parity validation
