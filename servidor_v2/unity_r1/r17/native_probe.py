"""R17 visual startup detector, independent of optional publisher log messages.
Only execute a hash-pinned, publicly released player in a disposable runner
with no archival/account credentials. Every label changes in isolation.
"""
import argparse,ctypes,json,os,re,shutil,subprocess,sys,tempfile,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r16"))
from visual_probe import acquire,clean_environment,win_window,linux_window,frame
from menu_table import apply,KEYS
from player import digest,ordinary
from compare_pixels import comparison,save_evidence,diff,validate_pair
import numpy as np

def log_signals(path):
    try:
        with path.open("rb") as f:
            f.seek(max(0,path.stat().st_size-2*1024*1024))
            raw=f.read()
    except OSError:raw=b""
    lower=raw.lower()
    return {"log_present":path.is_file(),"log_bytes":path.stat().st_size if path.is_file() else 0,
        "menu_log":b"textmanager read text database table mainmenu" in lower,
        "engine_initialized":b"initialize engine version" in lower,
        "graphics_error":any(x in lower for x in (b"failed to initialize graphics",b"failed to create graphics device",b"no graphics device",b"unable to initialize the graphics")),
        "missing_native_library":b"dllnotfoundexception" in lower,
        "managed_exception":b"exception:" in lower}

def diagnostics(phase,counts,log,process):
    print("UNITY_R17_STARTUP_DIAGNOSTIC "+json.dumps({"phase":phase,**counts,**log_signals(log),
        "process_exit":process.poll()},sort_keys=True),flush=True)

def reset_portable(player):
    marker=player.parent/"Portable.txt";data=player.parent/"PortableAppData"
    if marker.exists() or marker.is_symlink():
        if not ordinary(marker):raise ValueError("portable-marker")
    else:marker.write_bytes(b"")
    if data.exists() or data.is_symlink():
        if not ordinary(data,True):raise ValueError("portable-profile")
        shutil.rmtree(data)
    # Fresh setup screen for each run. Do not use global saves/settings.

def launch_capture(platform,player,root,phase):
    reset_portable(player)
    log=root/(phase+".log")
    env=clean_environment(platform,root)
    args=[str(player),"-screen-width","960","-screen-height","720","-screen-fullscreen","0","-popupwindow","-logFile",str(log)]
    if platform=="windows":
        # Unity 2019 documented WARP option: software Direct3D, no hardware GPU required.
        args+=["-force-d3d11","-force-driver-type-warp"]
    else:args+=["-force-glcore"]
    with (root/(phase+".stdout")).open("wb") as stdout:
        process=subprocess.Popen(args,cwd=player.parent,env=env,stdout=stdout,stderr=subprocess.STDOUT)
        counts={"window_polls":0,"window_seen":0,"graphic_frames":0,"stable_pairs":0}
        hwnd=None;result=None
        try:
            deadline=time.monotonic()+100
            first_window=None
            prev=None
            while time.monotonic()<deadline:
                if process.poll() is not None:raise RuntimeError("UNITY_R17_PLAYER_EXITED")
                counts["window_polls"]+=1
                window=(win_window if platform=="windows" else linux_window)(process.pid)
                if not window:
                    time.sleep(.5);continue
                hwnd,bounds=window;counts["window_seen"]+=1
                if first_window is None:first_window=time.monotonic()
                # Don't capture startup splash before the actual setup has settled.
                if time.monotonic()-first_window<9:time.sleep(.5);continue
                try:current=frame(bounds,platform)
                except (OSError,RuntimeError):
                    time.sleep(.5);continue
                counts["graphic_frames"]+=1
                if prev is not None and prev.size==current.size and float(np.mean(diff(prev,current)<=10))>=.985:
                    counts["stable_pairs"]+=1
                    result=[prev,current];break
                prev=current;time.sleep(1)
            if result is None:
                if not counts["window_seen"]:raise RuntimeError("UNITY_R17_NO_OWNED_WINDOW")
                if not counts["graphic_frames"]:raise RuntimeError("UNITY_R17_NO_GRAPHIC_FRAME")
                raise RuntimeError("UNITY_R17_NO_STABLE_FRAME")
            return result
        finally:
            diagnostics(phase,counts,log,process)
            if process.poll() is None:
                if platform=="windows" and hwnd:
                    from ctypes import wintypes as w
                    u=ctypes.WinDLL("user32");u.PostMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]
                    u.PostMessageW(hwnd,0x10,0,0)
                else:process.terminate()
                try:process.wait(timeout=15)
                except subprocess.TimeoutExpired:process.kill();process.wait(timeout=10)

def main():
    p=argparse.ArgumentParser();p.add_argument("--platform",required=True,choices=("windows","linux"));p.add_argument("--plan",required=True,type=Path);p.add_argument("--output",required=True,type=Path);a=p.parse_args()
    if (os.name=="nt")!=(a.platform=="windows"):raise RuntimeError("platform")
    plan=json.loads(a.plan.read_text(encoding="utf8"))
    a.output.mkdir()
    with tempfile.TemporaryDirectory(prefix="unity-r17-native-") as d:
        root=Path(d);player,menu=acquire(a.platform,root)
        original=menu.read_bytes()
        # Validate all selected answers before the original player starts.
        variants={k:apply(original,plan,(k,)) for k in KEYS}
        before_hash=digest(player);assembly=player.parent/"DaggerfallUnity_Data/Managed/Assembly-CSharp.dll";assembly_hash=digest(assembly)
        baseline=launch_capture(a.platform,player,root,"original")
        translated={}
        try:
            for key in KEYS:
                menu.write_bytes(variants[key])
                translated[key]=launch_capture(a.platform,player,root,key)
        finally:menu.write_bytes(original)
        restored=launch_capture(a.platform,player,root,"restored")
        if menu.read_bytes()!=original or digest(player)!=before_hash or digest(assembly)!=assembly_hash:raise RuntimeError("UNITY_R17_ORIGINAL_CHANGED")
        evidence={};panels={}
        for key in KEYS:
            panel,report=comparison(baseline,translated[key],restored,key)
            panels[key]=panel;evidence[key]=report
        validate_pair(evidence)
        for key in KEYS:evidence[key]=save_evidence(a.output,key,panels[key],evidence[key])
        result={"schema":"ia-unity-r17-native-causal-diff-v1","platform":a.platform,"unity":"2019.4.40f1","backend":"mono",
            "labels":evidence,"actual_player_executed":True,"pixel_change_confirmed":True,"originals_restored":True,
            "glyph_identity_review_required":True,"full_game_certified":False}
        (a.output/"result.json").write_text(json.dumps(result,indent=2),encoding="utf8")
        print("UNITY_R17_NATIVE_PIXELS_PASS "+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
