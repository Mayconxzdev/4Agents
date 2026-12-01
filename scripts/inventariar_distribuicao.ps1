param(
    [Parameter(Mandatory)][string]$PythonPath,
    [Parameter(Mandatory)][string]$CycloneDxPath,
    [Parameter(Mandatory)][string]$InstallerPath,
    [Parameter(Mandatory)][string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
$portalRoot = Split-Path -Parent $PSScriptRoot
$portalPayload = (Resolve-Path -LiteralPath (Join-Path $portalRoot '.release\PortalSGI')).Path
$portalInstaller = (Resolve-Path -LiteralPath $InstallerPath).Path
$portalPython = (Resolve-Path -LiteralPath $PythonPath).Path
$portalSbomTool = (Resolve-Path -LiteralPath $CycloneDxPath).Path
$null = New-Item -ItemType Directory -Path $OutputDirectory -Force

$portalSbom = Join-Path $OutputDirectory 'sbom-ambiente-build.cdx.json'
& $portalSbomTool environment -E --add-python-runtime --output-reproducible --sv 1.7 -o $portalSbom $portalPython
if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar o SBOM do ambiente de build.' }

$portalFiles = Get-ChildItem -LiteralPath $portalPayload -File -Recurse | Sort-Object FullName
$portalManifest = foreach ($portalFile in $portalFiles) {
    [ordered]@{
        path = $portalFile.FullName.Substring($portalPayload.Length + 1).Replace('\','/')
        bytes = $portalFile.Length
        sha256 = (Get-FileHash -LiteralPath $portalFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    }
}
$portalSignature = Get-AuthenticodeSignature -LiteralPath $portalInstaller
$portalRecord = [ordered]@{
    scope = 'Arquivos da pasta distribuída. O SBOM cobre o ambiente Python de build.'
    installer = [ordered]@{
        file = [IO.Path]::GetFileName($portalInstaller)
        sha256 = (Get-FileHash -LiteralPath $portalInstaller -Algorithm SHA256).Hash.ToLowerInvariant()
        signature = $portalSignature.Status.ToString()
    }
    payload = @($portalManifest)
}
$portalRecord | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $OutputDirectory 'inventario-arquivos.json') -Encoding utf8
