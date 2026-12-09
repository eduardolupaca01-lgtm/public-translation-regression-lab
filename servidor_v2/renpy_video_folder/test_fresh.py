"""Fresh OCR -> translation -> visible video, independent of old result folders."""
import argparse,json,re,shutil,subprocess,tempfile,unittest
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from folder_video import HERE
from fresh_preview import run,fresh_root
from prepare import sha

class Reference:
    def __init__(self,lang):self.lang=lang
    def __call__(self,source):
        if self.lang=="ja":
            assert "おはよう" in source,source
            return "Buenos días."
        assert "welcome" in source.casefold(),source
        return "Bienvenido a casa."
    def valid(self,s,t):return t in ("Buenos días.","Bienvenido a casa.")

def check(src,lang,models=None,seconds=2,old=False):
    with tempfile.TemporaryDirectory(prefix="r3-fresh-e2e-") as tmp:
        root=Path(tmp)/"Videos";root.mkdir();p=root/"clip"/src.name;p.parent.mkdir()
        shutil.copyfile(src,p);digest=sha(p)
        legacy=root.with_name("Videos_R3_FIX5_"+lang.upper()+"_ES")
        if old:
            legacy.mkdir();(legacy/"informe.json").write_text("SENTINEL-NOT-JSON",encoding="utf8")
        args=argparse.Namespace(folder=str(root),lang=lang,device="cpu",seconds=seconds,fps=4,models=models,match="")
        code=run(args,None if models else lambda:Reference(lang))
        trials=list(fresh_root(root,lang).glob("Muestra-*"));assert len(trials)==1,trials
        trial=trials[0];report=json.loads((trial/"informe.json").read_text("utf8"))
        assert code==0 and report["status"]=="sample_exported_for_review",report
        assert report["fresh_ocr"] and not report["prior_cache_used"] and report["rendered_cues"]>=1,report
        assert report["outside_alpha_margin_identical"] and report["changed_yuv_samples"]>0,report
        assert report["width"]==960 and report["height"]==540 and report["fps"]=="24",report
        assert report["frames"]==min(seconds*24,72),report
        assert sha(trial/report["output"])==report["output_sha256"] and sha(p)==digest
        assert (trial/"ocr-nuevo.json").is_file() and (trial/"subtitulos-nuevos.srt").is_file()
        srt=(trial/"subtitulos-nuevos.srt").read_text("utf8")
        if lang=="ja":assert re.search(r"buen|días|hola",srt,re.I),srt
        else:assert "Bienvenido" in srt,srt
        if old:assert (legacy/"informe.json").read_text("utf8")=="SENTINEL-NOT-JSON"
        else:assert not legacy.exists()
        print("R3_FIX54_TRACKED_VIDEO_PASS",lang,"OPUS_REAL" if models else "REFERENCE_TRANSLATION",report["rendered_cues"],report["frames"],flush=True)

class Fresh(unittest.TestCase):
    def test_center_color_preview_without_old_results(self):
        with tempfile.TemporaryDirectory(prefix="r3-color-") as tmp:
            p=Path(tmp)/"central.webm"
            vf="drawtext=fontcolor=yellow:bordercolor=black:borderw=2:fontsize=38:text='Welcome home':x=(w-tw)/2:y=(h-th)/2:enable='gte(t,0.5)*lt(t,2.5)'"
            subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","color=c=0x20364a:s=960x540:r=24:d=3","-f","lavfi","-i","sine=frequency=440:sample_rate=44100:duration=3","-vf",vf,"-c:v","libvpx-vp9","-lossless","1","-pix_fmt","yuv420p","-c:a","libvorbis","-shortest",str(p)],check=True,timeout=90)
            check(p,"en",seconds=2)
if __name__=="__main__":
    import sys
    if "--fixture" in sys.argv:
        p=argparse.ArgumentParser();p.add_argument("--fixture",required=True,type=Path);p.add_argument("--models");a=p.parse_args()
        check(a.fixture,"ja",a.models,seconds=3,old=True)
    else:unittest.main()
