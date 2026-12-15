@echo off
setlocal
cd /d "%~dp0"

powershell -NoProfile -Command ^
  "$ws = New-Object -ComObject WScript.Shell; " ^
  "$desktop = [Environment]::GetFolderPath('Desktop'); " ^
  "$lnkDesktop = Join-Path $desktop 'IES Attendance.lnk'; " ^
  "$sc1 = $ws.CreateShortcut($lnkDesktop); " ^
  "$sc1.TargetPath = 'wscript.exe'; " ^
  "$sc1.Arguments = '\"%~dp0launch_pwa_hidden.vbs\"'; " ^
  "$sc1.WorkingDirectory = '%~dp0'; " ^
  "$sc1.IconLocation = '%~dp0ies_attendance.ico,0'; " ^
  "$sc1.Description = 'Irshad English School - Smart Attendance App'; " ^
  "$sc1.Save(); " ^
  "$startup = [Environment]::GetFolderPath('Startup'); " ^
  "$lnkStartup = Join-Path $startup 'IES Attendance AutoStart.lnk'; " ^
  "$sc2 = $ws.CreateShortcut($lnkStartup); " ^
  "$sc2.TargetPath = 'wscript.exe'; " ^
  "$sc2.Arguments = '\"%~dp0start_hidden.vbs\"'; " ^
  "$sc2.WorkingDirectory = '%~dp0'; " ^
  "$sc2.IconLocation = '%~dp0ies_attendance.ico,0'; " ^
  "$sc2.Description = 'Irshad English School - Background Attendance AutoStart (Hidden)'; " ^
  "$sc2.Save(); " ^
  "Write-Output ('Desktop shortcut: ' + $lnkDesktop); " ^
  "Write-Output ('Startup auto-run shortcut: ' + $lnkStartup)"
