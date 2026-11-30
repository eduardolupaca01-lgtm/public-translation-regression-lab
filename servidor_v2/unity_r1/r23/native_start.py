"""R23 Fix4: actual publisher player + public ARENA2, isolated startup QA.

Use the publisher's documented StreamingAssets/GameFiles fallback and its
normal/portable settings locations. Observe the native window independently
of log readiness; never equate a visible setup window with gameplay.
"""
import argparse,hashlib,json,os,re,sys,tempfile,time,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r8","r16","r21_data"):
    sys.path.insert(0,str(HERE.parent/part))
from player import digest,ordinary,inside
from classic_data import extract,REQUIRED,DRIVE_ID,MAX_ARCHIVE

# Measured in both prior public acquisitions; not a publisher signature.
DATA_PIN="8be67a4ebb76ed684968f49d29cbbe57b0c10dc4554d111d64356a2355be5083"
MODES={"linux-copy":("linux",True),"windows-warp":("windows",False),
       "windows-profile":("windows",False),"windows-x86":("windows",False),
       "windows-2022":("windows",False)}
SYSTEM_ENV_NAMES=frozenset(("SYSTEMROOT","WINDIR","COMSPEC","PATH","PATHEXT","TEMP","TMP",
    "USERPROFILE","APPDATA","LOCALAPPDATA","PROGRAMDATA","ALLUSERSPROFILE","PUBLIC",
    "USERNAME","USERDOMAIN","USERDOMAIN_ROAMINGPROFILE","COMPUTERNAME",
    "HOMEDRIVE","HOMEPATH","OS","PROCESSOR_ARCHITECTURE","PROCESSOR_ARCHITEW6432",
    "PROCESSOR_IDENTIFIER","PROCESSOR_LEVEL","PROCESSOR_REVISION","NUMBER_OF_PROCESSORS",
    "PROGRAMFILES","PROGRAMFILES(X86)","PROGRAMW6432","COMMONPROGRAMFILES",
    "COMMONPROGRAMFILES(X86)","COMMONPROGRAMW6432","SYSTEMDRIVE"))
WIN32_SAMPLE=("dfu_windows_32bit-v1.1.1.zip",47364196,
    "757b648b754e1a28c889c0ee473bd05da18e690a7f9fd6e8d2b4ab1ca36dd23a","DaggerfallUnity.exe")

def system_environment(source):
    # Only standard OS variables. Do not inherit CI tokens, package keys,
    # arbitrary variables, or spoof an OS profile for native system APIs.
    return {k:v for k,v in source.items() if k.upper() in SYSTEM_ENV_NAMES}

def acquire_mode(mode,root):
    from visual_probe import acquire,SAMPLES
    platform,_=MODES[mode]
    if mode=="windows-x86":
        # This exact official archive was already pinned by R14. Select the
        # existing bounded unpack path without altering the certified R16 code.
        if "windows-x86" in SAMPLES:raise ValueError("duplicate-player-sample")
        SAMPLES["windows-x86"]=WIN32_SAMPLE
        try:return acquire("windows-x86",root)
        finally:del SAMPLES["windows-x86"]
    return acquire(platform,root)

def safe_native_frames(lines):
    """Native stack symbols only: no memory addresses, paths or machine IDs."""
    result=[]
    for line in lines:
        match=re.search(r"\((Mono JIT Code|[A-Za-z0-9_.-]{1,80})\)\s+(.+)$",line)
        if not match:continue
        module,method=match.groups()
        method=method.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.$:+<>\[\](), \x60&*?~=-]{1,200}",method):continue
        item=module+": "+method
        if item not in result:result.append(item)
        if len(result)>=48:break
    return result

def settings_property_names(lines):
    names=[]
    for line in lines:
        match=re.search(r"DFTFU\s+\S+:\s+([A-Za-z_][A-Za-z0-9_]*)\s+\|",line)
        if match:names.append(match.group(1))
    return names[-16:]

def exit_code_hex(code):
    return None if code is None else f"0x{code & 0xffffffff:08X}"


class BoundedWriter:
    def __init__(self,stream,limit):
        self.stream=stream;self.limit=limit;self.count=0
    def write(self,data):
        if self.count+len(data)>self.limit:raise ValueError("classic-download-size")
        n=self.stream.write(data)
        if n!=len(data):raise OSError("short-write")
        self.count+=n;return n
    def tell(self):return self.count

def acquire_data(path):
    """Public data only; same bounded byte path on Windows and Linux."""
    import gdown
    if path.exists() or path.is_symlink():raise ValueError("existing-download")
    try:
        with path.open("xb") as f:
            writer=BoundedWriter(f,MAX_ARCHIVE)
            if gdown.download(id=DRIVE_ID,output=writer,quiet=True,use_cookies=False) is None:
                raise RuntimeError("public-data-unavailable")
        if not ordinary(path) or not 0<path.stat().st_size<=MAX_ARCHIVE or digest(path)!=DATA_PIN:
            raise ValueError("classic-data-pin")
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def stage_data(player,assets):
    """Native documented fallback in an exclusive disposable publisher tree."""
    streaming=inside(player.parent,"DaggerfallUnity_Data/StreamingAssets",True)
    gamefiles=streaming/"GameFiles"
    if gamefiles.exists() or gamefiles.is_symlink():
        if not ordinary(gamefiles,True):raise ValueError("unsafe-gamefiles")
    else:gamefiles.mkdir()
    arena=assets/"ARENA2"
    if not ordinary(arena,True):raise ValueError("missing-arena2")
    names={p.name for p in arena.iterdir() if ordinary(p)}
    if not REQUIRED.issubset(names):raise ValueError("required-data:"+",".join(sorted(REQUIRED-names)))
    textures=sum(bool(re.fullmatch(r"TEXTURE\.\d{3}",n)) for n in names)
    videos=sum(n.endswith(".VID") for n in names)
    # Publisher DFValidator requires >=472 textures; 17 videos for full data.
    if textures<472 or videos<17:raise ValueError("publisher-data-minimum")
    if any((arena/n).stat().st_size==0 for n in REQUIRED):raise ValueError("empty-data")
    for name in ("arena2","ARENA2"):
        if (gamefiles/name).exists() or (gamefiles/name).is_symlink():
            raise ValueError("existing-native-data")
    arena.rename(gamefiles/"ARENA2")
    return gamefiles,{"textures":textures,"videos":videos,"data_files":len(names)}

def settings(player,assets,root,mode="linux-copy"):
    """Both known profile routes are confined to this run's disposable paths."""
    if not ordinary(player.parent,True) or not ordinary(assets/"ARENA2",True):
        raise ValueError("native-input")
    marker=player.parent/"Portable.txt"
    profile=player.parent/"PortableAppdata"
    platform,accelerate=MODES[mode]
    normal=root/("home/AppData/LocalLow/Daggerfall Workshop/Daggerfall Unity" if platform=="windows" else "home/.config/unity3d/Daggerfall Workshop/Daggerfall Unity")
    if any(p.exists() or p.is_symlink() for p in (marker,profile,normal)):
        raise ValueError("not-fresh-profile")
    path=str(assets.resolve(strict=True))
    if any(c in path for c in "\r\n;#="):raise ValueError("asset-path")
    config=(
        "[Daggerfall]\nMyDaggerfallPath="+path+"\n"
        "[Video]\nResolutionWidth=960\nResolutionHeight=720\nFullscreen=False\n"
        "RunInBackground=True\nVSync=False\nQualityLevel=0\nRetroRenderingMode=0\n"
        "[GUI]\nShowOptionsAtStart=False\nHideLoginName=True\nSDFFontRendering=True\n"
        "AccelerateUICopyTexture="+str(accelerate)+"\n"
        "[ChildGuard]\nPlayerNudity=False\n"
        "[Enhancements]\nLypyL_ModSystem=False\nAssetInjection=False\n"
    )
    marker.touch(exist_ok=False)
    for directory in (profile,normal):
        directory.mkdir(parents=True,exist_ok=False)
        with (directory/"settings.ini").open("x",encoding="utf8",newline="\n") as f:
            f.write(config)
    return profile,normal

def log_paths(player,root,profiles):
    paths={"engine":root/"unity-engine.log","stdout":root/"stdout.log"}
    paths.update({f"profile{i}":p/"Player.log" for i,p in enumerate(profiles)})
    # Read alternate casing / Unity persistent directory only within this run.
    paths.update({
        "portable_alt":player.parent/"PortableAppData/Player.log",
        "managed_portable":player.parent/"DaggerfallUnity_Data/Managed/PortableAppdata/Player.log",
        "xdg_data":root/"home/.local/share/unity3d/Daggerfall Workshop/Daggerfall Unity/Player.log",
        "legacy_xdg":root/"home/.config/unity3d/Daggerfall Workshop/Daggerfall Unity/output_log.txt",
    })
    return paths

def signals(paths,root):
    chunks=[];sizes={};hints=[];stacks=[];seen=set();exception_count=0
    native_frames=[];property_tail=[];portable_settings_used=False
    for label,p in paths.items():
        if not ordinary(p):continue
        # Never follow a linked parent or read outside the disposable run.
        try:
            resolved=p.resolve(strict=True);resolved.relative_to(root.resolve(strict=True))
            identity=os.path.normcase(str(resolved))
            if identity in seen:continue
            seen.add(identity)
            with p.open("rb") as f:
                size=p.stat().st_size;sizes[label]=size
                # Keep both startup and recent diagnostics for long logs.
                raw=f.read(min(size,2*1024*1024))
                if size>2*1024*1024:
                    f.seek(max(2*1024*1024,size-2*1024*1024));raw+=b"\n"+f.read(2*1024*1024)
        except (OSError,ValueError):continue
        chunks.append(raw.lower())
        # Selected bounded diagnostic lines, no raw logs or user data.
        lines=raw.decode("utf8","replace").splitlines()
        if label=="engine":native_frames=safe_native_frames(lines)
        if label=="profile0":
            property_tail=settings_property_names(lines)
            portable_settings_used=any("using" in x.lower() and "settings.ini" in x.lower() and "portableappdata" in x.lower() for x in lines)
        for i,line in enumerate(lines):
            # DFU LogHandler may write UnityEngine.UnityException without
            # the [Exception] prefix. Count real exception headers either way.
            if re.search(r"^\s*\[Exception\]|\b(?:[\w]+\.)*[\w]*Exception\s*:",line,re.I):
                exception_count+=1
                if len(stacks)<6:
                    block=[v.replace(str(root),"<qa-root>")[:300] for v in lines[i:i+10]]
                    if block not in stacks:stacks.append(block)
            if re.search(r"arena2|settings\.ini|exception|error|initialize engine|graphics device|hud pushed|content readers|game scene|renderer:",line,re.I):
                clean=line.replace(str(root),"<qa-root>")[:240]
                hints.append(label+": "+clean)
    raw=b"\n".join(chunks)
    fatal_markers=(b"could not find arena2 path",b"failed to initialize graphics",
                   b"failed to create graphics device",b"dllnotfoundexception",
                   b"could not load native texture",b"unhandled exception",
                   b"not configured correctly to allow getpixels")
    return {"arena2_validated":b"found valid arena2 path at" in raw or b"arena2 path validated." in raw,
            "content_reader":b"setting up content readers with arena2 path" in raw,
            "hud_initialized":b"hud pushed to stack." in raw,
            "engine_initialized":b"initialize engine version" in raw,
            "fatal":any(x in raw for x in fatal_markers),
            "texture_read_error":b"not configured correctly to allow getpixels" in raw,
            "exceptions":exception_count,"exception_stacks":stacks,
            "native_stack_symbols":native_frames,"last_diagnostic_properties":property_tail,
            "portable_settings_used":portable_settings_used,
            "log_bytes":sizes,"log_hints":hints[-16:]}

def ready(report):
    return all(report[k] for k in ("arena2_validated","content_reader","hud_initialized"))

def launch(player,root,profiles,mode):
    from visual_probe import clean_environment,linux_window,win_window,frame
    platform,_=MODES[mode]
    lookup=win_window if platform=="windows" else linux_window
    log=root/"unity-engine.log"
    paths=log_paths(player,root,profiles)
    args=[str(player),"-screen-width","960","-screen-height","720","-screen-fullscreen","0",
          "-popupwindow","-logFile",str(log)]
    args+=["-force-d3d11","-force-driver-type-warp"] if platform=="windows" else ["-force-glcore"]
    env=clean_environment(platform,root)
    if platform=="windows" and mode!="windows-warp":
        env=system_environment(os.environ)
    elif platform=="windows":
        home=root/"home";home.mkdir(exist_ok=True)
        for key,sub in (("APPDATA","AppData/Roaming"),("LOCALAPPDATA","AppData/Local")):
            target=home/sub;target.mkdir(parents=True,exist_ok=True);env[key]=str(target)
        env["USERPROFILE"]=str(home);env["HOME"]=str(home)
    with (root/"stdout.log").open("wb") as stdout:
        proc=subprocess.Popen(args,cwd=player.parent,env=env,stdout=stdout,stderr=subprocess.STDOUT)
        report={};image=None;ready_image=None;polls=windows=frames=0
        last_frame=0;ready_at=None;ready_frames=0
        try:
            deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                report=signals(paths,root);polls+=1
                if proc.poll() is not None:break
                now=time.monotonic()
                if ready(report) and ready_at is None:ready_at=now
                win=lookup(proc.pid)
                if win:
                    windows+=1
                    if now-last_frame>=4:
                        last_frame=now
                        try:
                            image=frame(win[1],platform);frames+=1
                            if ready_at is not None and now-ready_at>=5 and not report["fatal"] and report["exceptions"]==0:
                                ready_frames+=1;ready_image=image
                                if ready_frames>=2:break
                        except (OSError,RuntimeError):pass
                # Do not stop on a transient missing-path message before we have
                # a window; the final pass still requires no fatal signal.
                if report["fatal"] and image is not None:break
                time.sleep(.5)
            report=signals(paths,root)
            report.update({"window_polls":polls,"window_seen":windows,
                           "graphic_frames":frames,"owned_graphical_window":image is not None,
                           "ready_graphical_window":ready_frames>=2,"ready_frames":ready_frames,
                           "process_alive":proc.poll() is None,
                           "process_exit":proc.poll(),"process_exit_hex":exit_code_hex(proc.poll()),
                           "frame_sha256":hashlib.sha256(image.tobytes()).hexdigest() if image is not None else None,
                           "frame_size":list(image.size) if image is not None else None})
            return report
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)

def main():
    a=argparse.ArgumentParser();a.add_argument("--out",required=True,type=Path);a.add_argument("--mode",required=True,choices=MODES);v=a.parse_args()
    platform,accelerate=MODES[v.mode]
    if (os.name=="nt")!=(platform=="windows"):raise RuntimeError("platform mismatch")
    with tempfile.TemporaryDirectory(prefix="unity-r23-real-start-") as d:
        root=Path(d);archive=root/"classic.zip";assets=root/"classic"
        acquire_data(archive);data=extract(archive,assets)
        print("UNITY_R23_CLASSIC_DATA "+json.dumps(data,sort_keys=True),flush=True)
        player,menu=acquire_mode(v.mode,root)
        if platform=="windows":
            from player import pe
            expected="x86" if v.mode=="windows-x86" else "x64"
            if pe(player)!=expected:raise ValueError("publisher-player-architecture")
        assembly=inside(player.parent,"DaggerfallUnity_Data/Managed/Assembly-CSharp.dll")
        gamefiles,inventory=stage_data(player,assets)
        print("UNITY_R23_NATIVE_DATA "+json.dumps(inventory,sort_keys=True),flush=True)
        before={p:digest(p) for p in (player,menu,assembly)}
        before.update({p:digest(p) for p in (gamefiles/"ARENA2").iterdir() if ordinary(p)})
        profiles=settings(player,gamefiles,root,v.mode)
        result=launch(player,root,profiles,v.mode)
        unchanged=all(ordinary(p) and digest(p)==h for p,h in before.items())
        passed=unchanged and not result["fatal"] and result["exceptions"]==0 and result["process_alive"] and result["ready_graphical_window"] and ready(result)
        if platform=="windows" and not result["portable_settings_used"]:passed=False
        report={"schema":"unity-r23-native-start-fix4-v1","mode":v.mode,"accelerated_ui_copy":accelerate,**result,**inventory,"data_archive_sha256":data["archive_sha256"],
                "publisher_files_unchanged":unchanged,"pass":passed,"gameplay_certified":False,
                "tutorial_rendered":False,"native_translation_certified":False}
        v.out.write_text(json.dumps(report,indent=2),encoding="utf8")
        print("UNITY_R23_NATIVE_START "+json.dumps(report,sort_keys=True),flush=True)
        if not passed:raise RuntimeError("UNITY_R23_NATIVE_START_HOLD")

if __name__=="__main__":main()
