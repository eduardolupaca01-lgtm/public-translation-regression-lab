"""R23: run the actual hash-pinned DFU player with the classic data prerequisite.
CI-only portable settings, native content-reader and HUD logs, real window.
No game-code edits, mods, model credentials, archive binaries or classic-data
publication. Start-menu reachability is not tutorial rendering or gameplay.
"""
import argparse,hashlib,json,os,subprocess,sys,tempfile,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r8","r16","r21_data"):
    sys.path.insert(0,str(HERE.parent/part))
from player import digest,ordinary,inside
from classic_data import acquire as acquire_data,extract
from visual_probe import acquire as acquire_player,clean_environment,linux_window,frame

def settings(player,assets):
    """Only write an exclusive portable profile in a disposable extracted player."""
    root=player.parent
    if not ordinary(root,True) or not ordinary(assets/"ARENA2",True):raise ValueError("native-input")
    marker=root/"Portable.txt";profile=root/"PortableAppdata"
    if marker.exists() or marker.is_symlink() or profile.exists() or profile.is_symlink():
        raise ValueError("not-fresh-portable")
    marker.touch(exist_ok=False);profile.mkdir()
    # SettingsManager supplies defaults for absent keys. Use the actual public
    # configuration names from the pinned publisher version.
    relative=Path(os.path.relpath(assets,root)).as_posix()
    if any(c in relative for c in "\r\n;#="):raise ValueError("asset-path")
    config=(
        "[Daggerfall]\nMyDaggerfallPath = "+relative+"\n"
        "[Video]\nResolutionWidth = 960\nResolutionHeight = 720\nFullscreen = False\n"
        "RunInBackground = True\nVSync = False\nQualityLevel = 0\nRetroRenderingMode = 0\n"
        "[GUI]\nShowOptionsAtStart = False\nHideLoginName = True\nSDFFontRendering = True\n"
        "[ChildGuard]\nPlayerNudity = False\n"
        "[Enhancements]\nLypyL_ModSystem = False\nAssetInjection = False\n"
    )
    with (profile/"settings.ini").open("x",encoding="utf8",newline="\n") as f:f.write(config)
    return profile

def signals(profile,log):
    # The publisher's portable log handler writes its own Player.log; read both
    # native log routes because the engine command-line log can be incomplete.
    chunks=[]
    for p in (profile/"Player.log",log):
        if ordinary(p):
            with p.open("rb") as f:
                f.seek(max(0,p.stat().st_size-4*1024*1024));chunks.append(f.read().lower())
    raw=b"\n".join(chunks)
    return {"arena2_validated":b"found valid arena2 path at" in raw or b"arena2 path validated." in raw,
            "content_reader":b"setting up content readers with arena2 path" in raw,
            "hud_initialized":b"hud pushed to stack." in raw,
            "fatal":any(x in raw for x in (b"could not find arena2 path",b"failed to initialize graphics",b"failed to create graphics device",b"dllnotfoundexception",b"could not load native texture")),
            "exceptions":raw.count(b"[exception]")}

def launch(player,root,profile):
    log=root/"unity-engine.log"
    args=[str(player),"-screen-width","960","-screen-height","720","-screen-fullscreen","0",
          "-popupwindow","-force-glcore","-logFile",str(log)]
    env=clean_environment("linux",root)
    # Logs may be large and include disposable paths, never upload raw logs.
    with (root/"stdout.log").open("wb") as stdout:
        proc=subprocess.Popen(args,cwd=player.parent,env=env,stdout=stdout,stderr=subprocess.STDOUT)
        report={};image=None
        try:
            deadline=time.monotonic()+150;first=None
            while time.monotonic()<deadline:
                report=signals(profile,log)
                if proc.poll() is not None or report["fatal"]:break
                if all(report[k] for k in ("arena2_validated","content_reader","hud_initialized")):
                    win=linux_window(proc.pid)
                    if win:
                        if first is None:first=time.monotonic()
                        # Ignore transitional frames while the native UI loads.
                        if time.monotonic()-first>=5:
                            try:image=frame(win[1],"linux");break
                            except (OSError,RuntimeError):pass
                time.sleep(.5)
            report["owned_graphical_window"]=image is not None
            report["process_alive"]=proc.poll() is None
            report["frame_sha256"]=hashlib.sha256(image.tobytes()).hexdigest() if image is not None else None
            report["frame_size"]=list(image.size) if image is not None else None
            return report
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)

def main():
    a=argparse.ArgumentParser();a.add_argument("--out",required=True,type=Path);v=a.parse_args()
    if sys.platform!="linux":raise RuntimeError("isolated Linux only")
    with tempfile.TemporaryDirectory(prefix="unity-r23-real-start-") as d:
        root=Path(d);archive=root/"classic.zip";assets=root/"classic"
        acquire_data(archive);data=extract(archive,assets)
        print("UNITY_R23_CLASSIC_DATA "+json.dumps(data,sort_keys=True),flush=True)
        # This function verifies the exact publisher Linux release SHA and
        # extracts into a new isolated directory. No classic archive binary runs.
        player,menu=acquire_player("linux",root)
        assembly=inside(player.parent,"DaggerfallUnity_Data/Managed/Assembly-CSharp.dll")
        before={str(p):digest(p) for p in (player,menu,assembly)}
        profile=settings(player,assets)
        result=launch(player,root,profile)
        unchanged=all(digest(Path(p))==h for p,h in before.items())
        passed=unchanged and not result["fatal"] and result["exceptions"]==0 and result["process_alive"] and result["owned_graphical_window"] and all(result[k] for k in ("arena2_validated","content_reader","hud_initialized"))
        report={"schema":"unity-r23-native-start-v1",**result,"data_files":data["data_files"],"publisher_files_unchanged":unchanged,"pass":passed,
                "gameplay_certified":False,"tutorial_rendered":False,"native_translation_certified":False}
        v.out.write_text(json.dumps(report,indent=2),encoding="utf8")
        print("UNITY_R23_NATIVE_START "+json.dumps(report,sort_keys=True),flush=True)
        if not passed:raise RuntimeError("UNITY_R23_NATIVE_START_HOLD")

if __name__=="__main__":main()
