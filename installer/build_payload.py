"""Build an offline Windows installer payload from the CI interpreter.
Only tracked application files plus a clean Python runtime are packaged.
"""
import os, shutil, subprocess, sys, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from install_evidence import FILES
from core import VERSION
from launcher import icon
def main():
    if os.name!="nt" or sys.prefix!=sys.base_prefix:raise RuntimeError("Use Python 3.12 x64 on a fresh Windows runner, not a venv.")
    build=ROOT/"build";payload=build/"payload";runtime=payload/"runtime"
    if payload.exists():shutil.rmtree(payload)
    payload.mkdir(parents=True)
    # The Windows CI Python installation is a complete, redistributable runtime.
    shutil.copytree(sys.base_prefix,runtime,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    for n in FILES:
        dest=payload/n;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/n,dest)
    icon(payload/"Evidence.ico")
    exe=runtime/"python.exe"
    if not (runtime/"pythonw.exe").is_file() or not any(runtime.glob("LICENSE*")):
        raise RuntimeError("Runtime sem pythonw ou licença.")
    # Verify actual execution after relocation, not merely existence of files.
    env={**os.environ,"PYTHONIOENCODING":"utf-8","QT_QPA_PLATFORM":"offscreen"}
    for key in ("PYTHONHOME","PYTHONPATH","VIRTUAL_ENV"):env.pop(key,None)
    def run(*args):subprocess.run([str(exe),*args],cwd=payload,env=env,check=True,timeout=180)
    run("-c","import sys; from pathlib import Path; assert Path(sys.prefix).resolve()==Path(sys.executable).parent.resolve()")
    run("-m","pip","check")
    (runtime/"evidence-bundled-packages.txt").write_bytes(subprocess.check_output([str(exe),"-m","pip","freeze"],cwd=payload,env=env))
    run("ots_windows.py","--self-test")
    run("-m","unittest","discover","-s","tests","-v")
    run("evidence_gui.py","--smoke")
    run("evidence_gui.py","--version")
    run("evidence_gui.py","--verificador","--smoke")
    run("evidence_gui.py","--smoke","--lang","en")
    run("-Es","start_gui.py","--smoke")
    run("-Es","start_gui.py","--verificador","--smoke")
    for flags in (("--smoke",),("--verificador","--smoke")):
        subprocess.run([str(runtime/"pythonw.exe"),"-Es",str(payload/"start_gui.py"),*flags],cwd=payload,env=env,check=True,timeout=60)
    with zipfile.ZipFile(build/"evidence-payload.zip","w",zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for f in sorted(payload.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.suffix!=".pyc":z.write(f,f.relative_to(payload).as_posix())
    with zipfile.ZipFile(build/"evidence-payload.zip") as z:
        if z.testzip():raise RuntimeError("ZIP inválido.")
if __name__=="__main__":main()
