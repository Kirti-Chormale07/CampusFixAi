@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo CampusFix AI is not set up yet. Run setup.bat first.
    pause
    exit /b 1
)

set PORT=8501
echo Starting CampusFix AI on http://localhost:%PORT%
echo Press Ctrl+C in this window to stop the service.
echo.
start "" cmd /c "timeout /t 4 /nobreak >nul & start http://localhost:%PORT%"
".venv\Scripts\python.exe" -m streamlit run app.py --server.port %PORT% --server.headless true
exit /b %errorlevel%
