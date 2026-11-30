Param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    throw "Ambiente virtual não encontrado em $python. Execute instalar_windows.bat primeiro."
}

& $python -m pip install -r requirements.txt -r requirements-dev.txt "PySide6>=6.7,<7" "pyinstaller>=6,<7"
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
    '--collect-all', 'PySide6',
    '--collect-all', 'tesserocr',
    '--collect-all', 'pypdfium2',
    '--collect-submodules', 'sgi',
    '--collect-submodules', 'keyring.backends',
    '--hidden-import', 'sqlalchemy.dialects.sqlite',
    '--hidden-import', 'openpyxl.chart',
    '--hidden-import', 'native_review_ui',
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
