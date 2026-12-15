"""Read-only connector for eSSL Smart Office Suite 20.61 (SmartOffice.mdb).

Uses a shared-read snapshot copy + in-process pyodbc / COM ADODB (Mode=Read)
so it never locks Smart Office Suite and NEVER spawns any console/PowerShell windows.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

try:
    import pyodbc
except ImportError:  # Not required in cloud serverless environment
    pyodbc = None  # type: ignore[assignment]

DEFAULT_MDB_PATH = r"C:\Program Files (x86)\SmartOffice\Smart Office Suite\SmartOffice.mdb"


@dataclass
class SmartOfficeSnapshotResult:
    mdb_path: str
    mdb_exists: bool
    mdb_size_bytes: int
    mdb_modified_at: str | None
    ldb_active: bool
    company: dict[str, Any] | None
    departments: list[dict[str, Any]]
    shifts: list[dict[str, Any]]
    categories: list[dict[str, Any]]
    devices: list[dict[str, Any]]
    employees: list[dict[str, Any]]
    attendance_logs: list[dict[str, Any]]
    device_logs: list[dict[str, Any]]
    device_log_tables: list[str]
    leave_types: list[dict[str, Any]]
    leave_entries: list[dict[str, Any]]
    holidays: list[dict[str, Any]]


def _create_temp_snapshot(mdb_path: str) -> str:
    """Copy SmartOffice.mdb to a private temp snapshot in pure Python (shared read)."""
    snap_name = f"ies_smartoffice_snap_{uuid.uuid4().hex}.mdb"
    snap_path = os.path.join(tempfile.gettempdir(), snap_name)
    try:
        shutil.copyfile(mdb_path, snap_path)
        return snap_path
    except OSError:
        # Fallback using Win32 CreateFile with FILE_SHARE_READ | FILE_SHARE_WRITE
        import win32file

        handle = win32file.CreateFile(
            mdb_path,
            win32file.GENERIC_READ,
            win32file.FILE_SHARE_READ | win32file.FILE_SHARE_WRITE,
            None,
            win32file.OPEN_EXISTING,
            0,
            None,
        )
        try:
            with open(snap_path, "wb") as out_f:
                while True:
                    _, chunk = win32file.ReadFile(handle, 1024 * 1024)
                    if not chunk:
                        break
                    out_f.write(chunk)
        finally:
            win32file.CloseHandle(handle)
        return snap_path


def probe_smartoffice_status(mdb_path: str | None = None) -> dict[str, Any]:
    """Return non-intrusive filesystem and device sync metadata for SmartOffice.mdb."""
    path = Path(mdb_path or os.getenv("SMARTOFFICE_MDB_PATH", DEFAULT_MDB_PATH))
    ldb_path = path.with_suffix(".ldb")
    if not path.exists():
        return {
            "mdb_path": str(path),
            "reachable": False,
            "ldb_active": False,
            "size_bytes": 0,
            "modified_at": None,
            "error": "SmartOffice.mdb file not found at configured path.",
        }
    stat = path.stat()
    modified_iso = datetime.fromtimestamp(stat.st_mtime).isoformat()
    return {
        "mdb_path": str(path),
        "reachable": True,
        "ldb_active": ldb_path.exists(),
        "size_bytes": stat.st_size,
        "modified_at": modified_iso,
        "error": None,
    }


def _normalize_cell(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%dT%H:%M:%S")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%dT00:00:00")
    if isinstance(val, bool):
        return val
    # Handle pywin32 / COM pywintypes.datetime cleanly
    if hasattr(val, "year") and hasattr(val, "month") and hasattr(val, "day") and hasattr(val, "hour"):
        return f"{val.year:04d}-{val.month:02d}-{val.day:02d}T{val.hour:02d}:{val.minute:02d}:{val.second:02d}"
    return val


def _query_via_pyodbc(snap_path: str, since_date: date | None, include_raw_punches: bool) -> dict[str, Any]:
    if pyodbc is None:
        raise RuntimeError("pyodbc is unavailable in this environment.")
    conn_str = f"Driver={{Microsoft Access Driver (*.mdb, *.accdb)}};DBQ={snap_path};ReadOnly=1;"
    conn = pyodbc.connect(conn_str, readonly=True)
    try:
        cur = conn.cursor()

        def read_query(sql: str) -> list[dict[str, Any]]:
            cur.execute(sql)
            cols = [desc[0] for desc in cur.description]
            return [
                {col: _normalize_cell(val) for col, val in zip(cols, row)}
                for row in cur.fetchall()
            ]

        att_where = f" WHERE AttendanceDate >= #{since_date.strftime('%Y-%m-%d')}#" if since_date else ""
        min_ym = (since_date.year * 12 + since_date.month) if since_date else 0

        companies = read_query("SELECT CompanyId, CompanyFName, CompanySName, RecordStatus FROM Companies")
        departments = read_query("SELECT DepartmentId, DepartmentFName, DepartmentSName, Description, RecordStatus FROM Departments")
        shifts = read_query("SELECT ShiftId, ShiftName, ShiftCode, BeginTime, EndTime, ShiftDuration, ShiftType, RecordStatus, IsGraceTimeApplicable, GraceTime FROM Shifts")
        categories = read_query("SELECT CategoryId, CategoryName, CategorySName, GraceTimeForLateComing, GracetimeForEarlyGoing, WeeklyOff1Day, WeeklyOff2Day, ForSinglePunch, CHalfForLessDMins, CAbsentDisLessThanMins, TotalDurationFormula, WorkDurationFormula FROM Categories")
        devices = read_query("SELECT DeviceId, DeviceFName, DeviceSName, DeviceDirection, SerialNumber, ConnectionType, IpAddress, LastLogDownloadDate, DeviceType, IsRealTime, DeviceVendor, DeviceModel, DeviceSeries, UserCount, FPCount, AttLogsCount, LastPing FROM Devices")
        employees = read_query("SELECT EmployeeId, EmployeeCode, EmployeeCodeInDevice, EmployeeName, DepartmentId, CategoryId, Designation, EmployementType, Gender, DOJ, DOR, Status, RecordStatus FROM Employees")
        attendance = read_query(
            f"SELECT AttendanceLogId, AttendanceDate, EmployeeId, InTime, InDeviceId, OutTime, OutDeviceId, "
            f"Duration, TotalDuration, LateBy, EarlyBy, OverTime, ShiftId, Present, Absent, Status, StatusCode, "
            f"DetailedStatus, DetailedStatusCode, PunchRecords, PunchDirections, PunchDevicesName, MissedInPunch, "
            f"MissedOutPunch, IsOnLeave, LeaveType, LeaveDuration, WeeklyOff, Holiday, LastUpdatedOn "
            f"FROM AttendanceLogs{att_where} ORDER BY AttendanceDate ASC, EmployeeId ASC"
        )
        leave_types = read_query("SELECT LeaveTypeId, LeaveTypeName, LeaveTypeCode, YearlyLimit, IsLossOfPay, RecordStatus FROM LeaveTypes")
        leave_entries = read_query("SELECT EmployeeLeaveEntryId, LeaveTypeId, LeaveStatus, LeaveBegintime, LeaveEndTime, LeaveDuration, EmployeeId, LeaveDate FROM EmployeeLeaveEntries")
        holidays = read_query("SELECT HolidayId, HolidayName, CompanyId, HolidayDate, Description, RecordStatus, HolidayType FROM Holidays")

        dl_tables: list[str] = []
        device_logs: list[dict[str, Any]] = []
        if include_raw_punches:
            table_names = [row.table_name for row in cur.tables(tableType="TABLE")]
            for tn in table_names:
                m = re.match(r"^DeviceLogs_(\d{1,2})_(\d{4})$", tn)
                if m:
                    ym = int(m.group(2)) * 12 + int(m.group(1))
                    if ym >= min_ym:
                        dl_tables.append(tn)
                        rows = read_query(
                            f"SELECT DeviceLogId, DeviceId, UserId, LogDate, Direction, AttDirection, "
                            f"StatusCode, VerificationMode, DownloadDate FROM [{tn}] ORDER BY LogDate ASC"
                        )
                        for r in rows:
                            r["SourceTable"] = tn
                            device_logs.append(r)

        return {
            "companies": companies,
            "departments": departments,
            "shifts": shifts,
            "categories": categories,
            "devices": devices,
            "employees": employees,
            "attendance_logs": attendance,
            "device_logs": device_logs,
            "device_log_tables": dl_tables,
            "leave_types": leave_types,
            "leave_entries": leave_entries,
            "holidays": holidays,
        }
    finally:
        conn.close()


def _query_via_adodb(snap_path: str, since_date: date | None, include_raw_punches: bool) -> dict[str, Any]:
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    ado = win32com.client.Dispatch("ADODB.Connection")
    ado.Open(f"Provider=Microsoft.ACE.OLEDB.16.0;Data Source={snap_path};Mode=Read;")
    try:
        def read_query(sql: str) -> list[dict[str, Any]]:
            rs, _ = ado.Execute(sql)
            cols = [rs.Fields.Item(i).Name for i in range(rs.Fields.Count)]
            rows: list[dict[str, Any]] = []
            while not rs.EOF:
                rows.append({c: _normalize_cell(rs.Fields.Item(i).Value) for i, c in enumerate(cols)})
                rs.MoveNext()
            rs.Close()
            return rows

        att_where = f" WHERE AttendanceDate >= #{since_date.strftime('%Y-%m-%d')}#" if since_date else ""
        min_ym = (since_date.year * 12 + since_date.month) if since_date else 0

        companies = read_query("SELECT CompanyId, CompanyFName, CompanySName, RecordStatus FROM Companies")
        departments = read_query("SELECT DepartmentId, DepartmentFName, DepartmentSName, Description, RecordStatus FROM Departments")
        shifts = read_query("SELECT ShiftId, ShiftName, ShiftCode, BeginTime, EndTime, ShiftDuration, ShiftType, RecordStatus, IsGraceTimeApplicable, GraceTime FROM Shifts")
        categories = read_query("SELECT CategoryId, CategoryName, CategorySName, GraceTimeForLateComing, GracetimeForEarlyGoing, WeeklyOff1Day, WeeklyOff2Day, ForSinglePunch, CHalfForLessDMins, CAbsentDisLessThanMins, TotalDurationFormula, WorkDurationFormula FROM Categories")
        devices = read_query("SELECT DeviceId, DeviceFName, DeviceSName, DeviceDirection, SerialNumber, ConnectionType, IpAddress, LastLogDownloadDate, DeviceType, IsRealTime, DeviceVendor, DeviceModel, DeviceSeries, UserCount, FPCount, AttLogsCount, LastPing FROM Devices")
        employees = read_query("SELECT EmployeeId, EmployeeCode, EmployeeCodeInDevice, EmployeeName, DepartmentId, CategoryId, Designation, EmployementType, Gender, DOJ, DOR, Status, RecordStatus FROM Employees")
        attendance = read_query(
            f"SELECT AttendanceLogId, AttendanceDate, EmployeeId, InTime, InDeviceId, OutTime, OutDeviceId, "
            f"Duration, TotalDuration, LateBy, EarlyBy, OverTime, ShiftId, Present, Absent, Status, StatusCode, "
            f"DetailedStatus, DetailedStatusCode, PunchRecords, PunchDirections, PunchDevicesName, MissedInPunch, "
            f"MissedOutPunch, IsOnLeave, LeaveType, LeaveDuration, WeeklyOff, Holiday, LastUpdatedOn "
            f"FROM AttendanceLogs{att_where} ORDER BY AttendanceDate ASC, EmployeeId ASC"
        )
        leave_types = read_query("SELECT LeaveTypeId, LeaveTypeName, LeaveTypeCode, YearlyLimit, IsLossOfPay, RecordStatus FROM LeaveTypes")
        leave_entries = read_query("SELECT EmployeeLeaveEntryId, LeaveTypeId, LeaveStatus, LeaveBegintime, LeaveEndTime, LeaveDuration, EmployeeId, LeaveDate FROM EmployeeLeaveEntries")
        holidays = read_query("SELECT HolidayId, HolidayName, CompanyId, HolidayDate, Description, RecordStatus, HolidayType FROM Holidays")

        dl_tables: list[str] = []
        device_logs: list[dict[str, Any]] = []
        if include_raw_punches:
            schema_rs = ado.OpenSchema(20)  # adSchemaTables
            while not schema_rs.EOF:
                ttype = schema_rs.Fields.Item("TABLE_TYPE").Value
                tn = schema_rs.Fields.Item("TABLE_NAME").Value
                if ttype == "TABLE" and tn:
                    m = re.match(r"^DeviceLogs_(\d{1,2})_(\d{4})$", tn)
                    if m:
                        ym = int(m.group(2)) * 12 + int(m.group(1))
                        if ym >= min_ym:
                            dl_tables.append(tn)
                            rows = read_query(
                                f"SELECT DeviceLogId, DeviceId, UserId, LogDate, Direction, AttDirection, "
                                f"StatusCode, VerificationMode, DownloadDate FROM [{tn}] ORDER BY LogDate ASC"
                            )
                            for r in rows:
                                r["SourceTable"] = tn
                                device_logs.append(r)
                schema_rs.MoveNext()
            schema_rs.Close()

        return {
            "companies": companies,
            "departments": departments,
            "shifts": shifts,
            "categories": categories,
            "devices": devices,
            "employees": employees,
            "attendance_logs": attendance,
            "device_logs": device_logs,
            "device_log_tables": dl_tables,
            "leave_types": leave_types,
            "leave_entries": leave_entries,
            "holidays": holidays,
        }
    finally:
        ado.Close()
        pythoncom.CoUninitialize()


def read_smartoffice_snapshot(
    mdb_path: str | None = None,
    since_date: date | None = None,
    include_raw_punches: bool = True,
) -> SmartOfficeSnapshotResult:
    """Safely read SmartOffice.mdb via a read-only snapshot in pure Python (no subprocesses)."""
    path = mdb_path or os.getenv("SMARTOFFICE_MDB_PATH", DEFAULT_MDB_PATH)
    status = probe_smartoffice_status(path)
    if not status["reachable"]:
        return SmartOfficeSnapshotResult(
            mdb_path=status["mdb_path"],
            mdb_exists=False,
            mdb_size_bytes=0,
            mdb_modified_at=None,
            ldb_active=False,
            company=None,
            departments=[],
            shifts=[],
            categories=[],
            devices=[],
            employees=[],
            attendance_logs=[],
            device_logs=[],
            device_log_tables=[],
            leave_types=[],
            leave_entries=[],
            holidays=[],
        )

    snap_path = _create_temp_snapshot(status["mdb_path"])
    try:
        try:
            data = _query_via_pyodbc(snap_path, since_date, include_raw_punches)
        except Exception:
            data = _query_via_adodb(snap_path, since_date, include_raw_punches)
    finally:
        try:
            if os.path.exists(snap_path):
                os.remove(snap_path)
        except OSError:
            pass

    companies = data.get("companies") or []
    return SmartOfficeSnapshotResult(
        mdb_path=status["mdb_path"],
        mdb_exists=True,
        mdb_size_bytes=status["size_bytes"],
        mdb_modified_at=status["modified_at"],
        ldb_active=status["ldb_active"],
        company=companies[0] if companies else None,
        departments=data.get("departments") or [],
        shifts=data.get("shifts") or [],
        categories=data.get("categories") or [],
        devices=data.get("devices") or [],
        employees=data.get("employees") or [],
        attendance_logs=data.get("attendance_logs") or [],
        device_logs=data.get("device_logs") or [],
        device_log_tables=data.get("device_log_tables") or [],
        leave_types=data.get("leave_types") or [],
        leave_entries=data.get("leave_entries") or [],
        holidays=data.get("holidays") or [],
    )
