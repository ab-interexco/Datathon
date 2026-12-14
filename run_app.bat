@echo off
REM AEGIS MVP - start the web interface (Streamlit). Stop it with Ctrl+C in this window.
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo The virtual environment is missing. Run setup.bat first.
    pause
    goto :eof
)
echo Starting AEGIS ... your browser will open at http://localhost:8501
".venv\Scripts\python.exe" -m streamlit run app\Home.py
endlocal
