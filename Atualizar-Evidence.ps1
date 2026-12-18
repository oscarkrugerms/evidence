param(
    [Parameter(Mandatory=$true)][string]$Installer,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$ExpectedSha256,
    [Parameter(Mandatory=$true)][int]$GuiPid,
    [int]$LauncherPid=0
)
$ErrorActionPreference = 'Stop'
$base = Join-Path $env:LOCALAPPDATA 'PDFTools\Evidence'
$log = Join-Path $PSScriptRoot 'instalacao.log'
try {
    foreach ($id in @($GuiPid,$LauncherPid)) {
        if ($id -gt 0) {
            $process = Get-Process -Id $id -ErrorAction SilentlyContinue
            if ($process -and !$process.WaitForExit(60000)) {
                throw 'O Evidence ainda esta aberto. Nenhum arquivo foi substituido.'
            }
        }
    }
    if ((Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash -ne $ExpectedSha256) {
        throw 'SHA-256 do instalador divergente.'
    }
    # Keep the progress window, allow no restart, capture the installer log.
    $process = Start-Process -FilePath $Installer -ArgumentList @('/SP-','/SILENT','/NORESTART',('/LOG="'+$log+'"')) -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw "Instalador retornou codigo $($process.ExitCode)." }
    $python = Join-Path $base 'runtime\pythonw.exe'
    $entry = Join-Path $base 'start_gui.py'
    if (!(Test-Path -LiteralPath $python -PathType Leaf) -or !(Test-Path -LiteralPath $entry -PathType Leaf)) { throw 'Inicializacao ausente apos a instalacao.' }
    Start-Process -FilePath $python -ArgumentList @('-Es', ('"'+$entry+'"')) -WorkingDirectory $base
    Remove-Item -LiteralPath $Installer -Force -ErrorAction SilentlyContinue
} catch {
    $msg = $_.Exception.Message
    Add-Content -LiteralPath (Join-Path $PSScriptRoot 'atualizacao-erro.txt') -Value $msg -Encoding UTF8
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show("$msg`r`n`r`nDiagnostico: $PSScriptRoot`r`nAbra o Evidence pelo atalho para tentar novamente.",'Evidence - Atualizacao') | Out-Null
    exit 1
}
