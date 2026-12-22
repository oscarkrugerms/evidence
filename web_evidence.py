"""Opt-in public web acquisition. Preserve untrusted originals without executing them."""
import hashlib, http.client, ipaddress, io, json, os, re, socket, ssl, tempfile, uuid, zipfile, time
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit, urlencode, parse_qsl
from urllib.request import Request, build_opener, ProxyHandler
from core import VERSION, digest, hashfile, now, safe, canonical
import rfc3161 as tsa
ENDPOINT="https://freetsa.org/screenshot.php"
MAX_PDF=64*1024*1024
MAX_ARCHIVE=1024*1024*1024

def public_url(url, resolve=True):
    """No credentials, private addresses, fragments, non-HTTPS or unusual ports."""
    if not isinstance(url,str) or len(url)>4096 or any(ord(c)<33 or c=="\\" for c in url):
        raise ValueError("URL inválida")
    p=urlsplit(url)
    if p.scheme!="https" or not p.hostname or p.username is not None or p.password is not None or p.fragment or p.port not in (None,443):
        raise ValueError("Use URL HTTPS pública, sem credenciais, fragmentos ou portas alternativas.")
    host=p.hostname.rstrip(".").lower()
    if host.endswith((".local",".localhost",".internal",".onion",".test")) or "." not in host:
        raise ValueError("Endereço não público")
    if any(re.search(r"(?i)token|auth|session|secret|password|signature|credential|api[_-]?key|^code$",k) for k,_ in parse_qsl(p.query,keep_blank_values=True)):
        raise ValueError("URL possivelmente contém credenciais. Remova-as antes de enviar.")
    try: ips=[str(ipaddress.ip_address(host))]
    except ValueError:
        ips=list(dict.fromkeys(x[4][0] for x in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM))) if resolve else []
    if any(not ipaddress.ip_address(i).is_global or ipaddress.ip_address(i).is_multicast for i in ips) or resolve and not ips:
        raise ValueError("Endereço não público")
    return p,ips

def validate_request(session,url,mode):
    """Audit rejected syntax without recording possibly secret input or sending it."""
    try:return public_url(url,resolve=False)
    except (ValueError,TypeError):
        session.event("falha_web",provedor=mode,motivo="URL recusada na validação local; entrada omitida por privacidade.")
        raise

def request_capture(url, slow=False):
    public_url(url)
    req=Request(ENDPOINT,data=urlencode({"screenshot":url,"delay":"y" if slow else "n"}).encode(),headers={"User-Agent":"Evidence/"+VERSION,"Accept":"application/pdf","Content-Type":"application/x-www-form-urlencoded"})
    with build_opener(ProxyHandler({}),tsa.NoRedirect()).open(req,timeout=90) as r:
        if r.geturl()!=ENDPOINT:raise ValueError("Redirecionamento inesperado")
        data=r.read(MAX_PDF+1)
    if not 0<len(data)<=MAX_PDF or not data.startswith(b"%PDF-"):raise ValueError("Resposta não é um PDF dentro do limite")
    return data

def signature_ranges(raw):
    """Accept detached CMS and document timestamps covering a complete revision.
    A full-file result requires exact byte coverage, not merely a valid CMS."""
    from pypdf import PdfReader
    r=PdfReader(io.BytesIO(raw),strict=True)
    if r.is_encrypted or not r.pages:raise ValueError("PDF cifrado ou vazio")
    for label,f in (r.get_fields() or {}).items():
        if f.get("/FT")!="/Sig" or not f.get("/V"):continue
        v=f["/V"].get_object();br=list(map(int,v["/ByteRange"]))
        if len(br)!=4 or br[0]!=0 or not 0<br[1]<br[2]<=len(raw) or br[3]<0 or br[2]+br[3]>len(raw):
            raise ValueError("ByteRange inválido")
        a,b,end=br[1],br[2],br[2]+br[3]
        gap=raw[a:b]
        if not re.fullmatch(rb"<[0-9a-fA-F\s]+>",gap):raise ValueError("Lacuna de assinatura inválida")
        blob=bytes.fromhex(gap[1:-1].decode())
        if blob!=bytes(v["/Contents"]) or len(blob)<2 or blob[0]!=48:raise ValueError("CMS inválido")
        size=blob[1];off=2
        if size&128:
            width=size&127
            if not 1<=width<=4 or len(blob)<2+width:raise ValueError("DER inválido")
            size=int.from_bytes(blob[2:2+width],"big");off+=width
        if off+size>len(blob) or any(blob[off+size:]):raise ValueError("DER ou padding inválido")
        yield str(label),str(v.get("/SubFilter","")),raw[:a]+raw[b:end],blob[:off+size],end==len(raw)

def _der_items(raw):
    off=0
    while off<len(raw):
        start=off;tag=raw[off];off+=1
        if tag&31==31 or off>=len(raw):raise ValueError("DER não suportado")
        n=raw[off];off+=1
        if n&128:
            width=n&127
            if not 1<=width<=4 or off+width>len(raw):raise ValueError("DER inválido")
            n=int.from_bytes(raw[off:off+width],"big");off+=width
        if off+n>len(raw):raise ValueError("DER truncado")
        end=off+n;yield tag,raw[off:end],raw[start:end];off=end

def nested_timestamp(sig):
    # CMS SignedData > single SignerInfo > unsigned signatureTimeStampToken.
    oid_signed=bytes.fromhex("2a864886f70d010702")
    oid_stamp=bytes.fromhex("2a864886f70d010910020e")
    ci=list(_der_items(sig))
    if len(ci)!=1 or ci[0][0]!=48:raise ValueError("ContentInfo inválido")
    body=list(_der_items(ci[0][1]))
    if len(body)!=2 or body[0][:2]!=(6,oid_signed) or body[1][0]!=160:raise ValueError("CMS não é SignedData")
    sd=list(_der_items(body[1][1]));fields=list(_der_items(sd[0][1]))
    if fields[-1][0]!=49:raise ValueError("SignerInfos inválido")
    signers=list(_der_items(fields[-1][1]))
    if len(signers)!=1 or signers[0][0]!=48:raise ValueError("Quantidade de signatários inesperada")
    signer=list(_der_items(signers[0][1]));idx=3+(signer[3][0]==160)
    if signer[idx][0]!=48 or signer[idx+1][0]!=4:raise ValueError("SignerInfo inválido")
    if len(signer)==idx+2:return None
    if len(signer)!=idx+3 or signer[-1][0]!=161:raise ValueError("Atributos CMS inválidos")
    found=[]
    for tag,body,_ in _der_items(signer[-1][1]):
        if tag!=48:raise ValueError("Atributo CMS inválido")
        pair=list(_der_items(body))
        if len(pair)==2 and pair[0][:2]==(6,oid_stamp):
            values=list(_der_items(pair[1][1]))
            if pair[1][0]!=49 or len(values)!=1 or values[0][0]!=48:raise ValueError("Token temporal inválido")
            found.append(values[0][2])
    if len(found)>1:raise ValueError("Tokens temporais ambíguos")
    return (signer[idx+1][1],found[0]) if found else None

def _check_token(data,sig,root,leaf):
    from datetime import datetime,timezone
    tsa.pem_pin(root,tsa.ROOT_PIN);tsa.pem_pin(leaf,tsa.LEAF_PIN)
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        for n,b in (("data",data),("sig",sig),("root",root),("leaf",leaf)):(d/n).write_bytes(b)
        (d/"empty").mkdir()
        reply=tsa.run("ts","-reply","-token_in","-in",d/"sig","-text").decode("ascii","replace")
        m=re.search(r"(?m)^Time stamp:\s*(.+?)\s+GMT\s*$",reply)
        if not m:raise ValueError("genTime não reconhecido")
        value=m[1];dt=datetime.strptime(value,"%b %d %H:%M:%S.%f %Y" if "." in value else "%b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc)
        tsa.run("ts","-verify","-token_in","-in",d/"sig","-data",d/"data","-CAfile",d/"root","-CApath",d/"empty","-untrusted",d/"leaf","-attime",int(dt.timestamp()))
        tsa.run("cms","-verify","-binary","-inform","DER","-in",d/"sig","-noverify","-signer",d/"signer","-out",os.devnull)
        tsa.pem_pin((d/"signer").read_bytes(),tsa.LEAF_PIN)
        return dt.isoformat()

def verify_remote(raw,root_pem=None,leaf_pem=None):
    result={"estado":"nao_conferido","sha256":digest(raw),"assinaturas":[],"timestamp_independente":False}
    if len(raw)>MAX_PDF:raise ValueError("PDF excessivo")
    try:
        if root_pem:tsa.pem_pin(root_pem,tsa.ROOT_PIN)
        if leaf_pem:tsa.pem_pin(leaf_pem,tsa.LEAF_PIN)
        for label,sub,data,sig,full in signature_ranges(raw):
            row={"campo":label,"subfilter":sub,"cobre_pdf_integral":full,"criptografia":False,"cadeia_freetsa":False}
            result["assinaturas"].append(row)
            try:
                with tempfile.TemporaryDirectory() as td:
                    d=Path(td);(d/"data").write_bytes(data);(d/"sig").write_bytes(sig)
                    if sub=="/ETSI.RFC3161":
                        if not root_pem or not leaf_pem:raise ValueError("Certificados fixados indisponíveis")
                        row["gen_time_utc"]=_check_token(data,sig,root_pem,leaf_pem)
                        row.update(criptografia=True,cadeia_freetsa=True)
                        if full:result["timestamp_independente"]=True
                    elif sub in ("/adbe.pkcs7.detached","/ETSI.CAdES.detached"):
                        args=("cms","-verify","-binary","-inform","DER","-in",d/"sig","-content",d/"data")
                        tsa.run(*args,"-noverify","-signer",d/"signer","-out",os.devnull)
                        row["criptografia"]=True
                        pem=(d/"signer").read_text()
                        if pem.count("-----BEGIN CERTIFICATE-----")!=1:raise ValueError("Quantidade de signatários inesperada")
                        row["certificado_sha256"]=digest(ssl.PEM_cert_to_DER_cert(pem))
                        if root_pem:
                            (d/"root").write_bytes(root_pem);(d/"empty").mkdir()
                            tsa.run(*args,"-CAfile",d/"root","-CApath",d/"empty","-no-CAstore","-purpose","any","-out",os.devnull)
                            row["cadeia_freetsa"]=True
                        # Verify RFC3161 over the exact CMS signature value, if present.
                        token=nested_timestamp(sig)
                        if token and root_pem and leaf_pem:
                            row["gen_time_utc"]=_check_token(token[0],token[1],root_pem,leaf_pem)
                            if full and row["cadeia_freetsa"]:result["timestamp_independente"]=True
                    else:raise ValueError("SubFilter não suportado")
            except Exception as e:row["detalhe"]=str(e)[:1500]
        trusted=any(x["criptografia"] and x["cadeia_freetsa"] and x["cobre_pdf_integral"] for x in result["assinaturas"])
        result["estado"]="assinatura_e_cadeia_conferidas" if trusted else "assinatura_sem_cadeia_ou_cobertura" if any(x["criptografia"] for x in result["assinaturas"]) else "nao_conferido"
    except Exception as e:result["detalhe"]=str(e)[:1500]
    return result

def _write(s,folder,name,data,kind,**metadata):
    p=s.root/folder/name;p.parent.mkdir(exist_ok=True)
    with p.open("xb") as f:f.write(data);f.flush();os.fsync(f.fileno())
    return s.register(p.relative_to(s.root).as_posix(),kind,**metadata)

def remote_collect(s,url,slow=False,fetch=request_capture):
    validate_request(s,url,"remota")
    s.event("web_solicitada",url=url,provedor=ENDPOINT)
    try:
        raw=fetch(url,slow)
        if not raw.startswith(b"%PDF-") or len(raw)>MAX_PDF:raise ValueError("Resposta inválida")
        ident=uuid.uuid4().hex[:12]
        e=_write(s,"Web",f"FreeTSA-{ident}.pdf",raw,"web_remota",url=url,provedor=ENDPOINT)
        roots={}
        try:
            for name,uri,pin in (("raiz.pem",tsa.ROOT_URL,tsa.ROOT_PIN),("tsa.pem",tsa.LEAF_URL,tsa.LEAF_PIN)):
                b=tsa.fetch(uri);tsa.pem_pin(b,pin);roots[name]=b
                _write(s,"Web",f"{ident}-{name}",b,"web_certificado",referencia_seq=e["seq"],papel=name)
        except Exception as exc:s.event("web_aviso",motivo=str(exc),referencia_seq=e["seq"])
        result=verify_remote(raw,roots.get("raiz.pem"),roots.get("tsa.pem"))
        _write(s,"Web",f"FreeTSA-{ident}-verificacao.json",(canonical(result)+"\n").encode(),"web_verificacao",referencia_seq=e["seq"],estado=result["estado"],timestamp_independente=result["timestamp_independente"])
        return result
    except Exception as exc:
        s.event("falha_web",url=url,motivo=str(exc)[:1500]);raise

def inspect_archive(source):
    p=Path(source);ext=p.suffix.lower()
    if not p.is_file() or p.is_symlink() or not 0<p.stat().st_size<=MAX_ARCHIVE:raise ValueError("Arquivo ausente ou excessivo")
    if ext in (".html",".htm"):
        return {"formato":"HTML importado","origem_declarada":"SingleFile ou outro exportador; não autenticada"}
    if ext==".wacz":
        with zipfile.ZipFile(p) as z:
            names=[x.filename for x in z.infolist()]
            if len(names)>100000 or len(names)!=len({n.casefold().rstrip("/") for n in names}):raise ValueError("WACZ inválido")
            for item in z.infolist():
                safe(item.filename.rstrip("/"))
                if (item.external_attr>>16)&0o170000==0o120000:raise ValueError("Link simbólico no WACZ")
            if "datapackage.json" not in names or not any(n.startswith("archive/") and n.endswith((".warc",".warc.gz")) for n in names):raise ValueError("Estrutura WACZ incompleta")
        return {"formato":"WACZ importado","origem_declarada":"Webrecorder ou outro exportador; não autenticada"}
    raise ValueError("Formato aceito: HTML ou WACZ")

def import_archive(s,source):
    source=Path(source);meta=inspect_archive(source);before=hashfile(source)
    target=s.root/"Web"/("Arquivo-web-"+uuid.uuid4().hex[:12]+source.suffix.lower());target.parent.mkdir(exist_ok=True)
    try:
        import shutil
        with source.open("rb") as a,target.open("xb") as b:shutil.copyfileobj(a,b);b.flush();os.fsync(b.fileno())
        if hashfile(target)!=before or hashfile(source)!=before:raise ValueError("Arquivo alterado na importação")
        return s.register(target.relative_to(s.root).as_posix(),"web_importada",nome_original=source.name,**meta)
    except BaseException:target.unlink(missing_ok=True);raise

def http_metadata(url):
    p,ips=public_url(url)
    # Pin the actual public IP resolved above; TLS still verifies hostname.
    class Direct(http.client.HTTPSConnection):
        def connect(self):
            self.sock=ssl.create_default_context().wrap_socket(socket.create_connection((ips[0],443),timeout=12),server_hostname=self.host)
    conn=Direct(p.hostname,timeout=12)
    try:
        conn.connect();cert=conn.sock.getpeercert(binary_form=True);proto=conn.sock.version()
        conn.request("HEAD",(p.path or "/")+("?" +p.query if p.query else ""),headers={"User-Agent":"Evidence/"+VERSION})
        resp=conn.getresponse()
        headers={k:v for k,v in resp.getheaders() if k.lower() in ("date","location","content-type","content-length","etag","last-modified","server")}
        return {"url":url,"status":resp.status,"headers":headers,"ip":ips[0],"tls":proto,"cert_sha256":digest(cert),"consulta":now(),"metodo":"HEAD local; não é a resposta remota FreeTSA"},cert
    finally:conn.close()

def collect_metadata(s,url):
    meta,cert=http_metadata(url);ident=uuid.uuid4().hex[:12]
    e=_write(s,"Web",ident+"-tls.der",cert,"web_tls",url=url)
    return _write(s,"Web",ident+"-http.json",(canonical(meta)+"\n").encode(),"web_http",url=url,status=meta["status"],referencia_seq=e["seq"])

def dimensions(page):
    value=page.evaluate("() => ({w: Math.max(document.documentElement.scrollWidth,innerWidth), h: Math.max(document.documentElement.scrollHeight,innerHeight)})")
    w,h=int(value["w"]),int(value["h"])
    if not (0<w<=4096 and 0<h<=30000 and w*h<=45000000):
        raise ValueError("Página excede o limite de captura integral; preserve o HTML/WACZ ou use regiões.")
    return w,h

def prepare_page(page):
    """Bounded scroll; neither loaded images nor complete dynamic content guaranteed."""
    deadline=time.monotonic()+15
    count=0;stable=0;previous=None
    while count<40 and time.monotonic()<deadline:
        w,h=dimensions(page)
        pos=page.evaluate("() => ({y: scrollY, viewport: innerHeight})")
        bottom=pos["y"]+pos["viewport"]>=h-2
        if bottom and previous==(w,h):stable+=1
        else:stable=0
        if stable>=2:break
        previous=(w,h)
        page.evaluate("() => window.scrollBy(0, Math.max(1, Math.floor(innerHeight * .8)))")
        count+=1;page.wait_for_timeout(300)
    page.evaluate("() => window.scrollTo(0,0)")
    page.wait_for_timeout(300)
    w,h=dimensions(page)
    pending=page.evaluate("() => Array.from(document.images).filter(i => !i.complete || (i.currentSrc && i.naturalWidth === 0)).length")
    return {"passos":count,"estado":"fundo_estavel_observado" if stable>=2 else "limite_atingido",
            "imagens_pendentes_ou_com_falha":pending,"dimensoes_antes_px":[w,h],
            "limite_passos":40,"limite_tempo_s":15,"completude":"não garantida"}

def http_notice(status):
    if isinstance(status,int) and 200<=status<300:return ""
    reason={401:"autenticação exigida",403:"acesso negado",404:"página não encontrada",
            429:"limite de solicitações atingido",500:"erro interno do servidor",
            502:"resposta inválida do servidor intermediário",503:"serviço indisponível",
            504:"tempo de espera esgotado no servidor intermediário"}.get(status,"resposta sem sucesso")
    label=f"HTTP {status} — {reason}" if status else "Status HTTP desconhecido"
    return label+". A imagem registra a resposta exibida. O conteúdo solicitado não foi confirmado."


def web_error(exc):
    msg=str(exc).lower()
    match=re.match(r"http (\d{3})\. navegação interrompida",msg)
    if match:
        return http_notice(int(match[1])).split(". A imagem")[0]+". Navegação interrompida, sem imagem."
    for terms,reason in [
        (("getaddrinfo","name_not_resolved","name or service not known","temporary failure in name"),"Falha de DNS ao localizar o servidor."),
        (("ssl","tls","cert_","certificate"),"Não foi possível estabelecer a conexão segura (TLS)."),
        (("timeout","timed out"),"Tempo de espera esgotado."),
        (("connection","internet_disconnected","network is unreachable","tunnel_connection_failed"),"Falha de conexão. Confira a rede e o servidor."),
        (("invalid ipv6","invalid url"),"URL inválida.")]:
        if any(t in msg for t in terms):return reason
    if "page.goto" in msg or "call log:" in msg:return "Navegação interrompida. Consulte o diário técnico."
    return str(exc)[:400]


def full_page(url):
    """Local, isolated Edge browser profile. Capture all page pixels within limits."""
    public_url(url)
    try:from playwright.sync_api import sync_playwright
    except ImportError as exc:raise RuntimeError("Playwright indisponível; instale a distribuição oficial.") from exc
    from web_proxy import pinned_proxy
    # Playwright reads this path when launching the driver. Linux installation
    # always provisions this version's cache; never use another app's browsers.
    if os.name!="nt":
        from linux_support import browser_env
        os.environ["PLAYWRIGHT_BROWSERS_PATH"]=browser_env()["PLAYWRIGHT_BROWSERS_PATH"]
    with pinned_proxy() as proxy, sync_playwright() as p:
        browser=p.chromium.launch(**({"channel":"msedge"} if os.name=="nt" else {}),headless=True,chromium_sandbox=True,proxy={"server":proxy,"bypass":"<-loopback>"},args=["--disable-quic","--force-webrtc-ip-handling-policy=disable_non_proxied_udp","--disable-background-networking"])
        try:
            context=browser.new_context(viewport={"width":1365,"height":900},device_scale_factor=1,accept_downloads=False,service_workers="block")
            # Do not load local protocols or obviously private destinations. The
            # browser profile is fresh and has no cookies from the user.
            def route_handler(route):
                try:
                    address=route.request.url
                    parsed=urlsplit(address)
                    if parsed.scheme in ("data","blob"):route.continue_();return
                    public_url(address,resolve=False)
                    route.continue_()
                except Exception:route.abort()
            context.route("**/*",route_handler)
            page=context.new_page()
            documents=[]
            def observe(resp):
                if resp.request.is_navigation_request() and resp.frame==page.main_frame:
                    documents.append(resp)
            page.on("response",observe)
            try:
                response=page.goto(url,wait_until="domcontentloaded",timeout=30000)
            except Exception as exc:
                if documents and documents[-1].status>=400:
                    raise ValueError(f"HTTP {documents[-1].status}. Navegação interrompida, sem imagem. {exc}") from exc
                raise
            page.wait_for_timeout(1500)
            public_url(page.url)
            scroll=prepare_page(page)
            public_url(page.url)
            final_url=page.url
            response=documents[-1] if documents else response
            count=len(documents)
            png=page.screenshot(full_page=True,timeout=20000)
            if count!=len(documents) or page.url!=final_url:
                raise ValueError("A página mudou durante a captura. Tente novamente.")
            if len(png)>MAX_PDF:raise ValueError("Imagem integral excessiva")
            from PIL import Image
            with Image.open(io.BytesIO(png)) as image:w,h=image.size
            if not (0<w<=4096 and 0<h<=30000 and w*h<=45000000):raise ValueError("Imagem integral excede o limite")
            redirects=[];request=response.request if response else None
            while request is not None and len(redirects)<32:
                redirects.append(request.url);request=request.redirected_from
            meta={"url":url,"url_final":final_url,"status":response.status if response else None,"redirecionamentos":list(reversed(redirects)),"dimensoes_px":[w,h],"browser":browser.version,"metodo":("Edge" if os.name=="nt" else "Chromium")+" headless local, perfil isolado, conteúdo renderizado; rolagem limitada, completude não garantida","rolagem":scroll,"captura":now()}
            return png,meta
        finally:browser.close()

def collect_full_page(s,url,fetch=full_page):
    validate_request(s,url,"local")
    s.event("web_solicitada",url=url,provedor="Navegador local")
    try:
        png,meta=fetch(url)
        if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png)>MAX_PDF:raise ValueError("PNG inválido")
        status=meta["status"]
        notice=http_notice(status)
        pending=meta.get("rolagem",{}).get("imagens_pendentes_ou_com_falha",0)
        if pending:
            notice=(notice+f" HTTP {status} · Imagens pendentes ou com falha: {pending}. Confira a captura.").strip()
        e=s.capture(png,url_final=meta.get("url_final",url),imagens_pendentes=pending,status_http=status,aviso_http=notice,metodo=meta["metodo"],captura=meta["captura"],dimensoes_px=meta["dimensoes_px"],papel="principal",url=url,origem="web_local",regiao_px=None)
        _write(s,"Web","Navegador-"+uuid.uuid4().hex[:12]+".json",(canonical(meta)+"\n").encode(),"web_http",url=url,referencia_seq=e["seq"],status=status,url_final=meta.get("url_final",url),**({"rolagem":meta["rolagem"]} if "rolagem" in meta else {}))
        if notice:s.event("web_aviso",motivo=notice,referencia_seq=e["seq"])
        return e
    except Exception as exc:s.event("falha_web",url=url,motivo=web_error(exc),detalhe=str(exc)[:1500]);raise
