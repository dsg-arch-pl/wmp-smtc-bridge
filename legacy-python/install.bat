@echo off
setlocal
cd /d "%~dp0"
title WMP-SMTC Bridge - install

set "PY="
where py >nul 2>nul && set "PY=py -3" && set "PYW=pyw -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python" && set "PYW=pythonw"
)
if not defined PY (
    echo Python 3.10 or newer was not found.
    echo Install it from https://www.python.org/downloads/ and run this script again.
    pause
    exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
    echo Python 3.10 or newer is required.
    pause
    exit /b 1
)

echo [1/3] Installing dependencies...
%PY% -m pip install -r requirements.txt
if errorlevel 1 (
    echo Dependency installation failed.
    pause
    exit /b 1
)

echo [2/3] Registering autostart (Startup folder, no admin rights needed)...
%PY% wmp_watcher.py --install
if errorlevel 1 (
    echo Autostart registration failed.
    pause
    exit /b 1
)

echo [3/3] Starting the watcher in the background...
start "" %PYW% wmp_watcher.py

echo.
echo Done. The bridge now starts automatically whenever Windows Media Player runs.
echo Logs: bridge.log and watcher.log in this folder.
pause
