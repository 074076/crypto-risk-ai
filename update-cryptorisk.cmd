@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -m cryptorisk.operations.desktop update
pause
