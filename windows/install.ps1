$dir = Split-Path $PSScriptRoot
# tutup server lama dan jendela start.bat agar tidak berebut port
Get-CimInstance Win32_Process -Filter "name='cmd.exe'" | Where-Object { $_.CommandLine -like '*start.bat*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Stop-ScheduledTask RemoteKu -ErrorAction SilentlyContinue
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -ge 8765 -and $_.LocalPort -le 8799 -and (Get-Process -Id $_.OwningProcess).ProcessName -like 'python*' } | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }

# sudah pernah terpasang lengkap: cukup nyalakan ulang, lewati semua setup
$task = Get-ScheduledTask RemoteKu -ErrorAction SilentlyContinue
$need = 'venv\ok3', 'data\backup.json', 'data\kode.txt', 'windows\PsExec64.exe'
$installed = $task -and $task.Actions[0].Arguments -like "*$dir\windows\run-system.ps1*" -and
  !($need | Where-Object { !(Test-Path -LiteralPath "$dir\$_") })
if ($installed) {
  Write-Host 'RemoteKu sudah terpasang, setup dilewati. Menyalakan ulang...'
  Start-ScheduledTask RemoteKu
} else {
if (!(Test-Path "$env:ProgramFiles\Tailscale\tailscale.exe")) {
  if ((Read-Host 'Tailscale belum terpasang. Pasang sekarang? (y/n)') -eq 'y') {
    winget install -e --id Tailscale.Tailscale
    Read-Host 'Login Tailscale dari ikon di taskbar, lalu tekan Enter'
  }
}
& "$PSScriptRoot\setup.ps1"
Start-Sleep 8
& "$PSScriptRoot\mode-uac.ps1"
}
Start-Sleep 8

$sys = Get-CimInstance Win32_Process -Filter "name='pythonw.exe'" | Where-Object { (Invoke-CimMethod -InputObject $_ -MethodName GetOwner).User -eq 'SYSTEM' }
if ($sys) {
  $port = (Get-Content "$dir\data\port.txt" -ErrorAction SilentlyContinue)
  Write-Host "BERHASIL. Server jalan sebagai SYSTEM di port $port." -ForegroundColor Green
} else {
  Write-Host 'BELUM BERHASIL: server SYSTEM tidak ditemukan. Screenshot jendela ini.' -ForegroundColor Red
}
