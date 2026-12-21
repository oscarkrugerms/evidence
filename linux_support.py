"""Linux Mint XFCE/X11 integration; no privileged capture or services."""
import os, sys, subprocess, ctypes, signal
from pathlib import Path

def state_dir():
    if os.name=="nt":return Path(__file__).parent
    p=Path(os.environ.get("XDG_DATA_HOME",str(Path.home()/".local/share")))/"evidence"/"state"
    p.mkdir(parents=True,exist_ok=True,mode=0o700)
    return p

def browser_env():
    """Dedicated per-version browser cache; never mutate shared Playwright cache."""
    return {**os.environ,"PLAYWRIGHT_BROWSERS_PATH":str(Path(__file__).resolve().parent/"browser-runtime")}

def display_name():
    if os.environ.get("XDG_SESSION_TYPE","").lower()=="wayland" or not os.environ.get("DISPLAY"):
        raise RuntimeError("Evidence Linux requer sessão XFCE/X11 (não Wayland).")
    return os.environ["DISPLAY"]

def bounds():
    from Xlib import display
    d=display.Display(display_name())
    try:
        root=d.screen().root.get_geometry()
        return (0,0,root.width,root.height)
    finally:d.close()

class Hotkeys:
    def __init__(self,callback):
        self.callback=callback;self.d=None;self.keys={}
    def register(self):
        from Xlib import X,XK,display,error
        self.d=display.Display(display_name());root=self.d.screen().root
        failures=[]
        try:
            # Caps Lock, Num Lock and Scroll Lock variants (all modifiers other
            # than Ctrl, Shift, Alt and Super are not assumed to be lock keys).
            from itertools import combinations
            masks=[X.LockMask]
            mods=self.d.get_modifier_mapping()
            for name in ("Num_Lock","Scroll_Lock"):
                code=self.d.keysym_to_keycode(XK.string_to_keysym(name))
                for i,codes in enumerate(mods):
                    if code and code in codes:masks.append(1<<i)
            extra={0}
            for m in masks:extra|={x|m for x in list(extra)}
            for i,key in enumerate(("F9","F10","F11","F8","F7"),1):
                code=self.d.keysym_to_keycode(XK.string_to_keysym(key))
                if not code:raise RuntimeError("Tecla X11 indisponível")
                self.keys[code]=i
                for mask in extra:
                    root.grab_key(code,X.ControlMask|X.ShiftMask|mask,False,X.GrabModeAsync,X.GrabModeAsync,onerror=lambda e,r:failures.append(e))
            self.d.sync()
            if failures:raise RuntimeError("Atalhos Ctrl+Shift+F9/F10/F11/F8/F7 ocupados.")
        except BaseException:self.close();raise
    def poll(self):
        if self.d:
            from Xlib import X
            while self.d.pending_events():
                ev=self.d.next_event()
                if ev.type==X.KeyPress and ev.detail in self.keys:self.callback(self.keys[ev.detail])
    def close(self):
        if self.d:
            self.d.close();self.d=None
        self.keys={}

def child_exec(parent,args):
    # PR_SET_PDEATHSIG, avoiding preexec_fn in multithreaded Qt process.
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.prctl(1,signal.SIGTERM,0,0,0)!=0:raise OSError(ctypes.get_errno(),"prctl")
    if os.getppid()!=parent:sys.exit(1)
    os.execv(args[0],args)

if __name__=="__main__":child_exec(int(sys.argv[1]),sys.argv[2:])
