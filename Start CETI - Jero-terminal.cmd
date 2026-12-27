@echo off
setlocal
cd /d "%~dp0"
title CETI - Jero-terminal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" -Component desktop
if errorlevel 1 goto fail
runtime\env\Scripts\python.exe -I app.py
if not errorlevel 1 exit /b 0
:fail
echo Setup or startup failed. See the message above. Extract the entire folder before starting.
pause
exit /b 1
