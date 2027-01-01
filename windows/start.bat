@echo off
title RemoteKu
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
cd /d "%~dp0.."
if not exist venv\ok3 (
  py -3 -m venv venv 2>nul || python -m venv venv
  if not exist venv\Scripts\python.exe (
    echo Python belum ada. Install dari python.org, centang "Add to PATH", lalu jalankan lagi.
    pause & exit /b
  )
  venv\Scripts\python -m pip install aiohttp mss pillow psutil || (echo Install gagal, cek internet. & pause & exit /b)
  echo ok> venv\ok3
)
if "%1"=="install" set ONLYINSTALL=1
netsh advfirewall firewall delete rule name=RemoteKu >nul 2>&1
netsh advfirewall firewall add rule name=RemoteKu dir=in action=allow protocol=TCP localport=8765-8799 remoteip=LocalSubnet,100.64.0.0/10 >nul
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
if defined ONLYINSTALL exit /b
:loop
venv\Scripts\python app\server.py
echo Server berhenti, mulai ulang 5 detik lagi...
timeout /t 5 >nul
goto loop
