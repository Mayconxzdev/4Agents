@echo off
cd /d "%~dp0"
if exist "%~dp0ENTREGA\PortalSGI\PortalSGI.exe" (
    start "" "%~dp0ENTREGA\PortalSGI\PortalSGI.exe"
) else (
    call "%~dp0ABRIR_PORTAL_SGI.cmd"
)
