"""Windowless background service runner for Irshad English School Attendance.

Designed to be invoked via pythonw.exe so zero terminal/console windows appear
on desktop or taskbar during manual launch or Windows startup.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
LOGS_DIR = BACKEND_DIR / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(PROJECT_ROOT / ".env")
HOST = os.getenv("BACKEND_HOST", "0.0.0.0").strip() or "0.0.0.0"
PORT = int(os.getenv("BACKEND_PORT", "8765"))
BRIDGE_DIR = PROJECT_ROOT / "whatsapp-bridge"
BRIDGE_PORT = int(os.getenv("WHATSAPP_BRIDGE_PORT", "8787"))
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
CREATE_BREAKAWAY_FROM_JOB = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)


def _spawn_detached_hidden(cmd: list[str], log_path: Path) -> None:
    log_file = open(log_path, "a", encoding="utf-8")
    base_flags = CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    try:
        subprocess.Popen(
            cmd,
            cwd=str(PROJECT_ROOT),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=base_flags | CREATE_BREAKAWAY_FROM_JOB,
            startupinfo=_hidden_startupinfo(),
        )
    except OSError:
        subprocess.Popen(
            cmd,
            cwd=str(PROJECT_ROOT),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=base_flags,
            startupinfo=_hidden_startupinfo(),
        )


def _pythonw_exe() -> str:
    pw = PROJECT_ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if pw.exists():
        return str(pw)
    return sys.executable


def _is_port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _hidden_startupinfo():
    if os.name != "nt":
        return None
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    return si


def _node_exe() -> str | None:
    import shutil

    found = shutil.which("node")
    if found and os.path.exists(found):
        return found
    for candidate in (
        r"C:\Program Files\nodejs\node.exe",
        r"C:\Program Files (x86)\nodejs\node.exe",
    ):
        if os.path.exists(candidate):
            return candidate
    return None


def _is_process_running(pattern: str) -> bool:
    """Check running processes in-process via Win32 WMI COM (zero PowerShell popups)."""
    try:
        import re
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        try:
            wmi = win32com.client.GetObject("winmgmts:")
            procs = wmi.ExecQuery(
                "SELECT CommandLine FROM Win32_Process WHERE Name LIKE 'python%' OR Name = 'node.exe'"
            )
            rx = re.compile(pattern, re.IGNORECASE)
            for p in procs:
                cmd = getattr(p, "CommandLine", None) or ""
                if rx.search(cmd):
                    return True
            return False
        finally:
            pythoncom.CoUninitialize()
    except Exception:
        return False


def start_server_hidden() -> None:
    if _is_port_open("127.0.0.1", PORT) or _is_process_running(r"manage\.py\s+runserver"):
        return
    _spawn_detached_hidden(
        [
            _pythonw_exe(),
            str(BACKEND_DIR / "manage.py"),
            "runserver",
            f"{HOST}:{PORT}",
            "--noreload",
        ],
        LOGS_DIR / "server.log",
    )


def start_worker_hidden() -> None:
    if _is_process_running(r"manage\.py\s+run_sync_worker"):
        return
    _spawn_detached_hidden(
        [
            _pythonw_exe(),
            str(BACKEND_DIR / "manage.py"),
            "run_sync_worker",
        ],
        LOGS_DIR / "worker.log",
    )


def start_whatsapp_bridge_hidden() -> None:
    bridge_entry = BRIDGE_DIR / "index.js"
    node_bin = _node_exe()
    if not bridge_entry.exists() or not node_bin:
        return
    if _is_port_open("127.0.0.1", BRIDGE_PORT) or _is_process_running(r"whatsapp-bridge[\\/]+index\.js"):
        return
    _spawn_detached_hidden(
        [node_bin, str(bridge_entry)],
        LOGS_DIR / "whatsapp_bridge.log",
    )


def open_pwa_window() -> None:
    url = f"http://127.0.0.1:{PORT}/"
    for _ in range(25):
        if _is_port_open("127.0.0.1", PORT):
            break
        time.sleep(0.25)

    browser_candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for browser in browser_candidates:
        if os.path.exists(browser):
            subprocess.Popen(
                [browser, f"--app={url}"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.DETACHED_PROCESS,
            )
            return

    os.startfile(url)  # type: ignore[attr-defined]


def _terminate_python_pattern(pattern: str) -> int:
    """Terminate matching python background processes via Win32 TerminateProcess (no popups)."""
    killed = 0
    try:
        import ctypes
        import re
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        try:
            wmi = win32com.client.GetObject("winmgmts:")
            procs = wmi.ExecQuery(
                "SELECT ProcessId, CommandLine FROM Win32_Process WHERE Name LIKE 'python%' OR Name = 'node.exe'"
            )
            rx = re.compile(pattern, re.IGNORECASE)
            current_pid = os.getpid()
            for p in procs:
                pid = int(getattr(p, "ProcessId", 0) or 0)
                cmd = getattr(p, "CommandLine", None) or ""
                if pid and pid != current_pid and rx.search(cmd):
                    handle = ctypes.windll.kernel32.OpenProcess(1, False, pid)
                    if handle:
                        ctypes.windll.kernel32.TerminateProcess(handle, 0)
                        ctypes.windll.kernel32.CloseHandle(handle)
                        killed += 1
        finally:
            pythoncom.CoUninitialize()
    except Exception:
        pass
    return killed


def start_student_attendance_hidden() -> None:
    sa_dir = PROJECT_ROOT / "student_attendance"
    sa_server = sa_dir / "backend" / "server.py"
    sa_worker = sa_dir / "local_pc" / "pc_sync_agent.py"
    sa_port = int(os.getenv("SA_SERVER_PORT", "8770") or 8770)
    if sa_server.is_file() and not (
        _is_port_open("127.0.0.1", sa_port) or _is_process_running(r"student_attendance[\\/]+backend[\\/]+server\.py")
    ):
        _spawn_detached_hidden([_pythonw_exe(), str(sa_server)], sa_dir / "local_pc" / "server.log")
    if sa_worker.is_file() and not _is_process_running(r"student_attendance[\\/]+local_pc[\\/]+pc_sync_agent\.py"):
        _spawn_detached_hidden([_pythonw_exe(), str(sa_worker)], sa_dir / "local_pc" / "pc_agent_stdout.log")


def stop_all_hidden() -> int:
    return _terminate_python_pattern(
        r"(manage\.py\s+(runserver|run_sync_worker)|whatsapp-bridge[\\/]+index\.js|student_attendance[\\/]+(backend[\\/]+server\.py|local_pc[\\/]+pc_sync_agent\.py))"
    )


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "start-all"
    if mode in ("start-all", "start", "launch-pwa"):
        start_server_hidden()
        start_worker_hidden()
        start_whatsapp_bridge_hidden()
        start_student_attendance_hidden()
    elif mode == "stop":
        stop_all_hidden()
    elif mode == "restart":
        stop_all_hidden()
        time.sleep(1.0)
        start_server_hidden()
        start_worker_hidden()
        start_whatsapp_bridge_hidden()
        start_student_attendance_hidden()
    elif mode == "status":
        srv = _is_port_open("127.0.0.1", PORT) or _is_process_running(r"manage\.py\s+runserver")
        wrk = _is_process_running(r"manage\.py\s+run_sync_worker")
        brg = _is_port_open("127.0.0.1", BRIDGE_PORT) or _is_process_running(r"whatsapp-bridge[\\/]+index\.js")
        sa_port = int(os.getenv("SA_SERVER_PORT", "8770") or 8770)
        sa_srv = _is_port_open("127.0.0.1", sa_port) or _is_process_running(r"student_attendance[\\/]+backend[\\/]+server\.py")
        sa_wrk = _is_process_running(r"student_attendance[\\/]+local_pc[\\/]+pc_sync_agent\.py")
        print(f"server={srv} worker={wrk} bridge={brg} sa_server={sa_srv} sa_worker={sa_wrk}")
    if mode == "launch-pwa":
        open_pwa_window()


if __name__ == "__main__":
    main()
