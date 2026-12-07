@echo off
setlocal EnableExtensions
set "ROOT=%~dp0.."
if not exist "%ROOT%\.venv\Scripts\python.exe" (
  echo ERRO: instale o ambiente .venv conforme README.
  exit /b 2
)
set "SESSION=%ROOT%\.qa_tmp\qa-%RANDOM%-%RANDOM%"
if not exist "%SESSION%" mkdir "%SESSION%"
if errorlevel 1 exit /b 3
set "TEMP=%SESSION%"
set "TMP=%SESSION%"
set "PORTAL_SGI_DATA=%SESSION%\dados-isolados"
set "PYTHONIOENCODING=utf-8"
mkdir "%PORTAL_SGI_DATA%"
if errorlevel 1 exit /b 3
set "TARGET=tests"
if not "%~1"=="" set "TARGET=%~1"
cd /d "%ROOT%"
echo Dados de teste isolados: %PORTAL_SGI_DATA%
echo Relatorio: %SESSION%\resultado-pytest.log
".venv\Scripts\python.exe" -m pytest -q "%TARGET%" > "%SESSION%\resultado-pytest.log" 2>&1
set "CODE=%ERRORLEVEL%"
type "%SESSION%\resultado-pytest.log"
if not "%CODE%"=="0" echo FALHA. Relatorio mantido para analise.
exit /b %CODE%
