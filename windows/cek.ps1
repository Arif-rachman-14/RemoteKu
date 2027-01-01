$f = "$PSScriptRoot\..\data\kode.txt"
$pw = if (Test-Path $f) { (Get-Content $f -Raw).Trim() } else { exit 0 }
$in = Read-Host 'Password untuk menghentikan RemoteKu' -AsSecureString
if ((New-Object Net.NetworkCredential('', $in)).Password -cne $pw) { Write-Host 'Password salah. Dibatalkan.' -ForegroundColor Red; exit 1 }
exit 0
