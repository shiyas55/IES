"""HTTP route dispatcher for IES Student Attendance API (local server & AWS Lambda)."""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import parse_qs

from auth_utils import sign_lifetime_token, verify_lifetime_token
from db_adapter import StorageAdapter


def _local_today_iso() -> str:
    # IST (+05:30) fallback safe without external tzdata dependencies on Lambda/Windows
    from datetime import timedelta

    ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    return ist_now.date().isoformat()


def _json_response(status_code: int, payload: Any) -> tuple[int, dict[str, str], str]:
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Headers": "Authorization, Content-Type",
        "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
    }
    return status_code, headers, json.dumps(payload, default=str)


def _get_auth_user(headers: dict[str, str], db: StorageAdapter) -> dict[str, Any] | None:
    auth_hdr = ""
    for k, v in headers.items():
        if k.lower() == "authorization":
            auth_hdr = str(v or "").strip()
            break
    if not auth_hdr:
        return None
    if auth_hdr.lower().startswith("bearer "):
        tok = auth_hdr[7:].strip()
    elif auth_hdr.lower().startswith("token "):
        tok = auth_hdr[6:].strip()
    else:
        tok = auth_hdr
    claims = verify_lifetime_token(tok)
    if not claims:
        return None
    return {
        "id": str(claims.get("uid") or ""),
        "username": str(claims.get("username") or ""),
        "role": str(claims.get("role") or "TEACHER").upper(),
    }


def dispatch_request(
    method: str,
    path: str,
    query_string: str = "",
    headers: dict[str, str] | None = None,
    body_bytes: bytes = b"",
    db: StorageAdapter | None = None,
) -> tuple[int, dict[str, str], str]:
    method = (method or "GET").upper()
    if method == "OPTIONS":
        return _json_response(200, {"ok": True})

    headers = headers or {}
    db = db or StorageAdapter()
    norm_path = "/" + path.strip("/")
    qs = {k: v[0] for k, v in parse_qs(query_string or "", keep_blank_values=True).items() if v}

    body_data: dict[str, Any] = {}
    if body_bytes:
        try:
            parsed = json.loads(body_bytes.decode("utf-8"))
            if isinstance(parsed, dict):
                body_data = parsed
        except Exception:
            return _json_response(400, {"detail": "Invalid JSON body."})

    # Public endpoints
    if norm_path in {"/api/health", "/health"} and method == "GET":
        return _json_response(
            200,
            {
                "ok": True,
                "service": "ies-student-attendance",
                "backend": db.backend,
                "today": _local_today_iso(),
            },
        )

    if norm_path == "/api/auth/login" and method == "POST":
        username = str(body_data.get("username") or "").strip()
        password = str(body_data.get("password") or "")
        user = db.authenticate_user(username, password)
        if not user:
            return _json_response(401, {"detail": "Invalid username or password."})
        classes = db.list_classes_for_user(user)
        if user["role"] == "TEACHER" and not classes:
            return _json_response(403, {"detail": "No class/division assigned to this teacher account."})
        token = sign_lifetime_token(user)
        return _json_response(
            200,
            {
                "token": token,
                "user": user,
                "classes": classes,
                "today": _local_today_iso(),
            },
        )

    # Authenticated endpoints
    user = _get_auth_user(headers, db)
    if not user:
        return _json_response(401, {"detail": "Authentication credentials required."})

    if norm_path == "/api/auth/me" and method == "GET":
        full_user = db.get_user_by_username(user["username"]) or user
        classes = db.list_classes_for_user(full_user)
        return _json_response(200, {"user": full_user, "classes": classes, "today": _local_today_iso()})

    if norm_path == "/api/classes" and method == "GET":
        return _json_response(200, {"classes": db.list_classes_for_user(user), "today": _local_today_iso()})

    if norm_path == "/api/attendance" and method == "GET":
        target_date = qs.get("date") or _local_today_iso()
        if user["role"] == "TEACHER":
            target_date = _local_today_iso()
        res = db.get_attendance_sheet(
            user=user,
            target_date=target_date,
            division_id=qs.get("division_id"),
            class_id=qs.get("class_id"),
        )
        return _json_response(200, res)

    if norm_path in {"/api/attendance/mark-live", "/api/attendance/mark-batch"} and method == "POST":
        target_date = str(body_data.get("date") or _local_today_iso())
        if user["role"] == "TEACHER":
            target_date = _local_today_iso()
        if norm_path == "/api/attendance/mark-live" and "student_id" in body_data:
            entries = [
                {
                    "student_id": body_data.get("student_id"),
                    "status": body_data.get("status"),
                    "remarks": body_data.get("remarks", ""),
                }
            ]
        else:
            entries = list(body_data.get("entries") or [])
        try:
            res = db.mark_students_live(user=user, target_date=target_date, entries=entries)
            return _json_response(200, {"ok": True, "backend": db.backend, **res})
        except PermissionError as exc:
            return _json_response(403, {"detail": str(exc)})

    if norm_path == "/api/absentees" and method == "GET":
        target_date = qs.get("date") or _local_today_iso()
        if user["role"] == "TEACHER":
            target_date = _local_today_iso()
        rows = db.list_absentees(user=user, target_date=target_date)
        return _json_response(200, {"date": target_date, "count": len(rows), "rows": rows})

    if norm_path == "/api/students/search" and method == "GET":
        target_date = qs.get("date") or _local_today_iso()
        if user["role"] == "TEACHER":
            target_date = _local_today_iso()
        q = qs.get("q") or ""
        rows = db.search_students(user=user, target_date=target_date, query=q)
        return _json_response(200, {"date": target_date, "query": q, "rows": rows})

    if norm_path == "/api/summary" and method == "GET":
        target_date = qs.get("date") or _local_today_iso()
        if user["role"] == "TEACHER":
            target_date = _local_today_iso()
        return _json_response(200, db.get_school_summary(user=user, target_date=target_date))

    if norm_path == "/api/attendance/mark-remaining-present" and method == "POST":
        target_date = str(body_data.get("date") or _local_today_iso())
        if user["role"] == "TEACHER":
            target_date = _local_today_iso()
        div_id = str(body_data.get("division_id") or "").strip() or None
        try:
            res = db.mark_remaining_present(user=user, target_date=target_date, division_id=div_id)
            return _json_response(200, {"ok": True, **res})
        except PermissionError as exc:
            return _json_response(403, {"detail": str(exc)})

    return _json_response(404, {"detail": f"Route not found: {method} {norm_path}"})
