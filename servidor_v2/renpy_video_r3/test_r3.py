import argparse,hashlib,json,os,shutil,subprocess,tempfile,time,unittest
from pathlib import Path
import cv2,numpy as np
from natural import repair,glyph_core,grow,run,SCHEMA,SIDE,HOOK,R1
from prepare import atomic,sha,stamp
from unittest.mock import patch
from projection_r3 import load,select

def fixture(root):
    game=root/"game";game.mkdir();base=root/"IA Traductora RenPy";base.mkdir();(base/"owner-v1.json").write_text("{}")
    clip=game/"clip.webm"
    # Two real hardcoded subtitles, separated by clean frames.
    vf=("drawtext=fontcolor=white:bordercolor=black:borderw=2:fontsize=32:text='Welcome home':x=(w-tw)/2:y=h-th-18:enable='gte(t,0.4)*lt(t,1.4)',"
        "drawtext=fontcolor=white:bordercolor=black:borderw=2:fontsize=32:text='See you tomorrow':x=(w-tw)/2:y=h-th-18:enable='gte(t,1.9)*lt(t,2.9)'")
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=0x20364a:s=960x540:r=24:d=4","-f","lavfi","-i","sine=frequency=440:sample_rate=44100:duration=4","-vf",vf,"-c:v","libvpx-vp9","-lossless","1","-c:a","libvorbis","-shortest",str(clip)],check=True,timeout=90)
    digest=sha(clip)
    cues=[{"start":.4,"end":1.4,"rect":[.30,.88,.70,.98],"source":"Welcome home","target":"Bienvenido a casa."},{"start":1.9,"end":2.9,"rect":[.25,.88,.75,.98],"source":"See you tomorrow","target":"Hasta mañana."}]
    rec={"sha256":digest,"container":"clip.webm","stamp":stamp(clip),"duration":4.01,"width":960,"height":540,"cues":cues}
    args=argparse.Namespace(root=str(root),limit=3,all=False,match="",backend="temporal",fps=4,top=.86,lang="en",escalate=None)
    def fixture_record(*a):
        return rec,{"origin":"fixture","recognized":2,"translated":2,"rejected":0,"uncertain":0}
    with patch("natural.Fresh.record",fixture_record):code=run(args)
    report=json.loads((root/SIDE/"report-r3.json").read_text("utf8"))
    assert code==0,report
    record=load(root)["clip.webm"];v=record[0]
    assert len(v["cues"])==2,report
    assert sha(clip)==digest
    assert select(record,0) is None and select(record,1.6) is None
    assert select(record,.8)[1]["target"]=="Bienvenido a casa."
    assert select(record,2.4)[1]["target"]=="Hasta mañana."
    for c in v["cues"]:
        for i in range(c["first"],c["last"]):
            p=game/HOOK/"patches"/v["folder"]/f"{i:06d}.png"
            im=cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),cv2.IMREAD_UNCHANGED)
            assert im.shape==(v["roi"][3],v["roi"][2],4)
            alpha=im[:,:,3];assert 0<np.count_nonzero(alpha)<.35*alpha.size
            assert np.all(im[:,:,:3][alpha==0]==0)
    # Reuse the R3 patch catalog, not R1. Fail if rendering is attempted again.
    with patch("natural.Fresh.record",fixture_record), patch("natural.process_clip",side_effect=AssertionError("Cache hit should not reconstruct")):
        code=run(args)
    cached=json.loads((root/SIDE/"report-r3.json").read_text("utf8"))
    assert code==0 and cached["videos"]["clip.webm"]["status"]=="cached",cached
    assert load(root)["clip.webm"]==record
    assert not (root/R1).exists() and not (game/"ia_servidor_video_r1").exists()
    assert sha(clip)==digest
    return clip,digest,record

class Contracts(unittest.TestCase):
    def test_temporal_exact(self):
        h,w=72,280
        yy,xx=np.mgrid[:h,:w]
        clean=np.stack([45+xx%12,60+yy%15,75+xx%17],axis=2).astype(np.uint8)
        im=clean.copy()
        cv2.putText(im,"Hello",(50,45),cv2.FONT_HERSHEY_SIMPLEX,1,(0,0,0),5,cv2.LINE_AA)
        cv2.putText(im,"Hello",(50,45),cv2.FONT_HERSHEY_SIMPLEX,1,(255,255,255),2,cv2.LINE_AA)
        truth=np.any(im!=clean,axis=2)
        core=glyph_core(im,(30,12,220,62));mask=grow(core,4)
        self.assertGreater((truth&(mask>0)).sum()/truth.sum(),.90)
        restored,a,b=repair(im,mask,[(clean,np.zeros((h,w),np.uint8))])
        self.assertGreater(a,0)
        self.assertTrue(np.array_equal(restored[mask==0],im[mask==0]))
        self.assertLess(np.abs(restored[mask>0].astype(float)-clean[mask>0]).mean(),2.5)
    def test_no_large_hole(self):
        im=np.zeros((100,200,3),np.uint8);mask=np.zeros(im.shape[:2],np.uint8);mask[20:80,30:170]=1
        with self.assertRaises(ValueError):repair(im,mask,[])
    def test_reject_r1_without_touching_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"game").mkdir();old=root/R1;old.mkdir()
            p=old/"subtitles.json";p.write_bytes(b"independent original")
            with self.assertRaisesRegex(ValueError,"PRUEBA LIMPIA"):
                run(argparse.Namespace(root=str(root)))
            self.assertEqual(p.read_bytes(),b"independent original")
            self.assertFalse((root/SIDE).exists())
    def test_real_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);clip,digest,record=fixture(root)
            clip.write_bytes(b"changed");self.assertEqual(load(root),{})

SCRIPT=r'''
define config.name = "IA Video R3 QA"
define config.save_directory = "IA_VIDEO_R3_NATIVE_QA"
define config.screen_width = 960
define config.screen_height = 540
init 997 python hide:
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
            mod=sys.modules["_ia_renpy_video_r3"]
            assert getattr(renpy.display.video.Movie.render,"_ia_video_r3",False)
            deadline=time.monotonic()+25
            while time.monotonic()<deadline and not (len(mod.STATS["starts"])==2 and mod.STATS["gap"]>0):
                renpy.pause(.12,hard=True)
            assert len(mod.STATS["starts"])==2,repr(mod.STATS)
            assert mod.STATS["gap"]>0 and mod.STATS["errors"]==0,repr(mod.STATS)
            assert "_ia_renpy_video_r1" not in sys.modules,"Unexpected R1 module"
            paints=mod.STATS["painted"]
            renpy.hide("qa_movie")
            renpy.pause(.4,hard=True)
            assert mod.STATS["painted"]==paints,"Stale patch"
            with open(os.path.join(config.basedir,"native-r3-ok.json"),"w") as f:
                json.dump({"painted":paints,"starts":sorted(mod.STATS["starts"]),"gaps":mod.STATS["gap"]},f)
        except Exception:
            with open(os.path.join(config.basedir,"native-r3-error.txt"),"w") as f:
                f.write(traceback.format_exc())
    $ renpy.quit()
    return
'''
def native(sdk,client):
    exe=sdk/"renpy.exe"
    with tempfile.TemporaryDirectory(prefix="ia-r3-native-",ignore_cleanup_errors=True) as tmp:
        root=Path(tmp);clip,digest,_=fixture(root)
        shutil.copyfile(client,root/"fixture_client.py")
        (root/"game"/"script.rpy").write_text(SCRIPT,encoding="utf8")
        env=os.environ.copy();env.update(RENPY_DISABLE_JOYSTICK="1",RENPY_SKIP_MAIN_MENU="1",SDL_AUDIODRIVER="dummy")
        proc=subprocess.Popen([str(exe),str(root)],cwd=str(exe.parent),env=env)
        try:
            deadline=time.monotonic()+110
            while time.monotonic()<deadline:
                for name in ("native-r3-error.txt","traceback.txt","errors.txt"):
                    p=root/name
                    if p.is_file():raise RuntimeError(p.read_text("utf8",errors="replace"))
                p=root/"native-r3-ok.json"
                if p.is_file():
                    assert sha(clip)==digest
                    print("RENPY_R3_NATIVE_PASS",p.read_text("utf8"),flush=True);return
                if proc.poll() is not None:raise RuntimeError("RenPy exited without receipt")
                time.sleep(.25)
            raise RuntimeError("Native R3 timed out")
        finally:
            if proc.poll() is None:
                subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True);proc.wait(timeout=15)
if __name__=="__main__":
    import sys
    if "--sdk-root" in sys.argv:
        p=argparse.ArgumentParser();p.add_argument("--sdk-root",type=Path,required=True);p.add_argument("--client",type=Path,required=True)
        a=p.parse_args();native(a.sdk_root,a.client)
    else:unittest.main()
