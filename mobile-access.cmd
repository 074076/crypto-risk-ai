@echo off
setlocal
cd /d "%~dp0"
choice /C ED /M "Enable (E) or disable (D) private mobile access"
if errorlevel 2 (
  ".venv\Scripts\python.exe" -m cryptorisk.operations.mobile_setup disable
) else (
  ".venv\Scripts\python.exe" -m cryptorisk.operations.mobile_setup enable
)
pause
