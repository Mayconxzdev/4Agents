@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" scripts\diagnostico_ambiente.py
) else (
  py -3 scripts\diagnostico_ambiente.py
)
pause
