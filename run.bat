@echo off
setlocal
cd /d "%~dp0"

echo ==================================================
echo   Campus Assistant - 1-Click Setup and Launcher
echo ==================================================
echo.

REM 1. Find Python (prefer the tested 3.12 release).
set "PY_CMD="
py -3.12 -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3.12"
if defined PY_CMD goto :check_env
python -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"
if defined PY_CMD goto :check_env
py -3 -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3"

:check_env
if not defined PY_CMD (
    echo [ERROR] Python 3.10+ is required. Python 3.12 is recommended.
    echo Install from https://www.python.org/downloads/
    echo IMPORTANT: Check "Add python.exe to PATH" during installation.
    pause
    exit /b 1
)

REM 2. Check .env file (prompt once if missing)
if exist ".env" goto :check_venv
echo No .env file found. Let's set up your Gemini API key ^(first time only^).
echo.
set "USER_API_KEY="
set /p "USER_API_KEY=Paste your GEMINI_API_KEY and press Enter: "
if "%USER_API_KEY%"=="" (
    echo [WARNING] No API key entered. You can add it later inside the .env file.
    echo.
    goto :check_venv
)
(
    echo GEMINI_API_KEY=%USER_API_KEY%
    echo GEMINI_MODEL=gemini-flash-lite-latest
) > ".env"
echo Saved API key to .env!
echo.

:check_venv
REM 3. Create virtual environment and install dependencies on first run
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import mcp, ollama, httpx, streamlit, pandas, matplotlib, tabulate, pytest" >nul 2>&1
    if not errorlevel 1 goto :check_data
    ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1
    if not errorlevel 1 goto :install_deps
    echo [ERROR] Existing .venv is not usable. Delete only the .venv folder and rerun.
    pause
    exit /b 1
)

echo [1/3] Creating virtual environment ^(.venv^)...
%PY_CMD% -m venv .venv
if errorlevel 1 (
    echo [ERROR] Failed to create virtual environment.
    pause
    exit /b 1
)


:install_deps
echo [2/3] Installing required packages ^(first run only, ~1-2 minutes^)...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install packages. Check your internet connection.
    pause
    exit /b 1
)

:check_data
REM 4. Initialize database and notes if missing
if exist "data\campus.db" if exist "data\notes\attendance_policy.md" if exist "eval\test_cases.json" goto :launch

echo [3/3] Building campus database and policy notes...
".venv\Scripts\python.exe" init_project.py
if errorlevel 1 (
    echo [ERROR] Failed to initialize project data.
    pause
    exit /b 1
)

:launch
REM 5. Launch the Streamlit application
echo.
echo Starting Campus Assistant...
echo Your browser will open automatically. Keep this window open while using the app.
echo.
".venv\Scripts\python.exe" -m streamlit run app/streamlit_app.py

if errorlevel 1 (
    echo.
    echo [ERROR] Campus Assistant stopped unexpectedly.
    pause
)
