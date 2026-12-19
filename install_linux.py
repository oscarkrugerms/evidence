#!/usr/bin/env python3
"""Per-user Mint XFCE installer. Versioned runtime, atomic current pointer, shared preferences."""
import argparse, os, sys, shutil, subprocess, tempfile, time, uuid
from pathlib import Path
from core import VERSION, Lock, atomic
from linux_support import state_dir

def desktop_entry(path,launcher,verifier=False):
    # Desktop Entry Exec escaping (not shell).
    exe='"'+str(launcher).replace("\\","\\\\").replace('"','\\"').replace('%','%%').replace('$','\\$').replace(chr(96),'\\'+chr(96))+'"'
    data="[Desktop Entry]\nType=Application\nName=Evidence"+(" — Verificador" if verifier else "")+"\nExec="+exe+(" --verificador" if verifier else "")+"\nTerminal=false\nCategories=Utility;\n"
    atomic(path,data.encode());path.chmod(0o755)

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
            if old.parent!=(base/"versions").resolve() or not (old/"venv/bin/python").is_file():raise RuntimeError("Backup não reconhecido")
            former=current.resolve(strict=True)
            tmp=base/(".current-"+uuid.uuid4().hex);tmp.symlink_to(old);os.replace(tmp,current)
            tmp=base/(".previous-"+uuid.uuid4().hex);tmp.symlink_to(former);os.replace(tmp,previous)
            print("Versão anterior restaurada:",old);return 0
        if a.uninstall:
            for p in (apps/"evidence.desktop",apps/"evidence-verifier.desktop",desktop/"Evidence.desktop",launcher):
                p.unlink(missing_ok=True)
            current.unlink(missing_ok=True);previous.unlink(missing_ok=True)
            # Only managed versions are removed; state and user dossiers survive.
            shutil.rmtree(base/"versions",ignore_errors=True)
            print("Evidence removido. Preferências e dossiês preservados.");return 0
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
            subprocess.run([str(py),"-m","playwright","install","chromium"],check=True)
            env={**os.environ,"QT_QPA_PLATFORM":"offscreen"}
            for args in (["--version"],["--smoke"],["--verificador","--smoke"]):
                subprocess.run([str(py),str(dest/"start_gui.py"),*args],env=env,check=True,timeout=60)
            subprocess.run([str(py),"-m","unittest","discover","-s","tests"],cwd=dest,check=True,timeout=300)
            # Only switch after successful smoke/regression. Prior runtime remains for reversal.
            atomic(launcher,("#!/bin/sh\nroot=$(dirname -- \"$0\")\nexec \"$root/current/venv/bin/python\" -Es \"$root/current/start_gui.py\" \"$@\"\n").encode())
            launcher.chmod(0o755)
            apps.mkdir(parents=True,exist_ok=True)
            desktop_entry(apps/"evidence.desktop",launcher);desktop_entry(apps/"evidence-verifier.desktop",launcher,True)
            if desktop.is_dir() and desktop!=Path.home():desktop_entry(desktop/"Evidence.desktop",launcher)
            if current.is_symlink():
                former=current.resolve(strict=True)
                tmp=base/(".previous-"+uuid.uuid4().hex);tmp.symlink_to(former);os.replace(tmp,previous)
            tmp=base/(".current-"+uuid.uuid4().hex);tmp.symlink_to(dest);os.replace(tmp,current)
        except BaseException:
            shutil.rmtree(dest,ignore_errors=True);raise
        print("Evidence "+VERSION+" instalado em "+str(dest))
    finally:lock.close()
    if a.reopen:subprocess.Popen([str(launcher)],start_new_session=True)
    return 0

if __name__=="__main__":sys.exit(main())
