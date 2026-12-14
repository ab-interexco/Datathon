@echo off
REM AEGIS MVP - one-time setup on Windows (NFR-05).
REM Creates the virtual environment .venv and installs the pinned libraries.
setlocal
cd /d "%~dp0"
echo.
echo === AEGIS setup ===
echo.
if exist ".venv\Scripts\python.exe" (
    echo Virtual environment .venv already exists - reusing it.
) else (
    echo Creating the virtual environment .venv ...
    python -m venv .venv
    if errorlevel 1 (
        py -3 -m venv .venv
    )
    if not exist ".venv\Scripts\python.exe" (
        echo.
        echo ERROR: could not create .venv. Install Python 3.11 or newer from python.org
        echo and tick "Add python.exe to PATH" during installation, then run setup.bat again.
        goto :end
    )
)
echo.
echo Installing the libraries listed in requirements.txt (this can take a few minutes) ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo ERROR: the installation of the libraries failed. Check your internet connection
    echo and run setup.bat again.
    goto :end
)
echo.
echo Checking the installation ...
".venv\Scripts\python.exe" -c "import aegis, pandas, scipy.stats, streamlit, ruptures, plotly; print('AEGIS', aegis.__version__, 'is ready.')"
if errorlevel 1 (
    echo.
    echo WARNING: a library could not be loaded. See the message above.
    goto :end
)
REM scikit-learn is only used by the optional Isolation Forest method (M5, off by default).
".venv\Scripts\python.exe" -c "import sklearn" 2>nul
if errorlevel 1 (
    echo Note: scikit-learn could not be loaded on this PC; only the optional method M5 needs it.
)
echo.
echo Setup finished. Start the application with run_app.bat
echo or use the command line:  .venv\Scripts\python -m aegis --help
:end
echo.
pause
endlocal
