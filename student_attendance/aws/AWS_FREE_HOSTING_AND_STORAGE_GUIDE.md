# AWS Free Hosting & Free Storage Options for IES Student Attendance

## 1. Free-Tier Architecture Comparison ($0 / Month Setup)

| Layer | AWS / Cloud Service | Free Tier Allowance | Free Duration | Best Choice |
|---|---|---|---|---|
| **Mobile PWA Frontend** | **AWS Amplify Hosting** (or **S3 + CloudFront**) | 5 GB storage, 15 GB bandwidth/mo (Amplify) · 1 TB/mo CloudFront | **12 mo / Always Free** | **AWS Amplify** (connect GitHub `student_attendance/frontend`) |
| **Backend API** | **AWS Lambda + Function URL** (`backend/lambda_handler.py`) | **1,000,000 requests/month + 400,000 GB-s** | **Always Free Forever** | **AWS Lambda** (zero idle server bills) |
| **Database Option A** | **Existing Supabase Postgres** (`SA_DB_BACKEND=postgres`) | **500 MB** Postgres + Auth/Realtime | **Always Free Forever** | Best for sharing your live **606 students & 24 teachers** automatically |
| **Database Option B** | **AWS DynamoDB** (`SA_DB_BACKEND=dynamodb`) | **25 GB Storage + 25 WCU + 25 RCU** (~200M req/mo) | **Always Free Forever** | Best **100% Native AWS Free Storage** (25 GB!) |
| **Database Option C** | **AWS RDS Postgres** (`db.t3.micro`) | 20 GB storage, 750 hrs/mo | **12 months only** | Avoid after 12 months unless paid |
| **Local PC Backup + Auto-WA** | `local_pc/pc_sync_agent.py` + `whatsapp-bridge` | Unlimited local SQLite + free QR WhatsApp | **Always Free Forever** | Mirrors Cloud DB + **auto-sends parent WhatsApp on Absent/Leave** |

---

## 2. Recommended Deployment (Zero Monthly Cost)

### Step A — Deploy Backend on AWS Lambda (Always Free)
1. Install AWS SAM CLI on your PC.
2. From `student_attendance/aws/`:
   - **Using AWS DynamoDB (25 GB Always Free):**
     ```bat
     sam build -t template.yaml
     sam deploy --guided --parameter-overrides DbBackend=dynamodb
     ```
     Then run `python aws/dynamodb_setup.py` once to copy your 606 students & 24 teachers.
   - **OR using your existing Supabase Postgres (Shared Live Roster):**
     ```bat
     sam build -t template.yaml
     sam deploy --guided --parameter-overrides DbBackend=postgres DatabaseUrl="YOUR_SUPABASE_POSTGRES_URL"
     ```
3. Copy the printed `ApiFunctionUrl` (for example `https://abc123.lambda-url.ap-south-1.on.aws`).

### Step B — Host Mobile PWA on AWS Amplify Hosting (HTTPS)
1. Open **AWS Console -> AWS Amplify -> Create new app -> GitHub**.
2. Select repository `shiyas55/IES` and use build config `student_attendance/aws/amplify.yml`.
3. Add Environment Variable in Amplify:
   - `VITE_API_BASE_URL` = `https://abc123.lambda-url.ap-south-1.on.aws`
4. Deploy! Teachers open that HTTPS link on Android/iPhone Chrome/Safari and tap **Install Mobile App Icon** (`Add to Home Screen`).

### Step C — Keep Local PC Auto-Sync & Parent WhatsApp Running
Double-click `local_pc/start_pc_agent.bat` (or run `wscript.exe local_pc/start_pc_agent_hidden.vbs`):
- Keeps a full local SQLite mirror at `local_pc/student_attendance_local.db`.
- Checks every 10 seconds for any student marked **ABSENT** or **LEAVE** from mobile/AWS and **automatically sends WhatsApp messages to their parent's phone** via your paired local QR bridge (`http://127.0.0.1:8787`).
