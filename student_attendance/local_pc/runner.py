"""Detached windowless launcher for IES Standalone Student Attendance server & PC WhatsApp worker."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

LOCAL_PC_DIR = Path(__file__).resolve().parent
PROJ_DIR = LOCAL_PC_DIR.parent
ROOT_DIR = PROJ_DIR.parent

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
CREATE_BREAKAWAY_FROM_JOB = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)


def _pythonw() -> str:
    cand = ROOT_DIR / ".venv" / "Scripts" / "pythonw.exe"
    return str(cand) if cand.exists() else sys.executable


def _is_port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _spawn_hidden(cmd: list[str], log_name: str) -> None:
    log_fp = open(LOCAL_PC_DIR / log_name, "a", encoding="utf-8")
    flags = CREATE_NO_WINDOW | getattr(subprocess, "DETACHED_PROCESS", 8)
    si = None
    if os.name == "nt":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
    try:
        subprocess.Popen(
            cmd,
            cwd=str(PROJ_DIR),
            stdout=log_fp,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=flags | CREATE_BREAKAWAY_FROM_JOB,
            startupinfo=si,
        )
    except OSError:
        subprocess.Popen(
            cmd,
            cwd=str(PROJ_DIR),
            stdout=log_fp,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=flags,
            startupinfo=si,
        )


def start_all() -> None:
    port = int(os.getenv("SA_SERVER_PORT", "8770") or 8770)
    if not _is_port_open("127.0.0.1", port):
        _spawn_hidden([_pythonw(), str(PROJ_DIR / "backend" / "server.py")], "server.log")
    _spawn_hidden([_pythonw(), str(LOCAL_PC_DIR / "pc_sync_agent.py")], "pc_agent_stdout.log")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "start"
    if mode == "status":
        port = int(os.getenv("SA_SERVER_PORT", "8770") or 8770)
        print(f"sa_server={_is_port_open('127.0.0.1', port)}")
    else:
        start_all()
