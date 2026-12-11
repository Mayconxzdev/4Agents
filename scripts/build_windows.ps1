Param(
    [switch]$Installer,
    [switch]$SkipPipInstall,
    [string]$PythonPath,
    [string]$Version = '2.3.2'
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
    '--add-data', "$root\scripts\instalar_voz_ptbr.ps1;scripts",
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

$projectLicense = Join-Path $root 'LICENSE'
if (-not (Test-Path -LiteralPath $projectLicense -PathType Leaf)) {
    throw 'Licença do código do Portal ausente; não criar distribuição ambígua.'
}
Copy-Item -LiteralPath $projectLicense -Destination (Join-Path $payloadDir 'LICENSE') -Force

# O Qt Virtual Keyboard não é usado pelo Portal SGI. Ambientes de desenvolvimento
# com componentes Qt adicionais podem fazê-lo entrar no bundle automaticamente.
# Retirar SOMENTE os dois binários opcionais do payload gerado, antes de criar
# o manifesto de integridade. Nunca alterar as bibliotecas do Python instaladas.
$unusedQtFiles = @(
    (Join-Path $payloadDir '_internal\PySide6\Qt6VirtualKeyboard.dll'),
    (Join-Path $payloadDir '_internal\PySide6\plugins\platforminputcontexts\qtvirtualkeyboardplugin.dll')
)
foreach ($unused in $unusedQtFiles) {
    if (Test-Path -LiteralPath $unused) {
        Remove-Item -LiteralPath $unused -Force -ErrorAction Stop
    }
}
$unexpected = @(Get-ChildItem -LiteralPath $payloadDir -Recurse -File |
    Where-Object { $_.Name -match '(?i)virtualkeyboard' })
if ($unexpected.Count -gt 0) {
    throw 'O payload ainda contém componentes Qt Virtual Keyboard não aprovados.'
}

# A edição gratuita do Qt exige avisos e textos de licença com a distribuição.
$licensesSource = Join-Path $root 'licenses'
if (-not (Test-Path (Join-Path $licensesSource 'LGPL-3.0.txt'))) {
    throw 'Textos de licenciamento LGPLv3 ausentes; não distribuir.'
}
$licenseTarget = Join-Path $payloadDir 'LICENCAS'
New-Item -ItemType Directory -Force -Path $licenseTarget | Out-Null
Copy-Item -LiteralPath (Join-Path $licensesSource 'LGPL-3.0.txt') -Destination $licenseTarget
Copy-Item -LiteralPath (Join-Path $licensesSource 'GPL-3.0.txt') -Destination $licenseTarget
Copy-Item -LiteralPath (Join-Path $licensesSource 'NOTICES.txt') -Destination $licenseTarget

& $python -c "from pathlib import Path; from sgi.windows_distribution import generate_sbom_and_licenses; import json; r=generate_sbom_and_licenses(r'$distMetaDir', payload_dir=r'$payloadDir', version=r'$Version'); print(json.dumps(r, ensure_ascii=False))"
if ($LASTEXITCODE) { throw "Falha ao gerar SBOM, licenças e manifesto de integridade" }

if ($Installer) {
    # Apenas uma rota de instalador ativa: NSIS (uso comercial gratuito).
    # Evita a dependência anterior de Inno Setup e NÃO recompila o PyInstaller.
    & (Join-Path $PSScriptRoot 'build_nsis.ps1') -Version $Version -SkipPyInstaller -SkipPipInstall
    if ($LASTEXITCODE -ne 0) { throw 'Compilação do instalador NSIS falhou' }
}
