"""Isolated official OTS launcher: resolve CPython's bundled OpenSSL crypto DLL.
Only the child process's ctypes library lookup is adjusted; no PATH or registry changes.
"""
import ctypes, ctypes.util, os, re, sys
from pathlib import Path

ALIASES={"ssl.35","ssl","libeay32","libcrypto","crypto"}
DLL_NAMES=("libcrypto-3.dll","libcrypto-3-x64.dll","libcrypto-1_1.dll","libcrypto-1_1-x64.dll","libeay32.dll")

def crypto_candidates(base=None):
    base=Path(base or sys.base_prefix)
    # Only use the interpreter's own directories, never cwd or arbitrary PATH.
    for directory in (base,base/"DLLs"):
        for name in DLL_NAMES:
            p=directory/name
            if p.is_file():yield p.resolve()

def usable_lib(path):
    try:
        lib=ctypes.CDLL(str(path))
        for symbol in ("EC_KEY_new_by_curve_name","EC_KEY_free","ECDSA_sign","ECDSA_verify","BN_new","BN_free"):
            getattr(lib,symbol)
        new=lib.EC_KEY_new_by_curve_name;new.argtypes=[ctypes.c_int];new.restype=ctypes.c_void_p
        free=lib.EC_KEY_free;free.argtypes=[ctypes.c_void_p];free.restype=None
        key=new(714)
        if not key:return False
        free(key);return True
    except (OSError,AttributeError):return False

def setup_windows(base=None):
    if os.name!="nt":return None
    dll=next((p for p in crypto_candidates(base) if usable_lib(p)),None)
    if dll is None:
        # Let upstream use its normal lookup when the bundled DLL is absent.
        return None
    original=ctypes.util.find_library
    def find(name):
        if name in ALIASES:return str(dll)
        return original(name)
    ctypes.util.find_library=find
    return dll

def main():
    dll=setup_windows()
    if dll:print("OpenSSL do Python:",dll,file=sys.stderr)
    try:
        from otsclient.ots import main as cli
    except Exception as e:
        print("Não foi possível inicializar OpenTimestamps:",repr(e),file=sys.stderr)
        print("Python base:",sys.base_prefix,file=sys.stderr)
        print("DLLs detectadas:",list(map(str,crypto_candidates())),file=sys.stderr)
        return 2
    if sys.argv[1:]==["--self-test"]:
        print("OpenTimestamps: importação OK");return 0
    sys.argv[0]="ots"
    return cli()
if __name__=="__main__":sys.exit(main())
