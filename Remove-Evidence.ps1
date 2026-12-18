$ErrorActionPreference = 'Stop'
$base = Join-Path $env:LOCALAPPDATA 'PDFTools\Evidence'
if ([IO.Path]::GetFullPath($PSScriptRoot) -ne [IO.Path]::GetFullPath($base)) { throw 'Pasta inesperada.' }
$lock = [IO.File]::Open((Join-Path $base '.app.lock'), 'OpenOrCreate', 'ReadWrite', 'ReadWrite')
$backup = Join-Path $base ('backups\uninstall-' + [guid]::NewGuid().ToString('N'))
$files = @('start_gui.py','tests\test_evidence_v301.py','web_evidence.py','audit.py','verifier_gui.py','language.py','diagnostics.py','Verificador-Evidence.cmd','tests\test_evidence_v300.py','README.md','GUIA.md','METHODOLOGY.md','PRIVACY.md','editorial.py','tests\test_evidence_v260.py','Atualizar-Evidence.ps1','tests\test_evidence_v250.py','Evidence.exe','Evidence.ico','EvidenceLauncher.cs','launcher.py','tests\test_evidence_v241.py','rfc3161.py','tests\test_evidence_v240.py','blockchain.py','finalizacao.py','tests\test_evidence_v220.py','core.py','ots_windows.py','organized.py','assinatura.py','Assinar.ps1','temporal.py','recording.py','reports.py','presentation.py','evidence_gui.py','install_evidence.py','requirements.txt','Verificar.ps1','Abrir-Evidence.cmd','LEIA-ME.txt','tests\test_evidence_v2.py','tests\test_evidence_v201.py','tests\test_evidence_v210.py','tests\test_evidence_v211.py','tests\test_evidence_v212.py','updates.py','tests\test_evidence_v230.py','Remove-Evidence.ps1','LICENSE','THIRD_PARTY.md','runtime')
$moved = New-Object 'System.Collections.Generic.List[string]'
try {
    $lock.Lock(0,1)
    New-Item -ItemType Directory -Path $backup | Out-Null
    foreach ($name in $files) {
        $from = Join-Path $base $name
        if (Test-Path -LiteralPath $from) {
            $to = Join-Path $backup $name
            New-Item -ItemType Directory -Force -Path (Split-Path $to -Parent) | Out-Null
            Move-Item -LiteralPath $from -Destination $to
            $moved.Add($name)
        }
    }
} catch {
    foreach ($name in $moved) {
        Move-Item -LiteralPath (Join-Path $backup $name) -Destination (Join-Path $base $name)
    }
    throw
} finally {
    $lock.Dispose()
}
