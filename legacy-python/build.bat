@echo off
setlocal
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo Python 3.10 or newer was not found.
    pause
    exit /b 1
)
%PY% -m pip install -r requirements.txt pyinstaller
if errorlevel 1 ( pause & exit /b 1 )
%PY% build_exe.py %*
if errorlevel 1 ( echo Build failed. & pause & exit /b 1 )
echo.
echo Built: %~dp0dist\wmp-smtc-bridge.exe
echo Quick check: dist\wmp-smtc-bridge.exe --self-test  (result in %%LOCALAPPDATA%%\wmp-smtc-bridge\self-test.txt)
pause
