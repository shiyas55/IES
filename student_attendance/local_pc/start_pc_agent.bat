@echo off
setlocal
cd /d "%~dp0\.."
if exist "..\.venv\Scripts\pythonw.exe" (
    "..\.venv\Scripts\pythonw.exe" "%~dp0runner.py" start
) else (
    start "" wscript.exe "%~dp0start_pc_agent_hidden.vbs"
)
echo [OK] IES Student Attendance Server (port 8770) and Auto-WhatsApp PC Sync started silently.
endlocal
