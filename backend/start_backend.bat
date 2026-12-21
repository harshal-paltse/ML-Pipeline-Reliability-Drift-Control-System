@echo off
setlocal
cd /d "%~dp0.."

echo ========================================
echo Sydrel - Reliability API
echo ========================================

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Run setup_first_time.bat first.
    exit /b 1
)

echo API: http://127.0.0.1:8001
echo Docs: http://127.0.0.1:8001/docs

".venv\Scripts\python.exe" -m uvicorn sydrel.server.app:create_app --factory --host 127.0.0.1 --port 8001

exit /b %errorlevel%
