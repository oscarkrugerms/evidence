"""Windows certificate-store CMS and PDF byte-range signing. No private-key export."""
import json, os, re, subprocess, tempfile
from pathlib import Path
from datetime import datetime
from core import atomic

SCRIPT=Path(__file__).with_name("Assinar.ps1")
def ps(action, *args):
    if os.name!="nt": raise RuntimeError("Certificados do Windows disponíveis somente no Windows.")
    cmd=["powershell.exe","-NoProfile","-STA","-ExecutionPolicy","Bypass","-File",str(SCRIPT),"-Acao",action,*map(str,args)]
    r=subprocess.run(cmd,capture_output=True,encoding="utf-8",errors="replace",timeout=240,creationflags=0x08000000)
    if r.returncode:raise RuntimeError(r.stderr.strip() or r.stdout.strip() or "Falha na operação criptográfica.")
    return r.stdout.strip()
def choose():
    if os.name!="nt":
        from linux_signing import choose
        return choose()
    return ps("Selecionar")
def sign(data,thumb):
    if os.name!="nt":return thumb.sign(data)
    with tempfile.TemporaryDirectory() as td:
        a=Path(td)/"data.bin";b=Path(td)/"sig.p7s";a.write_bytes(data)
        ps("Assinar","-Entrada",a,"-Saida",b,"-Thumb",thumb)
        return b.read_bytes()
def check(data,sig):
    if os.name!="nt":return check_offline(data,sig)
    with tempfile.TemporaryDirectory() as td:
        a=Path(td)/"data.bin";b=Path(td)/"sig.p7s";a.write_bytes(data);b.write_bytes(sig)
        return json.loads(ps("Verificar","-Entrada",a,"-Saida",b))
PAD=32768
BR=b"[ 0 1111111111 2222222222 3333333333 ]"
def pdf_prepare(path):
    from pypdf import PdfReader,PdfWriter
    from pypdf.generic import (DictionaryObject as D,NameObject as N,ArrayObject as A,NumberObject as I,ByteStringObject as B,TextStringObject as T)
    import io
    reader=PdfReader(path)
    if reader.is_encrypted:raise ValueError("PDF cifrado não suportado.")
    writer=PdfWriter(clone_from=reader)
    if "/AcroForm" in writer._root_object:raise ValueError("PDF com formulário preexistente: não assinado automaticamente.")
    dt=datetime.now().astimezone();z=dt.strftime("%z")
    sig=D({N("/Type"):N("/Sig"),N("/Filter"):N("/Adobe.PPKLite"),N("/SubFilter"):N("/ETSI.CAdES.detached"),
        N("/ByteRange"):A([I(0),I(1111111111),I(2222222222),I(3333333333)]),
        N("/Contents"):B(bytes(PAD)),N("/M"):T(dt.strftime("D:%Y%m%d%H%M%S")+z[:3]+"'"+z[3:]+"'")})
    page=writer.pages[0]
    widget=D({N("/Type"):N("/Annot"),N("/Subtype"):N("/Widget"),N("/FT"):N("/Sig"),N("/T"):T("EvidenceSignature"),N("/Rect"):A([I(0)]*4),N("/F"):I(132),N("/V"):writer._add_object(sig),N("/P"):page.indirect_reference})
    ref=writer._add_object(widget)
    if "/Annots" not in page:page[N("/Annots")]=A()
    page["/Annots"].append(ref)
    writer._root_object[N("/AcroForm")]=writer._add_object(D({N("/Fields"):A([ref]),N("/SigFlags"):I(3)}))
    buf=io.BytesIO();writer.write(buf);data=buf.getvalue()
    placeholder=b"<"+b"00"*PAD+b">"
    if data.count(placeholder)!=1 or data.count(BR)!=1:raise ValueError("Reserva de assinatura ambígua.")
    start=data.index(placeholder);end=start+len(placeholder)
    br=("[ 0 %010d %010d %010d ]"%(start,end,len(data)-end)).encode()
    if len(br)!=len(BR):raise ValueError("PDF grande demais.")
    return data.replace(BR,br,1),start,end
def sign_pdf(path,signer):
    data,start,end=pdf_prepare(path)
    sig=signer(data[:start]+data[end:])
    if len(sig)>PAD:raise ValueError("CMS excede reserva PDF.")
    return data[:start]+b"<"+sig.hex().encode().ljust(2*PAD,b"0")+b">"+data[end:]
def pdf_parts(data):
    from pypdf import PdfReader
    import io
    r=PdfReader(io.BytesIO(data));fields=r.get_fields() or {}
    f=fields.get("EvidenceSignature")
    if not f:raise ValueError("Campo de assinatura ausente.")
    v=f["/V"].get_object();br=list(map(int,v["/ByteRange"]))
    if len(br)!=4 or br[0]!=0 or not 0<br[1]<br[2]<=len(data) or br[2]+br[3]!=len(data):raise ValueError("ByteRange não cobre o PDF inteiro.")
    a,b=br[1:3];gap=data[a:b]
    if not re.fullmatch(rb"<[0-9a-fA-F]+>",gap):raise ValueError("Conteúdo PDF inválido.")
    raw=bytes.fromhex(gap[1:-1].decode())
    if raw!=bytes(v["/Contents"]) or raw[0]!=0x30:raise ValueError("CMS divergente.")
    l=raw[1];offset=2
    if l&128:
        n=l&127
        if not 1<=n<=4:raise ValueError("DER inválido.")
        l=int.from_bytes(raw[2:2+n],"big");offset+=n
    stop=offset+l
    if stop>len(raw) or any(raw[stop:]):raise ValueError("Padding CMS inválido.")
    return data[:a]+data[b:],raw[:stop]

def check_offline(data,sig):
    """Cryptographic CMS check independent of Windows trust store (no PKI trust assertion)."""
    from rfc3161 import run
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);(d/"data").write_bytes(data);(d/"sig").write_bytes(sig)
        run("cms","-verify","-binary","-inform","DER","-in",d/"sig","-content",d/"data","-noverify","-signer",d/"signer.pem","-out",os.devnull)
        pem=(d/"signer.pem").read_bytes()
        if pem.count(b"-----BEGIN CERTIFICATE-----")!=1:raise ValueError("Quantidade de signatários inesperada")
        details=run("x509","-in",d/"signer.pem","-noout","-subject","-issuer","-serial","-fingerprint","-sha1","-nameopt","RFC2253").decode("utf-8","replace")
        rows=dict(line.split("=",1) for line in details.splitlines() if "=" in line)
        thumb=next((v.replace(":","").strip() for k,v in rows.items() if "fingerprint" in k.lower()),"")
        if not re.fullmatch(r"[A-Fa-f0-9]{40}",thumb):raise ValueError("Impressão digital do signatário não encontrada")
        return {"assinatura_criptografica":True,"thumbprint":thumb.upper(),"subject":rows.get("subject","").strip(),"issuer":rows.get("issuer","").strip(),"serial":rows.get("serial",""),"cadeia_windows":False,"status":["Não consultada: conferência criptográfica offline; use ITI VALIDAR para ICP-Brasil."]}

def check_portable(data,sig):
    try:return check(data,sig)
    except RuntimeError:
        if os.name=="nt":raise
        return check_offline(data,sig)
