@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 play-local.py %*
    goto done
)
where python >nul 2>nul
if not errorlevel 1 (
    python play-local.py %*
    goto done
)
echo Python 3.8 or newer is required for the tiny local HTML server.
echo Install Python from https://www.python.org/downloads/ and run this again.
pause
exit /b 1
:done
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
