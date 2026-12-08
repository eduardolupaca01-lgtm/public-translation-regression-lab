"""Genuine Japanese subtitle fixture with CPU OCR and pinned OPUS in Windows."""
import argparse,json,re,shutil,subprocess,tempfile
from pathlib import Path
from contextlib import redirect_stdout
from folder_video import configure_console
from PIL import Image,ImageDraw,ImageFont
from folder_video import run,output_root
from prepare import sha
TEXT="おはようございます。"
def generate(path):
    font=ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",40)
    w,h=960,540
    clean=Image.new("RGB",(w,h),(32,54,74));caption=clean.copy()
    draw=ImageDraw.Draw(caption)
    bb=draw.textbbox((0,0),TEXT,font=font,stroke_width=2)
    draw.text(((w-(bb[2]-bb[0]))//2-bb[0],h-18-(bb[3]-bb[1])-bb[1]),TEXT,font=font,fill="white",stroke_width=2,stroke_fill="black")
    cmd=["ffmpeg","-nostdin","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}","-r","24","-i","pipe:0","-f","lavfi","-i","sine=frequency=440:sample_rate=44100:duration=3","-map","0:v","-map","1:a","-c:v","libvpx-vp9","-lossless","1","-pix_fmt","yuv420p","-c:a","libvorbis","-shortest",str(path)]
    before,after=clean.tobytes(),caption.tobytes()
    subprocess.run(cmd,input=b"".join(after if 12<=i<60 else before for i in range(72)),check=True,timeout=120)
class FakeTranslation:
    identity="fixture-ja-only"
    def valid(self,text,out):return out=="Buenos días."
    def __call__(self,text):
        assert "おはよう" in text,text
        return "Buenos días."
def check(fixture,models=None):
    with tempfile.TemporaryDirectory(prefix="r3-fix5-ja-") as tmp:
        root=Path(tmp)/"Videos";root.mkdir()
        # Japanese path also exercises Unicode subprocesses and exports.
        p=root/"会話"/"挨拶.webm";p.parent.mkdir();shutil.copyfile(fixture,p)
        original=sha(p)
        args=argparse.Namespace(folder=str(root),limit=1,match="",lang="ja",fps=6,top=.80,models=models,backend="fast",scan_only=False,device="cpu")
        # Force the exact legacy-console condition that aborted Windows CI,
        # even on a Linux host. Do not change the real Unicode path.
        legacy_log=Path(tmp)/"legacy-console.txt"
        try:
            with legacy_log.open("w",encoding="cp1252",errors="strict") as legacy:
                with redirect_stdout(legacy):
                    code=run(args,None if models else FakeTranslation)
        finally:
            configure_console()
            if legacy_log.is_file():print(legacy_log.read_text("cp1252"),end="",flush=True)
        assert r"\u4f1a\u8a71" in legacy_log.read_text("cp1252"),"Unicode path was not safely escaped for legacy console"
        out=output_root(root,"ja");report=json.loads((out/"informe.json").read_text("utf8"));row=report["videos"]["会話/挨拶.webm"]
        assert code==0 and row["status"]=="translated",report
        assert row["recognized"]==1 and row["translated_cues"]==1,report
        assert row["audio_packets_identical"] and row["above_roi_identical"] and row["frames"]==72 and row["fps"]=="24",row
        assert sha(p)==original and (out/"Traducidos"/"会話"/"挨拶.webm").is_file()
        srt=(out/"SRT"/"会話"/"挨拶.webm.srt").read_text("utf8")
        assert re.search(r"buen|días|hola",srt,re.I) and not re.search(r"[\u3040-\u30ff\u4e00-\u9fff]",srt),srt
        assert report["source"]==str(root.resolve())
        assert not root.with_name("Videos_R3_ES").exists()
        print("R3_FIX5_JAPANESE_REAL_OCR_"+("OPUS_REAL" if models else "FIXTURE_TRANSLATION")+"_PASS",row,flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--generate",action="store_true");p.add_argument("--fixture",required=True,type=Path);p.add_argument("--models");a=p.parse_args()
    if a.generate:generate(a.fixture)
    check(a.fixture,a.models)
