"""FFmpeg recorder: independent Matroska segments, no audio."""
import ctypes, os, shutil, subprocess, time, json
from pathlib import Path
def locate():
    env=Path(os.environ.get("LOCALAPPDATA","."))/"FFmpeg"
    candidates=sorted(env.rglob("ffmpeg.exe")) if os.name=="nt" and env.is_dir() else []
    for p in candidates + ([Path(shutil.which("ffmpeg"))] if shutil.which("ffmpeg") else []):
        probe=p.with_name("ffprobe"+p.suffix)
        if p.is_file() and probe.is_file(): return p,probe
    raise RuntimeError("FFmpeg/FFprobe não encontrados. Verifique LOCALAPPDATA/FFmpeg.")
def bounds():
    if os.name!="nt":
        from linux_support import bounds as xbounds
        return xbounds()
    u=ctypes.windll.user32
    return tuple(u.GetSystemMetrics(i) for i in (76,77,78,79))
def commands(ffmpeg,rect,seconds=15,fps=12,platform_name=None):
    x,y,w,h=rect
    if (platform_name or os.name)=="nt":
        source=["-f","gdigrab","-framerate",str(fps),"-draw_mouse","1","-offset_x",str(x),"-offset_y",str(y),"-video_size",f"{w}x{h}","-i","desktop"]
    else:
        from linux_support import display_name
        source=["-f","x11grab","-framerate",str(fps),"-draw_mouse","1","-video_size",f"{w}x{h}","-i",display_name()+f"+{x},{y}"]
    return [str(ffmpeg),"-hide_banner","-loglevel","warning",*source,"-an","-c:v","libx264","-preset","ultrafast","-crf","18","-vf","pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-pix_fmt","yuv420p","-g",str(seconds*fps),"-force_key_frames",f"expr:gte(t,n_forced*{seconds})",
            "-f","segment","-segment_time",str(seconds),"-reset_timestamps","1","-segment_format","matroska",
            "-n","Video/Segmento-%06d.mkv"]
def job_for(proc):
    # Kill on close: no orphan recorder after app crash.
    from ctypes import wintypes as W
    class Basic(ctypes.Structure):
        _fields_=[("PerProcessUserTimeLimit",ctypes.c_longlong),("PerJobUserTimeLimit",ctypes.c_longlong),
        ("LimitFlags",W.DWORD),("MinimumWorkingSetSize",ctypes.c_size_t),("MaximumWorkingSetSize",ctypes.c_size_t),
        ("ActiveProcessLimit",W.DWORD),("Affinity",ctypes.c_size_t),("PriorityClass",W.DWORD),("SchedulingClass",W.DWORD)]
    class Counters(ctypes.Structure): _fields_=[(n,ctypes.c_ulonglong) for n in ("ReadOperationCount","WriteOperationCount","OtherOperationCount","ReadTransferCount","WriteTransferCount","OtherTransferCount")]
    class Extended(ctypes.Structure):
        _fields_=[("BasicLimitInformation",Basic),("IoInfo",Counters),("ProcessMemoryLimit",ctypes.c_size_t),
                  ("JobMemoryLimit",ctypes.c_size_t),("PeakProcessMemoryUsed",ctypes.c_size_t),("PeakJobMemoryUsed",ctypes.c_size_t)]
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.CreateJobObjectW.argtypes=[ctypes.c_void_p,W.LPCWSTR]; k.CreateJobObjectW.restype=W.HANDLE
    k.SetInformationJobObject.argtypes=[W.HANDLE,ctypes.c_int,ctypes.c_void_p,W.DWORD]; k.SetInformationJobObject.restype=W.BOOL
    k.AssignProcessToJobObject.argtypes=[W.HANDLE,W.HANDLE]; k.AssignProcessToJobObject.restype=W.BOOL
    k.CloseHandle.argtypes=[W.HANDLE]; k.CloseHandle.restype=W.BOOL
    h=k.CreateJobObjectW(None,None)
    if not h: raise ctypes.WinError(ctypes.get_last_error())
    info=Extended(); info.BasicLimitInformation.LimitFlags=0x2000
    if not k.SetInformationJobObject(h,9,ctypes.byref(info),ctypes.sizeof(info)) or not k.AssignProcessToJobObject(h,int(proc._handle)):
        error=ctypes.get_last_error(); k.CloseHandle(h); raise ctypes.WinError(error)
    return lambda:k.CloseHandle(h)
def probe_video(probe,p):
    try:
        r=subprocess.run([str(probe),"-v","error","-show_entries","format=duration:stream=codec_type,width,height","-of","json",str(p)],
          capture_output=True,timeout=20,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        d=json.loads(r.stdout)
        valid=not r.returncode and any(s.get("codec_type")=="video" for s in d.get("streams",[]))
        return {"legivel_ffprobe":valid,"duracao_s":d.get("format",{}).get("duration"),"streams":d.get("streams",[])}
    except Exception as e: return {"legivel_ffprobe":False,"erro":str(e)}
class Recorder:
    def __init__(self,s,rect):
        self.s=s; self.ff,self.probe=locate(); self.proc=None; self.release=None; self.closed=False
        self.cmd=commands(self.ff,rect)
    def start(self):
        self.s.event("gravacao_solicitada",comando=self.cmd,audio=False,segmentos_s=15)
        self.log=(self.s.root/"FFmpeg.log").open("xb")
        try:
            cmd=self.cmd
            if os.name!="nt":
                import sys
                cmd=[sys.executable,str(Path(__file__).with_name("linux_support.py")),str(os.getpid()),*cmd]
            self.proc=subprocess.Popen(cmd,cwd=self.s.root,stdin=subprocess.PIPE,stdout=self.log,stderr=self.log,
                                       creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            if os.name=="nt": self.release=job_for(self.proc)
            self.s.event("gravacao_processo_iniciado",pid=self.proc.pid)
        except BaseException:
            if self.proc and self.proc.poll() is None: self.proc.kill(); self.proc.wait()
            if self.release: self.release()
            self.log.close(); self.closed=True
            raise
    def collect(self,final=False):
        ps=sorted((self.s.root/"Video").glob("Segmento-*.mkv"))
        for p in (ps if final else ps[:-1]):
            n=p.relative_to(self.s.root).as_posix()
            if n not in self.s.registered():
                self.s.register(n,"segmento_video",**probe_video(self.probe,p))
    def stop(self,requested=True):
        if self.closed:return
        requested=requested and self.proc.poll() is None
        forced=False
        try:
            if self.proc.poll() is None:
                try:self.proc.stdin.write(b"q\n");self.proc.stdin.flush()
                except (OSError,ValueError):pass
                try:self.proc.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    forced=True;self.proc.kill();self.proc.wait(timeout=10)
        finally:
            if self.release:self.release();self.release=None
            if self.proc.stdin:self.proc.stdin.close()
            self.log.close();self.closed=True
        self.collect(True)
        self.s.register("FFmpeg.log","log_gravacao")
        self.s.event("gravacao_encerrada",codigo=self.proc.returncode,forcada=forced,solicitada=requested)
        if forced or self.proc.returncode!=0 or not requested or not any(e["tipo"]=="segmento_video" for e in self.s.events):
            with (self.s.root/"FFmpeg.log").open("rb") as log:
                log.seek(max(0,os.fstat(log.fileno()).st_size-8192))
                tail=log.read().lower()
            reason="Gravador interrompido ou sem segmentos."
            if b"gdigrab" in tail and (b"error 5" in tail or b"access is denied" in tail):
                reason+=" O Windows indicou possível restrição de acesso à tela. A causa não foi confirmada."
            self.s.event("falha_gravacao",motivo=reason+" Horário de detecção. Lacuna de duração desconhecida. Consulte FFmpeg.log.",codigo=self.proc.returncode)

def decode_ok(ff,path):
    # Restrict recovered input to local Matroska or MP4, never auto-open playlists.
    fmt="matroska" if path.suffix==".mkv" else "mov"
    result=subprocess.run([str(ff),"-nostdin","-v","error","-xerror","-protocol_whitelist","file",
        "-f",fmt,"-i",str(path),"-map","0:v:0","-f","null","-"],capture_output=True,
        timeout=1800,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    return result.returncode==0 and not result.stderr.strip()


def recover_video(s):
    import re, math
    from core import hashfile
    names=sorted(n for n in s.registered() if re.fullmatch(r"Video/Segmento-[0-9]{6}\.mkv",n))
    if not names or (s.root/"Video/Gravacao-consolidada.mp4").exists():return
    prefix=[]
    known=s.registered()
    reason=""
    try:
        ff,probe=locate()
        for i,name in enumerate(names):
            if name!=f"Video/Segmento-{i:06d}.mkv":
                reason=f"Falta o segmento {i:06d}."
                break
            path=s.root/name
            if hashfile(path)!=known[name]["sha256"]:raise ValueError("Segmento divergente.")
            if not decode_ok(ff,path):
                reason=f"{name} apresentou erro de decodificação."
                break
            info=probe_video(probe,path)
            seconds=float(info.get("duracao_s") or 0)
            if not info["legivel_ffprobe"] or not math.isfinite(seconds) or seconds<=0:
                reason=f"{name} sem duração verificável."
                break
            prefix.append({**known[name],**info})
        if not prefix:raise ValueError(reason)
        note=f"MP4 parcial com {len(prefix)} de {len(names)} segmentos encontrados. Continuidade não confirmada. "+reason
        return consolidate_mp4(s,recovered=prefix,note=note.strip(),excluded=names[len(prefix):])
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        s.event("falha_mp4",motivo="Recuperação parcial sem MP4. MKVs preservados. "+str(exc)[:500])


def frame_sequence(ff,paths,fmt):
    import tempfile
    for path in paths:
        with tempfile.TemporaryFile() as out:
            cmd=[str(ff),"-nostdin","-v","error","-xerror","-protocol_whitelist","file","-f",fmt,
                 "-i",str(path),"-map","0:v:0","-fps_mode","passthrough","-pix_fmt","yuv420p",
                 "-f","framehash","-hash","sha256","-"]
            result=subprocess.run(cmd,stdout=out,stderr=subprocess.PIPE,timeout=1800,
                                  creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            if result.returncode or result.stderr.strip():raise ValueError("Erro ao conferir quadros.")
            out.seek(0)
            count=0
            for line in out:
                if line.startswith(b"#"):continue
                digest=line.rsplit(b",",1)[-1].strip()
                if len(digest)!=64:raise ValueError("Hash de quadro inválido.")
                count+=1
                yield digest
            if not count:raise ValueError("Vídeo sem quadros verificáveis.")


def compare_video(ff,paths,target):
    from itertools import zip_longest
    count=0
    for a,b in zip_longest(frame_sequence(ff,paths,"matroska"),frame_sequence(ff,[target],"mov")):
        if a!=b:raise ValueError(f"Divergência no quadro {count+1}.")
        count+=1
    if not count:raise ValueError("Nenhum quadro conferido.")
    return count


def consolidate_mp4(s,*,recovered=None,note="",excluded=None):
    """Remux the registered, contiguous, readable MKV segments. No source edits."""
    import re, uuid
    from core import hashfile
    ff,probe=locate()
    es=recovered if recovered is not None else sorted((e["dados"] for e in s.events if e["tipo"]=="segmento_video"),key=lambda d:d["arquivo"])
    if not es:raise ValueError("Nenhum segmento registrado para consolidar.")
    if recovered is None and any(e["tipo"]=="falha_gravacao" for e in s.events):
        raise ValueError("Gravação interrompida: preserve os segmentos sem produzir um vídeo contínuo.")
    for i,d in enumerate(es):
        if d["arquivo"]!=f"Video/Segmento-{i:06d}.mkv" or not d.get("legivel_ffprobe"):
            raise ValueError("Segmentos ausentes, fora de ordem ou ilegíveis.")
        if hashfile(s.root/d["arquivo"])!=d["sha256"]:raise ValueError("Segmento divergente.")
    target=s.root/"Video/Gravacao-consolidada.mp4"
    if target.exists():raise FileExistsError(target)
    tag=uuid.uuid4().hex
    listing=s.root/("concat-"+tag+".txt");tmp=s.root/"Video"/("derivado-"+tag+".mp4")
    try:
        with listing.open("x",encoding="ascii",newline="\n") as f:
            for d in es:f.write("file '"+d["arquivo"]+"'\n")
        cmd=[str(ff),"-hide_banner","-loglevel","error","-xerror","-f","concat","-safe","1","-i",listing.name,
             "-map","0:v:0","-c:v","copy","-an","-movflags","+faststart","-n",tmp.relative_to(s.root).as_posix()]
        r=subprocess.run(cmd,cwd=s.root,capture_output=True,timeout=1800,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if r.returncode:raise RuntimeError(r.stderr.decode("utf-8","replace")[-1500:])
        if recovered is not None and (r.stderr.strip() or not decode_ok(ff,tmp)):
            raise RuntimeError("Falha na decodificação do MP4 parcial.")
        info=probe_video(probe,tmp)
        if not info["legivel_ffprobe"]:raise RuntimeError("MP4 resultante ilegível.")
        # Preserve all source files; reject an unexpectedly short output.
        try:expected=sum(float(d["duracao_s"]) for d in es);actual=float(info["duracao_s"])
        except (ValueError,TypeError):raise RuntimeError("Duração não verificável.")
        if abs(expected-actual)>max(0.5,len(es)*0.12):raise RuntimeError("Duração do MP4 diverge dos segmentos.")
        if recovered is not None:
            info["excluidos"]=excluded or []
            note+=f" Incluídos de {es[0]['arquivo']} até {es[-1]['arquivo']}."
            if excluded:note+=f" Excluídos de {excluded[0]} até {excluded[-1]}. Originais preservados."
        if getattr(s,"compare_frames",False):
            frames=compare_video(ff,[s.root/d["arquivo"] for d in es],tmp)
            info["quadros_conferidos"]=frames
            note+=f" {frames} quadros decodificados em YUV420p conferidos em ordem por SHA-256."
        with target.open("xb") as out:
            try:
                with tmp.open("rb") as inp:shutil.copyfileobj(inp,out)
                out.flush();os.fsync(out.fileno())
            except BaseException:
                out.close();target.unlink(missing_ok=True);raise
        return s.register(target.relative_to(s.root).as_posix(),"video_parcial" if recovered is not None else "video_derivado",**({"observacao":note} if note else {}),metodo="Remux H.264 sem recodificação",
                          fontes=[{"arquivo":d["arquivo"],"sha256":d["sha256"]} for d in es],**info)
    finally:
        listing.unlink(missing_ok=True);tmp.unlink(missing_ok=True)


def requires_mp4(mode):
    return mode in ("video","hibrido")

def finalize_video(s):
    """Mandatory MP4 for new video sessions; failure stays explicit in the journal."""
    if not requires_mp4(s.events[0]["dados"]["modo"]):
        return {"estado":"nao_aplicavel"}
    try:
        if any(e["tipo"]=="falha_gravacao" for e in s.events):
            e=recover_video(s)
            if e:return {"estado":"parcial","arquivo":e["dados"]["arquivo"],"motivo":e["dados"]["observacao"]}
            return {"estado":"falha","motivo":s.events[-1]["dados"].get("motivo","Sem segmentos íntegros.")}
        e=consolidate_mp4(s)
        return {"estado":"gerado","arquivo":e["dados"]["arquivo"]}
    except Exception as exc:
        s.event("falha_mp4",motivo=str(exc))
        return {"estado":"falha","motivo":str(exc)}
