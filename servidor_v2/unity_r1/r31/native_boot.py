"""Separate native-engine startup lane, disposable hosted Windows only.

The publisher fixture has no translated UI or camera acceptance requirement.
Window ownership + exact engine log + stable process proves only startup,
not actual scene rendering, controls, or translation. Fix1 permits only a
verified native configuration dialog Play button in the four legacy cases.
"""
import argparse,ctypes,json,os,re,shutil,subprocess,tempfile,time,zipfile
from ctypes import wintypes as w
from pathlib import Path
import matrix as m
import legacy_windows as lw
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

def launch_modes(row):
    # First repeat the already measured WARP configuration. Only the four
    # exact failed builds may use bounded alternate legacy launch flags.
    modes=[("d3d11-warp",("-force-d3d11","-force-driver-type-warp"))]
    if lw.legacy_case(row):
        modes.append(("d3d11-native",("-force-d3d11",)))
        if row["version"] in ("5.0.0f4","5.6.2f1"):
            modes.append(("d3d9-native",("-force-d3d9",)))
        else:
            modes.append(("publisher-default",()))
    return modes

def log_evidence(log,version):
    if not log.is_file():return {"engine_version_seen":False,"fatal":False}
    if log.stat().st_size>LOG_LIMIT:raise ValueError("r31-native-log-size")
    text=log.read_text(encoding="utf8",errors="replace")
    matches=re.findall(r"(?im)^\s*Initialize engine version:\s*([0-9][A-Za-z0-9.]+)",text)
    fatal=bool(re.search(r"AccessViolationException|NullReferenceException|Unhandled Exception|Crash!!!|"
                         r"Could not allocate memory|Failed to initialize graphics|Failed to load Player",text,re.I))
    graphics=bool(re.search(r"Failed to initialize graphics|Failed to create (?:D3D|Direct3D)|"
                            r"Failed to create graphics device",text,re.I))
    lines=[line.strip()[:240] for line in text.splitlines() if re.search(
        r"Initialize engine version|GfxDevice|Direct3D|D3D11|D3D9|Renderer:|Graphics device|"
        r"screen selector|resolution dialog|failed to initialize graphics|AccessViolationException|"
        r"NullReferenceException|Unhandled Exception|Crash!!!",line,re.I)]
    return {"engine_version_seen":bool(matches) and set(matches)=={version},
            "observed_versions":sorted(set(matches)),"fatal":fatal,
            "graphics_failure":graphics,"startup_diagnostics":lines[-18:]}

def attempt(row,player,log,mode,flags):
    legacy=lw.legacy_case(row)
    result={"mode":mode,"pass":False,"startup_observed":False,
            "owned_window_history":[],"selector_activation":None}
    args=[str(player),"-screen-width","800","-screen-height","600",
          "-screen-fullscreen","0",*flags,"-logFile",str(log)]
    proc=subprocess.Popen(args,cwd=player.parent,env=environment(),
                          stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        probe=lw.Windows(proc.pid)
        deadline=time.monotonic()+90;stable=None;stable_hwnd=None
        activated=False
        while time.monotonic()<deadline:
            if proc.poll() is not None:raise RuntimeError("r31-native-exit:"+hex(proc.returncode&0xffffffff))
            observed=log_evidence(log,row["version"])
            result["engine_log"]=observed
            records=probe.inspect();summary=lw.summarize(records)
            history=result["owned_window_history"]
            if not history or history[-1]!=summary:
                if len(history)>=16:history.pop(0)
                history.append(summary)
            if observed["fatal"]:raise RuntimeError("r31-native-fatal-log")
            if legacy and not activated:
                candidates=[(window,lw.selector(window,proc.pid)) for window in records]
                candidates=[(window,button) for window,button in candidates if button is not None]
                if len(candidates)>1:raise RuntimeError("r31-selector-ambiguous")
                if candidates:
                    window,button=candidates[0]
                    result["selector_activation"]=probe.activate(window,button)
                    activated=True
                    stable=None;stable_hwnd=None
                    time.sleep(.6)
                    continue
            ready=lw.player_windows(records,proc.pid,legacy)
            if ready and observed["engine_version_seen"]:
                window=ready[0]
                if stable is None or stable_hwnd!=window["hwnd"]:
                    stable=time.monotonic();stable_hwnd=window["hwnd"]
                if time.monotonic()-stable>=6:
                    result["owned_client_dimensions"]=list(window["client"])
                    result["owned_player_class"]=window["class"]
                    result["stable_seconds"]=round(time.monotonic()-stable,2)
                    result["startup_observed"]=True
                    break
            else:stable=None;stable_hwnd=None
            time.sleep(.5)
        if not result["startup_observed"]:raise RuntimeError("r31-native-start-timeout")
    except Exception as e:
        result["failure"]=type(e).__name__+":"+str(e)[:180]
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=15)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)
        result["stopped"]=proc.poll() is not None
        result["pass"]=(result["startup_observed"] and result["stopped"] and "failure" not in result)
    return result

def may_retry(result):
    if not result.get("stopped") or result.get("pass"):return False
    failure=result.get("failure","")
    log=result.get("engine_log",{})
    # Do not hide a native script fault or unrelated fatal crash by changing
    # the renderer. A documented graphics failure or absent owned window
    # may be tested with a different native graphics configuration.
    if log.get("fatal") and not log.get("graphics_failure"):return False
    return ("r31-native-start-timeout" in failure or
            "r31-selector-focus-held" in failure or
            "r31-selector-activation-held" in failure or
            bool(log.get("graphics_failure")))

def one(row,root):
    archive=root/"publisher.zip";m.r19.download(row,archive)
    player=extract(archive,row,root/"player")
    original=snapshot(player.parent)
    result={"version":row["version"],"variant":row["variant"],"backend":row["backend"],
            "arch":row["arch"],"archive_sha256":row["sha256"],"pass":False,
            "native_translation_certified":False,"scene_render_certified":False,
            "original_files":len(original),"attempts":[]}
    for index,(mode,flags) in enumerate(launch_modes(row)):
        value=attempt(row,player,root/("native-%d.log"%index),mode,flags)
        value["originals_unchanged"]=snapshot(player.parent)==original
        result["attempts"].append(value)
        for key in ("engine_log","stopped","startup_observed","owned_client_dimensions",
                    "owned_player_class","stable_seconds"):
            if key in value:result[key]=value[key]
            elif key in result:del result[key]
        result["originals_unchanged"]=value["originals_unchanged"]
        if not value["originals_unchanged"]:
            result["failure"]="RuntimeError:r31-native-inventory-drift";break
        if value["pass"]:
            result["pass"]=True;result["accepted_mode"]=mode;break
        if not may_retry(value):break
    if not result["pass"] and "failure" not in result:
        result["failure"]=result["attempts"][-1].get("failure","RuntimeError:r31-native-start-unproven")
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
