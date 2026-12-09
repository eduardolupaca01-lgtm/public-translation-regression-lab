"""Neutral tests for moving text, independent lines, block continuity and playback."""
import shutil,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import cv2,numpy as np
from folder_video import HERE
from tracked_ocr import Tracks
from tracked_render import locate,make_tracked_block,complete_tracks
from fresh_preview import compatible_copy
from device_backend import _rapid_session_patch

def fixture():
    w,h=640,360;times=[i/24 for i in range(12)]
    frames=np.full((12,h,w,3),(25,42,57),np.uint8)
    rows=[]
    for i in range(12):
        x=110+2*i;y=134
        if 2<=i<10:
            cv2.putText(frames[i],"HELLO",(x,y),cv2.FONT_HERSHEY_SIMPLEX,.85,(0,0,0),4,cv2.LINE_AA)
            cv2.putText(frames[i],"HELLO",(x,y),cv2.FONT_HERSHEY_SIMPLEX,.85,(0,255,255),2,cv2.LINE_AA)
        rows.append({"text":"HELLO","score":.99,"box":[x-2,y-22,x+88,y+5]})
    tr=Tracks(12)
    for i in (2,4,6,8):tr.add(times[i],frames[i],[rows[i]])
    cues=tr.finish(10/24)
    c={**cues[0],"target":"Hola"}
    return frames,times,c

class Tracking(unittest.TestCase):
    def test_moving_original_glyphs(self):
        frames,times,c=fixture()
        positions=[locate(frames[i],c,times[i])[1][0] for i in range(2,10)]
        self.assertGreater(positions[-1]-positions[0],10)
        self.assertTrue(all(abs((b-a)-2)<=2 for a,b in zip(positions,positions[1:])),positions)
        with tempfile.TemporaryDirectory() as tmp:
            path,stats=make_tracked_block(frames,times,[c],640,360,0,Path(tmp),None,24)
            self.assertEqual(stats["patched_frames"],8,stats)
            self.assertEqual(stats["review"],[],stats)
            p=np.memmap(path,dtype=np.uint8,mode="r",shape=(12,360,640,4))
            try:
                for i in range(12):
                    alpha=p[i,:,:,3]
                    if not 2<=i<10:self.assertFalse(alpha.any());continue
                    old=(frames[i,:,:,1]>220)&(frames[i,:,:,2]>220)&(frames[i,:,:,0]<60)
                    self.assertTrue(np.all(alpha[old]>0))
                    # No original yellow letters after alpha compositing.
                    bg=frames[i,:,:,::-1].astype(float);v=alpha[:,:,None]/255.
                    combined=bg*(1-v)+p[i,:,:,:3]*v
                    remains=(combined[:,:,0]>220)&(combined[:,:,1]>220)&(combined[:,:,2]<60)
                    self.assertFalse(np.any(remains&old))
            finally:p._mmap.close()
    def test_no_incomplete_track_across_blocks(self):
        _,times,c=fixture()
        a,b=complete_tracks([c],times,[{"rendered":[{"id":c["id"],"frames":3}],"review":[]},{"rendered":[{"id":c["id"],"frames":5}],"review":[]}])
        self.assertEqual(len(a),1);self.assertEqual(b,[])
        a,b=complete_tracks([c],times,[{"rendered":[{"id":c["id"],"frames":3}],"review":[]},{"rendered":[],"review":[{"id":c["id"],"reason":"lost"}]}])
        self.assertEqual(a,[]);self.assertEqual(b,[c["id"]])
    def test_separate_rows(self):
        frames,times,c=fixture();tr=Tracks(4)
        for i,t in ((2,0),(4,.25)):
            tr.add(t,frames[i],[{"text":"HELLO","score":.99,"box":[110,105,210,140]},
                               {"text":"WORLD","score":.98,"box":[350,220,450,260]}])
        self.assertEqual({v["source"] for v in tr.finish(.5)},{"HELLO","WORLD"})
    def test_directml_native_options(self):
        from rapidocr.inference_engine.onnxruntime.provider_config import ProviderConfig
        from omegaconf import OmegaConf
        _rapid_session_patch()
        provider=ProviderConfig(OmegaConf.create({"dml_ep_cfg":{"device_id":0},"cpu_ep_cfg":{}}))
        result=provider.dml_ep_cfg()
        self.assertIs(type(result),dict);self.assertEqual(result,{"device_id":0})
    def test_mp4_playback_profile(self):
        ffmpeg=shutil.which("ffmpeg");ffprobe=shutil.which("ffprobe")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"master.mp4";dest=Path(tmp)/"play.mp4"
            subprocess.run([ffmpeg,"-nostdin","-v","error","-f","lavfi","-i","color=c=0x20364a:s=320x240:r=24:d=1","-f","lavfi","-i","sine=frequency=440:duration=1","-c:v","libx264","-qp","0","-pix_fmt","yuv420p","-c:a","aac","-shortest",str(p)],check=True,timeout=60)
            r=compatible_copy(p,dest,ffmpeg,ffprobe)
            self.assertEqual(r["profile"],"High");self.assertTrue(r["audio_identical_to_master"]);self.assertEqual(r["frames"],24)
if __name__=="__main__":unittest.main()
