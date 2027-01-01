$dir = Split-Path $PSScriptRoot
$sid = (Get-Process -Id $PID).SessionId
& "$dir\windows\PsExec64.exe" -accepteula -nobanner -i $sid -s -d -w "$dir" "$dir\venv\Scripts\pythonw.exe" app\server.py
