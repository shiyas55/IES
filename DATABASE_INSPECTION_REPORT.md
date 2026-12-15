# Database & Environment Inspection Report

**School:** Irshad English School, Melattur  
**System Inspected:** eSSL Smart Office Suite 20.61 (Windows Local Installation)  
**Inspection Mode:** Strict Read-Only (via shadow snapshot copy; zero modifications to Smart Office files or database)

---

## 1. Environment Inspection Summary

| Item | Discovered Value |
| :--- | :--- |
| **Installation Directory** | `C:\Program Files (x86)\SmartOffice\Smart Office Suite\` |
| **Main Executable** | `Smart Office suite.exe` (36,434,432 bytes; FileDescription: `eTimeMate`, FileVersion: `1.0.0.0`) |
| **Reported App Version** | `Smart Office Suite 20.61` (confirmed in `SmartOfficeApplicationLogs\Log.txt` and `MasterSettings.Version`) |
| **Data Collector Executable** | `SmartOfficeNonPushDataCollector.exe` (279,552 bytes; FileDescription: `WindowsService1`) |
| **Payroll Executable** | `SmartOfficePayroll.exe` (20,525,056 bytes) |
| **Start Menu Shortcut** | `C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Smart Office Suite\Smart Office suite.lnk` |
| **Configuration Files** | `DatabaseSettings.txt`, `Smart Office suite.exe.config`, `SmartOfficeNonPushDataCollector.exe.config`, `SmartOfficePayroll.exe.config` |
| **Log Directories** | `SmartOfficeApplicationLogs\`, `SmartOfficeDataCollectorLogs\`, `TaskManagerLogs\`, `SMSServiceLogs\` |
| **Report / Export Directories** | `Reports\` (55 `.rdlc` templates), `HRReport\`, `CSV File Formats\`, `DecryptedAttFile\` |
| **Runtime Dependencies Present** | Python `3.14.7` (64-bit, `pip 26.2.1` only), `Microsoft.ACE.OLEDB.16.0` / `12.0` (64-bit), `Microsoft.Jet.OLEDB.4.0` (32-bit), Microsoft Access ODBC Drivers (32-bit & 64-bit) |
| **Missing Dependencies Noted** | **Node.js / npm** is not installed on this computer (needed to build the Vite + React frontend); Python packages (`django`, `djangorestframework`, `openpyxl`, `reportlab`, etc.) are not yet installed |

### Services, Collector & Data Download Behavior
- `DatabaseSettings.txt` specifies `MS Access` on line 1.
- `SmartOfficeNonPushDataCollector.exe.config` has `IsCollectAndExportDeviceLogs=false`, `IsExportLogs=false`, and `IsFTPUpload=false`.
- `MasterSettings.IsUsePushDataCollectorService` is `False`, `Devices.IsRealTime` is `False`, and `DeviceSettings.IsAutoDownLoading` is `0`.
- `SmartOffice.ldb` (`15/Dec/2026 9:14:23 AM`) is actively present alongside `SmartOffice.mdb` (`15/Dec/2026 9:15:08 AM`), confirming the desktop application is actively using the local Access database.
- *Note:* Direct Service Control Manager inspection (`Get-Service`) was blocked inside the restricted inspection sandbox (`Cannot open Service Control Manager`). We will inspect/verify Windows startup/service state safely if needed during deployment without stopping or modifying any Smart Office services.

---

## 2. Database Engine & Location

- **Database Engine:** Microsoft Access (`.mdb`, Jet 4.0 / ACE compatible)
- **Active Database File:** `C:\Program Files (x86)\SmartOffice\Smart Office Suite\SmartOffice.mdb` (13,049,856 bytes)
- **Lock File Observed:** `C:\Program Files (x86)\SmartOffice\Smart Office Suite\SmartOffice.ldb` (64 bytes)
- **Legacy / Unused File:** `SmartOfficePayrollDb.mdb` (4,587,520 bytes, last modified `25/Apr/2018`, unused)
- **Credentials:** No database password is required to open `SmartOffice.mdb` via ACE/Jet OLEDB. No passwords or secrets are recorded in this report.

### Safe Read-Only Access Findings
1. Opening `C:\Program Files (x86)\SmartOffice\Smart Office Suite\SmartOffice.mdb` directly with OLEDB raises `"Could not lock file."` when the caller lacks write access to `Program Files (x86)` or when Jet/ACE attempts to update the `.ldb` lock file while Smart Office Suite is running.
2. Opening via ODBC `ReadOnly=1` inside the sandbox raises `Unable to open registry key Temporary (volatile) Ace DSN`.
3. **Verified Safe Read-Only Method:** Copy `SmartOffice.mdb` (13 MB, `<0.1s`) using shared read stream (`FileShare.ReadWrite`) to a private snapshot file in our application's temp/sync directory, then open the snapshot using `Microsoft.ACE.OLEDB.16.0` with `Mode=Read;`. This guarantees:
   - Zero lock contention with Smart Office Suite
   - Zero writes inside `C:\Program Files (x86)\SmartOffice\`
   - Complete read-only safety for original punch and attendance records

---

## 3. Database Schema & Key Tables

`SmartOffice.mdb` contains 300+ tables (including HR and payroll `PRoll_*` modules). The core attendance, organization, device, and shift tables are documented below.

### 3.1 `Companies` (1 row)
| Field | Type | Observed Value |
| :--- | :--- | :--- |
| `CompanyId` (PK) | Int32 | `1` |
| `CompanyFName` | String(50) | `Irshad English School Melattur` |
| `CompanySName` | String(50) | `IES Melattur` |
| `RecordStatus` | Int32 | `1` |

### 3.2 `Departments` (2 rows)
| Field | Type | Observed Rows |
| :--- | :--- | :--- |
| `DepartmentId` (PK) | Int32 | `1`, `2` |
| `DepartmentFName` | String(50) | `Teaching`, `Non Teaching` |
| `DepartmentSName` | String(50) | `Teaching`, `Non Teaching` |
| `RecordStatus` | Int32 | `1`, `1` |

### 3.3 `Employees` (85 rows total: 41 active, 44 soft-deleted)
- **Active (`RecordStatus = 1`):** 41 staff (`37` in `Teaching`, `4` in `Non Teaching`, all `Status = 'Working'`).
- **Inactive/Deleted (`RecordStatus = 0`):** 44 legacy rows (`Del_1` .. `Del_*`). Must filter `RecordStatus = 1` when syncing active staff.
- **Key Columns:**
  - `EmployeeId` (Int32, PK)
  - `EmployeeCode` (String(50), indexed `IX_EmployeeCode`) — matches report `Employee Code` (e.g., `1`..`41`)
  - `EmployeeCodeInDevice` (String(50)) — maps to `DeviceLogs_MM_YYYY.UserId`
  - `EmployeeName` (String(50))
  - `DepartmentId` (Int32) → `Departments.DepartmentId`
  - `CompanyId` (Int32) → `Companies.CompanyId`
  - `CategoryId` (Int32) → `Categories.CategoryId`
  - `Designation` (String(255)), `EmployementType` (String(255)), `Gender` (String(255))
  - `DOJ` (DateTime), `DOR` (DateTime), `Status` (String(255)), `RecordStatus` (Int32)

### 3.4 `Devices` (6 rows)
Rows `1`–`5` are Smart Office virtual devices (`Leave Device`, `Special Off Device`, `Absent Device`, `System Entry (SE)`, `ManualEntry(Att)`).  
Row `6` is the physical biometric terminal:
- `DeviceId`: `6`
- `DeviceFName` / `DeviceSName`: `Principal Room`
- `SerialNumber`: `JNP2240200879`
- `ConnectionType`: `Tcp\IP`
- `IpAddress`: `192.168.1.22`
- `DeviceDirection`: `Alternate In\Out Device`
- `DeviceType`: `Attendance`
- `IsRealTime`: `False`
- `LastLogDownloadDate`: `14/Dec/2026 2:06:33 PM`

### 3.5 `Shifts` (5 rows) & `Categories` (1 row)
- **`Shifts`:**
  - `ShiftId=1`: `Week Off` (`WO`), `00:00–00:00`
  - `ShiftId=2`: `Regular Shift` (`RS`), `08:00–19:30`
  - `ShiftId=3`: `NotAvailable` (`NA`), `00:00–00:00` (assigned when employee is absent)
  - `ShiftId=4`: `PublicHoliday` (`HO`), `00:00–00:00`
  - `ShiftId=5`: `GeneralShift` (`GS`), `09:00–18:30`, `ShiftDuration=555` mins (currently used for present staff)
- **`Categories` (`CategoryId=1`, `DefaultCategory`):**
  - `GraceTimeForLateComing`: `10` mins
  - `GracetimeForEarlyGoing`: `20` mins
  - `WeeklyOff1Day`: `Saturday`, `WeeklyOff2Day`: `Sunday`
  - `ForSinglePunch`: `In punch + 1 mins` (Smart Office inserts a synthetic `System Entry (SE)` out-time `+1` min after single punch, e.g., `08:28:41` → `08:29:41(SE)`, `Duration = 1` min, `StatusCode = ½P`)
  - `TotalDurationFormula`: `OutTime- InTime`
  - `CHalfForLessDMins`: `2`, `CAbsentDisLessThanMins`: `1` (explains why `Duration = 1` min from single punch is marked `½P`!)

### 3.6 Raw Punch Tables: `DeviceLogs_<M>_<YYYY>`
- The base table `DeviceLogs` has `0` rows; Smart Office partitions raw biometric punches into monthly tables named `DeviceLogs_<M>_<YYYY>` (observed from `DeviceLogs_10_2024` through `DeviceLogs_12_2026`; e.g., `DeviceLogs_11_2026` has `1,065` rows, `DeviceLogs_12_2026` has `549` rows).
- **Schema (`DeviceLogs_12_2026`):**
  - `DeviceLogId` (Int32, PK)
  - `DeviceId` (Double) → `Devices.DeviceId`
  - `UserId` (String(50)) — matches `Employees.EmployeeCodeInDevice`
  - `LogDate` (DateTime) — original device punch timestamp
  - `Direction` (String(100)) — recorded as `'in'` by the `Alternate In\Out Device`
  - `AttDirection` (String(50)), `StatusCode` (String(50)), `VerificationMode` (String(50)), `DownloadDate` (DateTime)
  - Unique Index: `UIX_UserIdLogDate` on `(UserId, LogDate, IsApproved, DeviceId)`

### 3.7 Daily Calculated Attendance: `AttendanceLogs` (1,576 rows; `22/Dec/2025` to `14/Dec/2026`)
- **Key Columns:**
  - `AttendanceLogId` (Int32, PK)
  - `AttendanceDate` (DateTime), `EmployeeId` (Int32) → `Employees.EmployeeId` (Indexed `UIX_EmpIdAttDate`)
  - `ShiftId` (Int32) → `Shifts.ShiftId`
  - `InTime` (String), `OutTime` (String; may contain `(SE)` suffix), `InDeviceId` (Int32), `OutDeviceId` (Int32)
  - `Duration` (Double, minutes), `TotalDuration` (Double, minutes), `LateBy` (Int32, minutes), `EarlyBy` (Int32, minutes), `OverTime` (Int32, minutes)
  - `Present` (Double), `Absent` (Double)
  - `Status`, `StatusCode`, `DetailedStatus`, `DetailedStatusCode`
  - `PunchRecords` (String, e.g., `08:05:13(in),14:02:50(out),`)
  - `MissedInPunch` (Boolean), `MissedOutPunch` (Boolean), `IsOnLeave` (Boolean), `LeaveType` (String), `WeeklyOff` (Int32), `Holiday` (Int32)
- **Observed Distinct Status Values (all 1,576 rows):**
  - `P` (`Present`) — 398
  - `A` (`Absent` / `Did not come`) — 490
  - `½P` (`1/2Present` / `Half Present Less Work Duration`) — 267
  - `WO` (`On WeeklyOff`) — 365
  - `WOP` (`Present On WeeklyOff`) — 33
  - `½P(WO)` (`1/2Present On WeeklyOff`) — 23

### 3.8 Other Relevant Tables
- `LeaveTypes` (5 rows: `RHO`, `COFF`, `CL`, `PL`, `SL`), `EmployeeLeaveEntries` (0 rows), `Holidays` (0 rows), `CustomizeStatusCode` (6 rows: `P`, `HP`, `WOP`, `A`, `COFF`, `RH`).

### Entity Relationships
```
Companies (1) ──< Employees (N) >── (1) Departments
                     │
                     ├──< AttendanceLogs (N) >── (1) Shifts
                     │         └── InDeviceId / OutDeviceId ──> Devices
                     │
                     └── (EmployeeCodeInDevice = UserId) ──< DeviceLogs_<M>_<YYYY> (N) >── (1) Devices
```

---

## 4. Excel Report Inspection (`DailyAttendance_DetailedReport.xls`)

- **File:** `c:\Users\irsha\OneDrive\Documents\attendance\DailyAttendance_DetailedReport.xls`
- **Format:** Binary BIFF8 `.xls` (`0xD0CF11E0...`), 133,120 bytes, 1 worksheet (`DailyAttendance_DetailedReport$`), 346 rows × 26 columns (heavily merged layout for print formatting).
- **Note on Python Libraries:** `openpyxl` only supports `.xlsx`/`.xlsm`, NOT legacy `.xls`. Our Excel importer will support **both** `.xls` (via `xlrd` or ACE OLEDB fallback) and `.xlsx` (via `openpyxl`), while exporting `.xlsx` via `openpyxl`.
- **Structural Layout:**
  - **Rows 1–9 (Report Header):** `Irshad English School Melattur`, `Daily Detailed Attendance Report`, `08-Dec-2026 To 14-Dec-2026`, `Generated On: 15-Dec-2026 09:15 AM`.
  - **Date Section Header:** Col B = `Attendance Date-`, Col E = `08-Dec-2026` (7 date blocks: `08-Dec-2026` through `14-Dec-2026`).
  - **Department Sub-Header:** Col B = `Department:-`, Col E = `Non Teaching` (4 rows) followed by `Teaching` (37 rows).
  - **Table Column Header Row (repeated under every department block):**
    `S.No` (Col B) | `Employee Code` (Col D) | `Employee Name` (Col E) | `Shift` (Col G) | `S. InTime` (Col H) | `S. OutTime` (Col I) | `A. InTime` (Col K) | `A.OutTime` (Col L) | `Work Duration` (Col M) | `OT` (Col N) | `T Duration` (Col O) | `LateBy` (Col Q) | `EarlyGoing By` (Col S) | `Status` (Col T) | `Punch Records` (Col U)
  - **Data Rows:** Identified by integer `S.No` in Col B and valid `Employee Code` in Col D. Empty/spacer rows separate sections.
- **Exact Correspondence Verification (Dec 8–14, 2026):**
  - Excel row count: **287 employee-date records** (7 days × 41 active employees)
  - Excel status counts: `P = 104`, `A = 48`, `½P = 53`, `WO = 82`
  - `SmartOffice.mdb` `AttendanceLogs` (`2026-12-08` to `2026-12-14`): **287 rows**, `P = 104`, `A = 48`, `½P = 53`, `WO = 82` — **100% exact match**.

---

## 5. Recommended Integration Method

1. **Primary Sync (Read-Only Snapshot Access to `SmartOffice.mdb`):**
   - Every sync cycle (configurable 1–5 min, plus manual Sync Now), copy `C:\Program Files (x86)\SmartOffice\Smart Office Suite\SmartOffice.mdb` via shared-read stream to a local temp snapshot, then read:
     - Active staff from `Employees` (`RecordStatus = 1`) joined with `Departments`
     - Calculated daily attendance from `AttendanceLogs` (upsert idempotently by `(employee_code, attendance_date)` or `source_attendance_log_id`)
     - Raw device punch timestamps from `DeviceLogs_<M>_<YYYY>` for active months (upsert idempotently by `(month_table, source_device_log_id)` / `(user_id, log_date, device_id)`)
     - Device metadata (`Devices`), Shifts (`Shifts`), Categories (`Categories`), Holidays (`Holidays`), LeaveEntries (`EmployeeLeaveEntries`)
   - Because Python 3.14 on Windows 64-bit has `Microsoft.ACE.OLEDB.16.0` and `Microsoft Access Driver (*.mdb, *.accdb)` available, our sync connector can query the snapshot via `pyodbc` (with an automatic PowerShell/ACE-OLEDB JSON bridge fallback if `pyodbc` lacks a wheel for Python 3.14!).
   - **Important Operational Observation:** Smart Office Suite itself currently has `IsRealTime = False` and `IsAutoDownLoading = 0` (meaning someone manually triggers "Download Logs" inside Smart Office Suite, last done `14/Dec/2026 2:06:33 PM`). Our app will immediately sync any new rows whenever Smart Office downloads them, and display clearly in the dashboard whether `SmartOffice.mdb` is reachable and when the device last downloaded logs.
2. **Fallback / Historical Import:**
   - Dedicated `.xls` / `.xlsx` importer parsing Smart Office's `Daily Detailed Attendance Report` structure, preserving original employee codes, section headings, and status codes (`P`, `A`, `½P`, `WO`, `WOP`, `½P(WO)`), with idempotent deduplication.
3. **Important School Shift Observation to Confirm:**
   - Currently in Smart Office, `GeneralShift` (`GS`) is configured as `09:00–18:30` (9h 30m), whereas school staff arrive around `08:00–08:30` and leave around `14:00–15:00` (~6 hours). That causes Smart Office to record `EarlyBy ~260 mins` on full school days, and `½P` on single-punch days (`Duration=1 min` with `(SE)`).
   - Per project rules, our system will preserve Smart Office's `StatusCode` as the initial source of truth while allowing school administrators to configure school-specific shift/grace/half-day rules cleanly in Settings without altering `SmartOffice.mdb`.

---

## 6. Recommended Next Steps (Phase 2 → Phase 7)

1. **Confirm / Resolve Missing Runtime Dependencies:**
   - Install **Node.js (LTS)** if you want to build/run the Vite + React frontend locally (currently `node`/`npm` are not installed on this PC).
   - Install Python packages (`django`, `djangorestframework`, `django-cors-headers`, `openpyxl`, `xlrd`, `reportlab`, `requests`, `python-dotenv`, `pyodbc`) into a dedicated `.venv`.
2. **Phase 2 — Read-Only Data Integration & Validation:**
   - Build and test the read-only `SmartOffice.mdb` snapshot connector + `DailyAttendance_DetailedReport.xls` parser, and verify 100% row/status parity on real records (`DATA_VALIDATION_REPORT.md`).
3. **Phase 3 — Separate Django Application & SQLite Database:**
   - Create Django project + REST API with separate `db.sqlite3` (PostgreSQL-ready schema), admin authentication, audit logs, configurable school shift rules, and WhatsApp config models.
4. **Phase 4 — React + Vite + Tailwind + Recharts Dashboard:**
   - Build all 12 navigation views with dark sidebar, light workspace, blue accents, and real imported data.
5. **Phase 5–7 — Automation, Testing & Windows Deployment:**
   - Implement scheduled sync worker, OpenPyXL/ReportLab/CSV exports, WhatsApp Cloud API integration (disabled until credentials/recipients are configured), full edge-case test suite, and `.bat` scripts + startup automation.
