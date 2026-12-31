"""Local & LAN multi-threaded HTTP server for IES Standalone Student Attendance."""

from __future__ import annotations

import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from api import dispatch_request
from db_adapter import StorageAdapter

PROJECT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIST = PROJECT_DIR / "frontend" / "dist"


class StudentAttendanceHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    db = StorageAdapter()

    def log_message(self, format: str, *args) -> None:
        return  # Keep background service quiet

    def _serve_api(self, method: str) -> None:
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
            db=self.db,
        )
        raw = payload.encode("utf-8")
        self.send_response(status_code)
        for k, v in resp_headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _serve_spa(self) -> None:
        if not FRONTEND_DIST.exists():
            msg = b"Frontend not built yet. Run `npm install && npm run build` inside student_attendance/frontend."
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
            return

        rel = urlsplit(self.path).path.lstrip("/")
        target = (FRONTEND_DIST / rel).resolve() if rel else (FRONTEND_DIST / "index.html").resolve()
        if not str(target).startswith(str(FRONTEND_DIST.resolve())) or not target.is_file():
            target = (FRONTEND_DIST / "index.html").resolve()

        data = target.read_bytes()
        mime, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".webmanifest":
            mime = "application/manifest+json"
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        if target.name in {"index.html", "sw.js", "manifest.webmanifest"}:
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:
        self._serve_api("OPTIONS")

    def do_GET(self) -> None:
        if self.path.startswith("/api/") or self.path in {"/health", "/api/health"}:
            self._serve_api("GET")
        else:
            self._serve_spa()

    def do_POST(self) -> None:
        self._serve_api("POST")


def run_server(host: str | None = None, port: int | None = None) -> None:
    bind_host = host or os.getenv("SA_SERVER_HOST", "0.0.0.0")
    bind_port = int(port or os.getenv("SA_SERVER_PORT", "8770"))
    server = ThreadingHTTPServer((bind_host, bind_port), StudentAttendanceHandler)
    try:
        sys.stdout.write(
            f"IES Student Attendance Server listening on http://{bind_host}:{bind_port} "
            f"(backend={StudentAttendanceHandler.db.backend})\n"
        )
        sys.stdout.flush()
    except Exception:
        pass
    server.serve_forever()


if __name__ == "__main__":
    import sys

    run_server()
