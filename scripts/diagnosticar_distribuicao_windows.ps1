# Diagnóstico NÃO destrutivo da distribuição Windows.
# Não modifica App Control, Defender, SmartScreen, registro ou permissões.
[CmdletBinding()]
param(
    [string]$Installer = '',
    [string]$PortableExecutable = '',
    [string]$ReportPath = '',
    [int]$LookbackHours = 24
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $Installer) {
    $Installer = Join-Path $root 'ENTREGA\Portal_SGI_Setup_2.3.0_Windows_x64.exe'
}
if (-not $PortableExecutable) {
    $PortableExecutable = Join-Path $root '.release\PortalSGI\PortalSGI.exe'
}
if (-not $ReportPath) {
    $ReportPath = Join-Path $root '.qa_tmp\diagnostico-execucao-windows.json'
}
if ($LookbackHours -lt 1 -or $LookbackHours -gt 168) {
    throw 'LookbackHours deve estar entre 1 e 168.'
}
$programs = @()
foreach ($item in @(
    @{ kind = 'installer_nsis'; path = $Installer },
    @{ kind = 'portable_executable'; path = $PortableExecutable }
)) {
    $path = $item.path
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        $programs += [ordered]@{ kind=$item.kind; exists=$false; path=$path }
        continue
    }
    $file = Get-Item -LiteralPath $path
    $signature = Get-AuthenticodeSignature -LiteralPath $path
    $programs += [ordered]@{
        kind = $item.kind
        exists = $true
        file_name = $file.Name
        bytes = $file.Length
        sha256 = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
        signature_status = [string]$signature.Status
        publisher = if ($signature.SignerCertificate) { [string]$signature.SignerCertificate.Subject } else { '' }
        valid_trusted_signature = ([string]$signature.Status -eq 'Valid')
        notes = 'Assinatura ausente ou inválida não comprova, isoladamente, a causa do bloqueio.'
    }
}
$since = (Get-Date).AddHours(-$LookbackHours)
$logs = @('Microsoft-Windows-CodeIntegrity/Operational',
          'Microsoft-Windows-AppLocker/EXE and DLL')
$events = @()
$log_errors = @()
foreach ($name in $logs) {
    try {
        $found = @(Get-WinEvent -FilterHashtable @{LogName=$name;StartTime=$since} -MaxEvents 20 -ErrorAction Stop)
        foreach ($event in $found) {
            # Não exportar mensagens de logs que podem conter caminhos particulares.
            $events += [ordered]@{
                log = $name; event_id = $event.Id
                when = $event.TimeCreated.ToString('o')
            }
        }
    }
    catch {
        $log_errors += [ordered]@{
            log=$name
            state='não acessível ou sem eventos no período'
        }
    }
}
$result = [ordered]@{
    generated_at = (Get-Date).ToString('o')
    purpose = 'triagem de execução legítima da distribuição'
    programs = $programs
    event_log_summaries = $events
    unavailable_event_logs = $log_errors
    observed_installer_result = 'execução anteriormente cancelada no Windows; causa específica ainda não confirmada'
    app_control_cause_proven = $false
    security_controls_modified = $false
    guidance = @(
        'Não desativar Smart App Control, SmartScreen, Defender ou políticas da empresa.',
        'Verificar com TI/administrador autorizado os eventos de proteção no dispositivo de destino.',
        'Utilizar assinatura de código válida de emissor confiável e identificação de publicador antes da distribuição comercial.',
        'Após assinatura, validar instalação limpa, execução, atualização, restauração e desinstalação com dados de teste.',
        'Não inferir que o problema é Smart App Control somente por cancelamento do processo.'
    )
}
$parent = Split-Path -Parent $ReportPath
if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
$result | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $ReportPath -Encoding UTF8
$result | ConvertTo-Json -Depth 5
