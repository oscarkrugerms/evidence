#!/usr/bin/env python3
"""Per-user Mint XFCE installer. Versioned runtime, atomic current pointer, shared preferences."""
import argparse, os, sys, shutil, subprocess, tempfile, time, uuid
from pathlib import Path
from core import VERSION, Lock, atomic
from linux_support import state_dir

LAUNCHER=b'#!/bin/sh\nroot=$(dirname -- "$0")\nexec "$root/current/venv/bin/python" -Es "$root/current/start_gui.py" "$@"\n'

def desktop_bytes(launcher,verifier=False,legacy=False):
    exe='"'+str(launcher).replace("\\","\\\\").replace('"','\\"').replace('%','%%').replace('$','\\$').replace(chr(96),'\\'+chr(96))+'"'
    data="[Desktop Entry]\nType=Application\nName=Evidence"+(" — Verificador" if verifier else "")+"\nExec="+exe+(" --verificador" if verifier else "")+"\nTerminal=false\nCategories=Utility;\n"
    if not legacy:data+="X-Evidence-Managed=true\n"
    return data.encode()

def owned(path,expected):
    return path.is_file() and not path.is_symlink() and path.read_bytes() in expected

def protect(path,expected):
    if (path.exists() or path.is_symlink()) and not owned(path,expected):
        raise FileExistsError("Arquivo não gerenciado pelo Evidence: "+str(path))

def desktop_entry(path,launcher,verifier=False):
    expected=(desktop_bytes(launcher,verifier),desktop_bytes(launcher,verifier,True))
    protect(path,expected)
    atomic(path,expected[0]);path.chmod(0o755)

def managed_version(path,base):
    import re
    return (path.parent.resolve()==(base/"versions").resolve() and not path.is_symlink()
            and bool(re.fullmatch(r"\d+\.\d+\.\d+-[0-9a-f]{8}",path.name))
            and (path/"install_linux.py").is_file() and (path/"core.py").is_file())

def console(*parts):
    text=" ".join(map(str,parts))
    encoding=getattr(sys.stdout,"encoding",None)
    if encoding:text=text.encode(encoding,"backslashreplace").decode(encoding)
    print(text)

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--wait-pid",type=int);parser.add_argument("--reopen",action="store_true");parser.add_argument("--uninstall",action="store_true");parser.add_argument("--rollback",action="store_true");a=parser.parse_args()
    if sys.platform!="linux" or os.uname().machine!="x86_64":raise RuntimeError("Somente Linux Mint x64.")
    if os.geteuid()==0:raise RuntimeError("Execute como usuário, não como root.")
    state=state_dir();base=state.parent;current=base/"current";previous=base/"previous"
    if a.wait_pid:
        for _ in range(120):
            try:os.kill(a.wait_pid,0)
            except ProcessLookupError:break
            time.sleep(.5)
        else:raise RuntimeError("Evidence ainda aberto.")
    lock=Lock(state/".app.lock")
    try:
        apps=Path(os.environ.get("XDG_DATA_HOME",str(Path.home()/".local/share")))/"applications"
        launcher=base/"evidence"
        # Resolve desktop via xdg-user-dir, which handles localized Desktop.
        try:desktop=Path(subprocess.check_output(["xdg-user-dir","DESKTOP"],text=True).strip())
        except (OSError,subprocess.CalledProcessError):desktop=Path.home()/"Desktop"
        if a.rollback:
            old=previous.resolve(strict=True)
            if not managed_version(old,base) or not (old/"venv/bin/python").is_file():raise RuntimeError("Backup não reconhecido")
            former=current.resolve(strict=True)
            if not managed_version(former,base):raise RuntimeError("Versão atual não reconhecida")
            tmp=base/(".current-"+uuid.uuid4().hex);tmp.symlink_to(old);os.replace(tmp,current)
            tmp=base/(".previous-"+uuid.uuid4().hex);tmp.symlink_to(former);os.replace(tmp,previous)
            console("Versão anterior restaurada:",old);return 0
        shortcuts=[(apps/"evidence.desktop",False),(apps/"evidence-verifier.desktop",True)]
        if desktop.is_dir() and desktop!=Path.home():shortcuts.append((desktop/"Evidence.desktop",False))
        if a.uninstall:
            for p,verifier in shortcuts:
                if owned(p,(desktop_bytes(launcher,verifier),desktop_bytes(launcher,verifier,True))):p.unlink()
            if owned(launcher,(LAUNCHER,)):launcher.unlink()
            for link in (current,previous):
                if link.is_symlink() and managed_version(link.resolve(),base):link.unlink()
            versions=base/"versions"
            if versions.is_dir() and not versions.is_symlink():
                for v in versions.iterdir():
                    if managed_version(v,base):shutil.rmtree(v)
            console("Evidence removido. Preferências e dossiês preservados.");return 0
        protect(launcher,(LAUNCHER,))
        for p,verifier in shortcuts:protect(p,(desktop_bytes(launcher,verifier),desktop_bytes(launcher,verifier,True)))
        for pointer in (current,previous):
            if (pointer.exists() or pointer.is_symlink()) and (not pointer.is_symlink() or not managed_version(pointer.resolve(),base)):
                raise ValueError("Ponteiro de instalação não reconhecido: "+str(pointer))
        for binary in ("ffmpeg","ffprobe","openssl","python3"):
            if not shutil.which(binary):raise RuntimeError("Dependência de sistema ausente: "+binary)
        from install_evidence import FILES
        versions=base/"versions";versions.mkdir(exist_ok=True)
        dest=versions/(VERSION+"-"+uuid.uuid4().hex[:8]);dest.mkdir()
        try:
            source=Path(__file__).resolve().parent
            for n in (*FILES,"install_linux.py","requirements-linux.txt"):
                p=dest/n;p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source/n,p)
            subprocess.run([sys._base_executable,"-m","venv",str(dest/"venv")],check=True)
            py=dest/"venv/bin/python"
            subprocess.run([str(py),"-m","pip","install","-r",str(dest/"requirements-linux.txt")],check=True)
            subprocess.run([str(py),"-m","pip","check"],check=True)
            # The installer itself is running from the unpacked source, not dest.
            browser_env={**os.environ,"PLAYWRIGHT_BROWSERS_PATH":str(dest/"browser-runtime")}
            subprocess.run([str(py),"-m","playwright","install","chromium"],env=browser_env,check=True)
            env={**os.environ,"QT_QPA_PLATFORM":"offscreen"}
            for args in (["--version"],["--smoke"],["--verificador","--smoke"]):
                subprocess.run([str(py),str(dest/"start_gui.py"),*args],env=env,check=True,timeout=60)
            subprocess.run([str(py),"-m","unittest","discover","-s","tests"],cwd=dest,check=True,timeout=300)
            # Only switch after successful smoke/regression. Prior runtime remains for reversal.
            atomic(launcher,LAUNCHER)
            launcher.chmod(0o755)
            apps.mkdir(parents=True,exist_ok=True)
            for p,verifier in shortcuts:desktop_entry(p,launcher,verifier)
            if current.is_symlink():
                former=current.resolve(strict=True)
                tmp=base/(".previous-"+uuid.uuid4().hex);tmp.symlink_to(former);os.replace(tmp,previous)
            tmp=base/(".current-"+uuid.uuid4().hex);tmp.symlink_to(dest);os.replace(tmp,current)
        except BaseException:
            shutil.rmtree(dest,ignore_errors=True);raise
        console("Evidence "+VERSION+" instalado em "+str(dest))
    finally:lock.close()
    if a.reopen:subprocess.Popen([str(launcher)],start_new_session=True)
    return 0

if __name__=="__main__":sys.exit(main())
