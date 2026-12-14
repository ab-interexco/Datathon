@echo off
REM AEGIS - start the application (new interface + local API) at http://localhost:8501 (decision D-040).
REM Stop it with Ctrl+C in this window. The classic interface is still available: run_app_classic.bat
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo The virtual environment is missing. Run setup.bat first, then start run_app.bat again.
    pause
    goto :eof
)
".venv\Scripts\python.exe" -c "import fastapi, uvicorn" 2>nul
if errorlevel 1 (
    echo Some libraries of the new interface are missing. Run setup.bat again, then start run_app.bat.
    pause
    goto :eof
)
if not exist "web\dist\index.html" echo Note: the interface is not built yet. The page will explain what to do; the classic interface still works with run_app_classic.bat
echo.
echo Starting AEGIS ... your browser will open at http://localhost:8501
echo Keep this window open while you use AEGIS. Press Ctrl+C here to stop it.
echo.
REM Open the browser as soon as the server answers (waits at most 60 seconds).
start "" /b ".venv\Scripts\python.exe" -m api.open_browser 8501
".venv\Scripts\python.exe" -m uvicorn api.main:app --host 127.0.0.1 --port 8501
if errorlevel 1 (
    echo.
    echo AEGIS stopped with an error, see the message above.
    echo If it says the address or port is already in use, AEGIS is probably already running:
    echo open http://localhost:8501 in your browser, or close the other AEGIS window first.
    pause
)
endlocal
