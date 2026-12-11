# Teste reprodutível do instalador NSIS em uma pasta descartável.
# Protege uma instalação existente: se houver registro em HKCU, aborta.
[CmdletBinding()]
param(
    [string]$Installer = '',
    [int]$TimeoutSec = 120
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $Installer) {
    $Installer = Join-Path $root 'ENTREGA\Portal_SGI_Setup_2.3.2_Windows_x64.exe'
}
$Installer = (Resolve-Path $Installer).Path
$qa = Join-Path $root '.qa_tmp\installer-e2e'
$data = Join-Path $root '.qa_tmp\installer-e2e-userdata'
$qaReport = Join-Path $root '.qa_tmp\installer-e2e-report.json'
$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\PortalSGI'
$appReg = 'HKCU:\Software\PortalSGI'
if ((Test-Path $reg) -or (Test-Path $appReg)) {
    throw 'Instalacao existente detectada; teste destrutivo nao iniciado. Use uma VM Windows limpa.'
}
if (Test-Path $qa) {
    throw "Pasta QA ja existe; nao apagar dados desconhecidos: $qa"
}
New-Item -ItemType Directory -Force $qa,$data | Out-Null
$marker = Join-Path $data 'PRESERVAR-DADOS-CLIENTE.txt'
[IO.File]::WriteAllText($marker,'DADOS DE TESTE QUE DEVEM SOBREVIVER', [Text.Encoding]::UTF8)
$manifest = [ordered]@{
    installer = $Installer
    tested_at = (Get-Date).ToString('o')
    installed = $false
    frozen_app_smoke = $false
    data_preserved = $false
    uninstalled = $false
    notes = @()
}
try {
    $args = @('/S',"/D=$qa")
    $installerProcess = Start-Process -FilePath $Installer -ArgumentList $args -PassThru
    if (-not $installerProcess.WaitForExit($TimeoutSec * 1000)) {
        $installerProcess.Kill()
        throw 'Instalação não respondeu dentro do limite de segurança.'
    }
    $exe = Join-Path $qa 'PortalSGI.exe'
    if (-not (Test-Path $exe)) {
        throw "Instalador nao entregou PortalSGI.exe no local de teste (exit=$($installerProcess.ExitCode))"
    }
    $manifest.installed = $true
    $manifest.notes += 'Instalacao silenciosa concluida em pasta QA'
    $smoke = Join-Path $data 'captura-interface.png'
    $env:PORTAL_SGI_DATA = $data
    $env:TEMP = Join-Path $root '.qa_tmp'
    $env:TMP = $env:TEMP
    $smokeArguments = @('--data-dir',('"' + $data + '"'),'--smoke',('"' + $smoke + '"'))
    $appProcess = Start-Process -FilePath $exe -WorkingDirectory $qa -ArgumentList $smokeArguments -PassThru
    if (-not $appProcess.WaitForExit($TimeoutSec * 1000)) {
        $appProcess.Kill()
        throw 'O executável instalado não respondeu ao teste de abertura.'
    }
    if (-not (Test-Path $smoke)) {
        throw "App instalado nao produziu captura de tela (exit=$($appProcess.ExitCode))"
    }
    $manifest.frozen_app_smoke = $true
    $manifest.notes += 'App instalado abriu GUI e produziu captura de tela real'
} catch {
    $manifest.notes += ('ERRO: '+$_.Exception.Message)
} finally {
    if ($manifest.installed) {
        $uninstall = Join-Path $qa 'Uninstall.exe'
        if (Test-Path $uninstall) {
            try {
                $uninst = Start-Process -FilePath $uninstall -ArgumentList '/S' -PassThru
                if (-not $uninst.WaitForExit($TimeoutSec * 1000)) {
                    $uninst.Kill()
                    throw 'Tempo limite excedido ao desinstalar.'
                }
                # NSIS pode relançar o processo real de remoção no diretório
                # temporário e encerrar o stub antes do término. Aguarde o
                # desaparecimento do registro e do payload, sem apagar dados.
                $removeDeadline = (Get-Date).AddSeconds(45)
                do {
                    $registerPresent = (Test-Path $reg) -or (Test-Path $appReg)
                    $exePresent = Test-Path (Join-Path $qa 'PortalSGI.exe')
                    if (-not $registerPresent -and -not $exePresent) { break }
                    Start-Sleep -Milliseconds 500
                } while ((Get-Date) -lt $removeDeadline)
                $manifest.uninstalled = (-not(Test-Path $reg)) -and
                    (-not(Test-Path $appReg)) -and
                    (-not(Test-Path (Join-Path $qa 'PortalSGI.exe')))
                if (-not $manifest.uninstalled) {
                    $manifest.notes += 'Desinstalacao incompleta: registros ou executavel permanecem; investigar log e processo NSIS'
                }
            } catch {
                $manifest.notes += ('Desinstalacao nao confirmada: '+$_.Exception.Message)
            }
        }
    }
    $manifest.data_preserved = (Test-Path $marker)
    $manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $qaReport -Encoding UTF8
    $manifest | ConvertTo-Json -Depth 4
}
if (-not($manifest.installed -and $manifest.frozen_app_smoke -and $manifest.uninstalled -and $manifest.data_preserved)) {
    throw "Homologacao da instalacao incompleta. Leia $qaReport"
}
