"""Recovery must keep verified old OCR and never classify a partial as complete."""
import json,math,shutil,subprocess,tempfile,unittest
from pathlib import Path
from fractions import Fraction
import numpy as np
from folder_video import HERE
from recovery_export import normalized_cues,validate_clock,render_recovery
from wide_ocr import scan
from prepare import sha
from device_backend import FolderOCR
from test_folder import fixture

class Recovery(unittest.TestCase):
    def test_long_clock(self):
        validate_clock([i/30 for i in range(44942)],Fraction(30))
        with self.assertRaises(ValueError):validate_clock([0,.04,.10],Fraction(25))
    def test_partial_never_merges_over_unknown_gap(self):
        def c(a,b,source):
            return {"start":a,"end":b,"source":source,"rect":[.2,.8,.8,.96]}
        data={"duration":4,"uncertain":5,"cues":[c(0,1,"First"),c(1,2,"Unknown"),c(2,3,"First"),c(3,4,"First")]}
        cues,counts=normalized_cues(data,{"First":"Primero"},lambda a,b:b=="Primero")
        self.assertEqual([(v["start"],v["end"]) for v in cues],[(0,1),(2,4)])
        self.assertEqual(counts,{"recognized":4,"rejected":1,"uncertain_samples_or_runs":5})
    def test_export_blocks_and_resume(self):
        ffmpeg=shutil.which("ffmpeg");ffprobe=shutil.which("ffprobe")
        with tempfile.TemporaryDirectory(prefix="r3-recovery-fixture-") as tmp:
            root=Path(tmp);src=root/"original.webm";fixture(src)
            digest=sha(src);cache=root/"cache";cache.mkdir()
            cues=[{"start":.5,"end":2.5,"rect":[.20,.84,.80,.98],"target":"Gracias por tu ayuda.","source":"Thank you for your help.","id":1}]
            out=root/"partial.webm"
            r=render_recovery(src,out,cues,ffmpeg,ffprobe,cache,source_digest=digest,max_block_bytes=30*1024**2)
            self.assertTrue(r["partial"] and r["audio_packets_identical"] and r["above_roi_identical"])
            self.assertEqual(r["frames"],72);self.assertGreater(r["patched_frames"],0);self.assertGreater(len(r["blocks"]),1)
            self.assertEqual(sha(src),digest)
            p=root/"preview.webm"
            s=render_recovery(src,p,cues,ffmpeg,ffprobe,cache,preview_seconds=2,source_digest=digest,max_block_bytes=30*1024**2)
            self.assertTrue(s["preview"] and s["partial"]);self.assertEqual(s["frames"],48)
            self.assertTrue(s["above_roi_identical"])
            # Complete alpha blocks have receipts; a second run must reuse them.
            from unittest.mock import patch
            with patch("recovery_export.make_block",side_effect=AssertionError("cache not reused")):
                r2=render_recovery(src,root/"again.webm",cues,ffmpeg,ffprobe,cache,source_digest=digest,max_block_bytes=30*1024**2)
            self.assertEqual(r2["patched_frames"],r["patched_frames"])
            print("R3_FIX52_PARTIAL_BLOCK_EXPORT_PASS",r["patched_frames"],len(r["blocks"]),flush=True)
    def test_wide_profile(self):
        with tempfile.TemporaryDirectory(prefix="r3-wide-") as tmp:
            p=Path(tmp)/"central.webm"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=0x20364a:s=960x540:r=24:d=2","-vf","drawtext=fontcolor=yellow:bordercolor=black:borderw=2:fontsize=38:text='Welcome home':x=(w-tw)/2:y=(h-th)/2","-c:v","libvpx-vp9","-lossless","1",str(p)],check=True,timeout=90)
            r=scan(p,shutil.which("ffmpeg"),shutil.which("ffprobe"),FolderOCR("en","cpu",style="adaptive"),seconds=1,fps=4,top=0)
            self.assertTrue(any("welcome" in c["source"].casefold() for c in r["cues"]),r)
            self.assertTrue(any(c["rect"][1]<.8 for c in r["cues"]),r)
            self.assertLessEqual(r["samples"],4)
            print("R3_FIX52_WIDE_COLOR_OCR_PASS",flush=True)
if __name__=="__main__":unittest.main()
