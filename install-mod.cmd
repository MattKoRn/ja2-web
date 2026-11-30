@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-mod.ps1"
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" echo Installation incomplete. See the message above.
pause
exit /b %RESULT%
