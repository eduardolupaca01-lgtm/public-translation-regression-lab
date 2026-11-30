import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from visual_ocr import (VisualReader,frame_variants,assess,BASELINE_MENU,
                        label_region,search_variants,assess_region,recognized_words)

HEADER="level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
def row(line,word,x,text):
    return "5\t1\t1\t1\t%d\t%d\t%d\t40\t50\t20\t95\t%s\n"%(line,word,x,text)
READING=HEADER+row(1,1,20,"New")+row(1,2,75,"Game")

class OcrContracts(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        exe=self.root/"tesseract.exe";exe.write_bytes(b"fixture")
        data=self.root/"data";data.mkdir()
        for lang in ("eng","spa"):
            (data/(lang+".traineddata")).write_bytes(b"fixture")
        self.reader=VisualReader(self.root,{"R25_TESSERACT_EXE":str(exe),
                    "R25_TESSDATA_DIR":str(data),"GITHUB_TOKEN":"hidden"})
        self.img=Image.new("RGB",(960,720),"white")

    def good(self,args,**kw):
        self.assertEqual(kw["stdin"],subprocess.DEVNULL)
        self.assertEqual(kw["stdout"],subprocess.DEVNULL)
        self.assertNotIn("GITHUB_TOKEN",kw["env"])
        self.assertEqual(kw["env"]["OMP_NUM_THREADS"],"1")
        self.assertEqual(kw["env"]["OMP_THREAD_LIMIT"],"1")
        self.assertEqual(args[-1],"tsv")
        self.assertTrue(Path(args[1]).is_file())
        Path(args[2]).with_suffix(".tsv").write_text(READING,encoding="utf8")
        return SimpleNamespace(returncode=0)

    def test_timeout_does_not_abort_next_variant(self):
        with patch("visual_ocr.subprocess.run",side_effect=[subprocess.TimeoutExpired("ocr",24)]):
            self.assertIsNone(self.reader.read(self.img,11,time.monotonic()+50,"first"))
        with patch("visual_ocr.subprocess.run",side_effect=self.good):
            self.assertEqual(self.reader.read(self.img,6,time.monotonic()+50,"second"),READING)
        self.assertEqual(self.reader.metrics()["counts"],{"timeout":1,"completed":1})
        self.assertFalse(list(self.root.glob("ocr-*")))

    def test_missing_output_is_not_an_empty_success(self):
        with patch("visual_ocr.subprocess.run",return_value=SimpleNamespace(returncode=0)):
            self.assertIsNone(self.reader.read(self.img,11,time.monotonic()+50,"missing"))
        self.assertEqual(self.reader.metrics()["counts"],{"invalid-output":1})

    def test_stage_deadline_prevents_new_process(self):
        with patch("visual_ocr.subprocess.run") as run:
            self.assertIsNone(self.reader.read(self.img,11,time.monotonic()-1,"late"))
            run.assert_not_called()

    def test_variants_preserve_dimensions_and_limit_pixels(self):
        self.assertEqual([v.size for _,v,_ in frame_variants(self.img)],[self.img.size]*3)
        with self.assertRaises(ValueError):
            frame_variants(Image.new("L",(2000,2000)))

    def test_opposite_and_ambiguous_are_not_absent(self):
        data=READING+row(2,1,20,"Settings")+row(3,1,20,"Settings")
        hits,wrong,ambiguous=assess(data,{"menu":"New Game"},["Settings"],960,720)
        self.assertEqual(set(hits),{"menu"})
        self.assertEqual(wrong,{"Settings"})
        self.assertFalse(ambiguous)
        hits,wrong,ambiguous=assess(data,{"menu":"Settings"},[],960,720)
        self.assertFalse(hits)
        self.assertEqual(ambiguous,{"menu"})

    def test_menu_region_uses_observed_bounds_and_falls_back_to_full_frame(self):
        box=label_region(BASELINE_MENU,960,720)
        self.assertLess(box[0],134)
        self.assertGreater(box[2],320)
        self.assertLess(box[1],332)
        self.assertGreater(box[3],393)
        variants=list(search_variants(self.img,"main-menu",BASELINE_MENU))
        self.assertEqual(variants[0][3],box)
        self.assertLess(variants[0][1].width*variants[0][1].height,960*720)
        self.assertTrue(all(v.width*v.height<=1_000_000 for _,v,_,_,_ in variants))
        self.assertEqual(variants[-1][3],(0,0,960,720))

    def test_region_coordinates_return_to_actual_client_and_keep_conflicts(self):
        hits,wrong,ambiguous=assess_region(READING,{"menu":"New Game"},[],
                                           (100,200,400,400),1)
        self.assertEqual(hits["menu"]["bounds"],[120,240,225,260])
        self.assertFalse(wrong or ambiguous)
        hits,wrong,ambiguous=assess_region(READING,{"menu":"Juego nuevo"},["New Game"],
                                           (100,200,400,400),1)
        self.assertFalse(hits)
        self.assertEqual(wrong,{"New Game"})
        self.assertEqual(recognized_words(READING),["New","Game"])

    def test_scaled_region_preserves_original_coordinate_system(self):
        hits,_,_=assess_region(READING,{"menu":"New Game"},[],
                                (100,200,400,400),2)
        self.assertEqual(hits["menu"]["bounds"],[110,220,163,230])

    def test_line_regions_are_disjoint_and_include_observed_labels(self):
        from visual_ocr import menu_bands
        bands=dict(menu_bands(BASELINE_MENU,960,720,{"new game","settings"}))
        self.assertEqual(set(bands),{"new game","settings"})
        self.assertLessEqual(bands["new game"][3],bands["settings"][1])
        for key,region in bands.items():
            box=BASELINE_MENU["labels"][key]["bounds"]
            self.assertLessEqual(region[0],box[0])
            self.assertLessEqual(region[1],box[1])
            self.assertGreaterEqual(region[2],box[2])
            self.assertGreaterEqual(region[3],box[3])

    def test_incomplete_hint_cannot_authorize_line_reads(self):
        from visual_ocr import menu_bands
        self.assertEqual(menu_bands(BASELINE_MENU,960,720,{"new game"}),[])

if __name__=="__main__":
    unittest.main()
