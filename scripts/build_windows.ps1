Param(
    [switch]$Installer,
    [string]$PythonPath
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = if ($PythonPath) { $PythonPath } else { Join-Path $root '.venv\Scripts\python.exe' }
if (-not (Test-Path $python)) {
    throw "Ambiente virtual não encontrado em $python. Execute instalar_windows.bat primeiro."
}

& $python -m pip install -c constraints-windows-py312.txt -r requirements-desktop.txt -r requirements-dev.txt "pyinstaller>=6,<7"
if ($LASTEXITCODE) { throw "Falha na instalação de dependências" }

$pyiArgs = @(
    '-m', 'PyInstaller',
    '--noconfirm',
    '--clean',
    '--onedir',
    '--windowed',
    '--name', 'PortalSGI',
    '--distpath', "$root\.release",
    '--workpath', "$root\.build",
    '--specpath', "$root\.build",
    '--paths', "$root",
    '--add-data', "$root\templates;templates",
    '--add-data', "$root\static;static",
    '--collect-all', 'tesserocr',
    '--collect-all', 'pypdfium2',
    '--collect-submodules', 'sgi',
    '--collect-submodules', 'keyring.backends',
    '--hidden-import', 'sqlalchemy.dialects.sqlite',
    '--hidden-import', 'PySide6.QtWidgets',
    '--hidden-import', 'openpyxl.chart',
    '--hidden-import', 'native_review_ui',
    '--hidden-import', 'playwright.sync_api',
    '--exclude-module', 'PyQt5',
    '--exclude-module', 'PyQt6',
    '--exclude-module', 'tkinter'
)

$tessdata = Join-Path $root '.tools\tessdata'
if (Test-Path $tessdata) {
    $pyiArgs += @('--add-data', "$tessdata;.tools/tessdata")
}

$pyiArgs += "$root\native_main.py"

& $python @pyiArgs
if ($LASTEXITCODE) { throw "Falha na compilação do PortalSGI.exe" }

if ($Installer) {
    $isccCandidates = @(
        (Get-Command iscc -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles}\Inno Setup 6\ISCC.exe"
    ) | Where-Object { $_ -and (Test-Path $_) }
    $iscc = $isccCandidates | Select-Object -First 1
    if (-not $iscc) {
        throw "Inno Setup (ISCC.exe) não encontrado para gerar o instalador."
    }
    $issPath = Join-Path $PSScriptRoot 'installer.iss'
    & $iscc $issPath
    if ($LASTEXITCODE) { throw "Falha na compilação do instalador Inno Setup" }
}
