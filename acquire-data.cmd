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
echo CryptoRisk AI local data acquisition
echo.
echo Example dry run from Command Prompt:
echo acquire-data.cmd coin-metrics BTC community
echo acquire-data.cmd binance-vision ETH funding --start 2026-01 --end 2026-11
echo.
echo To download after reviewing the displayed source terms, repeat the command
echo with --authorize-local-storage followed by the selected source name.
echo Files are stored in CryptoRisk-Data under your home directory by default.
echo.
pause
