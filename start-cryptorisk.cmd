@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  where uv >nul 2>nul
  if errorlevel 1 (
    echo Install uv using the setup guide in README.md, then launch again.
    pause
    exit /b 1
  )
  uv sync --locked --no-dev
  if errorlevel 1 (
    pause
    exit /b 1
  )
)
".venv\Scripts\python.exe" -m cryptorisk.operations.launch
