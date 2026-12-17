@echo off
chcp 65001 >nul
setlocal

REM Switch to script directory if app\main.py is here, otherwise use C:\Project\AI_SmartHome
if exist "%~dp0app\main.py" (
    cd /d "%~dp0"
) else (
    cd /d "C:\Project\AI_SmartHome"
)

if not exist "app\main.py" (
    echo [ERROR] Could not find app\main.py in %CD%
    echo Please place this file inside C:\Project\AI_SmartHome
    pause
    exit /b 1
)

REM Prepare logs directory and timestamps
if not exist "logs" mkdir "logs"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd"') do set "TODAY=%%i"
for /f "delims=" %%i in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd HH:mm:ss'"') do set "NOW=%%i"

set "LAUNCHER_LOG=%CD%\logs\launcher_%TODAY%.log"
set "SERVER_LOG=%CD%\logs\server_%TODAY%.log"
set "TUNNEL_LOG=%CD%\logs\tunnel_%TODAY%.log"

REM Auto-detect virtual environment or fall back to global python
set "PY_EXE=python"
if exist ".venv\Scripts\python.exe" (
    set "PY_EXE=%CD%\.venv\Scripts\python.exe"
)

echo ============================================================
echo   Starting AI SmartHome v3.0.0 (Port 8095) + Cloudflare
echo   Logs folder: %CD%\logs
echo ============================================================
echo.

>> "%LAUNCHER_LOG%" echo [%NOW%] === START AI SmartHome (PY=%PY_EXE%) ===

echo [1/3] Starting FastAPI Uvicorn server on 0.0.0.0:8095 ...
>> "%LAUNCHER_LOG%" echo [%NOW%] Starting Uvicorn server, log file: %SERVER_LOG%
start "AI SmartHome Server (8095)" powershell -NoExit -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "& '%PY_EXE%' -m uvicorn app.main:app --host 0.0.0.0 --port 8095 --reload 2>&1 | ForEach-Object { $_.ToString() } | Tee-Object -FilePath '%SERVER_LOG%' -Append"

timeout /t 3 /nobreak >nul

echo [2/3] Starting Cloudflare Quick Tunnel ...
where cloudflared >nul 2>&1
if %errorlevel%==0 (
    >> "%LAUNCHER_LOG%" echo [%NOW%] Starting cloudflared tunnel, log file: %TUNNEL_LOG%
    start "AI SmartHome Cloudflare Tunnel" powershell -NoExit -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "cloudflared tunnel --url http://127.0.0.1:8095 2>&1 | ForEach-Object { $_.ToString() } | Tee-Object -FilePath '%TUNNEL_LOG%' -Append"
) else (
    echo [WARN] cloudflared not found in PATH. Skipping tunnel.
    >> "%LAUNCHER_LOG%" echo [%NOW%] WARN: cloudflared not found in PATH
)

echo [3/3] Opening AI SmartHome in browser ...
start "" "http://127.0.0.1:8095"
>> "%LAUNCHER_LOG%" echo [%NOW%] Opened http://127.0.0.1:8095 in default browser

echo.
echo Done! Live logs are visible on screen AND saved to %CD%\logs\
echo Run stop_ai_smarthome.bat when finished to close both services safely.
timeout /t 4 >nul
endlocal
