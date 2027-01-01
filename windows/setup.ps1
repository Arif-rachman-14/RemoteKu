param([switch]$Restore)
$dir = Split-Path $PSScriptRoot; $bak = "$dir\data\backup.json"
New-Item "$dir\data" -ItemType Directory -Force | Out-Null
$items = @(
 @('HKCU:\Control Panel\Desktop','ScreenSaveActive','0','String'),
 @('HKCU:\Control Panel\Desktop','ScreenSaverIsSecure','0','String'),
 @('HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Winlogon','EnableGoodbye',0,'DWord'),
 @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System','InactivityTimeoutSecs',0,'DWord'),
 @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System','PromptOnSecureDesktop',0,'DWord'))
$wu = 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings'
$start = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
$end = (Get-Date).ToUniversalTime().AddDays(14).ToString('yyyy-MM-ddTHH:mm:ssZ')
$pause = @{PauseUpdatesStartTime=$start; PauseUpdatesExpiryTime=$end; PauseFeatureUpdatesStartTime=$start
 PauseFeatureUpdatesEndTime=$end; PauseQualityUpdatesStartTime=$start; PauseQualityUpdatesEndTime=$end}

if ($Restore) {
  & powershell -NoProfile -ExecutionPolicy Bypass -File "$PSScriptRoot\cek.ps1"
  if ($LASTEXITCODE -ne 0) { return }
  if (!(Test-Path $bak)) { Write-Host 'Tidak ada backup.'; return }
  $b = Get-Content $bak -Raw | ConvertFrom-Json
  powercfg /setactive $b.scheme; powercfg /delete $b.newScheme
  foreach ($r in $b.reg) {
    if ($null -eq $r.value) { Remove-ItemProperty $r.path $r.name -ErrorAction SilentlyContinue }
    else { Set-ItemProperty $r.path $r.name $r.value }
  }
  $pause.Keys | ForEach-Object { Remove-ItemProperty $wu $_ -ErrorAction SilentlyContinue }
  Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -ge 8765 -and $_.LocalPort -le 8799 -and (Get-Process -Id $_.OwningProcess).ProcessName -like 'python*' } | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
  Unregister-ScheduledTask RemoteKu -Confirm:$false -ErrorAction SilentlyContinue
  netsh advfirewall firewall delete rule name=RemoteKu | Out-Null
  $ts = "$env:ProgramFiles\Tailscale\tailscale.exe"
  if (Test-Path $ts) { & $ts set --unattended=false }
  Remove-Item $bak
  Write-Host 'Setelan dipulihkan. Tutup jendela server RemoteKu.'; return
}

if (!(Test-Path $bak)) {
  $old = [regex]::Match((powercfg /getactivescheme), '[0-9a-f-]{36}').Value
  $new = [guid]::NewGuid().ToString()
  $reg = foreach ($i in $items) { @{path=$i[0]; name=$i[1]; value=(Get-ItemProperty $i[0] -ErrorAction SilentlyContinue).($i[1])} }
  powercfg /duplicatescheme $old $new | Out-Null
  @{scheme=$old; newScheme=$new; reg=$reg} | ConvertTo-Json -Depth 4 | Set-Content $bak
}
powercfg /setactive (Get-Content $bak -Raw | ConvertFrom-Json).newScheme
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /change monitor-timeout-ac 5
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setacvalueindex SCHEME_CURRENT SUB_NONE CONSOLELOCK 0
powercfg /setactive SCHEME_CURRENT
foreach ($i in $items) { New-ItemProperty $i[0] $i[1] -Value $i[2] -PropertyType $i[3] -Force | Out-Null }
$pause.GetEnumerator() | ForEach-Object { New-ItemProperty $wu $_.Key -Value $_.Value -PropertyType String -Force | Out-Null }
$ts = "$env:ProgramFiles\Tailscale\tailscale.exe"
if (Test-Path $ts) { & $ts set --unattended=true; Write-Host 'Tailscale unattended: diminta aktif' }
else { Write-Host 'PERHATIAN: Tailscale tidak ditemukan' }
Start-Process "$PSScriptRoot\start.bat" -ArgumentList install -Wait
if (!(Test-Path "$dir\venv\ok3")) { Write-Host 'GAGAL: instalasi belum berhasil.' -ForegroundColor Red; return }
$a = New-ScheduledTaskAction -Execute "$dir\venv\Scripts\pythonw.exe" -Argument 'app\server.py' -WorkingDirectory $dir
$t = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$s = New-ScheduledTaskSettingsSet -ExecutionTimeLimit 0 -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 99 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask RemoteKu -Action $a -Trigger $t -Settings $s -RunLevel Highest -Force | Out-Null
Start-ScheduledTask RemoteKu
Write-Host "Selesai. Update di-pause sampai $end (UTC)."
