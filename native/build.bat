@echo off
rem Builds the native WMP-SMTC Bridge with CMake and Visual Studio 2022 (Release, x64).
rem Run from a "x64 Native Tools Command Prompt for VS 2022" or any prompt where cmake is on PATH.
rem Alternative without any prompt: Visual Studio -> File -> Open -> Folder... -> this "native" folder.
setlocal
cd /d "%~dp0"
cmake -S . -B build -G "Visual Studio 17 2022" -A x64 || goto :fail
cmake --build build --config Release || goto :fail
echo.
echo Built: %~dp0build\Release\wmp-smtc-bridge.exe
for %%F in ("%~dp0build\Release\wmp-smtc-bridge.exe") do echo Size: %%~zF bytes
"%~dp0build\Release\wmp-smtc-bridge.exe" --self-test
echo Self-test report: %LOCALAPPDATA%\wmp-smtc-bridge-native\self-test.txt
exit /b 0
:fail
echo.
echo Build failed. Copy the first error lines and send them along.
exit /b 1
