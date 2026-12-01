@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if exist "%~dp0.venv\Scripts\pythonw.exe" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0native_main.py"
    exit /b 0
)
if exist "%~dp0.release\PortalSGI\PortalSGI.exe" (
    start "" "%~dp0.release\PortalSGI\PortalSGI.exe"
    exit /b 0
)
if exist "%LOCALAPPDATA%\Programs\PortalSGI\PortalSGI.exe" (
    start "" "%LOCALAPPDATA%\Programs\PortalSGI\PortalSGI.exe"
    exit /b 0
)
echo Ambiente desktop nao encontrado. Consulte o LEIA-ME.
pause
