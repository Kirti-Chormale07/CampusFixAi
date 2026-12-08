@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo  CampusFix AI - first-time setup
echo ==========================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY=py -3"
) else (
    set "PY=python"
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating virtual environment...
    %PY% -m venv .venv
    if errorlevel 1 goto :error
) else (
    echo [1/4] Virtual environment already exists.
)

echo [2/4] Installing dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo [3/4] Preparing .env with generated credentials...
".venv\Scripts\python.exe" scripts\init_env.py
if errorlevel 1 goto :error

echo [4/4] Initialising the database...
".venv\Scripts\python.exe" -c "from campusfix import seed; seed.ensure_seeded()"
if errorlevel 1 goto :error

echo.
echo Setup complete.
echo Start the service with: start.bat
echo.
pause
exit /b 0

:error
echo.
echo Setup failed. Review the message above and try again.
pause
exit /b 1
