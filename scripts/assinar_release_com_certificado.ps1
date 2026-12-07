# Assinatura Authenticode para release Windows; exige identidade confiável.
# Não gera certificado autoassinado, não desativa segurança e não pede senha PFX.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[A-Fa-f0-9]{40}$')]
    [string]$CertificateThumbprint,
    [ValidateSet('Payload','Installer')]
    [string]$Phase='Payload',
    [string]$Version='2.3.0',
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
$args = @('sign','/fd','SHA256','/tr',$TimestampUrl,'/td','SHA256','/sha1',$thumb,'/s','My')
if ($LocalMachineCertificate) { $args += '/sm' }
$args += $target
& $SignTool @args
if ($LASTEXITCODE -ne 0) {
    throw "SignTool falhou (exit=$LASTEXITCODE). Não distribuir sem assinatura válida."
}
$auth = Get-AuthenticodeSignature -LiteralPath $target
if ([string]$auth.Status -ne 'Valid') {
    throw 'Assinatura não passou na validação Authenticode; artefato não aprovado.'
}
$after = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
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
        'Regerar portátil e NSIS após assinar payload; conferir SHA-256 e assinar instalador depois.'
    }else{
        'Rever SHA-256 e homologar instalação, uso e desinstalação em Windows autorizado.'
    }
}
$result | ConvertTo-Json -Depth 4
