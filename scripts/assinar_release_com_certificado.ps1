# Assinatura Authenticode para release Windows; exige identidade confiável.
# Não gera certificado autoassinado, não desativa segurança e não pede senha PFX.
# Fluxo Payload -> rebuild de metadados/ZIP/NSIS sem recompilar -> Installer.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[A-Fa-f0-9]{40}$')]
    [string]$CertificateThumbprint,
    [ValidateSet('Payload','Installer')]
    [string]$Phase='Payload',
    [string]$Version='2.3.2',
    [string]$SignTool='',
    [string]$TimestampUrl='https://timestamp.digicert.com',
    [switch]$LocalMachineCertificate
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw 'Versão inválida' }
if ($TimestampUrl -notmatch '^https://') { throw 'Timestamp RFC3161 exige HTTPS' }
$store = if($LocalMachineCertificate){'Cert:\LocalMachine\My'}else{'Cert:\CurrentUser\My'}
$thumb = $CertificateThumbprint.ToUpperInvariant()
$certPath = Join-Path $store $thumb
if (-not (Test-Path -LiteralPath $certPath)) {
    throw "Certificado do publicador não encontrado em $store. Exigir certificado válido de autoridade confiável; não criar exceções de segurança."
}
$cert = Get-Item -LiteralPath $certPath
if (-not $cert.HasPrivateKey) { throw 'Chave privada inacessível; assinatura não iniciada.' }
if ([datetime]::Now -lt $cert.NotBefore -or [datetime]::Now -ge $cert.NotAfter) {
    throw 'Certificado expirado ou ainda não válido.'
}
if (-not @($cert.EnhancedKeyUsageList | Where-Object { $_.ObjectId.Value -eq '1.3.6.1.5.5.7.3.3' }).Count) {
    throw 'Certificado sem uso estendido Code Signing (EKU).'
}
$chain = New-Object System.Security.Cryptography.X509Certificates.X509Chain
if (-not $chain.Build($cert)) {
    $reasons = @($chain.ChainStatus | ForEach-Object { $_.StatusInformation.Trim() })
    throw ('Cadeia não confiável: ' + ($reasons -join '; '))
}
if (-not $SignTool) {
    $sdkBins = @(
        'C:\Program Files (x86)\Windows Kits\10\bin',
        'C:\Program Files\Windows Kits\10\bin'
    )
    $candidates = @(
        foreach ($bin in $sdkBins) {
            if (Test-Path $bin) {
                Get-ChildItem $bin -Directory -ErrorAction SilentlyContinue |
                    Sort-Object Name -Descending |
                    ForEach-Object { Join-Path $_.FullName 'x64\signtool.exe' } |
                    Where-Object { Test-Path $_ }
            }
        }
    )
    $SignTool = $candidates | Select-Object -First 1
}
if (-not $SignTool -or -not (Test-Path -LiteralPath $SignTool)) {
    throw 'SignTool x64 do Windows SDK não encontrado. Instale o SDK oficial da Microsoft.'
}
$target = if ($Phase -eq 'Payload') {
    Join-Path $root '.release\PortalSGI\PortalSGI.exe'
} else {
    Join-Path $root ('ENTREGA\Portal_SGI_Setup_' + $Version + '_Windows_x64.exe')
}
if (-not (Test-Path -LiteralPath $target -PathType Leaf)) {
    throw "Binário não encontrado: $target"
}
$before = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
$existing = Get-AuthenticodeSignature -LiteralPath $target
if ([string]$existing.Status -eq 'Valid') {
    if ($existing.SignerCertificate.Thumbprint -ne $thumb) {
        throw 'O artefato já possui assinatura válida de outro publicador; não substituir a identidade.'
    }
} else {
    $signArgs = @('sign','/fd','SHA256','/tr',$TimestampUrl,'/td','SHA256','/sha1',$thumb,'/s','My')
    if ($LocalMachineCertificate) { $signArgs += '/sm' }
    $signArgs += $target
    & $SignTool @signArgs
    if ($LASTEXITCODE -ne 0) {
        throw "SignTool falhou (exit=$LASTEXITCODE). Não distribuir sem assinatura válida."
    }
}
$auth = Get-AuthenticodeSignature -LiteralPath $target
if ([string]$auth.Status -ne 'Valid') {
    throw 'Assinatura não passou na validação Authenticode; artefato não aprovado.'
}
if (-not $auth.SignerCertificate -or $auth.SignerCertificate.Thumbprint -ne $thumb) {
    throw 'A identidade do publicador não corresponde ao certificado selecionado.'
}
$after = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Python do ambiente do projeto não encontrado para atualizar os manifestos.' }
Push-Location $root
try {
    $expiry = $cert.NotAfter.ToUniversalTime().ToString('o')
    if ($Phase -eq 'Payload') {
        $manifest = Join-Path $root ("ENTREGA\Distribuicao-{0}\manifesto-integridade-{0}.json" -f $Version)
        $metadataDir = Split-Path -Parent $manifest
        $payloadRoot = Join-Path $root '.release\PortalSGI'
        $code = @'
import sys
from sgi.windows_distribution import generate_sbom_and_licenses, record_distribution_signature
metadata_dir, payload_root, version, manifest, artifact, publisher, thumbprint, expires = sys.argv[1:]
generate_sbom_and_licenses(metadata_dir, payload_dir=payload_root, version=version)
record_distribution_signature(manifest, artifact, phase='Payload', publisher=publisher,
    authenticode_status='Valid', certificate_thumbprint=thumbprint, certificate_expires=expires)
'@
        & $python -c $code $metadataDir $payloadRoot $Version $manifest $target $cert.Subject $thumb $expiry
        if ($LASTEXITCODE -ne 0) { throw 'Manifesto/SBOM do payload não foi atualizado após a assinatura.' }
    } else {
        $manifest = Join-Path $root ("ENTREGA\Portal_SGI_Setup_{0}_manifest.json" -f $Version)
        if (-not (Test-Path -LiteralPath $manifest -PathType Leaf)) {
            throw 'Manifesto do instalador ausente; não registrar assinatura fora do inventário.'
        }
        $code = @'
import sys
from sgi.windows_distribution import record_distribution_signature
manifest, artifact, publisher, thumbprint, expires = sys.argv[1:]
record_distribution_signature(manifest, artifact, phase='Installer', publisher=publisher,
    authenticode_status='Valid', certificate_thumbprint=thumbprint, certificate_expires=expires)
'@
        & $python -c $code $manifest $target $cert.Subject $thumb $expiry
        if ($LASTEXITCODE -ne 0) { throw 'Manifesto do instalador não foi atualizado com o hash pós-assinatura.' }
    }
} finally {
    Pop-Location
}
$result = [ordered]@{
    version=$Version
    phase=$Phase
    artifact=(Split-Path -Leaf $target)
    publisher=$cert.Subject
    signed=$true
    authenticode_status=[string]$auth.Status
    before_sha256=$before
    after_sha256=$after
    certificate_expires=$cert.NotAfter.ToString('o')
    next_step=if($Phase -eq 'Payload'){
        'Regerar ZIP portátil e NSIS sem recompilar o payload; depois assinar o instalador e conferir os dois manifestos.'
    }else{
        'Rever SHA-256 e homologar instalação, uso e desinstalação em Windows autorizado.'
    }
}
$result | ConvertTo-Json -Depth 4
