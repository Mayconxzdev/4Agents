@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if exist "%~dp0ENTREGA\PortalSGI_Desktop_07\PortalSGI.exe" (
    start "" "%~dp0ENTREGA\PortalSGI_Desktop_07\PortalSGI.exe"
    exit /b 0
)
if exist "%~dp0.venv\Scripts\pythonw.exe" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0native_main.py"
    exit /b 0
)
echo Ambiente desktop nao encontrado. Consulte o LEIA-ME.
pause
