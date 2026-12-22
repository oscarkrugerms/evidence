"""Session storage. Integrity is relative to a trusted manifest, not authenticity."""
import hashlib, json, os, re, shutil, time, uuid, zipfile, platform
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

VERSION = "3.2.4"
ZERO = "0"*64
LIMIT = "O registro documenta o conteúdo exibido durante a sessão. Integridade dos arquivos, identificação do signatário e referência temporal são verificações distintas; não autenticam, por si, a origem remota ou a veracidade do conteúdo exibido."
def now():
    d = datetime.now().astimezone()
    return {"local": d.isoformat(timespec="milliseconds"), "utc": d.astimezone(timezone.utc).isoformat(timespec="milliseconds")}
def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
def digest(b): return hashlib.sha256(b).hexdigest()
def hashfile(p):
    with open(p, "rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()
def atomic(p, data):
    p = Path(p)
    tmp = p.with_name(p.name + ".tmp-" + uuid.uuid4().hex)
    try:
        with tmp.open("xb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, p)
    finally:
        tmp.unlink(missing_ok=True)
def safe(name):
    p = PurePosixPath(name)
    if not name or p.is_absolute() or str(p)!=name or any(x in ("..",".") for x in p.parts) or any(c in name for c in "\\:\r\n\x00") or not p.parts or any(x.endswith((".", " ")) for x in p.parts):
        raise ValueError("Caminho inválido: "+name)
    for part in p.parts:
        if any(ord(c)<32 or c in '<>"|?*' for c in part) or re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])",part.split(".")[0].rstrip(" ")):
            raise ValueError("Nome incompatível com Windows: "+name)
    return name
def unique_paths(names):
    # Also reject casing collisions in directory components and file/directory aliases.
    seen={}; files=set()
    for name in names:
        parts=safe(name).split("/")
        for i in range(1,len(parts)+1):
            prefix="/".join(parts[:i]); key=prefix.casefold(); existed=key in seen
            if key in seen and seen[key]!=prefix:raise ValueError("Nomes ambíguos: "+prefix)
            seen[key]=prefix
            if i<len(parts) and key in files:raise ValueError("Arquivo/diretório ambíguo")
            if i==len(parts):
                if existed:raise ValueError("Arquivo/diretório ambíguo")
                files.add(key)
    return names
def entries(root):
    result=[]
    for p in Path(root).rglob("*"):
        if p.is_symlink(): raise ValueError("Link simbólico não permitido")
        if p.is_file(): result.append(safe(p.relative_to(root).as_posix()))
    return sorted(unique_paths(result))
def parse_log(data):
    result=[]; prev=ZERO
    for line in data.splitlines():
        if not line: raise ValueError("Linha vazia no diário")
        rec=json.loads(line)
        payload=rec["payload"]; h=rec["sha256"]
        e=json.loads(payload)
        if digest(payload.encode("utf-8"))!=h or e["anterior"]!=prev or e["seq"]!=len(result)+1:
            raise ValueError("Cadeia de eventos divergente")
        result.append(e); prev=h
    return result,prev
class Lock:
    def __init__(self,path):
        self.f=open(path,"a+b")
        try:
            if os.name=="nt":
                import msvcrt
                self.f.seek(0); msvcrt.locking(self.f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BaseException:
            self.f.close(); raise
    def close(self): self.f.close()
class Session:
    def __init__(self, root):
        self.root=Path(root); self.lock=Lock(self.root/".lock")
        self.start_ns=time.monotonic_ns(); self.epoch=uuid.uuid4().hex
        try:
            self.events,self.prev=parse_log((self.root/"Eventos.jsonl").read_bytes())
        except BaseException:
            self.lock.close(); raise
    @classmethod
    def create(cls,parent,mode,case,operator,description,display,organized=False):
        if mode not in ("prints","video","hibrido","web") or not operator.strip(): raise ValueError("Modo ou responsável inválido")
        root=Path(parent)/("EV-"+datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8])
        if organized:
            root.mkdir()
            audit=root/"Auditoria";audit.mkdir()
            root=audit/root.name
        root.mkdir()
        (root/"Capturas").mkdir(); (root/"Video").mkdir()
        (root/"Eventos.jsonl").touch()
        s=cls(root)
        try:
            s.event("inicio",modo=mode,caso=case,operador=operator,finalidade=description,
                    ambiente={"sistema":platform.platform(),"versao_evidence":VERSION,"display":display,"codigo_sha256":{n:hashfile(Path(__file__).with_name(n)) for n in ("core.py","evidence_gui.py","recording.py","temporal.py","blockchain.py","finalizacao.py","rfc3161.py","reports.py","editorial.py","assinatura.py","web_evidence.py","audit.py","verifier_gui.py","language.py","diagnostics.py","dossier.py","linux_support.py","linux_signing.py","web_proxy.py","update_auth.py","ui_theme.py")}})
            return s
        except BaseException: s.close(); raise
    def event(self,kind,**fields):
        if self.events and self.events[-1]["tipo"] in ("encerramento","encerramento_recuperado"):
            raise ValueError("Sessão encerrada")
        e={"seq":len(self.events)+1,"anterior":self.prev,"tipo":kind,**now(),
           "monotonico_ns":time.monotonic_ns()-self.start_ns,"epoca_monotonica":self.epoch,"dados":fields}
        payload=canonical(e); h=digest(payload.encode("utf-8"))
        line=(canonical({"payload":payload,"sha256":h})+"\n").encode("utf-8")
        with (self.root/"Eventos.jsonl").open("ab") as f:
            f.write(line); f.flush(); os.fsync(f.fileno())
        self.events.append(e); self.prev=h
        return e
    def capture(self,png,**fields):
        if not png.startswith(b"\x89PNG\r\n\x1a\n"): raise ValueError("PNG inválido")
        name="Capturas/Captura-"+uuid.uuid4().hex[:12]+".png"
        p=self.root/name
        with p.open("xb") as f: f.write(png); f.flush(); os.fsync(f.fileno())
        return self.register(name,"captura",**fields)
    def register(self,name,kind,**fields):
        safe(name); p=self.root/name
        if not p.is_file() or p.is_symlink(): raise ValueError("Arquivo inexistente ou inválido")
        if name in self.registered(): raise ValueError("Arquivo já registrado")
        return self.event(kind,arquivo=name,bytes=p.stat().st_size,sha256=hashfile(p),**fields)
    def registered(self): return {e["dados"]["arquivo"]:e["dados"] for e in self.events if "arquivo" in e["dados"]}
    def check_registered(self):
        for n,d in self.registered().items():
            p=self.root/safe(n)
            if not p.is_file() or p.is_symlink() or p.stat().st_size!=d["bytes"] or hashfile(p)!=d["sha256"]:
                raise ValueError("Artefato registrado divergente: "+n)
    def close(self): self.lock.close()
    @classmethod
    def recover(cls,root,compare_frames=False):
        root=Path(root); lock=Lock(root/".lock")
        try:
            if (root/"SHA256SUMS.txt").exists(): raise ValueError("Sessão já publicada; use verificar")
            log=root/"Eventos.jsonl"; data=log.read_bytes()
            try: parse_log(data)
            except (ValueError,KeyError,TypeError):
                # Only a syntactically torn final record may be repaired.
                prefix,sep,tail=data.rpartition(b"\n")
                if not sep or not tail: raise
                parse_log(prefix+b"\n")
                try: json.loads(tail)
                except (ValueError,UnicodeError):
                    name="Diario-interrompido-"+uuid.uuid4().hex[:8]+".bin"
                    atomic(root/name,data); atomic(log,prefix+b"\n")
                else: raise ValueError("Último evento íntegro sintaticamente, mas cadeia inválida")
            else:
                if data and not data.endswith(b"\n"): atomic(log,data+b"\n")
                name=None
        finally: lock.close()
        s=cls(root)
        try:
            if not s.events or s.events[0]["tipo"]!="inicio": raise ValueError("Diário sem início")
            s.check_registered()
            if s.events[-1]["tipo"] not in ("encerramento","encerramento_recuperado"):
                s.event("interrupcao",motivo="Sessão não encerrada normalmente. Horário de detecção na recuperação. Instante da interrupção e duração da lacuna desconhecidos.")
                if name: s.register(name,"diario_parcial")
                for n in entries(root):
                    if n in s.registered() or n in (".lock","Eventos.jsonl","Relatorio.html","Relatorio.pdf","Relatorio.pdf.tmp","Sessao.json","Verificar.ps1","Verificar.sh"): continue
                    s.register(n,"artefato_recuperado",observacao="Encontrado após interrupção; aquisição não confirmada pelo diário.")
                from recording import recover_video
                s.compare_frames=compare_frames
                recover_video(s)
                s.event("encerramento_recuperado")
            return s
        except BaseException: s.close(); raise
def manifest(root):
    root=Path(root)
    names=[n for n in entries(root) if n not in (".lock","SHA256SUMS.txt")]
    data="".join(hashfile(root/n)+"  "+n+"\n" for n in names)
    atomic(root/"SHA256SUMS.txt",data.encode("utf-8"))
def verify(source):
    source=Path(source)
    z=None
    try:
        if source.is_dir():
            names=set(entries(source))- {".lock"}
            def read(n): return (source/n).read_bytes()
            def fhash(n): return hashfile(source/n)
        else:
            z=zipfile.ZipFile(source); ls=[i.filename for i in z.infolist()]
            if len(ls)!=len(set(ls)): raise ValueError("ZIP contém duplicatas")
            names=set(unique_paths(ls))
            def read(n): return z.read(n)
            def fhash(n):
                with z.open(n) as f: return hashlib.file_digest(f,"sha256").hexdigest()
        expected={}
        for line in read("SHA256SUMS.txt").decode("utf-8").splitlines():
            h,n=line.split("  ",1); safe(n)
            if n in expected or not re.fullmatch("[0-9a-f]{64}",h): raise ValueError("Manifesto inválido")
            expected[n]=h
        extra=set()
        if "Certificacao/SHA256SUMS.txt" in names:
            if z is None:raise ValueError("Certificação suplementar apenas no ZIP")
            for line in read("Certificacao/SHA256SUMS.txt").decode("utf-8").splitlines():
                h,n=line.split("  ",1);safe(n)
                if not n.startswith("Certificacao/") or n=="Certificacao/SHA256SUMS.txt" or n in extra or not re.fullmatch("[0-9a-f]{64}",h):raise ValueError("Manifesto suplementar inválido")
                if fhash(n)!=h:raise ValueError("Certificação suplementar divergente: "+n)
                extra.add(n)
            extra.add("Certificacao/SHA256SUMS.txt")
        required=set(expected)|{"SHA256SUMS.txt"}|extra
        if names!=required or extra.intersection(expected):
            issues=[]
            for label,items in (("Ausentes",required-names),("Extras",names-required),("Sobrepostos",extra.intersection(expected))):
                if items:
                    issues.append(f"{label} ({len(items)}): "+", ".join(repr(n[:150]) for n in sorted(items)[:5]))
            raise ValueError("Arquivos ausentes ou extras. "+" / ".join(issues))
        for n,h in expected.items():
            if fhash(n)!=h: raise ValueError("Hash divergente: "+n)
        if "Eventos.jsonl" in expected:
            ev,_=parse_log(read("Eventos.jsonl"))
            if not ev or ev[0]["tipo"]!="inicio" or ev[-1]["tipo"] not in ("encerramento","encerramento_recuperado"): raise ValueError("Sessão sem início/fim")
            for e in ev:
                d=e["dados"]
                if "arquivo" in d and expected.get(safe(d["arquivo"]))!=d["sha256"]: raise ValueError("Hash do evento divergente")
            return f"OK: {len(expected)} arquivos, {len(ev)} eventos; integridade relativa ao manifesto."+ (f" Certificação suplementar: {len(extra)-1} arquivos conferidos por hash." if extra else "")
        return f"OK: {len(expected)} arquivos (formato anterior); integridade relativa ao manifesto."
    finally:
        if z: z.close()
def export_zip(root,destination=None, certification=None):
    root=Path(root); verify(root)
    dest=Path(destination) if destination is not None else root.with_name(root.name+".zip")
    if dest.exists():
        if destination is not None:raise FileExistsError(dest)
        dest=root.with_name(root.name+"-"+uuid.uuid4().hex[:8]+".zip")
    tmp=dest.with_suffix(".part-"+uuid.uuid4().hex)
    try:
        with zipfile.ZipFile(tmp,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
            for n in entries(root):
                if n!=".lock": z.write(root/n,n)
            if certification:
                names=unique_paths(["Certificacao/"+n for n in certification])
                if "Certificacao/SHA256SUMS.txt" in names:raise ValueError("Nome reservado")
                for n,raw in certification.items():z.writestr("Certificacao/"+safe(n),raw)
                z.writestr("Certificacao/SHA256SUMS.txt","".join(digest(certification[n])+"  Certificacao/"+n+"\n" for n in sorted(certification)))
        verify(tmp)
        # Exclusive publication, no replacement.
        with dest.open("xb") as out:
            try:
                with tmp.open("rb") as inp: shutil.copyfileobj(inp,out)
                out.flush(); os.fsync(out.fileno())
            except BaseException:
                out.close(); dest.unlink(missing_ok=True); raise
        return dest
    finally: tmp.unlink(missing_ok=True)
