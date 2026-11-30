@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=%~dp0.venv\Scripts\python.exe"
set "PLAYWRIGHT_BROWSERS_PATH=%~dp0.pw-browsers"
if not exist "%PY%" (echo Execute ABRIR_PORTAL.cmd primeiro. & pause & exit /b 1)
"%PY%" -m pytest -q
if errorlevel 1 (pause & exit /b 1)
"%PY%" scripts\browser_guided_smoke.py --live-ai --model qwen3:4b
if errorlevel 1 (pause & exit /b 1)
echo Testes concluidos. Validacao profissional ainda necessaria.
pause
