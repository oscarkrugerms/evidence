"""Install only Evidence; test, back up and roll back code/runtime on failure."""
import argparse, os, sys, shutil, subprocess, uuid, traceback
from datetime import datetime
from pathlib import Path
from core import Lock, hashfile, VERSION

FILES=("Verificar.sh","tests/test_evidence_v321.py","tests/test_evidence_v322.py","ui_theme.py","tests/test_evidence_v320.py","update_auth.py","web_proxy.py","tests/test_evidence_v311.py","SECURITY.md","CHANGELOG.md","TESTES.txt","linux_support.py","linux_signing.py","dossier.py","tests/test_evidence_v310.py","start_gui.py","tests/test_evidence_v301.py","language.py","diagnostics.py","web_evidence.py","audit.py","verifier_gui.py","Verificador-Evidence.cmd","tests/test_evidence_v300.py","README.md","GUIA.md","METHODOLOGY.md","PRIVACY.md","editorial.py","tests/test_evidence_v260.py","Atualizar-Evidence.ps1","tests/test_evidence_v250.py","EvidenceLauncher.cs","launcher.py","tests/test_evidence_v241.py","rfc3161.py","tests/test_evidence_v240.py","blockchain.py","finalizacao.py","tests/test_evidence_v220.py","core.py","ots_windows.py","organized.py","assinatura.py","Assinar.ps1","temporal.py","recording.py","reports.py","presentation.py","evidence_gui.py","install_evidence.py","requirements.txt","Verificar.ps1","Abrir-Evidence.cmd","LEIA-ME.txt","tests/test_evidence_v2.py","tests/test_evidence_v201.py","tests/test_evidence_v210.py","tests/test_evidence_v211.py","tests/test_evidence_v212.py","updates.py","tests/test_evidence_v230.py","Remove-Evidence.ps1","LICENSE","THIRD_PARTY.md")
GENERATED=("Evidence.ico",)
LEGACY=("Evidence.exe","evidence_core.py","native_capture.py","tests/test_evidence.py")

def diagnostic_log():
    return Path(os.environ["LOCALAPPDATA"])/"PDFTools"/"Evidence"/"instalacao-diagnostico.log"

def run(*args,**kw):
    cmd=list(map(str,args))
    print("Executando:", cmd, flush=True)
    with diagnostic_log().open("a",encoding="utf-8") as out:
        out.write("\nExecutando: "+repr(cmd)+"\n");out.flush()
        subprocess.run(cmd,check=True,stdout=out,stderr=subprocess.STDOUT,**kw)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--portable-runtime", action="store_true", help="Use the runtime shipped in the official setup payload.")
    args=parser.parse_args()
    if os.name!="nt":raise RuntimeError("Instalador destinado ao Windows")
    src=Path(__file__).resolve().parent
    base=Path(os.environ["LOCALAPPDATA"])/"PDFTools"/"Evidence"
    base.mkdir(parents=True,exist_ok=True)
    if src==base:raise ValueError("Extraia em pasta temporária, não no aplicativo.")
    if any(not (src/n).is_file() for n in FILES):raise ValueError("Pacote incompleto.")
    lock=Lock(base/".app.lock")
    stage=None
    icon_stage=None
    try:
        runtime=base/"runtime"
        if args.portable_runtime:
            bundled=src/"runtime"
            if Path(sys.executable).resolve()!= (bundled/"python.exe").resolve() or not (bundled/"pythonw.exe").is_file():
                raise ValueError("Runtime do instalador inválido.")
            stage=base/(".runtime-new-"+uuid.uuid4().hex)
            shutil.copytree(bundled,stage)
            py=stage/"python.exe"
        else:
            py=runtime/"python.exe" if (runtime/"python.exe").is_file() else base/".venv/Scripts/python.exe"
            if not py.is_file():run(sys.executable,"-m","venv",base/".venv")
            run(py,"-m","pip","install","-r",src/"requirements.txt")
            try:run(py,"-m","pip","install","opentimestamps-client")
            except subprocess.CalledProcessError:print("AVISO: cliente OTS não instalado; selagem local disponível.")
        run(py,"-m","pip","check")
        try:run(py,src/"ots_windows.py","--self-test")
        except subprocess.CalledProcessError:
            if args.portable_runtime:raise
            print("AVISO: inicialização OTS falhou; confira diagnóstico acima. Coleta local preservada.")
        env=os.environ.copy()
        from recording import locate
        try:
            ff,_=locate();env["PATH"]=str(ff.parent)+os.pathsep+env.get("PATH","")
        except RuntimeError:print("AVISO: FFmpeg não localizado; modo prints disponível.")
        run(py,"-m","unittest","discover","-s","tests","-v",cwd=src,env=env)
        run(py,src/"evidence_gui.py","--smoke",timeout=60)
        if args.portable_runtime:
            icon_source=src/"Evidence.ico"
            if not icon_source.is_file():raise ValueError("Ícone ausente no pacote.")
        else:
            import tempfile
            icon_stage=tempfile.TemporaryDirectory(prefix="Evidence-icon-")
            icon_source=Path(icon_stage.name)/"Evidence.ico"
            run(py,"-Es","-c","from launcher import icon; from pathlib import Path; import sys; icon(Path(sys.argv[1]))",icon_source,cwd=src)
        backup=base/"backups"/("pre-v3-"+datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8])
        backup.mkdir(parents=True)
        touched=tuple(dict.fromkeys(FILES+GENERATED+LEGACY))
        for n in touched:
            if (base/n).is_file():
                (backup/n).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(base/n,backup/n)
                if hashfile(base/n)!=hashfile(backup/n):raise RuntimeError("Falha no backup: "+n)
        old_runtime_moved=False
        new_runtime_moved=False
        try:
            if stage:
                if runtime.exists():
                    runtime.rename(backup/"runtime");old_runtime_moved=True
                stage.rename(runtime);new_runtime_moved=True;stage=None
                py=runtime/"python.exe"
            for n in FILES:
                (base/n).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src/n,base/n)
                if hashfile(base/n)!=hashfile(src/n):raise RuntimeError("Falha na cópia: "+n)
            for n in GENERATED:
                shutil.copy2(icon_source,base/n)
                if hashfile(base/n)!=hashfile(icon_source):raise RuntimeError("Falha na cópia do ícone")
            run(py,"-Es",base/"start_gui.py","--smoke",timeout=60)
            run(py,"-Es",base/"start_gui.py","--verificador","--smoke",timeout=60)
            run(py.with_name("pythonw.exe"),"-Es",base/"start_gui.py","--smoke",timeout=60)
            run(py.with_name("pythonw.exe"),"-Es",base/"start_gui.py","--verificador","--smoke",timeout=60)
            for n in LEGACY:(base/n).unlink(missing_ok=True)
            run(py,base/"evidence_gui.py","--version")
        except BaseException:
            for n in touched:
                if (backup/n).is_file():shutil.copy2(backup/n,base/n)
                else:(base/n).unlink(missing_ok=True)
            if new_runtime_moved:runtime.rename(backup/"runtime-falhou")
            if old_runtime_moved:(backup/"runtime").rename(runtime)
            raise
        print("Backup verificado:",backup)
        print(f"Evidence {VERSION} instalado:",base)
    finally:
        if icon_stage:icon_stage.cleanup()
        if stage and stage.exists():shutil.rmtree(stage)
        lock.close()
if __name__=="__main__":
    try:main()
    except Exception:
        traceback.print_exc()
        if os.name=="nt":
            try:
                log=diagnostic_log();log.parent.mkdir(parents=True,exist_ok=True)
                with log.open("a",encoding="utf-8") as out:out.write(traceback.format_exc()+"\n")
            except OSError:pass
        sys.exit(1)

