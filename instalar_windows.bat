@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  echo Instale Python 3.12 ou superior no site oficial python.org e execute novamente.
  pause
  exit /b 1
)
py -3.13 -c "import sys; assert sys.version_info >= (3,12)" >nul 2>&1
if not errorlevel 1 (set PYVER=-3.13) else (set PYVER=-3)
py %PYVER% -c "import sys; assert sys.version_info >= (3,12), 'Requer Python 3.12+'"
if errorlevel 1 goto error
py %PYVER% -m venv .venv
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m pip install -r requirements.txt "PySide6>=6.7,<7"
if errorlevel 1 goto error
echo.
echo Instalacao concluida. Abrindo o Portal SGI via ABRIR_PORTAL.cmd...
call "%~dp0ABRIR_PORTAL.cmd"
exit /b %errorlevel%
:error
echo Nao foi possivel concluir a instalacao. Verifique a versao do Python e a conexao com a internet.
pause
exit /b 1
