@echo off
cd /d "%~dp0"
if not exist venv\ok3 (
  py -3 -V >nul 2>&1 || python -V >nul 2>&1 || (winget install -e --id Python.Python.3.12 & echo Jalankan run.bat sekali lagi. & pause & exit /b)
  py -3 -m venv venv 2>nul || python -m venv venv
  venv\Scripts\python -m pip install aiohttp mss pillow psutil || (pause & exit /b)
  echo ok> venv\ok3
)
venv\Scripts\python app\manage.py
pause
