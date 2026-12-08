"""Actual Ren'Py 8.5.3 native movie and native text composition. Synthetic only."""
import argparse, hashlib, json, os, shutil, subprocess, tempfile, time
from pathlib import Path
from prepare import install, atomic, SCHEMA, sha
SCRIPT=r'''
define config.name = "IA Video R1 QA"
define config.save_directory = "IA_VIDEO_R1_NATIVE_QA"
define config.screen_width = 960
define config.screen_height = 540
init 998 python hide:
    import sys, types, os, renpy
    _module=types.ModuleType("_ia_servidor_renpy_r1")
    _path=os.path.join(renpy.config.basedir,"fixture_client.py")
    with open(_path,"rb") as _f:
        exec(compile(_f.read(),_path,"exec"),_module.__dict__)
    sys.modules[_module.__name__]=_module
image qa_movie = Movie(play="clip.webm",loop=True)
label main_menu:
    return
label start:
    show qa_movie
    python:
        import sys, time, os, traceback, json
        try:
            mod=sys.modules["_ia_renpy_video_r1"]
            assert getattr(renpy.display.video.Movie.render,"_ia_video_r1",False)
            deadline=time.monotonic()+20
            while time.monotonic()<deadline and not ({0.4,1.9}.issubset(mod.STATS["starts"]) and mod.STATS["gap"]>0):
                renpy.pause(.12,hard=True)
            assert {0.4,1.9}.issubset(mod.STATS["starts"]),repr(mod.STATS)
            assert mod.STATS["gap"]>0 and mod.STATS["errors"]==0,repr(mod.STATS)
            paints=mod.STATS["painted"]
            renpy.hide("qa_movie")
            renpy.pause(.4,hard=True)
            assert mod.STATS["painted"]==paints,"Stale movie subtitles"
            with open(os.path.join(config.basedir,"native-video-ok.json"),"w") as f:
                json.dump({"painted":paints,"starts":sorted(mod.STATS["starts"]),"gaps":mod.STATS["gap"]},f)
        except Exception:
            with open(os.path.join(config.basedir,"native-video-error.txt"),"w") as f:
                f.write(traceback.format_exc())
    $ renpy.quit()
    return
'''
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--sdk-root",type=Path,required=True);parser.add_argument("--client",type=Path,required=True)
    a=parser.parse_args()
    exe=a.sdk_root/"renpy.exe"
    if not exe.is_file():raise RuntimeError("Official SDK missing")
    with tempfile.TemporaryDirectory(prefix="ia-video-native-",ignore_cleanup_errors=True) as tmp:
        root=Path(tmp);game=root/"game";game.mkdir();side=root/"IA Traductora RenPy Video";side.mkdir()
        clip=game/"clip.webm"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=0x20364a:s=960x540:r=24:d=4","-f","lavfi","-i","sine=frequency=440:sample_rate=44100:duration=4","-vf","drawtext=fontcolor=white:fontsize=36:text='Welcome home':x=(w-tw)/2:y=h-th-16","-c:v","libvpx-vp9","-c:a","libvorbis","-shortest",str(clip)],check=True,timeout=90)
        original=sha(clip);s=clip.stat()
        cues=[{"start":.4,"end":1.4,"rect":[.2,.86,.8,.98],"target":"Bienvenido a casa."},{"start":1.9,"end":2.9,"rect":[.2,.86,.8,.98],"target":"Hasta mañana."}]
        atomic(side/"subtitles.json",{"schema":SCHEMA,"videos":{"clip.webm":{"sha256":original,"container":"clip.webm","stamp":[s.st_size,s.st_mtime_ns],"duration":4,"width":960,"height":540,"cues":cues}}})
        install(root,game,side)
        shutil.copyfile(a.client,root/"fixture_client.py")
        (game/"script.rpy").write_text(SCRIPT,encoding="utf8")
        env=os.environ.copy();env.update(RENPY_DISABLE_JOYSTICK="1",RENPY_SKIP_MAIN_MENU="1",SDL_AUDIODRIVER="dummy")
        proc=subprocess.Popen([str(exe),str(root)],cwd=str(exe.parent),env=env)
        try:
            deadline=time.monotonic()+100
            while time.monotonic()<deadline:
                for name in ("native-video-error.txt","traceback.txt","errors.txt"):
                    f=root/name
                    if f.is_file():raise RuntimeError(f.read_text(encoding="utf8",errors="replace"))
                ok=root/"native-video-ok.json"
                if ok.is_file():
                    receipt=json.loads(ok.read_text("utf8"));assert sha(clip)==original
                    print("RENPY_VIDEO_NATIVE_853_PASS",receipt,flush=True);return
                if proc.poll() is not None:raise RuntimeError("RenPy exited without receipt")
                time.sleep(.25)
            raise RuntimeError("Native video test timed out")
        finally:
            if proc.poll() is None:
                subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True)
                proc.wait(timeout=15)
if __name__=="__main__":main()
