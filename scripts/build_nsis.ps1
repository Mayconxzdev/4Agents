# Constrói instalador Windows NSIS — licença zlib/libpng, inclusive uso comercial.
# Não altera bancos/documentos da usuária e não depende de licença comercial Inno Setup.
[CmdletBinding()]
param(
    [string]$Version = '2.2.0',
    [switch]$SkipPyInstaller,
    [switch]$SkipPipInstall,
    [switch]$QATestOutput
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "Versão inválida: $Version (use X.Y.Z)" }
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw "Python do projeto indisponível" }
if (-not $SkipPyInstaller) {
    & (Join-Path $PSScriptRoot 'build_windows.ps1') -Version $Version -SkipPipInstall:$SkipPipInstall
    if ($LASTEXITCODE -ne 0) { throw "Falha no build PyInstaller" }
}
$payload = Join-Path $root '.release\PortalSGI\PortalSGI.exe'
if (-not (Test-Path $payload)) { throw "Payload PortalSGI.exe ausente" }
$payloadRoot = Join-Path $root '.release\PortalSGI'
$integrity = Join-Path $root ("ENTREGA\Distribuicao-{0}\manifesto-integridade-{0}.json" -f $Version)
if (-not (Test-Path $integrity)) { throw 'Manifesto de integridade ausente; recuse empacotar arquivos sem auditoria' }
$payloadInfo = & $python -c "from sgi.windows_distribution import verify_distribution_integrity;import json;v=verify_distribution_integrity(r'$payloadRoot',r'$integrity');print(json.dumps(v))"
if ($LASTEXITCODE -ne 0) { throw 'Verificador de integridade falhou' }
$resultado = $payloadInfo | ConvertFrom-Json
if (-not $resultado.valid) { throw 'Payload não corresponde ao manifesto; faça build completo' }
if ((Get-ChildItem $payloadRoot -Recurse -File -ErrorAction Stop).Count -ne $resultado.verified_files) {
    throw 'Foram encontrados arquivos extras ou não manifestados no pacote.'
}
$ban = @(Get-ChildItem $payloadRoot -Recurse -File -Filter '*VirtualKeyboard*')
if ($ban.Count -gt 0) { throw 'Qt Virtual Keyboard (GPL adicional) inesperado no build.' }
$uninstallInclude = Join-Path $PSScriptRoot 'generated_uninstall_payload.nsh'
# Lista exata dos arquivos gerados pelo PyInstaller. O desinstalador NUNCA
# aplica RMDir /r na pasta que a usuária pode ter escolhido.
$files = @(Get-ChildItem -LiteralPath $payloadRoot -Recurse -File)
if ($files.Count -lt 15) { throw 'Payload incompleto; não criar desinstalador' }
$lines = [System.Collections.Generic.List[string]]::new()
$lines.Add('; Gerado no build — deletar apenas arquivos instalados pelo Portal')
foreach ($file in $files) {
    $relative = $file.FullName.Substring($payloadRoot.Length).TrimStart('\')
    if ($relative.Contains('"')) { throw "Nome de arquivo inesperado: $relative" }
    $escaped = $relative.Replace('$','$$')
    $lines.Add(('  Delete "$INSTDIR\{0}"' -f $escaped))
}
$directories = @(Get-ChildItem -LiteralPath $payloadRoot -Recurse -Directory | Sort-Object { $_.FullName.Length } -Descending)
foreach ($directory in $directories) {
    $relative = $directory.FullName.Substring($payloadRoot.Length).TrimStart('\')
    $escaped = $relative.Replace('$','$$')
    $lines.Add(('  RMDir "$INSTDIR\{0}"' -f $escaped))
}
[System.IO.File]::WriteAllLines($uninstallInclude, $lines, [System.Text.UTF8Encoding]::new($false))
$nsis = @(
    (Get-Command makensis -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
    "${env:ProgramFiles(x86)}\NSIS\makensis.exe",
    "$env:ProgramFiles\NSIS\makensis.exe",
    "$env:LOCALAPPDATA\Programs\NSIS\makensis.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $nsis) { throw "Compilador NSIS não encontrado; instale NSIS 3.x (licença zlib/libpng)" }
$outputDir = if ($QATestOutput) { Join-Path $root '.qa_tmp' } else { Join-Path $root 'ENTREGA' }
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
Push-Location $PSScriptRoot
try {
    & $nsis "/DSGI_VERSION=$Version" "/DSGI_OUTPUT_DIR=$outputDir" (Join-Path $PSScriptRoot 'installer_nsis.nsi')
    if ($LASTEXITCODE -ne 0) { throw "Falha ao compilar instalador NSIS" }
} finally {
    Pop-Location
}
$installer = Join-Path $outputDir ("Portal_SGI_Setup_{0}_Windows_x64.exe" -f $Version)
if (-not (Test-Path $installer)) { throw "Instalador não foi gerado em $installer" }
$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $installer).Hash
$result = [ordered]@{
    version = $Version
    installer = $installer
    sha256 = $hash
    bytes = (Get-Item $installer).Length
    compiler = $nsis
    compiler_license = 'zlib/libpng (uso comercial permitido)'
    signed = $false
    qa = [bool]$QATestOutput
    generated_at = (Get-Date).ToString('o')
}
$result | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 (Join-Path $outputDir ("Portal_SGI_Setup_{0}_manifest.json" -f $Version))
$result | ConvertTo-Json -Depth 4
