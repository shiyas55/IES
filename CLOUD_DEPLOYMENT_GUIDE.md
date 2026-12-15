# Cloud Deployment & Anywhere-Access Guide (Supabase + Backend + Frontend)

This guide explains how to access the **Irshad English School Smart Attendance Portal** from anywhere (Principal's phone, home PC, or browser) using **Supabase PostgreSQL** as the central cloud database.

---

## Architecture: How Local Biometric + Cloud Work Together

Because the eSSL `Principal Room` device (`192.168.1.22`) and `SmartOffice.mdb` live on the **school's local Windows computer**, a cloud server cannot read `SmartOffice.mdb` directly. Instead, both the school PC and the cloud portal share the same **Supabase PostgreSQL** database:

```
[eSSL Device 192.168.1.22]
        │  (TCP/IP LAN)
        ▼
[Smart Office Suite 20.61] ──► SmartOffice.mdb (untouched)
                                       │
                                       ▼ (Read-Only Snapshot every 3 min, hidden)
                        [School PC: run_sync_worker]
                                       │
                                       ▼ (SSL PostgreSQL connection)
                      ┌────────────────────────────────┐
                      │   Supabase PostgreSQL (Cloud)  │
                      └────────────────────────────────┘
                                       ▲
                                       │
                  ┌────────────────────┴────────────────────┐
                  │  Cloud Backend (Render / Railway)       │
                  │  + React PWA Frontend (Render / Vercel) │
                  └─────────────────────────────────────────┘
                                       ▲
                                       │ HTTPS (Anywhere on Mobile / PC)
                          [Principal / Admin Browser]
```

---

## Step 1: Create the Cloud Database on Supabase

1. Sign in to [Supabase](https://supabase.com/) and create a new project (e.g., `ies-attendance`).
2. Open **Project Settings → Database → Connection string** and copy the **Session pooler** (IPv4-compatible) URI:
   ```text
   postgresql://postgres.<project-ref>:<YOUR_DB_PASSWORD>@aws-0-<region>.pooler.supabase.com:5432/postgres
   ```
   *(Use the **Session Pooler** port `5432` or Direct IPv4/Transaction Pooler as provided in your Supabase dashboard.)*

---

## Step 2: Connect the School Windows PC to Supabase

On the school computer, edit `.env` (copied from `.env.example`):

```ini
DJANGO_SECRET_KEY=<generate-a-long-random-string>
DJANGO_DEBUG=False
DATABASE_URL=postgresql://postgres.<project-ref>:<YOUR_DB_PASSWORD>@aws-0-<region>.pooler.supabase.com:5432/postgres
DB_SSL_REQUIRE=True
SMARTOFFICE_MDB_PATH=C:\Program Files (x86)\SmartOffice\Smart Office Suite\SmartOffice.mdb
```

Then run in the project folder:
```bat
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe backend\manage.py migrate
.venv\Scripts\python.exe backend\manage.py seed_admin
.venv\Scripts\python.exe backend\manage.py sync_smartoffice --full-history
```

From now on, your hidden Windows startup service (`start_hidden.vbs`) will automatically push new SmartOffice attendance & raw punches to Supabase every 1–5 minutes.

---

## Step 3: Deploy the Backend + Frontend to the Cloud

### Option A — Single-Service Deployment on Render (Recommended, Easiest)

The repository already includes [render.yaml](render.yaml) and [Procfile](Procfile), which build the React PWA (`frontend/dist`) and serve both API + PWA from Django + WhiteNoise + Gunicorn:

1. Push this repository to a **private** GitHub repository (make sure `.env` and `backend/db.sqlite3` stay excluded via `.gitignore`).
2. In **Render**, choose **New → Blueprint** (or **Web Service**) and connect your repository.
3. Set the environment variables in Render:
   - `DATABASE_URL` = your Supabase PostgreSQL URI
   - `DB_SSL_REQUIRE` = `True`
   - `DJANGO_DEBUG` = `False`
   - `DJANGO_ALLOWED_HOSTS` = `<your-app>.onrender.com`
   - `DJANGO_SECRET_KEY` = generated strong random key
4. Once deployed, open `https://<your-app>.onrender.com/` from any phone or computer and sign in with the admin account you created in Step 2!

---

### Option B — Split Hosting (Backend on Render/Railway + Frontend on Vercel)

If you want the React PWA hosted separately on **Vercel**:

1. **Backend (Render / Railway):**
   - Deploy `backend/` using `requirements-cloud.txt` and `Procfile`.
   - Add environment variables:
     - `DATABASE_URL=<your-supabase-uri>`
     - `CORS_ALLOWED_ORIGINS=https://your-site.vercel.app`
     - `CSRF_TRUSTED_ORIGINS=https://your-api.onrender.com,https://your-site.vercel.app`
2. **Frontend (Vercel):**
   - Set **Root Directory** to `frontend`.
   - Framework Preset: **Vite** (`npm run build`, output `dist`, SPA rewrites already configured in [frontend/vercel.json](frontend/vercel.json)).
   - Add Vercel Environment Variable:
     - `VITE_API_BASE_URL=https://your-api.onrender.com`
   - Deploy!

---

## Step 4: Install as a Mobile/Desktop PWA Anywhere

Once hosted over HTTPS (`onrender.com` or `vercel.app`):
- **Android (Chrome):** Open the URL → Tap **Add to Home screen / Install app**.
- **iPhone (Safari):** Open the URL → Tap **Share → Add to Home Screen**.
- **Windows/Mac (Edge/Chrome):** Click the **Install App** icon in the address bar.
