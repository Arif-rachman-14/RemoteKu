@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\cek.ps1" || (pause & exit /b)
powershell -NoProfile -Command "Stop-ScheduledTask RemoteKu -ErrorAction SilentlyContinue; Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -ge 8765 -and $_.LocalPort -le 8799 -and (Get-Process -Id $_.OwningProcess).ProcessName -like 'python*' } | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }"
echo RemoteKu dihentikan.
pause
