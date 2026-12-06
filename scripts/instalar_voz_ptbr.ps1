# Preparacao opcional da voz PT-BR e verificador de narracao offline.
# Sem serviços pagos, sem contas, sem acesso aos documentos da profissional.
# Codigo Tiny Voca + pesos Apache-2.0; eSpeak NG GPL, INSTALADO SEPARADAMENTE.
# Requer Windows, internet inicial e consentimento expresso do titular.
[CmdletBinding()]
param(
    [string]$Destino = '',
    [switch]$SemVerificadorASR,
    [switch]$AceitarLicencas
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$TinyCommit = '1e7ed993260ecdd91552762f7403c00632bf5dab'
# Hashes fixados do script e do manifesto, verificados no upstream ancorado.
$TinySpeakSha256 = '96EDED7E8EF967FC25536505A01FC7389F67FFC6A8C891D29BA5D40DF4046EAB'
$TinyManifestSha256 = 'AC7C8C4D784DBC635599FD7E1583EBFACA0B4739C8DD0EC6D89816BF92819ECC'
$WhisperRevision = 'd90ca5fe260221311c53c58e660288d3deb8d356'
$Repo = 'https://github.com/Haple/tiny-voca-ptbr-kokoro'
$PinnedPackages = @('numpy==2.5.5', 'onnxruntime==1.32.0', 'soundfile==0.14.0')
$AsrPackages = @('faster-whisper==1.2.1', 'av==18.1.1', 'huggingface-hub==2.6.0')

if ([string]::IsNullOrWhiteSpace($Destino)) {
    if ($env:LOCALAPPDATA) {
        $Destino = Join-Path $env:LOCALAPPDATA 'PortalSGI\voice-engine'
    } else {
        $Destino = Join-Path $env:USERPROFILE 'AppData\Local\PortalSGI\voice-engine'
    }
}
$DestinationPath = [System.IO.Path]::GetFullPath($Destino)

Write-Host ''
Write-Host 'PORTAL SGI | CONFIGURACAO GRATUITA DE VOZ PT-BR' -ForegroundColor Cyan
Write-Host 'Componentes opcionais:' -ForegroundColor Cyan
Write-Host '  - eSpeak NG (licenca GPL, instalado externamente via WinGet)'
Write-Host '  - Tiny Voca PT-BR (Apache 2.0, modelo ONNX para CPU)'
if (-not $SemVerificadorASR) {
    Write-Host '  - faster-whisper tiny (verificacao independente de idioma e roteiro)'
}
Write-Host "  - Destino: $DestinationPath"
Write-Host 'Nenhum roteiro particular e enviado a servidores; apenas o download inicial de codigo e pesos publicos.'
Write-Host 'Os componentes sao opcionais. A funcionalidade basica do Portal nao depende deles.'
if (-not $AceitarLicencas) {
    if ([Console]::IsInputRedirected) {
        throw 'Consentimento necessario. Use -AceitarLicencas somente apos revisao dos termos das licencas.'
    }
    $choice = Read-Host 'Li as licencas e autorizo instalar os componentes gratuitos? (S/N)'
    if ($choice.Trim().ToUpperInvariant() -ne 'S') { throw 'Instalacao cancelada pelo titular.' }
}
New-Item -ItemType Directory -Force -Path $DestinationPath | Out-Null
$source = Join-Path $DestinationPath 'source'
$venv = Join-Path $DestinationPath 'venv'
$python = Join-Path $venv 'Scripts\python.exe'
$modelDir = Join-Path $DestinationPath 'models\whisper-tiny'
$configFile = Join-Path $DestinationPath 'config.json'

function Invoke-Checked {
    param([string]$Executable, [string[]]$CommandArguments, [string]$Title)
    Write-Host ("Etapa: " + $Title) -ForegroundColor DarkCyan
    & $Executable @CommandArguments
    if ($LASTEXITCODE -ne 0) {
        throw ("Falha em " + $Title + " (codigo " + $LASTEXITCODE + ")")
    }
}

function Find-Executable {
    param([string]$Name, [string[]]$Extra)
    $fromPath = Get-Command $Name -ErrorAction SilentlyContinue
    if ($fromPath -and (Test-Path $fromPath.Source)) { return $fromPath.Source }
    foreach ($p in $Extra) {
        if ($p -and (Test-Path $p)) { return $p }
    }
    return $null
}

$espeak = Find-Executable 'espeak-ng' @(
    'C:\Program Files\eSpeak NG\espeak-ng.exe',
    'C:\Program Files (x86)\eSpeak NG\espeak-ng.exe'
)
if (-not $espeak) {
    $winget = Find-Executable 'winget' @()
    if (-not $winget) {
        throw 'WinGet nao encontrado; instale Microsoft App Installer e tente novamente.'
    }
    Invoke-Checked -Executable $winget -CommandArguments @(
        'install', '--id', 'eSpeak-NG.eSpeak-NG', '--exact',
        '--accept-source-agreements', '--accept-package-agreements'
    ) -Title 'Instalacao separada do eSpeak NG'
    $espeak = Find-Executable 'espeak-ng' @(
        'C:\Program Files\eSpeak NG\espeak-ng.exe',
        'C:\Program Files (x86)\eSpeak NG\espeak-ng.exe'
    )
}
if (-not $espeak) { throw 'eSpeak NG nao foi encontrado apos instalacao.' }
Write-Host ("eSpeak NG: " + $espeak) -ForegroundColor Green

$uvPaths = @(
    (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links\uv.exe'),
    (Join-Path $env:USERPROFILE '.local\bin\uv.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\uv\uv.exe')
)
$uv = Find-Executable 'uv' $uvPaths
if (-not $uv) {
    $winget = Find-Executable 'winget' @()
    if (-not $winget) { throw 'Instale o gerenciador gratuito uv antes de continuar.' }
    Invoke-Checked -Executable $winget -CommandArguments @(
        'install', '--id', 'astral-sh.uv', '--exact',
        '--accept-source-agreements', '--accept-package-agreements'
    ) -Title 'Instalacao do gerenciador uv (MIT/Apache 2.0)'
    $uv = Find-Executable 'uv' $uvPaths
}
if (-not $uv) { throw 'uv nao localizado; reabra o terminal e repita a instalacao.' }

function Verify-PinnedModel {
    param([string]$Directory)
    $onnx = Join-Path $Directory 'model\tiny-voca-ptbr.onnx'
    $manifest = Join-Path $Directory 'model\SHA256SUMS'
    $speak = Join-Path $Directory 'speak.py'
    if (-not (Test-Path $speak)) { throw 'Script de voz ausente' }
    $actualSpeak = (Get-FileHash -Algorithm SHA256 -LiteralPath $speak).Hash.ToUpperInvariant()
    if ($actualSpeak -ne $TinySpeakSha256) { throw 'Script de voz não corresponde à revisão aprovada' }
    if (Test-Path $manifest) {
        $actualManifest = (Get-FileHash -Algorithm SHA256 -LiteralPath $manifest).Hash.ToUpperInvariant()
        if ($actualManifest -ne $TinyManifestSha256) { throw 'Manifesto de pesos não corresponde à revisão aprovada' }
    }
    if (-not(Test-Path $onnx) -or -not(Test-Path $manifest)) {
        throw 'Modelo ONNX ou manifesto SHA256SUMS ausente.'
    }
    $entry = Get-Content $manifest | Where-Object { $_ -match '^[0-9a-fA-F]{64}\s+.+tiny-voca-ptbr\.onnx$' } | Select-Object -First 1
    if (-not $entry) { throw 'SHA256SUMS nao contem o modelo esperado.' }
    $expected = $entry.Split(' ',[StringSplitOptions]::RemoveEmptyEntries)[0].ToLowerInvariant()
    $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $onnx).Hash.ToLowerInvariant()
    if ($expected -ne $actual) { throw 'SHA-256 do modelo ONNX nao corresponde ao manifesto.' }
    Write-Host ("Modelo ONNX verificado: " + $actual) -ForegroundColor Green
}

if (-not (Test-Path (Join-Path $source 'speak.py'))) {
    $tempDir = Join-Path $DestinationPath ("staging-" + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $tempDir | Out-Null
    try {
        $cloned = $false
        $git = Find-Executable 'git' @()
        if ($git) {
            $checkout = Join-Path $tempDir 'git-checkout'
            Write-Host ("Baixando repo fixado por Git: " + $TinyCommit)
            $env:GIT_TERMINAL_PROMPT = '0'
            & $git clone --depth 1 $Repo $checkout
            if ($LASTEXITCODE -eq 0) {
                $actualCommit = (& $git -C $checkout rev-parse HEAD).Trim()
                if ($actualCommit -ne $TinyCommit) {
                    & $git -C $checkout fetch --depth 1 origin $TinyCommit
                    if ($LASTEXITCODE -eq 0) {
                        & $git -C $checkout checkout --detach $TinyCommit
                    }
                }
                $actualCommit = (& $git -C $checkout rev-parse HEAD).Trim()
                if ($actualCommit -eq $TinyCommit) {
                    Verify-PinnedModel $checkout
                    Move-Item -LiteralPath $checkout -Destination $source
                    $cloned = $true
                }
            }
        }
        if (-not $cloned) {
            $archive = Join-Path $tempDir 'source.zip'
            Write-Host ("Git indisponivel. Tentando download de arquivo fixado: " + $TinyCommit)
            $url = "https://codeload.github.com/Haple/tiny-voca-ptbr-kokoro/zip/$TinyCommit"
            Invoke-WebRequest -Uri $url -OutFile $archive -UseBasicParsing -TimeoutSec 90
            if ((Get-Item $archive).Length -lt 5000000) { throw 'Arquivo baixado pequeno demais.' }
            $expanded = Join-Path $tempDir 'unpacked'
            Expand-Archive -LiteralPath $archive -DestinationPath $expanded -Force
            $script = Get-ChildItem $expanded -Recurse -File -Filter 'speak.py' |
                Where-Object { Test-Path (Join-Path $_.Directory.FullName 'model\tiny-voca-ptbr.onnx') } |
                Select-Object -First 1
            if (-not $script) { throw 'Arquivo de modelo ou script nao encontrado no arquivo fixado.' }
            Verify-PinnedModel $script.Directory.FullName
            Move-Item -LiteralPath $script.Directory.FullName -Destination $source
        }
    } finally {
        if (Test-Path $tempDir) { Remove-Item -LiteralPath $tempDir -Recurse -Force }
    }
}
Verify-PinnedModel $source

if (-not (Test-Path $python)) {
    Invoke-Checked -Executable $uv -CommandArguments @('python', 'install', '3.12') -Title 'Python gratuito isolado'
    Invoke-Checked -Executable $uv -CommandArguments @('venv', '--python', '3.12', $venv) -Title 'Ambiente de voz isolado'
}
Invoke-Checked -Executable $uv -CommandArguments (@('pip', 'install', '--python', $python) + $PinnedPackages) -Title 'Dependencias ONNX do sintetizador'

if (-not $SemVerificadorASR) {
    Invoke-Checked -Executable $uv -CommandArguments (@('pip', 'install', '--python', $python) + $AsrPackages) -Title 'Verificador ASR local'
    New-Item -ItemType Directory -Force -Path $modelDir | Out-Null
    $code = @'
import sys
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id='Systran/faster-whisper-tiny',
    revision='d90ca5fe260221311c53c58e660288d3deb8d356',
    local_dir=sys.argv[1],
    allow_patterns=['model.bin','config.json','tokenizer.json','vocabulary.txt']
)
'@
    Invoke-Checked -Executable $python -CommandArguments @('-c', $code, $modelDir) -Title 'Download do modelo publico ASR fixado'
    foreach ($required in @('model.bin', 'config.json', 'tokenizer.json')) {
        if (-not (Test-Path (Join-Path $modelDir $required))) {
            throw ("Modelo de verificacao ASR incompleto: " + $required)
        }
    }
}

$env:PATH = (Split-Path -Parent $espeak) + ';' + $env:PATH
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$sample = Join-Path $DestinationPath 'verificacao-voz-ptbr.wav'
Invoke-Checked -Executable $python -CommandArguments @(
    (Join-Path $source 'speak.py'),
    '--text', 'Bem-vindos ao Portal SGI. Este e um teste de voz em portugues brasileiro.',
    '--voice','F', '--threads','1', '--output', $sample
) -Title 'Teste real de sintese PT-BR'
if (-not (Test-Path $sample) -or (Get-Item $sample).Length -lt 12000) {
    throw 'Motor local nao produziu audio WAV adequado.'
}

$config = [ordered]@{
    schema_version = 1
    model_root = $source
    python = $python
    espeak = $espeak
    asr_model = if ($SemVerificadorASR) { '' } else { $modelDir }
    model_revision = $TinyCommit
    asr_revision = if ($SemVerificadorASR) { '' } else { $WhisperRevision }
    configured_at = (Get-Date).ToString('o')
}
$tmpConfig = $configFile + '.tmp'
$config | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 -Path $tmpConfig
Move-Item -LiteralPath $tmpConfig -Destination $configFile -Force
Write-Host ''
Write-Host 'VOZ LOCAL PT-BR: INSTALADA E TESTADA' -ForegroundColor Green
Write-Host ("Configuracao: " + $configFile)
Write-Host ("Teste WAV: " + $sample)
if ($SemVerificadorASR) {
    Write-Host 'Verificacao independente de idioma/roteiro nao foi instalada (opcao -SemVerificadorASR).' -ForegroundColor Yellow
} else {
    Write-Host 'Verificador independente de narracao instalado e disponivel localmente.' -ForegroundColor Green
}
Write-Host 'Reabra o Portal SGI para utilizar automaticamente a nova capacidade.'
