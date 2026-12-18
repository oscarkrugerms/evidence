"""Update only Evidence; test before touching active files."""
import os, sys, shutil, subprocess, uuid, hashlib
from datetime import datetime
from pathlib import Path
from core import Lock, hashfile
FILES=("blockchain.py","finalizacao.py","tests/test_evidence_v220.py","core.py","ots_windows.py","organized.py","assinatura.py","Assinar.ps1","temporal.py","recording.py","reports.py","presentation.py","evidence_gui.py","install_evidence.py","requirements.txt","Verificar.ps1","Abrir-Evidence.cmd","LEIA-ME.txt","tests/test_evidence_v2.py","tests/test_evidence_v201.py","tests/test_evidence_v210.py","tests/test_evidence_v211.py","tests/test_evidence_v212.py")
LEGACY=("evidence_core.py","native_capture.py","tests/test_evidence.py")
def run(*args,**kw): subprocess.run(list(map(str,args)),check=True,**kw)
def main():
    if os.name!="nt":raise RuntimeError("Instalador destinado ao Windows")
    src=Path(__file__).resolve().parent
    base=Path(os.environ["LOCALAPPDATA"])/"PDFTools"/"Evidence"
    base.mkdir(parents=True,exist_ok=True)
    if src==base:raise ValueError("Extraia em pasta temporária, não no aplicativo.")
    lock=Lock(base/".app.lock")
    try:
        py=base/".venv/Scripts/python.exe"
        if not py.is_file():run(sys.executable,"-m","venv",base/".venv")
        run(py,"-m","pip","install","-r",src/"requirements.txt")
        try:run(py,"-m","pip","install","opentimestamps-client")
        except subprocess.CalledProcessError:print("AVISO: cliente OTS não instalado; selagem local disponível.")
        run(py,"-m","pip","check")
        try:run(py,src/"ots_windows.py","--self-test")
        except subprocess.CalledProcessError:print("AVISO: inicialização OTS falhou; confira diagnóstico acima. Coleta local preservada.")
        env=os.environ.copy()
        from recording import locate
        try:
            ff,_=locate();env["PATH"]=str(ff.parent)+os.pathsep+env.get("PATH","")
        except RuntimeError:print("AVISO: FFmpeg não localizado; modo prints disponível.")
        run(py,"-m","unittest","discover","-s","tests","-v",cwd=src,env=env)
        run(py,src/"evidence_gui.py","--smoke")
        backup=base/"backups"/("pre-v2-"+datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8])
        backup.mkdir(parents=True)
        touched=tuple(dict.fromkeys(FILES+LEGACY))
        for n in touched:
            if (base/n).is_file():
                (backup/n).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(base/n,backup/n)
                if hashfile(base/n)!=hashfile(backup/n):raise RuntimeError("Falha no backup: "+n)
        def install(n):
            (base/n).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src/n,base/n)
            if hashfile(base/n)!=hashfile(src/n):raise RuntimeError("Falha na cópia: "+n)
        try:
            for n in FILES:install(n)
            for n in LEGACY:(base/n).unlink(missing_ok=True)
            run(py,base/"evidence_gui.py","--version")
        except BaseException:
            for n in touched:
                if (backup/n).is_file():shutil.copy2(backup/n,base/n)
                else:(base/n).unlink(missing_ok=True)
            raise
        print("Backup verificado:",backup)
        print("Evidence 2.2.0 instalado:",base)
    finally:lock.close()
if __name__=="__main__":main()
