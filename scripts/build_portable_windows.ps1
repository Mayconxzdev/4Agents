# Empacota a versão onedir existente em ZIP portátil, sem UAC.
# Não modifica bases, dados da usuária ou instalações pré-existentes.
[CmdletBinding()]
param([string]$Version='2.3.2',[switch]$RunSmoke,[int]$SmokeTimeoutSec=90)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$payload=Join-Path $root '.release\PortalSGI'
$delivery=Join-Path $root 'ENTREGA'
$qa=Join-Path $root '.qa_tmp'
$zip=Join-Path $delivery ("Portal_SGI_{0}_Portatil_Windows_x64.zip" -f $Version)
$manifest=Join-Path $delivery ("Portal_SGI_{0}_Portatil_manifest.json" -f $Version)
if ($Version -notmatch '^\d+\.\d+\.\d+$') {throw "Versão inválida"}
if (-not (Test-Path (Join-Path $payload 'PortalSGI.exe'))) {throw 'Primeiro execute scripts/build_windows.ps1'}
if (-not (Test-Path (Join-Path $payload 'LICENCAS_TERCEIROS.txt'))) {throw 'Licenças ausentes; não empacotar'}
$staging=Join-Path $qa ("portable-stage-"+[guid]::NewGuid().ToString('N'))
$rootFolder=Join-Path $staging 'PortalSGI-Portable'
$testFolder=Join-Path $qa ("portable-smoke-"+[guid]::NewGuid().ToString('N'))
if (Test-Path $zip) {throw "Pacote portátil já existe; não substituir sem análise: $zip"}
New-Item -ItemType Directory -Force -Path $rootFolder | Out-Null
try {
    Copy-Item -Path (Join-Path $payload '*') -Destination $rootFolder -Recurse -Force
    Copy-Item -LiteralPath (Join-Path $root 'LEIA-ME.txt') -Destination $rootFolder
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::CreateFromDirectory($staging,$zip,[IO.Compression.CompressionLevel]::Optimal,$false)
    $result=[ordered]@{
        version=$Version
        type='Windows x64 onedir portable ZIP'
        file=$zip
        bytes=(Get-Item $zip).Length
        sha256=(Get-FileHash -Algorithm SHA256 $zip).Hash
        signed=$false
        tested=$false
        tested_at=(Get-Date).ToString('o')
        notes=@('Execução sem instalação ou elevação; os dados permanecem na pasta de usuário definida pelo Portal.')
    }
    if ($RunSmoke) {
        [IO.Compression.ZipFile]::ExtractToDirectory($zip,$testFolder)
        $exe=Join-Path $testFolder 'PortalSGI-Portable\PortalSGI.exe'
        $smoke=Join-Path $qa ("portable-qa-"+[guid]::NewGuid().ToString('N')+".png")
        $data=Join-Path $qa ("portable-data-"+[guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Force $data | Out-Null
        $quotedData = '"' + $data + '"'
        $quotedSmoke = '"' + $smoke + '"'
        $proc=Start-Process -FilePath $exe -ArgumentList @('--data-dir',$quotedData,'--smoke',$quotedSmoke) -PassThru -WorkingDirectory (Split-Path $exe)
        if (-not $proc.WaitForExit($SmokeTimeoutSec * 1000)) {
            $proc.Kill()
            throw 'EXE portátil congelou no smoke de abertura.'
        }
        $result.tested=(Test-Path $smoke)
        $result.notes+=("Smoke do EXE extraído: " + $result.tested + "; exit=" + $proc.ExitCode)
        if (-not $result.tested) {throw "Portable smoke falhou: $exe"}
    }
    $result | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 -Path $manifest
    $result | ConvertTo-Json -Depth 4
}
catch {
    # O pacote ainda não foi homologado, não deixar ZIP candidato incompleto.
    if (Test-Path $zip) {Remove-Item -LiteralPath $zip -Force}
    throw
}
finally {
    if (Test-Path $staging) {Remove-Item $staging -Force -Recurse}
    # Os arquivos de execução QA ficam no diretório temporário ignorado pelo Git
    # para permitir diagnóstico de uma eventual falha.
}
