@echo off
setlocal
cd /d "%~dp0"
echo Close CryptoRisk before repairing Python dependencies.
uv sync --locked --no-dev --reinstall
if errorlevel 1 echo Repair failed. Review the messages above.
pause
