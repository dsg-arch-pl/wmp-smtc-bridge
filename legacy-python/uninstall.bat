@echo off
setlocal
cd /d "%~dp0"
title WMP-SMTC Bridge - uninstall

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo Python was not found.
    pause
    exit /b 1
)

echo [1/2] Removing autostart entry...
%PY% wmp_watcher.py --uninstall

echo [2/2] Stopping running watcher and bridge...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -match 'wmp_watcher.py|wmp_smtc_bridge.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"

echo.
echo Done. You can now delete this folder.
pause
