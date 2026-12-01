"""Separate native-engine startup lane, disposable hosted Windows only.

The publisher fixture has no translated UI or camera acceptance requirement.
Window ownership + exact engine log + stable process proves only startup,
not actual scene rendering, controls, or translation. No input is sent.
"""
import argparse,ctypes,json,os,re,shutil,subprocess,tempfile,time,zipfile
from ctypes import wintypes as w
from pathlib import Path
import matrix as m
from player import inspect,ordinary,digest,relative_parts

SCHEMA="unity-r31-native-start-shard-v1"
MAX_UNPACKED=500*1024*1024
LOG_LIMIT=4*1024*1024
ALLOWED_ENV={"SYSTEMROOT","WINDIR","SYSTEMDRIVE","COMSPEC","TEMP","TMP",
    "USERPROFILE","LOCALAPPDATA","APPDATA","HOMEDRIVE","HOMEPATH","USERNAME",
    "USERDOMAIN","PROGRAMDATA","PROGRAMFILES","PROGRAMFILES(X86)",
    "COMMONPROGRAMFILES","PUBLIC","ALLUSERSPROFILE","NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE","OS"}

def hosted():
    return os.name=="nt" and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"

def environment():
    env={k:v for k,v in os.environ.items() if k.upper() in ALLOWED_ENV}
    win=Path(os.environ["SystemRoot"])
    env["PATH"]=str(win/"System32")+";"+str(win)
    return env

def extract(archive,row,root):
    m.pinned(archive,row);root.mkdir()
    with zipfile.ZipFile(archive) as z:
        files=m.zip_index(z)
        if sum(e.file_size for e in files.values())>MAX_UNPACKED:
            raise ValueError("r31-native-archive-size")
        candidates=[name for name in files if name.lower().endswith(".exe") and
            any(name[:-4].casefold()+"_data/"+p.casefold() in {n.casefold() for n in files} for p in m.r19.MARKERS)]
        if len(candidates)!=1:raise ValueError("r31-native-exe-scope")
        selected=candidates[0];prefix=selected[:-len(selected.rsplit("/",1)[-1])]
        for name,entry in files.items():
            if not name.startswith(prefix):continue
            rel=name[len(prefix):]
            if rel.lower().endswith((".pdb",".debug")):continue
            path=root.joinpath(*relative_parts(rel));path.parent.mkdir(parents=True,exist_ok=True)
            with z.open(entry) as src,path.open("xb") as out:shutil.copyfileobj(src,out,1024*1024)
            if path.stat().st_size!=entry.file_size:raise ValueError("r31-native-entry-drift")
    player=root/selected.rsplit("/",1)[-1]
    info=inspect(player)
    if (info["version"],info["arch"],info["backend"],info["route"],info["steam"])!=(
            row["version"],row["arch"],row["backend"],"owner-adapter-required",False):
        raise ValueError("r31-native-player-identity")
    return player

def snapshot(root):
    result={}
    for p in root.rglob("*"):
        if ordinary(p,True):continue
        if not ordinary(p) or p.stat().st_nlink!=1:raise ValueError("r31-native-linked-entry")
        result[p.relative_to(root).as_posix()]=digest(p)
    if not result:raise ValueError("r31-native-empty-inventory")
    return result

def windows_for(pid):
    u=ctypes.WinDLL("user32",use_last_error=True)
    cb=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def api(name,args,result):
        f=getattr(u,name);f.argtypes=args;f.restype=result;return f
    enum=api("EnumWindows",[cb,w.LPARAM],w.BOOL)
    owner=api("GetWindowThreadProcessId",[w.HWND,ctypes.POINTER(w.DWORD)],w.DWORD)
    visible=api("IsWindowVisible",[w.HWND],w.BOOL)
    rect=api("GetClientRect",[w.HWND,ctypes.POINTER(w.RECT)],w.BOOL)
    found=[]
    @cb
    def visit(hwnd,unused):
        n=w.DWORD();owner(hwnd,ctypes.byref(n))
        if n.value==pid and visible(hwnd):
            b=w.RECT()
            if rect(hwnd,ctypes.byref(b)) and b.right-b.left>=640 and b.bottom-b.top>=400:
                found.append((b.right-b.left,b.bottom-b.top))
        return True
    enum(visit,0)
    return sorted(found)

def log_evidence(log,version):
    if not log.is_file():return {"engine_version_seen":False,"fatal":False}
    if log.stat().st_size>LOG_LIMIT:raise ValueError("r31-native-log-size")
    text=log.read_text(encoding="utf8",errors="replace")
    matches=re.findall(r"(?im)^\s*Initialize engine version:\s*([0-9][A-Za-z0-9.]+)",text)
    fatal=bool(re.search(r"AccessViolationException|NullReferenceException|Unhandled Exception|Crash!!!|"
                         r"Could not allocate memory|Failed to initialize graphics|Failed to load Player",text,re.I))
    return {"engine_version_seen":bool(matches) and set(matches)=={version},
            "observed_versions":sorted(set(matches)),"fatal":fatal}

def one(row,root):
    archive=root/"publisher.zip";m.r19.download(row,archive)
    player=extract(archive,row,root/"player")
    original=snapshot(player.parent);log=root/"native.log"
    result={"version":row["version"],"variant":row["variant"],"backend":row["backend"],
            "arch":row["arch"],"archive_sha256":row["sha256"],"pass":False,
            "native_translation_certified":False,"scene_render_certified":False}
    args=[str(player),"-screen-width","800","-screen-height","600",
          "-screen-fullscreen","0","-force-d3d11","-force-driver-type-warp","-logFile",str(log)]
    proc=subprocess.Popen(args,cwd=player.parent,env=environment(),
                          stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        deadline=time.monotonic()+90;stable=None
        while time.monotonic()<deadline:
            if proc.poll() is not None:raise RuntimeError("r31-native-exit:"+hex(proc.returncode&0xffffffff))
            observed=log_evidence(log,row["version"])
            windows=windows_for(proc.pid)
            result["engine_log"]=observed
            if observed["fatal"]:raise RuntimeError("r31-native-fatal-log")
            if windows and observed["engine_version_seen"]:
                if stable is None:stable=time.monotonic()
                if time.monotonic()-stable>=6:
                    result["owned_client_dimensions"]=list(max(windows))
                    result["stable_seconds"]=round(time.monotonic()-stable,2)
                    result["startup_observed"]=True
                    break
            else:stable=None
            time.sleep(.5)
        if not result.get("startup_observed"):raise RuntimeError("r31-native-start-timeout")
    except Exception as e:
        result["failure"]=type(e).__name__+":"+str(e)[:180]
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=15)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)
        result["stopped"]=proc.poll() is not None
        result["original_files"]=len(original)
        result["originals_unchanged"]=snapshot(player.parent)==original
        result["pass"]=(result.get("startup_observed") is True and result["stopped"]
                        and result["originals_unchanged"] and "failure" not in result)
    return result

def shard(index,out):
    if not hosted():raise RuntimeError("r31-hosted-windows-only")
    rows={m.identity(x):x for x in m.matrix()}
    results=[]
    for key in m.BOOT_KEYS[index*3:(index+1)*3]:
        with tempfile.TemporaryDirectory(prefix="unity-r31-native-") as d:
            row=rows[key]
            try:r=one(row,Path(d))
            except Exception as e:r={"version":key[0],"variant":key[1],"pass":False,
                "archive_sha256":row["sha256"],"native_translation_certified":False,
                "failure":type(e).__name__+":"+str(e)[:240]}
            results.append(r)
            print("UNITY_R31_NATIVE_START "+json.dumps(r,ensure_ascii=True),flush=True)
    doc={"schema":SCHEMA,"shard":index,"cases":results,
         "pass":len(results)==3 and all(r["pass"] is True for r in results)}
    out.write_text(json.dumps(doc,indent=2),encoding="utf8")
    if not doc["pass"]:raise RuntimeError("r31-native-start-shard-held")

if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--shard",type=int,choices=range(4),required=True)
    a.add_argument("--out",type=Path,required=True);v=a.parse_args();shard(v.shard,v.out)
