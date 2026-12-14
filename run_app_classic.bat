@echo off
REM AEGIS - start the CLASSIC interface (Streamlit) at http://localhost:8502 (decision D-040).
REM Fallback until the new interface (run_app.bat, port 8501) has passed QA. Stop it with Ctrl+C.
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo The virtual environment is missing. Run setup.bat first.
    pause
    goto :eof
)
echo Starting the classic AEGIS interface ... your browser will open at http://localhost:8502
".venv\Scripts\python.exe" -m streamlit run app\Home.py --server.port 8502
endlocal
