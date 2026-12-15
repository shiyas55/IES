@echo off
setlocal
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "PYTHONW=%ROOT%\.venv\Scripts\pythonw.exe"
set "PYTHON_EXE=%ROOT%\.venv\Scripts\python.exe"

if not exist "%PYTHONW%" (
    echo [ERROR] Python virtualenv not found at "%PYTHONW%".
    exit /b 1
)

echo Configuring silent Windows auto-start for IES Live Attendance...

schtasks /Create /TN "IES_Attendance_Worker" /TR "\"%PYTHONW%\" \"%ROOT%\backend\manage.py\" run_sync_worker" /SC ONSTART /DELAY 0000:15 /RU "%USERNAME%" /F >nul 2>&1
if errorlevel 1 (
    schtasks /Create /TN "IES_Attendance_Worker" /TR "\"%PYTHONW%\" \"%ROOT%\backend\manage.py\" run_sync_worker" /SC ONLOGON /F >nul 2>&1
)

schtasks /Create /TN "IES_Attendance_Server" /TR "\"%PYTHONW%\" \"%ROOT%\backend\manage.py\" runserver 127.0.0.1:8765 --noreload" /SC ONSTART /DELAY 0000:10 /RU "%USERNAME%" /F >nul 2>&1
if errorlevel 1 (
    schtasks /Create /TN "IES_Attendance_Server" /TR "\"%PYTHONW%\" \"%ROOT%\backend\manage.py\" runserver 127.0.0.1:8765 --noreload" /SC ONLOGON /F >nul 2>&1
)

rem Always ensure non-admin Startup folder shortcut using pythonw.exe (zero console popup)
"%PYTHON_EXE%" -c "import os, win32com.client; s=win32com.client.Dispatch('WScript.Shell'); lnk=s.CreateShortcut(os.path.join(os.environ['APPDATA'], r'Microsoft\Windows\Start Menu\Programs\Startup', 'IES_Attendance_Silent.lnk')); lnk.TargetPath=r'%PYTHONW%'; lnk.Arguments=r'\"%ROOT%\backend\service_runner.py\" start'; lnk.WorkingDirectory=r'%ROOT%'; lnk.WindowStyle=7; lnk.Save(); print('[OK] Startup shortcut updated:', lnk.FullName)"

echo Starting background services silently...
"%PYTHON_EXE%" "%ROOT%\backend\service_runner.py" start
echo [OK] Silent background services started.
endlocal
