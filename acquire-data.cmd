@echo off
setlocal
cd /d "%~dp0"
where uv >nul 2>&1
if errorlevel 1 (
  echo Install uv from https://docs.astral.sh/uv/getting-started/installation/ and reopen this window.
  pause
  exit /b 1
)
if not "%~1"=="" (
  uv run --locked python -m cryptorisk.predictive.acquisition %*
  exit /b
)
uv run --locked streamlit run acquisition_app.py --server.address 127.0.0.1 --server.port 8510 --server.headless false
