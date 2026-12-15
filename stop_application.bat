@echo off
setlocal
powershell -NoProfile -WindowStyle Hidden -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'backend\\manage\.py\s+(runserver|run_sync_worker)|backend\\service_runner\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
echo Background services stopped.
