@echo off
chcp 65001 >nul
setlocal

if exist "%~dp0app\main.py" (
    cd /d "%~dp0"
) else if exist "C:\Project\AI_SmartHome" (
    cd /d "C:\Project\AI_SmartHome"
)

if not exist "logs" mkdir "logs"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd"') do set "TODAY=%%i"
for /f "delims=" %%i in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd HH:mm:ss'"') do set "NOW=%%i"
set "LAUNCHER_LOG=%CD%\logs\launcher_%TODAY%.log"

echo Stopping AI SmartHome services...
>> "%LAUNCHER_LOG%" echo [%NOW%] === STOP AI SmartHome requested ===

taskkill /F /IM cloudflared.exe >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq AI SmartHome Server (8095)*" /T >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq AI SmartHome Cloudflare Tunnel*" /T >nul 2>&1

>> "%LAUNCHER_LOG%" echo [%NOW%] Stopped AI SmartHome Server and Cloudflare Tunnel
echo AI SmartHome Server and Cloudflare Tunnel have been stopped.
timeout /t 3 >nul
endlocal
