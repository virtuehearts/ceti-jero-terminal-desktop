@echo off
setlocal
cd /d "%~dp0.."
if not exist "runtime\env\Scripts\python.exe" (
 echo Run desktop setup first. See docs\LAPTOP-PROOF.md.
 pause
 exit /b 1
)
echo Real local proof. Keep the proof window focused. Cancel the review after capture.
echo Default duration is two hours. Create STOP in the printed run folder to interrupt. Checking dependencies, local model and offline voice first.
"runtime\env\Scripts\python.exe" -s tools\laptop_proof.py --real
set "result=%errorlevel%"
pause
exit /b %result%
