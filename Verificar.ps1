param([string]$Pasta = $PSScriptRoot)
$ErrorActionPreference = 'Stop'
try {
    $root = [IO.Path]::GetFullPath($Pasta).TrimEnd('\','/')
    $expected = @{}
    $manifest = Join-Path $root 'SHA256SUMS.txt'
    foreach ($line in [IO.File]::ReadAllLines($manifest,[Text.Encoding]::UTF8)) {
        if ($line -notmatch '^([a-f0-9]{64})  (.+)$') { throw 'Manifesto invalido' }
        $hash = $Matches[1]; $name = $Matches[2]
        if ($name -match '(^/|\\|:|(^|/)\.\.?(/|$))' -or $expected.ContainsKey($name)) { throw "Caminho invalido: $name" }
        $p = Join-Path $root ($name.Replace('/','\'))
        $item = Get-Item -LiteralPath $p
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "Arquivo invalido: $name" }
        if ((Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant() -ne $hash) { throw "Hash divergente: $name" }
        $expected[$name]=$hash
    }
    $all = @(Get-ChildItem -LiteralPath $root -Force -Recurse)
    foreach ($item in $all) {
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Reparse point nao permitido' }
        if ($item.PSIsContainer) { continue }
        $name=$item.FullName.Substring($root.Length+1).Replace('\','/')
        if ($name -notin @('.lock','SHA256SUMS.txt') -and !$expected.ContainsKey($name)) { throw "Arquivo extra: $name" }
    }
    if ($expected.ContainsKey('Eventos.jsonl')) {
        $prev='0'*64; $seq=0; $first=$null; $last=$null
        $sha=[Security.Cryptography.SHA256]::Create()
        try {
            foreach ($line in [IO.File]::ReadAllLines((Join-Path $root 'Eventos.jsonl'),[Text.Encoding]::UTF8)) {
                $record=ConvertFrom-Json -InputObject $line
                $actual=[BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($record.payload))).Replace('-','').ToLowerInvariant()
                $ev=ConvertFrom-Json -InputObject $record.payload
                $seq++
                if ($actual -cne $record.sha256 -or $ev.anterior -cne $prev -or $ev.seq -ne $seq) { throw "Cadeia divergente: evento $seq" }
                if ($seq -eq 1) { $first=$ev.tipo }
                $last=$ev.tipo; $prev=$actual
                if ($ev.dados.arquivo -and $expected[$ev.dados.arquivo] -cne $ev.dados.sha256) { throw "Artefato divergente: $seq" }
            }
        } finally { $sha.Dispose() }
        if ($first -ne 'inicio' -or $last -notin @('encerramento','encerramento_recuperado')) { throw 'Sessao incompleta' }
        Write-Host "Eventos conferidos: $seq"
    }
    Write-Host "OK: $($expected.Count) arquivos. Integridade relativa ao manifesto; nao autentica a origem."
    exit 0
} catch { Write-Error $_ -ErrorAction Continue; exit 1 }
