"""User-facing copies; canonical dossier and seal are kept in Auditoria."""
from pathlib import Path
import re, shutil, os, uuid
from core import verify, hashfile, digest, entries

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

def put(dest, source=None, data=None, exact=False):
    dest=Path(dest)
    expected=hashfile(source) if source is not None else digest(data)
    candidate=dest;i=1
    while candidate.exists():
        if candidate.is_file() and not candidate.is_symlink() and hashfile(candidate)==expected:return candidate
        if exact:raise FileExistsError(candidate)
        i+=1;candidate=dest.with_name(f"{dest.stem} ({i}){dest.suffix}")
    # Exclusive destination; remove partially written copy on failure.
    with candidate.open("xb") as f:
        try:
            if source is not None:
                with Path(source).open("rb") as src:shutil.copyfileobj(src,f)
            else:f.write(data)
            f.flush();os.fsync(f.fileno())
        except BaseException:
            f.close();candidate.unlink(missing_ok=True);raise
    if hashfile(candidate)!=expected:
        candidate.unlink(missing_ok=True);raise ValueError("Cópia divergente: "+str(candidate))
    return candidate

def present(root,seal=None):
    root=Path(root);folder=outer(root)
    if folder is None:return []
    verify(root)
    selected=Path(seal)/"Relatorio-assinado.pdf" if seal else None
    result=[]
    if selected is not None and selected.is_file():
        # The signed copy is byte-identical, not rewritten.
        import json
        m=json.loads((selected.parent/"Manifesto.json").read_bytes())
        if m["manifesto_sha256"]!=hashfile(root/"SHA256SUMS.txt") or m["arquivos_suplementares"]["Relatorio-assinado.pdf"]!=hashfile(selected):
            raise ValueError("PDF assinado não corresponde ao manifesto.")
        result.append(put(folder/"Relatorio-assinado.pdf",source=selected))
    elif not any(folder.glob("Relatorio-assinado*.pdf")) and not any(folder.glob("Relatorio-definitivo-assinado*.pdf")) and not any(folder.glob("Relatorio-imediato-assinado*.pdf")):
        result.append(put(folder/"Relatorio.pdf",source=root/"Relatorio.pdf"))
    # The canonical HTML remains within the immutable audit dossier.
    video=root/"Video"/"Gravacao-consolidada.mp4"
    if video.is_file():result.append(put(folder/"Gravacao.mp4",source=video))
    return result

def verify_presentation(path):
    p=Path(path);root=original(p)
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
        elif __import__("dossier").valid_name(f.name):valid=any(hashfile(f)==hashfile(x) for x in root.with_name(root.name+"-Integridade").glob("Finalizacao/Emissao-*/"+f.name))
        elif __import__("editorial").valid_package_name(stem+f.suffix):valid=any(hashfile(f)==hashfile(x) for x in root.with_name(root.name+"-Integridade").glob("Finalizacao/Emissao-*/"+stem+f.suffix))
        elif stem=="Relatorio-consulta" and f.suffix==".html":valid=any(hashfile(f)==hashfile(x) for x in root.with_name(root.name+"-Integridade").glob("Finalizacao/Emissao-*/Relatorio-consulta.html"))
        elif stem=="Relatorio" and f.suffix==".html":valid=hashfile(f)==digest(html_copy(root))
        elif stem=="Gravacao" and f.suffix==".mp4":valid=hashfile(f)==hashfile(root/"Video"/"Gravacao-consolidada.mp4")
        else:raise ValueError("Arquivo de apresentação não reconhecido: "+f.name)
        if not valid:raise ValueError("Cópia de apresentação divergente: "+f.name)
        checks.append(f.name)
    if not any(re.fullmatch(r"Relatorio(?:-definitivo-assinado|-imediato-assinado|-assinado)?(?: \(\d+\))?\.pdf",n) for n in checks):raise ValueError("Cópia PDF principal ausente.")
    # Legacy outer HTML copies are checked if present, but no longer required.
    if (root/"Video"/"Gravacao-consolidada.mp4").is_file() and not any(re.fullmatch(r"Gravacao(?: \(\d+\))?\.mp4",n) for n in checks):raise ValueError("Cópia MP4 principal ausente.")
    return base+"\nCópias de apresentação conferidas: "+(", ".join(checks) or "nenhuma")+".\nAssinatura e OTS exigem verificação específica do selo."


def clean_verified_copies(root):
    """Only retire exact presentation HTML/PDF duplicates; never edit audit or unknown files."""
    root=Path(root);folder=outer(root)
    if folder is None:return []
    verify(root)
    removed=[]
    provisional_hash=hashfile(root/"Relatorio.pdf")
    html_hash=digest(html_copy(root))
    final_hashes={hashfile(p) for p in root.with_name(root.name+"-Integridade").glob("Finalizacao/Emissao-*/Relatorio-consulta.html") if p.is_file() and not p.is_symlink()}
    for f in folder.iterdir():
        if f.is_symlink() or not f.is_file():continue
        stem=re.sub(r" \(\d+\)$","",f.stem)
        hashes=({provisional_hash} if stem=="Relatorio" and f.suffix==".pdf" else
                {html_hash} if stem=="Relatorio" and f.suffix==".html" else
                final_hashes if stem=="Relatorio-consulta" and f.suffix==".html" else set())
        if hashes and hashfile(f) in hashes:
            try:f.unlink();removed.append(f.name)
            except OSError:pass  # Locked presentation copy is retained; signed output stays published.
    return removed
