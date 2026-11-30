"""R23 Fix1: actual publisher player + public ARENA2, isolated startup QA.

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
from classic_data import acquire as acquire_data,extract,REQUIRED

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
    if not REQUIRED.issubset(names):raise ValueError("required-data")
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

def settings(player,assets,root):
    """Both known profile routes are confined to this run's disposable paths."""
    if not ordinary(player.parent,True) or not ordinary(assets/"ARENA2",True):
        raise ValueError("native-input")
    marker=player.parent/"Portable.txt"
    profile=player.parent/"PortableAppdata"
    normal=root/"home/.config/unity3d/Daggerfall Workshop/Daggerfall Unity"
    if any(p.exists() or p.is_symlink() for p in (marker,profile,normal)):
        raise ValueError("not-fresh-profile")
    path=str(assets.resolve(strict=True))
    if any(c in path for c in "\r\n;#="):raise ValueError("asset-path")
    config=(
        "[Daggerfall]\nMyDaggerfallPath="+path+"\n"
        "[Video]\nResolutionWidth=960\nResolutionHeight=720\nFullscreen=False\n"
        "RunInBackground=True\nVSync=False\nQualityLevel=0\nRetroRenderingMode=0\n"
        "[GUI]\nShowOptionsAtStart=False\nHideLoginName=True\nSDFFontRendering=True\n"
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
    chunks=[];sizes={};hints=[]
    for label,p in paths.items():
        if not ordinary(p):continue
        # Never follow a linked parent or read outside the disposable run.
        try:
            p.resolve(strict=True).relative_to(root.resolve(strict=True))
            with p.open("rb") as f:
                size=p.stat().st_size;sizes[label]=size
                # Keep both startup and recent diagnostics for long logs.
                raw=f.read(min(size,2*1024*1024))
                if size>2*1024*1024:
                    f.seek(max(2*1024*1024,size-2*1024*1024));raw+=b"\n"+f.read(2*1024*1024)
        except (OSError,ValueError):continue
        chunks.append(raw.lower())
        # Selected bounded diagnostic lines, no raw logs or user data.
        for line in raw.decode("utf8","replace").splitlines():
            if re.search(r"arena2|settings\.ini|exception|error|initialize engine|graphics device|hud pushed|content readers|game scene",line,re.I):
                clean=line.replace(str(root),"<qa-root>")[:240]
                hints.append(label+": "+clean)
    raw=b"\n".join(chunks)
    fatal_markers=(b"could not find arena2 path",b"failed to initialize graphics",
                   b"failed to create graphics device",b"dllnotfoundexception",
                   b"could not load native texture",b"unhandled exception")
    return {"arena2_validated":b"found valid arena2 path at" in raw or b"arena2 path validated." in raw,
            "content_reader":b"setting up content readers with arena2 path" in raw,
            "hud_initialized":b"hud pushed to stack." in raw,
            "engine_initialized":b"initialize engine version" in raw,
            "fatal":any(x in raw for x in fatal_markers),
            "exceptions":raw.count(b"[exception]"),
            "log_bytes":sizes,"log_hints":hints[-16:]}

def ready(report):
    return all(report[k] for k in ("arena2_validated","content_reader","hud_initialized"))

def launch(player,root,profiles):
    from visual_probe import clean_environment,linux_window,frame
    log=root/"unity-engine.log"
    paths=log_paths(player,root,profiles)
    args=[str(player),"-screen-width","960","-screen-height","720","-screen-fullscreen","0",
          "-popupwindow","-force-glcore","-logFile",str(log)]
    env=clean_environment("linux",root)
    with (root/"stdout.log").open("wb") as stdout:
        proc=subprocess.Popen(args,cwd=player.parent,env=env,stdout=stdout,stderr=subprocess.STDOUT)
        report={};image=None;ready_image=None;polls=windows=frames=0
        last_frame=0;ready_at=None
        try:
            deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                report=signals(paths,root);polls+=1
                if proc.poll() is not None:break
                now=time.monotonic()
                if ready(report) and ready_at is None:ready_at=now
                win=linux_window(proc.pid)
                if win:
                    windows+=1
                    if now-last_frame>=4:
                        last_frame=now
                        try:
                            image=frame(win[1],"linux");frames+=1
                            if ready_at is not None and now-ready_at>=5:
                                ready_image=image;break
                        except (OSError,RuntimeError):pass
                # Do not stop on a transient missing-path message before we have
                # a window; the final pass still requires no fatal signal.
                if report["fatal"] and image is not None:break
                time.sleep(.5)
            report=signals(paths,root)
            report.update({"window_polls":polls,"window_seen":windows,
                           "graphic_frames":frames,"owned_graphical_window":image is not None,
                           "ready_graphical_window":ready_image is not None,
                           "process_alive":proc.poll() is None,
                           "process_exit":proc.poll(),
                           "frame_sha256":hashlib.sha256(image.tobytes()).hexdigest() if image is not None else None,
                           "frame_size":list(image.size) if image is not None else None})
            return report
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)

def main():
    from visual_probe import acquire as acquire_player
    a=argparse.ArgumentParser();a.add_argument("--out",required=True,type=Path);v=a.parse_args()
    if sys.platform!="linux":raise RuntimeError("isolated Linux only")
    with tempfile.TemporaryDirectory(prefix="unity-r23-real-start-") as d:
        root=Path(d);archive=root/"classic.zip";assets=root/"classic"
        acquire_data(archive);data=extract(archive,assets)
        print("UNITY_R23_CLASSIC_DATA "+json.dumps(data,sort_keys=True),flush=True)
        player,menu=acquire_player("linux",root)
        assembly=inside(player.parent,"DaggerfallUnity_Data/Managed/Assembly-CSharp.dll")
        gamefiles,inventory=stage_data(player,assets)
        print("UNITY_R23_NATIVE_DATA "+json.dumps(inventory,sort_keys=True),flush=True)
        before={p:digest(p) for p in (player,menu,assembly)}
        before.update({p:digest(p) for p in (gamefiles/"ARENA2").iterdir() if ordinary(p)})
        profiles=settings(player,gamefiles,root)
        result=launch(player,root,profiles)
        unchanged=all(ordinary(p) and digest(p)==h for p,h in before.items())
        passed=unchanged and not result["fatal"] and result["exceptions"]==0 and result["process_alive"] and result["ready_graphical_window"] and ready(result)
        report={"schema":"unity-r23-native-start-fix1-v1",**result,**inventory,"data_archive_sha256":data["archive_sha256"],
                "publisher_files_unchanged":unchanged,"pass":passed,"gameplay_certified":False,
                "tutorial_rendered":False,"native_translation_certified":False}
        v.out.write_text(json.dumps(report,indent=2),encoding="utf8")
        print("UNITY_R23_NATIVE_START "+json.dumps(report,sort_keys=True),flush=True)
        if not passed:raise RuntimeError("UNITY_R23_NATIVE_START_HOLD")

if __name__=="__main__":main()
