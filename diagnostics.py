"""Read-only status of the standalone installation and optional tools."""
import importlib.util, platform, sys, os
from pathlib import Path
from core import VERSION
def check():
    r={"versao":VERSION,"sistema":platform.platform(),"python":sys.version.split()[0],"dependencias":{}}
    for name in ("PySide6","PIL","reportlab","pypdf","cryptography","playwright"):
        r["dependencias"][name]=bool(importlib.util.find_spec(name))
    try:
        import rfc3161
        r["OpenSSL"]={"encontrado":True,"versao":rfc3161.run("version").decode().strip()}
    except Exception:r["OpenSSL"]={"encontrado":False,"instalacao":"https://gitforwindows.org/"}
    try:
        import recording
        ff,probe=recording.locate();r["FFmpeg"]={"encontrado":True,"ffprobe":probe.name}
    except Exception:r["FFmpeg"]={"encontrado":False,"instalacao":"https://ffmpeg.org/download.html"}
    r["Edge"]={"necessario":"Captura integral local (Windows e Edge instalado)","instalacao":"https://www.microsoft.com/edge"}
    return r
