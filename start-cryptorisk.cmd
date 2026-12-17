@echo off
setlocal
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo Installing uv from its official Windows Package Manager entry.
  winget install --id astral-sh.uv --exact --source winget
  echo Close this window and open start-cryptorisk.cmd again to load the updated PATH.
  pause
  exit /b 1
)
uv sync --locked --no-dev
if errorlevel 1 (
  echo Dependency preparation failed. Check your connection, then open repair-cryptorisk.cmd.
  pause
  exit /b 1
)
if /I "%~1"=="--prepare-only" exit /b 0
".venv\Scripts\python.exe" -m cryptorisk.operations.launch --open-browser
if errorlevel 1 pause
