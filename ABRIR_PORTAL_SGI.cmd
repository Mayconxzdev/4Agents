@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if defined SGI_PYTHON goto launch
if exist ".venv\Scripts\python.exe" goto installed
where py >nul 2>&1
if errorlevel 1 goto missing
py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 (set "PYVER=-3.12") else (set "PYVER=-3.13")
py %PYVER% -c "import sys; assert sys.version_info >= (3,12)" >nul 2>&1
if errorlevel 1 goto missing
echo Preparando o Portal SGI pela primeira vez. Os dados ficam neste computador.
py %PYVER% -m venv .venv
if errorlevel 1 goto error
:installed
set "SGI_PYTHON=%~dp0.venv\Scripts\python.exe"
:launch
"%SGI_PYTHON%" scripts\launch.py
if errorlevel 1 goto error
exit /b 0
:missing
echo O Portal requer Python 3.12 ou 3.13. Instale pelo site oficial python.org e abra novamente.
pause
exit /b 1
:error
echo O Portal nao iniciou. Confira a mensagem acima e a conexao para a primeira instalacao.
pause
exit /b 1
