"""Create a source-based, checksum-verifiable Linux Mint installer (no root)."""
import sys, zipfile
from pathlib import Path
root=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(root))
from core import VERSION,hashfile
from install_evidence import FILES
def main():
    dest=root/"dist";dest.mkdir(exist_ok=True)
    archive=dest/f"Evidence-{VERSION}-linux-x64.zip"
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
        for name in (*FILES,"install_linux.py","requirements-linux.txt"):z.write(root/name,name)
    with zipfile.ZipFile(archive) as z:
        if z.testzip():raise ValueError("ZIP inválido")
    (dest/"SHA256SUMS-linux.txt").write_text(hashfile(archive)+"  "+archive.name+"\n",encoding="ascii")
if __name__=="__main__":main()
