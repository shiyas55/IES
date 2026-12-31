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

echo Configuring silent Windows auto-start & same-network LAN access for IES Attendance...

rem 1. Open Windows Firewall for ports 8765 & 8770 on LAN/Wi-Fi (requests admin only if needed)
netsh advfirewall firewall show rule name="IES Attendance LAN 8765" >nul 2>&1
if errorlevel 1 (
    netsh advfirewall firewall add rule name="IES Attendance LAN 8765" dir=in action=allow protocol=TCP localport=8765,8770 profile=any >nul 2>&1
    if errorlevel 1 (
        echo Requesting Windows Administrator permission once to allow ports 8765 & 8770 on same network...
        powershell -NoProfile -Command "Start-Process -FilePath 'netsh' -ArgumentList 'advfirewall firewall add rule name=\"IES Attendance LAN 8765\" dir=in action=allow protocol=TCP localport=8765,8770 profile=any' -Verb RunAs -Wait" >nul 2>&1
    )
)

rem 2. Register Scheduled Tasks binding 0.0.0.0:8765 so all LAN devices can connect automatically
schtasks /Create /TN "IES_Attendance_Worker" /TR "\"%PYTHONW%\" \"%ROOT%\backend\manage.py\" run_sync_worker" /SC ONSTART /DELAY 0000:15 /RU "%USERNAME%" /F >nul 2>&1
if errorlevel 1 (
    schtasks /Create /TN "IES_Attendance_Worker" /TR "\"%PYTHONW%\" \"%ROOT%\backend\manage.py\" run_sync_worker" /SC ONLOGON /F >nul 2>&1
)

schtasks /Create /TN "IES_Attendance_Server" /TR "\"%PYTHONW%\" \"%ROOT%\backend\manage.py\" runserver 0.0.0.0:8765 --noreload" /SC ONSTART /DELAY 0000:10 /RU "%USERNAME%" /F >nul 2>&1
if errorlevel 1 (
    schtasks /Create /TN "IES_Attendance_Server" /TR "\"%PYTHONW%\" \"%ROOT%\backend\manage.py\" runserver 0.0.0.0:8765 --noreload" /SC ONLOGON /F >nul 2>&1
)

rem 3. Ensure clean single Startup folder shortcut using pythonw.exe (zero console popup, starts server+worker+bridge)
"%PYTHON_EXE%" -c "import os, win32com.client; d=os.path.join(os.environ['APPDATA'], r'Microsoft\Windows\Start Menu\Programs\Startup'); old=os.path.join(d, 'IES Attendance AutoStart.lnk'); (os.remove(old) if os.path.exists(old) else None); s=win32com.client.Dispatch('WScript.Shell'); lnk=s.CreateShortcut(os.path.join(d, 'IES_Attendance_Silent.lnk')); lnk.TargetPath=r'%PYTHONW%'; lnk.Arguments=r'\"%ROOT%\backend\service_runner.py\" start-all'; lnk.WorkingDirectory=r'%ROOT%'; lnk.WindowStyle=7; lnk.Save(); print('[OK] Startup shortcut updated:', lnk.FullName)"

echo Restarting background services silently on 0.0.0.0:8765...
"%PYTHON_EXE%" "%ROOT%\backend\service_runner.py" restart
"%PYTHON_EXE%" -c "import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.connect(('192.168.1.1',80)); ip=s.getsockname()[0]; s.close(); print('[OK] Same-network URL: http://' + ip + ':8765/  and  http://' + socket.gethostname().lower() + '.local:8765/')" 2>nul
echo [OK] Silent auto-run & same-network setup complete.
endlocal
