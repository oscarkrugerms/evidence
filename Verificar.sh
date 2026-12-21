#!/bin/sh
# Execute somente uma cópia confiável deste verificador.
exec python3 -I - "${1:-$(dirname -- "$0")}" <<'PYVERIFY'
import hashlib,json,re,zipfile,sys
from pathlib import Path,PurePosixPath
ZERO="0"*64
def digest(b): return hashlib.sha256(b).hexdigest()

def hashfile(p):
    with open(p, "rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()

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
        if names!=set(expected)|{"SHA256SUMS.txt"}|extra or extra.intersection(expected): raise ValueError("Arquivos ausentes ou extras")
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

def outer(root):
    p=Path(root)
    if p.parent.name=="Auditoria" and p.parent.parent.name==p.name:
        return p.parent.parent
    return None

def original(path):
    p=Path(path)
    candidate=p/"Auditoria"/p.name
    if (candidate/"Eventos.jsonl").is_file():
        return candidate
    return p

def html_copy(root):
    # Only actual asset attributes are changed; original HTML stays sealed.
    prefix="Auditoria/"+root.name+"/"
    body=(root/"Relatorio.html").read_bytes()
    return re.sub(rb'((?:src|href)=")(Capturas/|Video/)',lambda m:m[1]+prefix.encode()+m[2],body)

def verify_presentation(path):
    p=Path(path);root=original(p)
    if p.is_symlink() or root.is_symlink() or root.parent.name=="Auditoria" and root.parent.is_symlink():raise ValueError("Link simbólico não permitido")
    base=verify(root)
    folder=outer(root)
    if folder is None:return base
    checks=[]
    import json
    signed_hashes=set()
    for seal in root.with_name(root.name+"-Integridade").glob("Selo-*"):
        pdf=seal/"Relatorio-assinado.pdf";manifest=seal/"Manifesto.json"
        if pdf.is_file() and manifest.is_file():
            m=json.loads(manifest.read_bytes())
            h=hashfile(pdf)
            if m.get("manifesto_sha256")==hashfile(root/"SHA256SUMS.txt") and m.get("arquivos_suplementares",{}).get(pdf.name)==h:signed_hashes.add(h)
    for f in sorted(folder.iterdir()):
        if f.name=="Auditoria":continue
        if f.is_symlink() or not f.is_file():raise ValueError("Entrada de apresentação inesperada: "+f.name)
        stem=re.sub(r" \(\d+\)$","",f.stem)
        if stem in ("Relatorio-definitivo-assinado","Relatorio-imediato-assinado") and f.suffix==".pdf":
            valid=any(hashfile(f)==hashfile(x) for x in root.with_name(root.name+"-Integridade").glob("Finalizacao/Emissao-*/Relatorio-definitivo-assinado.pdf"))
        elif stem=="Relatorio-assinado" and f.suffix==".pdf":valid=hashfile(f) in signed_hashes or any(hashfile(f)==hashfile(x) for x in root.with_name(root.name+"-Integridade").glob("Finalizacao/Emissao-*/Relatorio-definitivo-assinado.pdf"))
        elif stem=="Relatorio" and f.suffix==".pdf":valid=hashfile(f)==hashfile(root/"Relatorio.pdf")
        elif re.fullmatch(r"Dossie-ID[0-9a-f]{16}\.zip",f.name):valid=any(hashfile(f)==hashfile(x) for x in root.with_name(root.name+"-Integridade").glob("Finalizacao/Emissao-*/"+f.name))
        elif re.fullmatch(r"Evidencias(?:ID[a-f0-9]{16})?\.zip",stem+f.suffix):valid=any(hashfile(f)==hashfile(x) for x in root.with_name(root.name+"-Integridade").glob("Finalizacao/Emissao-*/"+stem+f.suffix))
        elif stem=="Relatorio-consulta" and f.suffix==".html":valid=any(hashfile(f)==hashfile(x) for x in root.with_name(root.name+"-Integridade").glob("Finalizacao/Emissao-*/Relatorio-consulta.html"))
        elif stem=="Relatorio" and f.suffix==".html":valid=hashfile(f)==digest(html_copy(root))
        elif stem=="Gravacao" and f.suffix==".mp4":valid=hashfile(f)==hashfile(root/"Video"/"Gravacao-consolidada.mp4")
        else:raise ValueError("Arquivo de apresentação não reconhecido: "+f.name)
        if not valid:raise ValueError("Cópia de apresentação divergente: "+f.name)
        checks.append(f.name)
    if not any(re.fullmatch(r"Relatorio(?:-definitivo-assinado|-imediato-assinado|-assinado)?(?: \(\d+\))?\.pdf",n) for n in checks):raise ValueError("Cópia PDF principal ausente.")
    # Legacy outer HTML copies are checked if present, but no longer required.

    return base+"\nCópias de apresentação conferidas: "+(", ".join(checks) or "nenhuma")+".\nAssinatura e OTS exigem verificação específica do selo."

try:
    path=Path(sys.argv[1])
    print(verify_presentation(path) if path.is_dir() else verify(path))
except Exception as exc:
    print("FALHA:",exc,file=sys.stderr);sys.exit(1)
PYVERIFY
