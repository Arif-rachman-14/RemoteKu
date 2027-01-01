$dir = Split-Path $PSScriptRoot
if (!(Test-Path "$dir\data\backup.json") -or !(Test-Path "$dir\venv\ok3")) { Write-Host 'Jalankan INSTALL.bat dulu.' -ForegroundColor Red; return }
$old = if (Test-Path "$dir\data\kode.txt") { (Get-Content "$dir\data\kode.txt" -Raw).Trim() } else { '' }
if ($old.Length -ge 12 -and $old -notmatch '[^\x21-\x7E]') { $pw = $old; Write-Host 'Password lama dipakai.' }
else { $pw = Read-Host 'Password baru (minimal 12 karakter)' }
if ($pw.Length -lt 12 -or $pw -match '[^\x21-\x7E]') { Write-Host 'Batal: minimal 12 karakter, tanpa spasi.' -ForegroundColor Red; return }
$ps = "$dir\windows\PsExec64.exe"
if (!(Test-Path $ps)) {
  [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
  Invoke-WebRequest 'https://download.sysinternals.com/files/PSTools.zip' -OutFile "$env:TEMP\pstools.zip" -UseBasicParsing
  Expand-Archive "$env:TEMP\pstools.zip" "$env:TEMP\pstools" -Force
  Copy-Item "$env:TEMP\pstools\PsExec64.exe" $ps
}
if ((Get-AuthenticodeSignature $ps).Status -ne 'Valid') { Write-Host 'PsExec tidak valid.' -ForegroundColor Red; return }
Set-Content "$dir\data\kode.txt" $pw -Encoding ascii
Stop-ScheduledTask RemoteKu -ErrorAction SilentlyContinue
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -ge 8765 -and $_.LocalPort -le 8799 -and (Get-Process -Id $_.OwningProcess).ProcessName -like 'python*' } | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$dir\windows\run-system.ps1`""
$t = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$s = New-ScheduledTaskSettingsSet -ExecutionTimeLimit 0 -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask RemoteKu -Action $a -Trigger $t -Settings $s -RunLevel Highest -Force | Out-Null
Start-ScheduledTask RemoteKu
Write-Host 'Mode UAC terpasang.'
