@echo off
set "PATH=%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin;C:\Program Files\Docker\Docker\resources\bin;%PATH%"
echo ========================================================
echo  Stopping Thesis Services
echo ========================================================

docker compose down

echo.
echo All services stopped.
pause

