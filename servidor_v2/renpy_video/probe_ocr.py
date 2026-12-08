"""Real neutral FFmpeg -> OCR -> timeline, with no game files uploaded."""
import argparse,hashlib,subprocess,tempfile
from pathlib import Path
from prepare import OCR,recognize
def main():
    p=argparse.ArgumentParser();p.add_argument("--backend",default="rapid");a=p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"fixture.webm"
        filt="drawtext=fontcolor=white:fontsize=42:text='Welcome home':x=(w-tw)/2:y=h-th-24:enable='between(t,0.4,1.4)',drawtext=fontcolor=white:fontsize=42:text='See you tomorrow':x=(w-tw)/2:y=h-th-24:enable='between(t,1.8,2.6)'"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=0x20364a:s=960x540:r=24:d=3","-vf",filt,"-c:v","libvpx-vp9","-pix_fmt","yuv420p",str(path)],check=True,timeout=60)
        before=hashlib.sha256(path.read_bytes()).hexdigest()
        data=recognize(path,"ffmpeg","ffprobe",OCR(a.backend,"en",True),6,.78)
        texts=[v["source"].lower() for v in data["cues"]]
        print("REAL_OCR",texts)
        assert any("welcome home" in v for v in texts) and any("see you tomorrow" in v for v in texts)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==before
        assert all(.60<=c["rect"][1]<c["rect"][3]<=1 for c in data["cues"])
        print("RENPY_VIDEO_REAL_OCR_TIMELINE_SOURCE_SHA_PASS")
if __name__=="__main__":main()
