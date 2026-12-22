"""FreeTSA RFC 3161 receipts. Only SHA-256 imprint + nonce leave the device.
OpenSSL performs CMS, ESS, timestamp purpose, chain, digest and nonce checks.
No OS trust-store changes; trust is restricted to the published FreeTSA pins.
"""
import hashlib, os, re, shutil, ssl, subprocess, tempfile, threading, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from core import VERSION, hashfile, now

URL = "https://freetsa.org/tsr"
ROOT_URL = "https://freetsa.org/files/cacert.pem"
LEAF_URL = "https://freetsa.org/files/tsa.crt"
# DER fingerprints from https://www.freetsa.org/freetsa.html (2026-12-16).
ROOT_PIN = "a6379e7cecc05faa3cbf076013d745e327bbbaa38c0b9af22469d4701d18aabc"
LEAF_PIN = "32e841a95cc1164101ffde41298ef2fc75c1c4372ef095e88a6bbd47dfb191fc"
READY = "verificado_rfc3161"
FILES = ("requisicao.tsq", "resposta.tsr", "raiz.pem", "tsa.pem")
_limit = threading.Lock()
_last = 0.0

def executable():
    # The Windows standalone installer uses an existing Git for Windows or
    # OpenSSL installation. Prefer fixed locations over a document's directory.
    candidates = []
    if os.name == "nt":
        for env in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if base:
                for rel in ("Git/mingw64/bin/openssl.exe", "Programs/Git/mingw64/bin/openssl.exe", "OpenSSL-Win64/bin/openssl.exe"):
                    candidates.append(Path(base)/rel)
    found = shutil.which("openssl")
    if found: candidates.append(Path(found))
    for candidate in candidates:
        if candidate.is_absolute() and candidate.is_file():
            return str(candidate.resolve())
    raise RuntimeError("OpenSSL CLI não localizado. Instale Git for Windows ou OpenSSL 3.x gratuito.")

def run(*args):
    env = {**os.environ, "LC_ALL": "C", "LANG": "C"}
    # Do not use application/user-supplied OpenSSL configuration or providers.
    for k in ("OPENSSL_CONF", "OPENSSL_MODULES", "OPENSSL_ENGINES", "SSL_CERT_FILE", "SSL_CERT_DIR"):
        env.pop(k, None)
    r = subprocess.run([executable(), *map(str,args)], capture_output=True, timeout=15, env=env,
                       creationflags=0x08000000 if os.name=="nt" else 0)
    if r.returncode: raise ValueError((r.stderr+r.stdout).decode("utf-8","replace")[-1500:])
    return r.stdout

def pem_pin(data, expected):
    if not re.fullmatch(rb"\s*-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\r\n]+-----END CERTIFICATE-----\s*",data):
        raise ValueError("Certificado PEM inválido ou múltiplo")
    der = ssl.PEM_cert_to_DER_cert(data.decode("ascii").strip())
    h = hashlib.sha256(der).hexdigest()
    if h != expected: raise ValueError("Certificado divergente da impressão digital fixada")
    return h

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("Redirecionamento inesperado FreeTSA")

def _fetch_once(url, data=None):
    global _last
    headers = {"User-Agent":"Evidence/"+VERSION}
    if data is not None: headers.update({"Content-Type":"application/timestamp-query","Accept":"application/timestamp-reply"})
    req = Request(url,data=data,headers=headers)
    # Public policy: at most one timestamp request per second/IP.
    with _limit:
        if data is not None:
            time.sleep(max(0,1.1-(time.monotonic()-_last)))
            _last=time.monotonic()
        with build_opener(NoRedirect()).open(req,timeout=8) as r:
            if r.geturl()!=url: raise ValueError("URL inesperada")
            b=r.read(262145)
    if not b or len(b)>262144: raise ValueError("Resposta FreeTSA vazia ou excessiva")
    return b

def fetch(url,data=None):
    import socket
    from urllib.error import URLError,HTTPError
    for attempt in range(2):
        try:return _fetch_once(url,data)
        except (TimeoutError,URLError) as exc:
            cause=exc.reason if isinstance(exc,URLError) else exc
            transient=isinstance(cause,(TimeoutError,socket.timeout,ConnectionResetError))
            if isinstance(exc,HTTPError):transient=exc.code in (502,503,504)
            if not transient or attempt:raise
            time.sleep(1.1)

def receipt(path): return Path(path).with_name(Path(path).name+".rfc3161")

def verify_bytes(data_hash, parts):
    """Offline validation against pinned roots, at the signed genTime.
    Revocation/long-term qualified trust is deliberately not asserted.
    """
    if not re.fullmatch("[0-9a-f]{64}",data_hash): raise ValueError("Hash inválido")
    if set(parts)!=set(FILES) or any(not 0<len(b)<=262144 for b in parts.values()):
        raise ValueError("Comprovante incompleto ou excessivo")
    pem_pin(parts["raiz.pem"],ROOT_PIN);pem_pin(parts["tsa.pem"],LEAF_PIN)
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);empty=d/"empty";empty.mkdir()
        for name,b in parts.items(): (d/name).write_bytes(b)
        q=d/FILES[0];r=d/FILES[1];root=d/FILES[2];leaf=d/FILES[3]
        query=run("ts","-query","-in",q,"-text").decode("ascii","replace")
        if not re.search(r"(?im)^Hash Algorithm:\s*sha256\s*$",query) or not re.search(r"(?im)^Nonce:\s*0x[0-9a-f]+\s*$",query):
            raise ValueError("Solicitação sem SHA-256 ou nonce")
        reply=run("ts","-reply","-in",r,"-text").decode("ascii","replace")
        match=re.search(r"(?m)^Time stamp:\s*([A-Z][a-z]{2})\s+(\d{1,2})\s+(\d\d:\d\d:\d\d)(\.\d+)?\s+(\d{4})\s+GMT\s*$",reply)
        if not match: raise ValueError("genTime não interpretado")
        month,day,clock,frac,year=match.groups()
        dt=datetime.strptime(f"{month} {day} {clock} {year}","%b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc)
        if frac:dt=dt.replace(microsecond=int(frac[1:7].ljust(6,"0")))
        # A dedicated empty CApath prevents any fallback to other local roots.
        base=("ts","-verify","-in",r,"-CAfile",root,"-CApath",empty,"-untrusted",leaf,"-attime",int(dt.timestamp()),"-auth_level","2")
        run(*base,"-queryfile",q)
        run(*base,"-digest",data_hash)
        # Pin the actual CMS signer, not just the separately archived leaf.
        token=d/"token.der";signer=d/"signer.pem"
        run("ts","-reply","-in",r,"-token_out","-out",token)
        run("cms","-verify","-binary","-inform","DER","-in",token,"-noverify","-signer",signer,"-out",os.devnull)
        pem_pin(signer.read_bytes(),LEAF_PIN)
    def field(key):
        m=re.search(r"(?m)^"+re.escape(key)+r":\s*(.+)$",reply)
        return m[1].strip() if m else ""
    return {"estado":READY,"sha256":data_hash,"gen_time_utc":dt.isoformat(),"serial":field("Serial number"),
            "politica":field("Policy OID"),"precisao_declarada":field("Accuracy"),"nonce":field("Nonce"),
            "raiz_sha256":ROOT_PIN,"tsa_sha256":LEAF_PIN,"revogacao":"nao_consultada",
            "provedor":"FreeTSA","comprovantes":{k:hashlib.sha256(b).hexdigest() for k,b in parts.items()}}

def read_parts(path):
    folder=receipt(path)
    if not folder.is_dir() or folder.is_symlink(): raise ValueError("Comprovante ausente")
    result={}
    for name in FILES:
        p=folder/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size>262144:raise ValueError("Comprovante inválido: "+name)
        result[name]=p.read_bytes()
    return result

def verify(path):
    h=hashfile(path)
    try:
        return verify_bytes(h,read_parts(path))
    except Exception as e:
        return {"estado":"invalido_ou_indisponivel" if receipt(path).exists() else "sem_comprovante","sha256":h,"detalhe":str(e)}

def stamp(path):
    path=Path(path);dest=receipt(path)
    if dest.exists():return verify(path)
    h=hashfile(path)
    try:
        q=run("ts","-query","-sha256","-digest",h,"-cert")
        parts={FILES[0]:q,FILES[2]:fetch(ROOT_URL),FILES[3]:fetch(LEAF_URL)}
        pem_pin(parts[FILES[2]],ROOT_PIN);pem_pin(parts[FILES[3]],LEAF_PIN)
        parts[FILES[1]]=fetch(URL,q)
        result=verify_bytes(h,parts)
        if hashfile(path)!=h:raise ValueError("Arquivo alterado durante a consulta")
        with tempfile.TemporaryDirectory(dir=path.parent,prefix=".rfc3161-") as td:
            tmp=Path(td)/"receipt";tmp.mkdir()
            for n,b in parts.items():
                with (tmp/n).open("xb") as f:f.write(b);f.flush();os.fsync(f.fileno())
            if dest.exists():raise FileExistsError("Comprovante já existente")
            tmp.rename(dest)
        return result
    except Exception as e:
        return {"estado":"erro","sha256":h,"detalhe":str(e),"consultado":now()}

if __name__=="__main__":
    import argparse, json
    p=argparse.ArgumentParser(description="FreeTSA: teste fictício ou verificação local")
    p.add_argument("--teste-online",action="store_true",help="Envia somente o hash de dados fictícios")
    p.add_argument("--verificar",type=Path)
    a=p.parse_args()
    if a.verificar:
        result=verify(a.verificar)
    elif a.teste_online:
        with tempfile.TemporaryDirectory() as td:
            test=Path(td)/"teste.txt";test.write_bytes(os.urandom(32))
            result=stamp(test)
    else:
        print(run("version").decode().strip());raise SystemExit(0)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result["estado"]==READY else 1)

CRL_URL="https://www.freetsa.org/crl/root_ca.crl"
def verify_crl(raw,root,leaf,at=None):
    """Validate the signed CRL at the stated consultation instant; not historical OCSP."""
    pem_pin(root,ROOT_PIN);pem_pin(leaf,LEAF_PIN)
    at=at or datetime.now(timezone.utc).isoformat()
    dt=datetime.fromisoformat(at)
    if dt.tzinfo is None:raise ValueError("Consulta CRL sem fuso")
    if not 0<len(raw)<=262144:raise ValueError("CRL vazia ou excessiva")
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);(d/"empty").mkdir()
        for n,b in (("root.pem",root),("leaf.pem",leaf),("crl.raw",raw)):(d/n).write_bytes(b)
        fmt="PEM" if raw.lstrip().startswith(b"-----BEGIN") else "DER"
        pem=run("crl","-inform",fmt,"-in",d/"crl.raw","-outform","PEM");(d/"crl.pem").write_bytes(pem)
        dates=run("crl","-in",d/"crl.pem","-noout","-lastupdate","-nextupdate").decode("ascii","replace")
        try:
            run("verify","-CAfile",d/"root.pem","-CApath",d/"empty","-no-CAstore","-CRLfile",d/"crl.pem","-crl_check","-attime",int(dt.timestamp()),d/"leaf.pem")
            state="sem_revogacao_na_crl"
        except ValueError as e:
            if re.search(r"error 23 at 0 depth lookup: certificate revoked",str(e),re.I):state="revogado_na_crl"
            else:raise
    return {"estado":state,"consulta_utc":at,"sha256_crl":hashlib.sha256(raw).hexdigest(),"periodo_crl":"\n".join(dates.strip().splitlines())}

def consult_crl(parts):
    at=datetime.now(timezone.utc).isoformat()
    try:
        raw=fetch(CRL_URL)
        return verify_crl(raw,parts["raiz.pem"],parts["tsa.pem"],at),raw
    except Exception as e:return {"estado":"indisponivel","consulta_utc":at,"detalhe":str(e)[:500]},None


def equivalent_crl(actual,recorded):
    # Preserve every other signed field and compare only Windows CRLF / Unix LF equivalently.
    def normalized(d):
        d=dict(d)
        if isinstance(d.get("periodo_crl"),str):
            d["periodo_crl"]=d["periodo_crl"].replace("\r\n","\n")
        return d
    return normalized(actual)==normalized(recorded)

OCSP_URL="http://www.freetsa.org:2560"
def verify_ocsp(raw,root,leaf,at):
    """Signed OCSP response for the pinned TSA. Freshness checked at recorded UTC."""
    from cryptography.x509 import ocsp, load_pem_x509_certificate
    pem_pin(root,ROOT_PIN);pem_pin(leaf,LEAF_PIN)
    when=datetime.fromisoformat(at)
    if when.tzinfo is None:raise ValueError("Consulta OCSP sem fuso")
    if not 0<len(raw)<=262144:raise ValueError("OCSP excessivo")
    response=ocsp.load_der_ocsp_response(raw)
    if response.response_status!=ocsp.OCSPResponseStatus.SUCCESSFUL:raise ValueError("Resposta OCSP não bem-sucedida")
    rows=list(response.responses);cert=load_pem_x509_certificate(leaf)
    if len(rows)!=1 or rows[0].serial_number!=cert.serial_number:raise ValueError("Serial OCSP divergente")
    row=rows[0];before=row.this_update_utc;after=row.next_update_utc;produced=response.produced_at_utc
    check_ocsp_times(before,after,produced,when)
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);(d/"root").write_bytes(root);(d/"leaf").write_bytes(leaf);(d/"raw").write_bytes(raw);(d/"empty").mkdir()
        args=("ocsp","-respin",d/"raw","-issuer",d/"root","-"+row.hash_algorithm.name,"-cert",d/"leaf","-CAfile",d/"root","-CApath",d/"empty","-no-CAstore","-no_nonce","-attime",int(when.timestamp()))
        # openssl prints the confirmation of response signature on stderr.
        env={**os.environ,"LC_ALL":"C","LANG":"C"}
        for k in ("OPENSSL_CONF","OPENSSL_MODULES","OPENSSL_ENGINES","SSL_CERT_FILE","SSL_CERT_DIR"):env.pop(k,None)
        proc=subprocess.run([executable(),*map(str,args)],capture_output=True,timeout=15,env=env,creationflags=0x08000000 if os.name=="nt" else 0)
        details=(proc.stdout+proc.stderr).decode("utf-8","replace")
        if proc.returncode or "Response verify OK" not in details or re.search(r"Response Verify Failure|ERROR",details,re.I):raise ValueError("Assinatura OCSP não conferida")
        state={ocsp.OCSPCertStatus.GOOD:"bom_na_consulta",ocsp.OCSPCertStatus.REVOKED:"revogado",ocsp.OCSPCertStatus.UNKNOWN:"desconhecido"}[row.certificate_status]
        if not re.search(r":\s*"+{"bom_na_consulta":"good","revogado":"revoked","desconhecido":"unknown"}[state]+r"\s*$",details,re.M):raise ValueError("Estado OCSP não confirmado pelo OpenSSL")
    return {"estado":state,"consulta_utc":at,"sha256_ocsp":hashlib.sha256(raw).hexdigest(),"this_update":before.isoformat(),"next_update":after.isoformat(),"produced_at":produced.isoformat(),"serial":format(cert.serial_number,"X")}

def check_ocsp_times(before,after,produced,when):
    for invalid,reason in [
        (after is None,"sem próxima atualização informada"),
        (before>when,"início posterior à consulta"),
        (after is not None and when>after,"prazo de atualização vencido"),
        (produced>when,"produção posterior à consulta"),
        ((when-before).total_seconds()>86400*7,"atualização anterior a sete dias")]:
        if invalid:raise ValueError("Resposta OCSP fora da janela de validade — "+reason)

def consult_ocsp(parts):
    raw=None
    try:
        root,leaf=parts["raiz.pem"],parts["tsa.pem"];pem_pin(root,ROOT_PIN);pem_pin(leaf,LEAF_PIN)
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);(d/"root").write_bytes(root);(d/"leaf").write_bytes(leaf)
            run("ocsp","-issuer",d/"root","-sha512","-cert",d/"leaf","-url",OCSP_URL,"-no_nonce","-timeout",6,"-respout",d/"raw","-CAfile",d/"root","-no-CApath","-no-CAstore")
            if not 0<(d/"raw").stat().st_size<=262144:raise ValueError("Tamanho OCSP inválido")
            raw=(d/"raw").read_bytes()
        return verify_ocsp(raw,root,leaf,datetime.now(timezone.utc).isoformat()),raw
    except Exception as e:
        result={"estado":"indisponivel","consulta_utc":datetime.now(timezone.utc).isoformat(),"detalhe":str(e)[:500]}
        if raw:result["sha256_diagnostico"]=hashlib.sha256(raw).hexdigest()
        return result,raw
