"""Vercel Python Serverless Function entrypoint for IES Student Attendance API."""

from __future__ import annotations

import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from api import dispatch_request  # noqa: E402
from db_adapter import StorageAdapter  # noqa: E402

_DB = StorageAdapter()


class handler(BaseHTTPRequestHandler):
    def _handle(self, method: str) -> None:
        parsed = urlsplit(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length > 0 else b""
        hdrs = {k: v for k, v in self.headers.items()}
        status_code, resp_headers, payload = dispatch_request(
            method=method,
            path=parsed.path,
            query_string=parsed.query,
            headers=hdrs,
            body_bytes=body,
            db=_DB,
        )
        raw = payload.encode("utf-8")
        self.send_response(status_code)
        for k, v in resp_headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:
        self._handle("OPTIONS")

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")
