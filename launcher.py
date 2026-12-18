"""Build the Windows-native launcher with the OS .NET Framework C# compiler."""
import os, subprocess
from pathlib import Path
from PIL import Image, ImageDraw

def icon(path):
    # Original Evidence mark, rendered at several native icon sizes.
    im=Image.new("RGBA",(256,256),(0,0,0,0));d=ImageDraw.Draw(im)
    d.rounded_rectangle((8,8,248,248),radius=48,fill="#18354c")
    d.polygon([(128,37),(205,64),(199,148),(181,181),(128,217),(75,181),(57,148),(51,64)],fill="#f7f8fa")
    d.line([(86,127),(115,155),(171,94)],fill="#a66a42",width=18,joint="curve")
    im.save(path,format="ICO",bitmap_format="bmp",sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])

def compiler():
    base=Path(os.environ["WINDIR"])/"Microsoft.NET"
    for p in (base/"Framework64/v4.0.30319/csc.exe",base/"Framework/v4.0.30319/csc.exe"):
        if p.is_file():return p
    raise RuntimeError("Compilador C# do .NET Framework 4.x não localizado. Use o instalador EXE oficial.")
def build(source,dest):
    if os.name!="nt":raise RuntimeError("Compilação do launcher somente Windows.")
    source=Path(source).resolve();dest=Path(dest).resolve();dest.mkdir(parents=True,exist_ok=True)
    ico=dest/"Evidence.ico";exe=dest/"Evidence.exe"
    icon(ico)
    subprocess.run([str(compiler()),"/nologo","/target:winexe","/platform:x64","/optimize+","/codepage:65001","/reference:System.Windows.Forms.dll","/out:"+str(exe),"/win32icon:"+str(ico),str(source/"EvidenceLauncher.cs")],check=True,timeout=60)
    with exe.open("rb") as f:
        if f.read(2)!=b"MZ":raise RuntimeError("Launcher não é executável PE.")
    return exe,ico
if __name__=="__main__":
    import sys
    build(Path(__file__).parent,Path(sys.argv[1]))
