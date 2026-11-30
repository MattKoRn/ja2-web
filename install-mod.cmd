@echo off
setlocal
cd /d "%~dp0"
where docker >nul 2>nul || (echo Install and start Docker Desktop first. & pause & exit /b 1)
docker info >nul 2>nul || (echo Start Docker Desktop first. & pause & exit /b 1)
docker image inspect ja2-builder:1 >nul 2>nul
if errorlevel 1 (
  docker build -t ja2-builder:1 -f Dockerfile.builder .
  if errorlevel 1 goto failed
)
docker build --build-arg CLOUD_LOCKER=0 -t ja2-web-mod:local .
if errorlevel 1 goto failed
docker container inspect ja2-web-mod >nul 2>nul
if not errorlevel 1 docker rm -f ja2-web-mod
docker run -d --restart unless-stopped --name ja2-web-mod -p 127.0.0.1:8795:80 ja2-web-mod:local
if errorlevel 1 goto failed
powershell -NoProfile -Command "$p=Join-Path ([Environment]::GetFolderPath('Desktop')) 'JA2 Web Mod.url'; Set-Content -LiteralPath $p -Value @('[InternetShortcut]','URL=http://127.0.0.1:8795/')"
if errorlevel 1 goto failed
start "" "http://127.0.0.1:8795/"
echo Installed. Select your legally owned JA2 Data folder in the launcher.
pause
exit /b 0
:failed
echo Build or installation failed. See the Docker output above.
pause
exit /b 1
