@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" -Component whatsapp
if errorlevel 1 (
 echo Installation failed. Close Mya and retry this component.
 pause
 exit /b 1
)
echo Component ready. Restart Mya.
pause
