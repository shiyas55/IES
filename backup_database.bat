@echo off
setlocal
cd /d "%~dp0"

if not exist "backups" mkdir "backups"

for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set TS=%%I
set DEST=backups\attendance_db_%TS%.sqlite3

if exist "backend\db.sqlite3" (
    ".venv\Scripts\python.exe" -c "import sqlite3, sys; s=sqlite3.connect(r'backend\db.sqlite3'); d=sqlite3.connect(sys.argv[1]); s.backup(d); d.close(); s.close()" "%DEST%"
    echo Backup created safely at %DEST%
) else (
    echo ERROR: backend\db.sqlite3 not found.
    exit /b 1
)
