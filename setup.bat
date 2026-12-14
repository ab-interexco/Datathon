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
".venv\Scripts\python.exe" -c "import aegis, pandas, scipy.stats, streamlit, ruptures, plotly, fastapi, uvicorn, api.main; print('AEGIS', aegis.__version__, 'is ready.')"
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
call :web_tools
echo.
echo Setup finished. Start the application with run_app.bat  (http://localhost:8501)
echo Classic interface: run_app_classic.bat  (http://localhost:8502)
echo Command line:  .venv\Scripts\python -m aegis --help
:end
echo.
pause
endlocal
goto :eof

REM Optional, for developers only: install the tools that rebuild the interface (web\dist is
REM already built and committed, so Node.js is NOT needed to use AEGIS). Failures are warnings.
:web_tools
where npm >nul 2>nul
if errorlevel 1 goto :no_node
if not exist "web\package.json" goto :eof
echo.
echo Node.js found - installing the interface development tools in web - optional ...
pushd web
if exist "package-lock.json" goto :npm_ci
call npm install
goto :npm_done
:npm_ci
call npm ci
:npm_done
if errorlevel 1 echo WARNING: npm could not install the interface tools. AEGIS still works with the built interface in web\dist.
popd
goto :eof
:no_node
echo.
echo Node.js is not installed - that is fine: the interface is already built in web\dist.
goto :eof
