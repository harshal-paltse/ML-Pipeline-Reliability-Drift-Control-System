@echo off
setlocal
cd /d "%~dp0"

echo ========================================
echo Sydrel - First Time Setup
echo ========================================

python --version
if errorlevel 1 goto :fail

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto :fail
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :fail

".venv\Scripts\python.exe" -m pip install -e ".[cli,server,safe-models,dev]"
if errorlevel 1 goto :fail

".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto :fail

pushd frontend
call npm ci
if errorlevel 1 (
    popd
    goto :fail
)
popd

echo.
echo Sydrel setup completed successfully.
echo Run backend\start_backend.bat to start the API.
echo Run npm run dev inside frontend to start the dashboard.
exit /b 0

:fail
echo ERROR: Sydrel setup failed.
exit /b 1
