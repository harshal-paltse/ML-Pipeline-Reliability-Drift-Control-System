@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo   Sydrel - The Reliability Layer for AI
echo ============================================

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Virtual environment not found.
    echo Run setup_first_time.bat first.
    exit /b 1
)

if not exist "frontend\node_modules" (
    echo ERROR: Frontend dependencies not installed.
    echo Run setup_first_time.bat first.
    exit /b 1
)

echo [1/2] Starting Sydrel backend...
start "Sydrel Backend" cmd /k ".venv\Scripts\python.exe -m uvicorn sydrel.server.app:create_app --factory --host 127.0.0.1 --port 8001"

echo [2/2] Starting Sydrel frontend...
start "Sydrel Frontend" /D "%~dp0frontend" cmd /k "npm run dev -- --host 127.0.0.1 --port 5173 --strictPort"

echo.
echo Backend:  http://127.0.0.1:8001
echo Health:   http://127.0.0.1:8001/health
echo API Docs: http://127.0.0.1:8001/docs
echo Frontend: http://localhost:5173
echo.
echo Check both terminal windows for startup errors.
endlocal
