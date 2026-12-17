# IES School Store & Central Student Database Deployment Guide

## 1. Apply Database Migrations (Supabase PostgreSQL)

Ensure `.env` (or Vercel environment variables) has `DATABASE_URL` pointing to your Supabase PostgreSQL instance (`DB_SSL_REQUIRE=True`), then run:

```bash
.venv/bin/python backend/manage.py migrate
```

To enable PostgreSQL Row Level Security (RLS) policies on the new `students` and `store_*` tables for direct Supabase client queries, execute [supabase_students_store_rls.sql](file:///Users/shiyasahmad/Documents/IES/backend/sql/supabase_students_store_rls.sql) in the **Supabase SQL Editor**.

## 2. Import the 606 Student Records (`Dec 07 - students data - Data.csv`)

> Keep the CSV file outside the Git repository and outside `frontend/public/` so student data is never publicly exposed.

### Option A — Via Web UI
1. Sign in as **Administrator**.
2. Switch to the **Students** portal (`/students`).
3. Click **Import CSV (41 Cols)**, select `Dec 07 - students data - Data.csv`, set Academic Year (`2026-27`), click **Preview & Validate**, verify classes (`Std-LKG` → `LKG`, `Std-I`..`Std-X` → `Class 1`..`Class 10`) and counts, then click **Confirm & Import**.

### Option B — Via CLI
```bash
.venv/bin/python backend/manage.py import_students_csv "/path/to/Dec 07 - students data - Data.csv" --year 2026-27
```

## 3. Shared Local WhatsApp Bridge & Offline Queue

- The School Store and Student Attendance modules reuse the existing `whatsapp-bridge/index.js` session (`http://127.0.0.1:8787`) and the shared `WhatsAppDeliveryLog` table in Supabase PostgreSQL.
- No second QR pairing is needed.
- When bills or payment confirmations are created from Vercel (or while the school PC is switched off), messages are saved with `status = 'QUEUED'` and idempotency keys.
- When the school PC's background worker (`manage.py run_sync_worker`) is running and the bridge is connected, `flush_queued_whatsapp_messages()` automatically delivers queued messages and updates logs (`SENT` / `FAILED`).

## 4. Receipt Printing & User Roles

- Configure School Name, Logo URL, Contact, Footer, and default printer format (`58MM` thermal, `80MM` thermal, or `A4`) under **School Store → Settings** (`/store/settings`).
- Create Storekeeper, Accountant, Class Teacher, Principal, or Report Viewer accounts under **Staff → Settings** (`/settings`).

## 5. Build Frontend & Deploy to Vercel

```bash
npm --prefix frontend run build
```

All new routes (`/store`, `/store/billing`, `/store/products`, `/store/inventory`, `/store/sales`, `/store/payments`, `/store/reports`, `/store/settings`, `/students`, `/student-attendance`) are automatically routed to the SPA via `vercel.json`.
