"""Discover releases and verify official Windows installers before handoff."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from core import VERSION

REPOSITORY = "oscarkrugerms/evidence"
API = "https://api.github.com/repos/" + REPOSITORY + "/releases?per_page=30"
RELEASES = "https://github.com/" + REPOSITORY + "/releases"
MAX_INSTALLER = 1024 ** 3
MAX_MANIFEST = 64 * 1024
ASSET_HOSTS = {"github.com", "release-assets.githubusercontent.com",
               "objects.githubusercontent.com", "github-releases.githubusercontent.com"}

def version(value):
    m = re.fullmatch(r"v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", str(value))
    return tuple(map(int, m.groups())) if m else None

def asset_url(tag, name):
    return RELEASES + "/download/" + tag + "/" + name

def asset_names(v,platform_name=None):
    # Explicit platform for tests; current OS for app at runtime.
    platform_name=platform_name or ("win" if os.name=="nt" else "linux")
    return ("Evidence-"+v+"-win64-setup.exe","SHA256SUMS.txt") if platform_name=="win" else ("Evidence-"+v+"-linux-x64.zip","SHA256SUMS-linux.txt")
def select_release(items, current=VERSION, previews=False, platform_name="win"):
    local = version(current)
    if local is None or not isinstance(items, list):
        raise ValueError("Resposta de versões inválida.")
    options = []
    for item in items:
        if not isinstance(item, dict) or item.get("draft") is not False:
            continue
        if item.get("prerelease") is not False and not previews:
            continue
        v = version(item.get("tag_name"))
        if v is None or v <= local:
            continue
        tag = item["tag_name"]
        installer,manifest = asset_names(tag.lstrip("v"),platform_name)
        assets = item.get("assets", [])
        files = {}
        for name, limit in ((installer, MAX_INSTALLER), (manifest, MAX_MANIFEST), (manifest+".sig",64)):
            matches = [a for a in assets if isinstance(a, dict) and a.get("name")==name] if isinstance(assets,list) else []
            if len(matches) != 1:
                continue
            a = matches[0]
            size = a.get("size")
            if (a.get("state") != "uploaded" or a.get("browser_download_url") != asset_url(tag,name)
                    or type(size) is not int or not 0 < size <= limit):
                continue
            digest = a.get("digest")
            if digest is not None and not re.fullmatch(r"sha256:[0-9a-fA-F]{64}",str(digest)):
                continue
            files[name] = {"size":size,"digest":digest}
        options.append((v, {"versao": tag.lstrip("v"), "tag":tag,
                            "pre_release": item.get("prerelease") is True,
                            "url": RELEASES + "/tag/" + tag,
                            "assets":files,"platform":platform_name}))
    return max(options, key=lambda x: x[0])[1] if options else None

def allowed_url(url, api=False):
    try:
        p=urlsplit(url)
        return (p.scheme=="https" and p.hostname in ({"api.github.com"} if api else ASSET_HOSTS)
                and p.port in (None,443) and not p.username and not p.password and not p.fragment)
    except ValueError:
        return False

class Redirects(HTTPRedirectHandler):
    def __init__(self, api=False):
        self.api=api
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if self.api or not allowed_url(newurl):
            raise ValueError("Redirecionamento não autorizado.")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def check(previews=False, fetch=None):
    req = Request(API, headers={"Accept": "application/vnd.github+json", "User-Agent": "Evidence/" + VERSION})
    fetch=fetch or build_opener(Redirects(api=True)).open
    with fetch(req, timeout=10) as response:
        if response.geturl() != API:
            raise ValueError("Redirecionamento inesperado na consulta.")
        data = response.read(2*1024*1024+1)
    if len(data) > 2*1024*1024:
        raise ValueError("Resposta excessiva.")
    return select_release(json.loads(data), previews=previews, platform_name="win" if os.name=="nt" else "linux")

def manifest_hash(data, name):
    # Standard sha256sum format, including PowerShell's uppercase digest.
    rows=[]
    for line in data.decode("utf-8-sig").splitlines():
        m=re.fullmatch(r"([0-9a-fA-F]{64})[ \t]+\*?(.+)",line.strip())
        if m and m[2]==name:rows.append(m[1].lower())
    if len(rows)!=1:
        raise ValueError("O manifesto deve conter exatamente um SHA-256 para o instalador.")
    return rows[0]

def installer_name(release):
    tag=release["tag"]
    v=version(tag)
    if v is None or v<=version(VERSION) or release["versao"]!=tag.lstrip("v"):
        raise ValueError("Versão de atualização inválida.")
    return asset_names(release["versao"],release.get("platform","win"))[0]

def downloadable(release):
    name=installer_name(release)
    return name in release["assets"] and asset_names(release["versao"],release.get("platform","win"))[1] in release["assets"]

def authenticated_downloadable(release):
    import update_auth
    manifest=asset_names(release["versao"],release.get("platform","win"))[1]
    return downloadable(release) and manifest+".sig" in release["assets"] and update_auth.trusted_key() is not None

def download(release, destination=None, fetch=None, progress=lambda done,total:None, cancelled=lambda:False, require_signature=True):
    """Stage both assets outside the app; clean incomplete downloads."""
    name=installer_name(release)
    if not downloadable(release):raise ValueError("Release sem instalador e manifesto oficiais.")
    fetch=fetch or build_opener(Redirects()).open
    if destination:parent=Path(destination)
    elif release.get("platform","win")=="linux":
        from linux_support import state_dir
        parent=state_dir().parent/"updates"
    else:parent=Path(os.environ["LOCALAPPDATA"])/"PDFTools"/"Evidence-updates"
    parent.mkdir(parents=True,exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix="update-",dir=parent))
    def get(asset, limit, expected=None):
        meta=release["assets"][asset]
        req=Request(asset_url(release["tag"],asset),headers={"User-Agent":"Evidence/"+VERSION})
        h=hashlib.sha256();count=0
        target=folder/asset
        with fetch(req,timeout=30) as response,target.open("xb") as out:
            if not allowed_url(response.geturl()):raise ValueError("Origem de download inesperada.")
            while True:
                if cancelled():raise InterruptedError("Download cancelado.")
                chunk=response.read(1024*1024)
                if not chunk:break
                count+=len(chunk)
                if count>limit or count>meta["size"]:raise ValueError("Tamanho do arquivo excedido.")
                h.update(chunk);out.write(chunk)
                if asset==name:progress(count,meta["size"])
        if count!=meta["size"]:raise ValueError("Download incompleto.")
        digest=h.hexdigest()
        if expected and digest!=expected:raise ValueError("SHA-256 do instalador não confere.")
        if meta["digest"] and meta["digest"].lower()!="sha256:"+digest:
            raise ValueError("SHA-256 informado pelo GitHub não confere.")
        return target
    try:
        manifest=get(asset_names(release["versao"],release.get("platform","win"))[1],MAX_MANIFEST)
        if require_signature:
            import update_auth
            if not authenticated_downloadable(release):raise ValueError("Atualização sem assinatura confiável; use instalação manual.")
            signature=get(manifest.name+".sig",64)
            update_auth.verify(manifest.read_bytes(),signature.read_bytes())
        expected=manifest_hash(manifest.read_bytes(),name)
        exe=get(name,MAX_INSTALLER,expected)
        with exe.open("rb") as f:
            if f.read(2)!=(b"PK" if release.get("platform")=="linux" else b"MZ"):raise ValueError("Formato de instalador inválido.")
        return exe,expected
    except BaseException:
        shutil.rmtree(folder,ignore_errors=True)
        raise

def handoff(exe, digest):
    """Use PowerShell outside the app/runtime, after the GUI and launcher exit."""
    import update_auth
    exe=Path(exe).resolve()
    manifest=exe.parent/("SHA256SUMS.txt" if os.name=="nt" else "SHA256SUMS-linux.txt")
    raw=manifest.read_bytes()
    update_auth.verify(raw,manifest.with_name(manifest.name+".sig").read_bytes())
    if manifest_hash(raw,exe.name)!=digest:raise ValueError("Manifesto assinado divergente")
    from core import hashfile
    if hashfile(exe)!=digest:raise ValueError("SHA-256 divergente antes da instalação")
    if os.name!="nt":
        import sys,zipfile
        from core import safe,unique_paths
        from linux_support import state_dir
        root=Path(__file__).resolve().parent
        if root!=(state_dir().parent/"current").resolve():raise RuntimeError("Use a instalação oficial para atualizar.")
        exe=Path(exe).resolve()
        stage=Path(tempfile.mkdtemp(prefix="linux-stage-",dir=exe.parent))
        with zipfile.ZipFile(exe) as z:
            names=unique_paths(z.namelist())
            if len(names)!=len(set(names)) or "install_linux.py" not in names:raise ValueError("Inventário instalador inválido")
            if sum(i.file_size for i in z.infolist())>50*1024**2:raise ValueError("Pacote Linux excessivo")
            for i in z.infolist():
                n=safe(i.filename)
                if i.is_dir() or i.flag_bits&1:raise ValueError("Entrada inválida")
                p=stage/n;p.parent.mkdir(parents=True,exist_ok=True)
                with z.open(i) as src,p.open("xb") as out:shutil.copyfileobj(src,out)
        log=(state_dir()/"Atualizacao.log").open("ab")
        try:return subprocess.Popen([sys._base_executable,str(stage/"install_linux.py"),"--wait-pid",str(os.getpid()),"--reopen"],cwd=stage,stdout=log,stderr=log,start_new_session=True)
        finally:log.close()
    root=Path(__file__).resolve().parent
    installed=Path(os.environ["LOCALAPPDATA"])/"PDFTools"/"Evidence"
    if root!=installed.resolve():raise RuntimeError("Use o instalador oficial para atualizar esta cópia.")
    exe=Path(exe).resolve()
    script=exe.parent/"Atualizar-Evidence.ps1"
    shutil.copy2(root/script.name,script)
    ps=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    parent=os.getpid()
    launcher=int(os.getenv("EVIDENCE_LAUNCHER_PID","0"))
    return subprocess.Popen([str(ps),"-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass",
        "-WindowStyle","Hidden","-File",str(script),"-Installer",str(exe),"-ExpectedSha256",digest,
        "-GuiPid",str(parent),"-LauncherPid",str(launcher)],cwd=exe.parent,
        creationflags=subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP)
