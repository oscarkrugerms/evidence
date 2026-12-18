param([Parameter(Mandatory=$true)][ValidateSet('Selecionar','Assinar','Verificar')][string]$Acao,
      [string]$Entrada,[string]$Saida,[string]$Thumb)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Security
if ($Acao -eq 'Selecionar') {
    $store=[Security.Cryptography.X509Certificates.X509Store]::new('My','CurrentUser')
    $store.Open('ReadOnly')
    try {
        $list=[Security.Cryptography.X509Certificates.X509Certificate2Collection]::new()
        foreach($c in $store.Certificates) {
            if ($c.HasPrivateKey -and $c.NotBefore -le (Get-Date) -and $c.NotAfter -ge (Get-Date)) {[void]$list.Add($c)}
        }
        $chosen=[Security.Cryptography.X509Certificates.X509Certificate2UI]::SelectFromCollection($list,'PDFTools Evidence','Escolha o certificado para assinar o dossie.','SingleSelection')
        if ($chosen.Count) {$chosen[0].Thumbprint}
    } finally {$store.Close()}
    exit
}
$bytes=[IO.File]::ReadAllBytes($Entrada)
$info=[Security.Cryptography.Pkcs.ContentInfo]::new($bytes)
$cms=[Security.Cryptography.Pkcs.SignedCms]::new($info,$true)
if ($Acao -eq 'Assinar') {
    if ($Thumb -notmatch '^[0-9a-fA-F]{40}$') {throw 'Thumbprint invalido'}
    $cert=Get-Item -LiteralPath ('Cert:\CurrentUser\My\'+$Thumb)
    if (!$cert.HasPrivateKey -or $cert.NotAfter -lt (Get-Date) -or $cert.NotBefore -gt (Get-Date)) {throw 'Certificado indisponivel ou fora da validade'}
    $signer=[Security.Cryptography.Pkcs.CmsSigner]::new($cert)
    $signer.DigestAlgorithm=[Security.Cryptography.Oid]::new('2.16.840.1.101.3.4.2.1')
    $signer.IncludeOption=[Security.Cryptography.X509Certificates.X509IncludeOption]::WholeChain
    # ESS SigningCertificateV2 (SHA256 default); SEQUENCE { SEQUENCE OF { SEQUENCE { OCTET STRING } } }
    $hash=[Security.Cryptography.SHA256]::Create().ComputeHash($cert.RawData)
    $der=[byte[]](@(0x30,0x26,0x30,0x24,0x30,0x22,0x04,0x20)+$hash)
    $attr=[Security.Cryptography.AsnEncodedData]::new([Security.Cryptography.Oid]::new('1.2.840.113549.1.9.16.2.47'),$der)
    [void]$signer.SignedAttributes.Add($attr)
    $cms.ComputeSignature($signer,$false)
    $cms.CheckSignature($true)
    $stream=[IO.File]::Open($Saida,'CreateNew','Write')
    try {$data=$cms.Encode();$stream.Write($data,0,$data.Length)} finally {$stream.Dispose()}
} else {
    $cms.Decode([IO.File]::ReadAllBytes($Saida))
    $cms.CheckSignature($true)
    if ($cms.SignerInfos.Count -ne 1) {throw 'Quantidade de signatarios inesperada'}
    $cert=$cms.SignerInfos[0].Certificate
    $chain=[Security.Cryptography.X509Certificates.X509Chain]::new()
    $chain.ChainPolicy.RevocationMode='Online'
    $chain.ChainPolicy.UrlRetrievalTimeout=[TimeSpan]::FromSeconds(10)
    $chain.ChainPolicy.ExtraStore.AddRange($cms.Certificates)
    $ok=$chain.Build($cert)
    [pscustomobject]@{assinatura_criptografica=$true;subject=$cert.Subject;issuer=$cert.Issuer;serial=$cert.SerialNumber;thumbprint=$cert.Thumbprint;cadeia_windows=$ok;status=@($chain.ChainStatus | ForEach-Object {$_.Status.ToString()});raiz=($chain.ChainElements | Select-Object -Last 1).Certificate.Subject} | ConvertTo-Json -Compress
}
