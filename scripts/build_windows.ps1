Param(
    [switch]$Installer,
    [switch]$SkipPipInstall,
    [string]$PythonPath,
    [string]$Version = '2.0.0'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = if ($PythonPath) { $PythonPath } else { Join-Path $root '.venv\Scripts\python.exe' }
if (-not (Test-Path $python)) {
    throw "Ambiente virtual não encontrado em $python. Execute instalar_windows.bat primeiro."
}

if (-not $SkipPipInstall) {
    & $python -m pip install -c constraints-windows-py312.txt -r requirements-desktop.txt -r requirements-dev.txt "pyinstaller>=6,<7"
    if ($LASTEXITCODE) { throw "Falha na instalação de dependências" }
}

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
    '--add-data', "$root\sgi\rule_packs;sgi/rule_packs",
    '--collect-all', 'pypdfium2',
    '--collect-submodules', 'sgi',
    '--collect-submodules', 'keyring.backends',
    '--hidden-import', 'sqlalchemy.dialects.sqlite',
    '--hidden-import', 'PySide6.QtWidgets',
    '--hidden-import', 'openpyxl.chart',
    '--hidden-import', 'native_review_ui',
    '--hidden-import', 'native_memory_ui',
    '--hidden-import', 'native_research_ui',
    '--hidden-import', 'native_ecosystem_ui',
    '--hidden-import', 'native_routine_ui',
    '--hidden-import', 'native_ux_polish',
    '--exclude-module', 'PyQt5',
    '--exclude-module', 'PyQt6',
    '--exclude-module', 'tkinter'
)

$hasTesserocr = & $python -c "import importlib.util; print('1' if importlib.util.find_spec('tesserocr') else '0')"
if ($hasTesserocr.Trim() -eq '1') {
    $pyiArgs += @('--collect-all', 'tesserocr')
}

$tessdata = Join-Path $root '.tools\tessdata'
if (Test-Path $tessdata) {
    $pyiArgs += @('--add-data', "$tessdata;.tools/tessdata")
}

$pyiArgs += "$root\native_main.py"

& $python @pyiArgs
if ($LASTEXITCODE) { throw "Falha na compilação do PortalSGI.exe" }

$distMetaDir = Join-Path $root "ENTREGA\Distribuicao-$Version"
$null = New-Item -ItemType Directory -Path $distMetaDir -Force
$payloadDir = Join-Path $root '.release\PortalSGI'

& $python -c "from pathlib import Path; from sgi.windows_distribution import generate_sbom_and_licenses; import json; r=generate_sbom_and_licenses(r'$distMetaDir', payload_dir=r'$payloadDir', version=r'$Version'); print(json.dumps(r, ensure_ascii=False))"
if ($LASTEXITCODE) { throw "Falha ao gerar SBOM, licenças e manifesto de integridade" }

Copy-Item -LiteralPath (Join-Path $distMetaDir 'LICENCAS_TERCEIROS.txt') -Destination (Join-Path $payloadDir 'LICENCAS_TERCEIROS.txt') -Force
Copy-Item -LiteralPath (Join-Path $distMetaDir "sbom-portal-sgi-$Version.cdx.json") -Destination (Join-Path $payloadDir "sbom-portal-sgi-$Version.cdx.json") -Force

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
    & $iscc "/DMyAppVersion=$Version" $issPath
    if ($LASTEXITCODE) { throw "Falha na compilação do instalador Inno Setup" }

    $setupExe = Join-Path $root "ENTREGA\Portal_SGI_Setup_${Version}_Windows_x64.exe"
    if (Test-Path $setupExe) {
        & $python -c "from sgi.windows_distribution import generate_sbom_and_licenses; import json; r=generate_sbom_and_licenses(r'$distMetaDir', payload_dir=r'$payloadDir', installer_path=r'$setupExe', version=r'$Version'); print(json.dumps(r, ensure_ascii=False))"
        if ($LASTEXITCODE) { throw "Falha ao atualizar manifesto de integridade com o instalador" }
    }
}
