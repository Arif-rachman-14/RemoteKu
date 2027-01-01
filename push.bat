@echo off
cd /d "%~dp0"
where git >nul 2>&1 || (echo Git belum ada. Pasang dari https://git-scm.com/downloads & pause & exit /b)
if not exist .git (git init -b main & git remote add origin https://github.com/alexyugo14/RemoteKu.git)
git fetch origin || (pause & exit /b)
git reset origin/main
git config user.name "Arif Rachman"
git config user.email >nul || (set /p EM=Email GitHub Anda: )
if defined EM git config user.email "%EM%"
git add .
git commit -m "RemoteKu: remote desktop via browser, lisensi MIT"
git push -u origin main && echo BERHASIL di-push. || echo GAGAL, screenshot jendela ini.
pause
