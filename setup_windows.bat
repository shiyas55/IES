@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo  Irshad English School - Smart Attendance Setup (Windows)
echo ============================================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/5] Creating Python virtual environment...
    python -m venv .venv
) else (
    echo [1/5] Python virtual environment already exists.
)

echo [2/5] Installing Python dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt

if not exist ".env" (
    echo [3/5] Creating .env from .env.example...
    copy ".env.example" ".env" >nul
    echo IMPORTANT: Please edit .env to set DJANGO_SECRET_KEY and ADMIN_INITIAL_PASSWORD.
) else (
    echo [3/5] .env already exists.
)

echo [4/5] Running Django database migrations...
".venv\Scripts\python.exe" backend\manage.py migrate
".venv\Scripts\python.exe" backend\manage.py seed_admin

if exist "frontend\package.json" (
    where node >nul 2>&1
    if %errorlevel%==0 (
        echo [5/5] Installing frontend packages and building UI...
        pushd frontend
        call npm.cmd install
        call npm.cmd run build
        popd
    ) else (
        echo [5/5] WARNING: Node.js not found on PATH. Install Node.js LTS to rebuild frontend.
    )
)

echo [6/6] Creating Desktop PWA app shortcut...
call create_desktop_shortcut.bat

echo.
echo Setup complete. Use the "IES Attendance" Desktop icon or start_application.bat to launch.
pause
