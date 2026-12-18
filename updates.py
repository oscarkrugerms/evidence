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

def select_release(items, current=VERSION, previews=False):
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
        installer = "Evidence-" + tag.lstrip("v") + "-win64-setup.exe"
        assets = item.get("assets", [])
        files = {}
        for name, limit in ((installer, MAX_INSTALLER), ("SHA256SUMS.txt", MAX_MANIFEST)):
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
                            "assets":files}))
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
    return select_release(json.loads(data), previews=previews)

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
    return "Evidence-"+release["versao"]+"-win64-setup.exe"

def downloadable(release):
    name=installer_name(release)
    return name in release["assets"] and "SHA256SUMS.txt" in release["assets"]

def download(release, destination=None, fetch=None, progress=lambda done,total:None, cancelled=lambda:False):
    """Stage both assets outside the app; clean incomplete downloads."""
    name=installer_name(release)
    if not downloadable(release):raise ValueError("Release sem instalador e manifesto oficiais.")
    fetch=fetch or build_opener(Redirects()).open
    parent=Path(destination) if destination else Path(os.environ["LOCALAPPDATA"])/"PDFTools"/"Evidence-updates"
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
        manifest=get("SHA256SUMS.txt",MAX_MANIFEST)
        expected=manifest_hash(manifest.read_bytes(),name)
        exe=get(name,MAX_INSTALLER,expected)
        with exe.open("rb") as f:
            if f.read(2)!=b"MZ":raise ValueError("O arquivo não é um executável Windows.")
        return exe,expected
    except BaseException:
        shutil.rmtree(folder,ignore_errors=True)
        raise

def handoff(exe, digest):
    """Use PowerShell outside the app/runtime, after the GUI and launcher exit."""
    if os.name!="nt":raise RuntimeError("Atualização integrada disponível no Windows.")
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
