"""Actual model smoke and fresh OCR path. Only the translation fixture is mocked."""
import argparse,json,subprocess,tempfile
from pathlib import Path
from unittest.mock import patch
import cv2,numpy as np
from neural import Lama
from natural import run,SIDE,R1
from prepare import sha
from projection_r3 import load
class FixtureTranslator:
    identity="fixture-only"
    def __init__(self,root,lang):pass
    def valid(self,text,out):return isinstance(out,str) and out=="Bienvenido a casa."
    def __call__(self,text):return "Bienvenido a casa."
def test_fresh():
    with tempfile.TemporaryDirectory(prefix="ia-r3-fresh-") as tmp:
        root=Path(tmp);g=root/"game";g.mkdir();base=root/"IA Traductora RenPy";base.mkdir()
        (base/"owner-v1.json").write_text("{}")
        clip=g/"clip.webm"
        vf="drawtext=fontcolor=white:bordercolor=black:borderw=2:fontsize=36:text='Welcome home':x=(w-tw)/2:y=h-th-12:enable='gte(t,0.4)*lt(t,2.4)'"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=0x20364a:s=960x540:r=24:d=3","-vf",vf,"-c:v","libvpx-vp9","-lossless","1",str(clip)],check=True,timeout=90)
        before=sha(clip)
        with patch("natural.Translator",FixtureTranslator):
            code=run(argparse.Namespace(root=str(root),limit=3,all=False,match="",backend="auto",escalate=None,fps=4,top=.86,lang="en"))
        report=json.loads((root/SIDE/"report-r3.json").read_text("utf8"))
        row=report["videos"]["clip.webm"]
        assert row.get("origin")=="R3" and row.get("translated",0)>0,report
        assert row.get("accepted",0)>0,report
        assert load(root)["clip.webm"][0]["cues"]
        assert sha(clip)==before and not (root/R1).exists()
        print("R3_FRESH_REAL_OCR_PASS (fixture translation)",row,flush=True)
def test_lama():
    model=Lama(Path(__file__).resolve().parent/"models")
    im=np.zeros((128,192,3),np.uint8);im[:]=(70,100,140)
    mask=np.zeros(im.shape[:2],np.uint8);mask[48:80,64:128]=1
    im[mask>0]=255
    out=model.fill(im,mask)
    assert model.calls>0 and out.shape==im.shape
    assert np.array_equal(out[mask==0],im[mask==0])
    assert np.mean(np.abs(out[mask>0].astype(float)-im[mask>0].astype(float)))>10
    assert np.mean(np.abs(out[mask>0].astype(float)-np.array([70,100,140])))<55,"LaMa output scale or channel order wrong"
    print("R3_LAMA_REAL_INFERENCE_PASS",model.provider,model.calls,flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--mode",choices=["fresh","lama"],required=True);a=p.parse_args()
    (test_fresh if a.mode=="fresh" else test_lama)()
