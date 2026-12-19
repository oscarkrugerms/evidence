"""Transport ZIP: the signed PDF authenticates the inner ZIP and MP4, not itself."""
import os, re, shutil, tempfile, zipfile, uuid
from pathlib import Path
from core import hashfile
from editorial import valid_package_name

PDF="Relatorio-assinado.pdf"
MP4="Gravacao.mp4"
def valid_name(name):
    return bool(re.fullmatch(r"Dossie-ID[0-9a-f]{16}\.zip",name))
def create(pdf,archive,mp4=None):
    pdf,archive=Path(pdf),Path(archive)
    if not valid_package_name(archive.name):raise ValueError("Nome de pacote inválido")
    dest=pdf.parent/("Dossie-ID"+archive.stem.removeprefix("EvidenciasID")+".zip")
    if not valid_name(dest.name):raise ValueError("Nome de dossiê inválido")
    sources={PDF:pdf,archive.name:archive}
    if mp4 is not None:sources[MP4]=Path(mp4)
    tmp=dest.with_name(dest.name+".part-"+uuid.uuid4().hex)
    try:
        with zipfile.ZipFile(tmp,"x",compression=zipfile.ZIP_STORED,allowZip64=True) as z:
            for name,source in sources.items():z.write(source,name)
        with zipfile.ZipFile(tmp) as z:
            import hashlib
            for name,source in sources.items():
                with z.open(name) as f:
                    if hashlib.file_digest(f,"sha256").hexdigest()!=hashfile(source):raise ValueError("Cópia divergente")
        from organized import put
        put(dest,source=tmp,exact=True)
        return dest
    finally:tmp.unlink(missing_ok=True)

def verify_bundle(path,online=False):
    from audit import verify_all
    from pypdf import PdfReader
    import json
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory(prefix="evidence-check-") as td:
        files=z.infolist();names=[x.filename for x in files]
        inner=[n for n in names if valid_package_name(n)]
        if len(inner)!=1 or len(names)!=len(set(names)) or set(names) not in ({PDF,inner[0]},{PDF,inner[0],MP4}):
            raise ValueError("Inventário de dossiê inválido")
        # Never extract paths from the archive; only fixed, validated filenames.
        if any(i.is_dir() or i.flag_bits & 1 or i.file_size>64*1024**3 for i in files):raise ValueError("Entrada inválida ou excessiva")
        if sum(i.file_size for i in files)>shutil.disk_usage(td).free:raise ValueError("Espaço temporário insuficiente")
        for n in names:
            with z.open(n) as src,(Path(td)/n).open("xb") as dst:shutil.copyfileobj(src,dst)
        d=Path(td)
        at=PdfReader(d/PDF).attachments
        package=json.loads(at["Pacote-evidencias.json"][0])
        if package["arquivo"]!=inner[0]:raise ValueError("Nome do pacote interno divergente")
        has_video=any(line.endswith("  Video/Gravacao-consolidada.mp4") for line in at["SHA256SUMS.txt"][0].decode().splitlines())
        if has_video!=(MP4 in names):raise ValueError("MP4 obrigatório ausente ou não referenciado")
        result=verify_all(d/PDF,d/inner[0],d/MP4 if has_video else None,online=online)
        result["dossie_transporte"]="Componentes conferidos; o ZIP externo não é objeto da própria assinatura."
        return result
