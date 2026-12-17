"""Strictly read-only SQL Server connector for e-School Solutions (GJSOFTWARES / GJSCHOOL).

Connects over ODBC using SQL Browser resolution (e.g. OFFICE2\\GJ -> 192.168.1.140,49721)
with ApplicationIntent=ReadOnly and NOLOCK SELECTs. Never executes INSERT/UPDATE/DELETE/DDL.
"""

from __future__ import annotations

import logging
import os
import re
import socket
from dataclasses import dataclass, field
from typing import Any

from django.conf import settings

logger = logging.getLogger(__name__)


@dataclass
class GJSchoolSnapshot:
    server: str
    database: str
    student_table: str = ""
    students: list[dict[str, Any]] = field(default_factory=list)
    discovered_tables: list[str] = field(default_factory=list)


def resolve_gjschool_server(server: str) -> str:
    """Resolve `HOST\\INSTANCE` via SQL Browser UDP 1434 to `IP,PORT` when reachable."""
    raw = (server or "").strip()
    if not raw or "," in raw or "\\" not in raw:
        return raw
    host, instance = raw.split("\\", 1)
    host = host.strip()
    instance = instance.strip().upper()
    if not host or not instance:
        return raw

    try:
        ip = socket.gethostbyname(host)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(2.5)
        try:
            sock.sendto(b"\x02", (ip, 1434))
            data, _ = sock.recvfrom(4096)
        finally:
            sock.close()
        text = data[3:].decode("ascii", errors="ignore")
        # Parse pairs: ServerName;X;InstanceName;GJ;...;tcp;49721;;
        for block in text.split(";;"):
            parts = block.split(";")
            kv = {parts[i].lower(): parts[i + 1] for i in range(0, len(parts) - 1, 2)}
            if kv.get("instancename", "").upper() == instance and kv.get("tcp"):
                return f"{ip},{kv['tcp']}"
    except Exception:
        pass
    return raw


def _get_pyodbc():
    try:
        import pyodbc  # type: ignore

        return pyodbc
    except ImportError as exc:
        raise RuntimeError(f"pyodbc is required for e-School SQL sync: {exc}") from exc


def connect_gjschool_readonly(
    server: str | None = None,
    database: str | None = None,
    user: str | None = None,
    password: str | None = None,
    timeout: int = 8,
):
    """Open a strictly read-only ODBC connection to the GJ School SQL Server database."""
    pyodbc = _get_pyodbc()
    srv = resolve_gjschool_server(server or getattr(settings, "GJSCHOOL_SQL_SERVER", "192.168.1.140,49721"))
    db = (database or getattr(settings, "GJSCHOOL_SQL_DATABASE", "SCHOOL2627")).strip()
    uid = (user if user is not None else getattr(settings, "GJSCHOOL_SQL_USER", "")).strip()
    pwd = password if password is not None else getattr(settings, "GJSCHOOL_SQL_PASSWORD", "")

    drivers = pyodbc.drivers()
    preferred_driver = next(
        (d for d in ["ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server Native Client 11.0", "SQL Server"] if d in drivers),
        "SQL Server",
    )

    parts = [
        f"DRIVER={{{preferred_driver}}}",
        f"SERVER={srv}",
        f"DATABASE={db}",
    ]
    if "ODBC Driver 1" in preferred_driver or "Native Client" in preferred_driver:
        parts.append(f"Connection Timeout={int(timeout)}")
        parts.append("ApplicationIntent=ReadOnly")
        parts.append("TrustServerCertificate=yes")
    if uid:
        parts.append(f"UID={uid}")
        parts.append(f"PWD={pwd}")
    else:
        parts.append("Trusted_Connection=yes")

    conn_str = ";".join(parts) + ";"
    try:
        return pyodbc.connect(conn_str, readonly=True, timeout=timeout)
    except Exception as exc:
        raise RuntimeError(_format_odbc_error(exc, uid=uid, server=srv, database=db)) from exc


def _format_odbc_error(exc: Exception, *, uid: str, server: str, database: str) -> str:
    raw = str(exc)
    if "SSPI" in raw or not uid:
        return (
            f"Windows Authentication cannot connect across workgroup PCs to {server} ({database}). "
            "Enter the e-School SQL Server Username and Password (SQL Authentication, e.g. a read-only SQL login or sa) and test again."
        )
    if "18456" in raw or "Login failed" in raw:
        return f"SQL Server rejected login for user '{uid}' on {server} ({database}). Verify SQL Username and Password."
    return raw


def _quote_ident(name: str) -> str:
    clean = str(name).replace("]", "]]")
    return f"[{clean}]"


def _norm(col: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(col or "").lower())


def _discover_tables_and_columns(cur) -> dict[str, dict[str, list[str]]]:
    """Return {schema.table: {'schema': s, 'table': t, 'columns': [...]}} via INFORMATION_SCHEMA."""
    cur.execute(
        """
        SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        ORDER BY TABLE_SCHEMA, TABLE_NAME, ORDINAL_POSITION
        """
    )
    meta: dict[str, dict[str, Any]] = {}
    for schema, table, col in cur.fetchall():
        key = f"{schema}.{table}"
        entry = meta.setdefault(key, {"schema": schema, "table": table, "columns": []})
        entry["columns"].append(col)
    return meta


def _pick_best_student_table(meta: dict[str, dict[str, Any]]) -> tuple[str | None, dict[str, Any] | None]:
    best_key = None
    best_score = -1
    for key, info in meta.items():
        t_norm = _norm(info["table"])
        if any(skip in t_norm for skip in ("backup", "log", "temp", "audit", "fee", "bill", "mark", "exam")):
            continue
        cols_norm = {_norm(c) for c in info["columns"]}
        score = 0
        if any(k in t_norm for k in ("student", "studmaster", "admission")):
            score += 40
        if t_norm in {"student", "students", "studentmaster", "tblstudent", "tblstudents"}:
            score += 40
        for hint, pts in [
            (("admno", "admissionno", "admissionnumber", "admnno"), 30),
            (("studname", "studentname", "name", "fullname"), 25),
            (("dob", "dateofbirth"), 15),
            (("gender", "sex"), 10),
            (("fathersname", "fathername"), 15),
            (("mothersname", "mothername"), 10),
            (("course", "courseid", "class", "classid"), 15),
            (("division", "divisionid", "section"), 10),
            (("mobileno", "guardianmobileno", "fathermobile", "phone"), 10),
        ]:
            if cols_norm & set(hint):
                score += pts
        if score > best_score:
            best_score = score
            best_key = key
    if best_score < 50:
        return None, None
    return best_key, meta[best_key]


def _load_lookup_map(
    cur,
    meta: dict[str, dict[str, Any]],
    table_hints: tuple[str, ...],
    id_hints: tuple[str, ...],
    name_hints: tuple[str, ...],
) -> dict[str, str]:
    best_info = None
    best_score = 0
    for info in meta.values():
        t_norm = _norm(info["table"])
        cols_norm = {_norm(c): c for c in info["columns"]}
        score = sum(20 for h in table_hints if h in t_norm)
        id_col = next((cols_norm[h] for h in id_hints if h in cols_norm), None)
        name_col = next((cols_norm[h] for h in name_hints if h in cols_norm), None)
        if id_col and name_col:
            score += 30
            if score > best_score:
                best_score = score
                best_info = (info, id_col, name_col)
    if not best_info:
        return {}
    info, id_col, name_col = best_info
    sql = (
        f"SELECT {_quote_ident(id_col)}, {_quote_ident(name_col)} "
        f"FROM {_quote_ident(info['schema'])}.{_quote_ident(info['table'])} WITH (NOLOCK)"
    )
    out: dict[str, str] = {}
    try:
        cur.execute(sql)
        for k, v in cur.fetchall():
            if k is not None and v is not None:
                out[str(k).strip()] = str(v).strip()
    except Exception:
        return {}
    return out


def probe_gjschool_connection(
    server: str | None = None,
    database: str | None = None,
    user: str | None = None,
    password: str | None = None,
) -> dict[str, Any]:
    """Verify read-only ODBC connectivity and inspect student table & count."""
    srv_raw = server or getattr(settings, "GJSCHOOL_SQL_SERVER", "192.168.1.140,49721")
    srv_resolved = resolve_gjschool_server(srv_raw)
    db = (database or getattr(settings, "GJSCHOOL_SQL_DATABASE", "SCHOOL2627")).strip()
    try:
        conn = connect_gjschool_readonly(server=srv_resolved, database=db, user=user, password=password, timeout=6)
        try:
            cur = conn.cursor()
            meta = _discover_tables_and_columns(cur)
            best_key, best_info = _pick_best_student_table(meta)
            row_count = 0
            if best_info:
                cur.execute(
                    f"SELECT COUNT(*) FROM {_quote_ident(best_info['schema'])}.{_quote_ident(best_info['table'])} WITH (NOLOCK)"
                )
                row_count = int(cur.fetchone()[0] or 0)
            student_tables = [
                k for k in sorted(meta.keys())
                if any(w in k.lower() for w in ("stud", "adm", "class", "course", "div", "guard", "parent"))
            ]
            return {
                "ok": True,
                "server": srv_resolved,
                "database": db,
                "total_tables": len(meta),
                "student_table": best_key or "",
                "student_row_count": row_count,
                "related_tables": student_tables[:25],
            }
        finally:
            conn.close()
    except Exception as exc:
        return {
            "ok": False,
            "server": srv_resolved,
            "database": db,
            "error": str(exc),
        }


def fetch_gjschool_students_snapshot(
    server: str | None = None,
    database: str | None = None,
    user: str | None = None,
    password: str | None = None,
) -> GJSchoolSnapshot:
    """Read normalized student rows strictly read-only from GJ School SQL Server."""
    srv_resolved = resolve_gjschool_server(server or getattr(settings, "GJSCHOOL_SQL_SERVER", "192.168.1.140,49721"))
    db = (database or getattr(settings, "GJSCHOOL_SQL_DATABASE", "SCHOOL2627")).strip()
    conn = connect_gjschool_readonly(server=srv_resolved, database=db, user=user, password=password, timeout=10)
    try:
        cur = conn.cursor()
        meta = _discover_tables_and_columns(cur)
        best_key, best_info = _pick_best_student_table(meta)
        if not best_info:
            raise RuntimeError(f"Could not detect a student master table inside {db}.")

        course_map = _load_lookup_map(
            cur,
            meta,
            ("course", "class"),
            ("courseid", "classid", "id"),
            ("coursename", "course", "classname", "class", "shortname"),
        )
        division_map = _load_lookup_map(
            cur,
            meta,
            ("division", "section"),
            ("divisionid", "sectionid", "id"),
            ("divisionname", "division", "sectionname", "section", "name"),
        )

        # Optional extra guardian/address/transport table keyed by StudentID / AdmNo
        cur.execute(
            f"SELECT * FROM {_quote_ident(best_info['schema'])}.{_quote_ident(best_info['table'])} WITH (NOLOCK)"
        )
        raw_cols = [desc[0] for desc in cur.description]
        norm_cols = [_norm(c) for c in raw_cols]

        def get_field(row_map: dict[str, Any], *aliases: str, default: Any = "") -> Any:
            for al in aliases:
                v = row_map.get(al)
                if v is not None and str(v).strip() != "":
                    return v
            return default

        students: list[dict[str, Any]] = []
        for raw_row in cur.fetchall():
            rmap = {norm_cols[i]: raw_row[i] for i in range(len(norm_cols))}
            adm_no = str(
                get_field(rmap, "admno", "admissionno", "admissionnumber", "admnno", "regno")
            ).strip()
            full_name = str(
                get_field(rmap, "name", "studname", "studentname", "fullname")
            ).strip()
            if not adm_no or not full_name:
                continue

            raw_course = str(
                get_field(rmap, "course", "coursename", "class", "classname", "std")
            ).strip()
            if not raw_course:
                cid = str(get_field(rmap, "courseid", "classid")).strip()
                raw_course = course_map.get(cid, cid)

            raw_div = str(
                get_field(rmap, "division", "divisionname", "section", "sectionname")
            ).strip()
            if not raw_div:
                did = str(get_field(rmap, "divisionid", "sectionid")).strip()
                raw_div = division_map.get(did, did)

            source_id = str(get_field(rmap, "studentid", "studid", "id")).strip()
            is_tc = bool(get_field(rmap, "istc", "tcissued", "leftschool", default=False))
            is_active_raw = rmap.get("isactive")
            active_flag = rmap.get("active")
            rec_status = rmap.get("recordstatus")
            status_val = "ACTIVE"
            if is_tc:
                status_val = "TRANSFERRED"
            elif is_active_raw is False or is_active_raw == 0 or active_flag is False or active_flag == 0 or rec_status == 0:
                status_val = "INACTIVE"
            else:
                st_text = str(get_field(rmap, "status")).strip().upper()
                if st_text in {"INACTIVE", "LEFT", "DROPPED"}:
                    status_val = "INACTIVE"
                elif st_text in {"TC", "TRANSFERRED"}:
                    status_val = "TRANSFERRED"
                elif st_text in {"PASSED", "PASSED_OUT", "ALUMNI"}:
                    status_val = "PASSED_OUT"

            students.append(
                {
                    "source_student_id": source_id,
                    "sl_no": get_field(rmap, "slno", "serialno", default=None),
                    "admission_number": adm_no,
                    "admission_date": get_field(rmap, "admdate", "admissiondate", "dateofadmission", default=None),
                    "admit_course": str(get_field(rmap, "admitcourse", "admittedcourse", "admitclass")).strip(),
                    "full_name": full_name,
                    "gender": str(get_field(rmap, "gender", "sex")).strip(),
                    "course_raw": raw_course,
                    "division_raw": raw_div,
                    "roll_number": str(get_field(rmap, "classno", "rollno", "rollnumber", "slorder")).strip(),
                    "dob": get_field(rmap, "dob", "dateofbirth", default=None),
                    "dob_in_words": str(get_field(rmap, "dobinwords", "dobwords")).strip(),
                    "fathers_name": str(get_field(rmap, "fathersname", "fathername")).strip(),
                    "father_mobile": str(get_field(rmap, "fathermobile", "fathermobileno", "fatherphone")).strip(),
                    "father_occupation": str(get_field(rmap, "fatheroccupation", "fatherjob")).strip(),
                    "mothers_name": str(get_field(rmap, "mothersname", "mothername")).strip(),
                    "mother_mobile": str(get_field(rmap, "mothermobile", "mothermobileno", "motherphone")).strip(),
                    "mother_occupation": str(get_field(rmap, "motheroccupation", "motherjob")).strip(),
                    "guardian_mobile_no": str(
                        get_field(rmap, "guardianmobileno", "guardianmobile", "mobileno", "smsno", "contactno")
                    ).strip(),
                    "phone": str(get_field(rmap, "phone", "phoneno", "telephone", "resphone")).strip(),
                    "present_address": str(get_field(rmap, "presentaddress", "address", "permaddress")).strip(),
                    "present_guardian": str(get_field(rmap, "presentguardian", "guardianname", "guardian")).strip(),
                    "present_guardian_relation": str(get_field(rmap, "presentguardianrelation", "guardianrelation")).strip(),
                    "bus": str(get_field(rmap, "bus", "busno")).strip(),
                    "bus_route": str(get_field(rmap, "busroute", "route")).strip(),
                    "bus_stop": str(get_field(rmap, "busstop", "stop", "boardingpoint")).strip(),
                    "religion": str(get_field(rmap, "religion")).strip(),
                    "caste": str(get_field(rmap, "caste")).strip(),
                    "nationality": str(get_field(rmap, "nationality")).strip(),
                    "mother_tongue": str(get_field(rmap, "mothertongue")).strip(),
                    "admit_medium": str(get_field(rmap, "admitmedium", "medium")).strip(),
                    "present_medium": str(get_field(rmap, "presentmedium", "medium")).strip(),
                    "area": str(get_field(rmap, "area", "place")).strip(),
                    "status": status_val,
                }
            )

        return GJSchoolSnapshot(
            server=srv_resolved,
            database=db,
            student_table=best_key or "",
            students=students,
            discovered_tables=sorted(meta.keys()),
        )
    finally:
        conn.close()
