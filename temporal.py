"""Independent supplements. Never mutate the original acquisition or its manifest."""
import concurrent.futures, hashlib, html, json, os, re, shutil, socket, struct, subprocess, sys, time, uuid, zipfile, tempfile
from pathlib import Path
from core import atomic, canonical, now, digest, hashfile, parse_log, verify, entries, safe, Lock

SERVERS=("time.google.com","time.cloudflare.com","a.ntp.br")
def ntp(host):
    # Unauthenticated NTP observation, not a timestamp certificate.
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            s.settimeout(2)
            s.connect((host,123)); t1=time.time()
            packet=bytearray(48);packet[0]=0x23
            sec=t1+2208988800
            struct.pack_into("!II",packet,40,int(sec),int((sec%1)*2**32))
            s.send(packet);data=s.recv(512);t4=time.time()
        if len(data)<48 or data[0]&7!=4 or data[0]>>6==3 or not 1<=data[1]<=15 or data[24:32]!=packet[40:48]:raise ValueError("Resposta NTP inválida")
        def ts(i):
            a,b=struct.unpack_from("!II",data,i);return a-2208988800+b/2**32
        t2,t3=ts(32),ts(40)
        if not t2 or t3<t2:raise ValueError("Horários NTP inválidos")
        return {"servidor":host,"offset_ms":round(((t2-t1)+(t3-t4))*500,3),"rtt_ms":round(((t4-t1)-(t3-t2))*1000,3),"recebido_utc":now()["utc"]}
    except Exception as e:return {"servidor":host,"erro":str(e)}
def ntp_all():
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:return list(pool.map(ntp,SERVERS))
def ots(action,path):
    path=Path(path)
    if action not in ("stamp","upgrade","verify"):raise ValueError("Operação OTS inválida.")
    try:
        r=subprocess.run([sys.executable,str(Path(__file__).with_name("ots_windows.py")),action,str(path)],capture_output=True,text=True,encoding="utf-8",env={**os.environ,"PYTHONIOENCODING":"utf-8"},errors="replace",timeout=30,creationflags=0x08000000 if os.name=="nt" else 0)
        proof=path.with_suffix(path.suffix+".ots") if action=="stamp" else path
        ok=r.returncode==0 and proof.is_file() and proof.stat().st_size>0
        return {"estado":("verificado_pelo_cliente" if action=="verify" else "solicitado_nao_verificado") if ok else "nao_confirmado","codigo":r.returncode,"detalhe":(r.stdout+"\n"+r.stderr)[-12000:]}
    except Exception as e:return {"estado":"erro","detalhe":str(e)}
def write_new(path,data):
    path=Path(path)
    with path.open("xb") as f:f.write(data);f.flush();os.fsync(f.fileno())
def record(path,obj):write_new(path,(canonical(obj)+"\n").encode())
def supplement(root):return Path(root).with_name(Path(root).name+"-Integridade")
def run_mark(path,network,clock,dual=False):
    state={"operacao":"marco","arquivo":path.name,"hora_consulta":now(),"ntp":ntp_all() if clock else []}
    if network and dual:
        import rfc3161
        state["rfc3161"]=rfc3161.stamp(path)
    if network:state["ots"]=ots("stamp",path)
    else:state["ots"]={"estado":"desativado"}
    record(path.with_suffix(".resultado.json"),state)
class Anchors:
    def __init__(self,root,network,clock,dual=False):
        self.root=Path(root);self.dir=supplement(root);self.dir.mkdir(exist_ok=False)
        self.marks=self.dir/"Marcos";self.marks.mkdir()
        self.network=network;self.clock=clock;self.dual=dual;self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=2);self.last=0;self.futures=[];self.last_capture=0
    def mark(self,s,kind):
        self.last=time.monotonic()
        name=f"{len(s.events):08d}-{kind}-{uuid.uuid4().hex[:8]}.json"
        path=self.marks/name
        record(path,{"schema":1,"sessao":self.root.name,"tipo":kind,"seq":len(s.events),"hash_evento":s.prev,"horario_local":now(),"nonce":uuid.uuid4().hex})
        self.futures.append(self.pool.submit(run_mark,path,self.network,self.clock and kind in ("inicio","fim"),self.dual))
    def tick(self,s):
        if time.monotonic()-self.last>=60:self.mark(s,"intermediario")
    def mark_capture(self,s):
        # Limit burst submissions; intervening captures remain in the chain.
        if time.monotonic()-self.last_capture>=30:
            self.last_capture=time.monotonic();self.mark(s,"captura")
    def close(self):
        self.pool.shutdown(wait=True)
        for f in self.futures:f.result()
def final_seal(root,network=False,thumb=None,pdf=True):
    import assinatura
    root=Path(root);verify(root)
    out=supplement(root);out.mkdir(exist_ok=True)
    folder=out/("Selo-"+now()["utc"][:10]+"-"+uuid.uuid4().hex[:12]);folder.mkdir()
    original=root/"SHA256SUMS.txt"
    refs={}
    # All local checkpoints are included, but receipts remain upgradeable outside the signed seal.
    marks=out/"Marcos"
    if marks.is_dir():
        for p in sorted(marks.glob("*.json")):
            refs["Marcos/"+p.name]=hashfile(p)
    failures=[];signature_info={}
    if thumb and pdf and (root/"Relatorio.pdf").is_file():
        try:
            signed=assinatura.sign_pdf(root/"Relatorio.pdf",lambda b:assinatura.sign(b,thumb))
            # Verify CMS before publishing signed PDF.
            a,b=assinatura.pdf_parts(signed);signature_info["pdf"]=assinatura.check(a,b)
            write_new(folder/"Relatorio-assinado.pdf",signed);refs["Relatorio-assinado.pdf"]=digest(signed)
        except Exception as e:failures.append("PDF: "+str(e))
    payload={"schema":1,"sessao":root.name,"data_selagem":now(),"manifesto_sha256":hashfile(original),"arquivos_suplementares":refs,
             "assinatura_solicitada":bool(thumb),"falhas":failures,"nota":"Selagem posterior não altera a data da coleta. Conteúdo remoto não autenticado."}
    record(folder/"Manifesto.json",payload)
    if thumb:
        try:
            data=(folder/"Manifesto.json").read_bytes();sig=assinatura.sign(data,thumb);signature_info["manifesto"]=assinatura.check(data,sig)
            write_new(folder/"Manifesto.json.p7s",sig)
        except Exception as e:failures.append("Manifesto: "+str(e))
    record(folder/"Compromisso.json",{"manifesto":hashfile(folder/"Manifesto.json"),"assinatura":hashfile(folder/"Manifesto.json.p7s") if (folder/"Manifesto.json.p7s").is_file() else None,"nonce":uuid.uuid4().hex})
    state=ots("stamp",folder/"Compromisso.json") if network else {"estado":"desativado"}
    record(folder/"Resultado.json",{"ots":state,"falhas":failures,"assinaturas":signature_info,"data":now()})
    report(folder,{"manifesto":payload,"ots":state,"falhas":failures,"assinatura_presente":(folder/"Manifesto.json.p7s").exists(),"assinaturas":signature_info})
    return folder
def ots_label(state):
    return {"solicitado_nao_verificado":"Comprovante recebido; confirmação blockchain ainda não verificada",
            "verificado_pelo_cliente":"Verificado pelo cliente OTS","desativado":"Não solicitada",
            "nao_confirmado":"Solicitação sem comprovante válido / não confirmada","erro":"Falha na comunicação",
            "indisponivel":"Cliente indisponível"}.get(state.get("estado"),"Estado não identificado")
def report(folder,data):
    h=html.escape;m=data["manifesto"]
    rows=[("Dossiê",m["sessao"]),("Momento local da selagem",m["data_selagem"]["local"]),("Assinatura do manifesto","Presente; verificar certificado" if data["assinatura_presente"] else "Ausente"),("Ancoragem externa",ots_label(data["ots"])),("Marcos e arquivos vinculados",str(len(m["arquivos_suplementares"]))),("SHA-256 do manifesto original",m["manifesto_sha256"])]
    for typ,info in data.get("assinaturas",{}).items():
        rows.extend([(f"Signatário ({typ})",str(info.get("subject","Não informado"))),(f"Cadeia Windows ({typ})","Válida segundo repositório local" if info.get("cadeia_windows") else "Não confirmada: "+str(info.get("status")) )])
    table="".join(f"<tr><th>{h(k)}</th><td>{h(v)}</td></tr>" for k,v in rows)
    issues="".join("<li>"+h(str(x))+"</li>" for x in data["falhas"]) or "<li>Nenhuma falha de assinatura registrada.</li>"
    if data["ots"]["estado"] not in ("desativado","solicitado_nao_verificado"):issues+="<li>"+h(ots_label(data["ots"]))+". Consulte Resultado.json.</li>"
    write_new(folder/"Integridade.html",f"""<!doctype html><meta charset="utf-8"><title>Integridade temporal</title><style>body{{font:16px Segoe UI,sans-serif;max-width:850px;margin:40px auto;color:#173247}}h1{{border-bottom:3px solid #ad7951;padding-bottom:16px}}table{{border-collapse:collapse;width:100%}}th,td{{text-align:left;border-bottom:1px solid #ccd4db;padding:12px;overflow-wrap:anywhere}}th{{width:36%;background:#eef2f5}}@page{{size:A4;margin:18mm}}</style><h1>Registro complementar de integridade</h1><table>{table}</table><h2>Ocorrências</h2><ul>{issues}</ul><h2>Limitações</h2><p>Estado observado no momento da selagem. NTP não autenticado. Uma solicitação OTS não equivale a confirmação independente. Não autentica conteúdo remoto nem equivale a carimbo ICP-Brasil.</p><p>Consulte o manifesto e os comprovantes originais. Este relatório é informativo, não constitui validação criptográfica.</p>""".encode())
def verify_seal(root,folder,blockchain=False):
    import assinatura
    root=Path(root);folder=Path(folder);out=folder.parent
    base=verify(root);m=json.loads((folder/"Manifesto.json").read_bytes())
    if m["sessao"]!=root.name or m["manifesto_sha256"]!=hashfile(root/"SHA256SUMS.txt"):raise ValueError("Manifesto original divergente.")
    log=(root/"Eventos.jsonl").read_bytes().splitlines() if (root/"Eventos.jsonl").exists() else []
    for n,h in m["arquivos_suplementares"].items():
        safe(n)
        if n=="Relatorio-assinado.pdf":p=folder/n
        elif re.fullmatch(r"Marcos/[\w-]+(?:\.resultado)?\.json",n):
            p=out/n
            if not n.endswith(".resultado.json"):
                j=json.loads(p.read_bytes());seq=j["seq"]
                if j["sessao"]!=root.name or not 1<=seq<=len(log) or parse_log(b"\n".join(log[:seq]))[1]!=j["hash_evento"]:raise ValueError("Marco divergente: "+n)
        else:raise ValueError("Caminho suplementar inválido")
        if hashfile(p)!=h:raise ValueError("Hash suplementar divergente: "+n)
    sig=folder/"Manifesto.json.p7s";comp=json.loads((folder/"Compromisso.json").read_bytes())
    if comp["manifesto"]!=hashfile(folder/"Manifesto.json") or comp["assinatura"]!=(hashfile(sig) if sig.is_file() else None):raise ValueError("Compromisso divergente.")
    result={"integridade":base,"assinatura_manifesto":"ausente","assinatura_pdf":"ausente","ancoragem":"não verificada"}
    if sig.is_file():result["assinatura_manifesto"]=assinatura.check((folder/"Manifesto.json").read_bytes(),sig.read_bytes())
    if "Relatorio-assinado.pdf" in m["arquivos_suplementares"]:
        a,b=assinatura.pdf_parts((folder/"Relatorio-assinado.pdf").read_bytes());result["assinatura_pdf"]=assinatura.check(a,b)
    if blockchain:
        for p in [folder/"Compromisso.json",*[out/n for n in m["arquivos_suplementares"] if n.startswith("Marcos/") and not n.endswith(".resultado.json")]]:
            proof=p.with_suffix(p.suffix+".ots")
            result.setdefault("ots",{})[p.name]=ots("verify",proof) if proof.exists() else {"estado":"sem comprovante"}
    return result
def upgrade(root):
    root=Path(root);verify(root);out=supplement(root);res={}
    if not out.is_dir():raise ValueError("Não há complemento de integridade.")
    # An earlier failed submission can be retried now, never backdated.
    for data in [*out.glob("Marcos/*.json"),*out.glob("Selo-*/Compromisso.json")]:
        if data.name.endswith(".resultado.json") or not data.is_file():continue
        proof=data.with_suffix(data.suffix+".ots")
        if not proof.exists():
            res[str(data.relative_to(out))]={"nova_solicitacao_em":now(),**ots("stamp",data)}
    for p in sorted(out.rglob("*.ots")):
        # Upgrade a temporary copy, retain prior receipt and replace atomically.
        with tempfile.TemporaryDirectory() as td:
            temp=Path(td)/p.name;shutil.copyfile(p,temp)
            res[str(p.relative_to(out))]=ots("upgrade",temp)
            if res[str(p.relative_to(out))]["estado"]=="solicitado_nao_verificado" and temp.read_bytes()!=p.read_bytes():
                backup=p.with_name(p.name+".bak-"+uuid.uuid4().hex[:8]);write_new(backup,p.read_bytes());atomic(p,temp.read_bytes())
    record(out/("Atualizacao-"+uuid.uuid4().hex[:8]+".json"),{"data":now(),"resultados":res})
    return res
def export_supplement(root):
    out=supplement(root);dest=out.with_name(out.name+"-"+uuid.uuid4().hex[:8]+".zip")
    temp=dest.with_suffix(".part-"+uuid.uuid4().hex)
    try:
        with zipfile.ZipFile(temp,"x",compression=zipfile.ZIP_DEFLATED) as z:
            for n in entries(out):z.write(out/n,n)
        with zipfile.ZipFile(temp) as z:
            if z.testzip() is not None:raise ValueError("ZIP suplementar inválido.")
        with dest.open("xb") as f:
            try:
                with temp.open("rb") as inp:shutil.copyfileobj(inp,f)
                f.flush();os.fsync(f.fileno())
            except BaseException:
                f.close();dest.unlink(missing_ok=True);raise
    finally:temp.unlink(missing_ok=True)
    return dest
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("acao",choices=["verificar","atualizar","selar"]);p.add_argument("pasta",type=Path);p.add_argument("--selo",type=Path);p.add_argument("--ots",action="store_true");p.add_argument("--assinar",action="store_true")
    a=p.parse_args()
    if a.acao=="verificar":
        print(json.dumps(verify_seal(a.pasta,a.selo,a.ots),ensure_ascii=False,indent=2))
    elif a.acao=="atualizar":print(json.dumps(upgrade(a.pasta),ensure_ascii=False,indent=2))
    else:
        import assinatura
        print(final_seal(a.pasta,a.ots,assinatura.choose() if a.assinar else None))
