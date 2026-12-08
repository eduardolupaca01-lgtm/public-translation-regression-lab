"""Neutral recursive fixture, real OCR and optional approved OPUS; no game data."""
import argparse,json,os,re,shutil,subprocess,tempfile,unittest
from pathlib import Path
from folder_video import run,inventory,acquire_lock,HERE,output_root
from prepare import sha,atomic
from direct_core import probe,geometry
class FakeTranslation:
    identity="fixture"
    def valid(self,text,out):return out=="Gracias por tu ayuda."
    def __call__(self,text):return "Gracias por tu ayuda."
def fixture(path,text=True):
    path.parent.mkdir(parents=True,exist_ok=True)
    vf="drawtext=fontcolor=white:bordercolor=black:borderw=2:fontsize=32:text='Thank you for your help.':x=(w-tw)/2:y=h-th-12:enable='gte(t,0.5)*lt(t,2.5)'"
    cmd=["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","color=c=0x20364a:s=960x540:r=24:d=3","-f","lavfi","-i","sine=frequency=440:sample_rate=44100:duration=3"]
    if text:cmd+=["-vf",vf]
    cmd+=["-c:v","libvpx-vp9","-lossless","1","-pix_fmt","yuv420p","-c:a","libvorbis","-shortest",str(path)]
    subprocess.run(cmd,check=True,timeout=90)
def args(root,models=None,scan_only=False,limit=0):
    return argparse.Namespace(folder=str(root),limit=limit,match="",lang="en",fps=6,top=.80,models=models,backend="fast",scan_only=scan_only)
def end_to_end(model_root=None):
    with tempfile.TemporaryDirectory(prefix="r3-folder-test-") as tmp:
        root=Path(tmp)/"gui";root.mkdir()
        one=root/"Cinematic Dialouge"/"A"/"Deep"/"same.webm";two=root/"B"/"Deep"/"same.webm";none=root/"animations"/"no_text.webm"
        fixture(one);two.parent.mkdir(parents=True);shutil.copyfile(one,two);fixture(none,False)
        before={p:sha(p) for p in (one,two,none)}
        out=output_root(root,"en")
        factory=None if model_root else FakeTranslation
        # Scan all first; no translator needed, no video output.
        assert run(args(root,model_root,scan_only=True),factory)==0
        scan=json.loads((out/"informe.json").read_text("utf8"))
        assert scan["total"]==3 and scan["with_text_detected"]==2,scan
        assert scan["counts"]=={"text_detected":2,"no_text_detected":1},scan
        assert not list((out/"Traducidos").rglob("*.webm"))
        code=run(args(root,model_root),factory)
        report=json.loads((out/"informe.json").read_text("utf8"))
        assert code==0,report
        assert report["counts"]=={"translated":2,"no_text_detected":1},report
        results={}
        for p,digest in before.items():
            assert sha(p)==digest
            row=report["videos"][p.relative_to(root).as_posix()]
            if p==none:continue
            dest=out/"Traducidos"/p.relative_to(root)
            assert dest.is_file() and row["width"]==960 and row["height"]==540 and row["fps"]=="24" and row["frames"]==72,row
            assert row["audio_packets_identical"] and row["above_roi_identical"] and row["dialogs"]==1 and row["max_pts_drift_ms"]<=2,row
            text=(out/"SRT"/(str(p.relative_to(root))+".srt")).read_text("utf8")
            assert re.search(r"gracias|agradec|ayuda",text,re.I),text
            assert sha(dest)==row["output_sha256"]
            results[dest]=sha(dest)
        assert not (out/"Traducidos"/none.relative_to(root)).exists()
        # Resume with locked file left on disk; no re-render.
        assert run(args(root,model_root),factory)==0
        assert all(sha(p)==h for p,h in results.items())
        # Scanning after translation does not invalidate the completed record.
        assert run(args(root,model_root,scan_only=True),factory)==0
        report=json.loads((out/"informe.json").read_text("utf8"))
        assert report["counts"]["translated"]==2
        print("R3_FOLDER_REAL_EXPORT_PASS",report["counts"],"OPUS_REAL" if model_root else "FIXTURE_TRANSLATION",flush=True)
class Contracts(unittest.TestCase):
    def test_recursive_real_ocr(self):end_to_end()
    def test_output_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"lock";one=acquire_lock(p)
            try:
                with self.assertRaises(ValueError):acquire_lock(p)
            finally:one.close()
            two=acquire_lock(p);two.close()
    def test_inventory_does_not_follow_output_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"nested").mkdir();(root/"nested"/"a.webm").touch()
            (root/"generated_R3_ES").mkdir();(root/"generated_R3_ES"/"a.webm").touch()
            result,_=inventory(root);self.assertEqual(len(result),1)
if __name__=="__main__":
    import sys
    if "--models" in sys.argv:
        p=argparse.ArgumentParser();p.add_argument("--models",required=True);end_to_end(p.parse_args().models)
    else:unittest.main()
