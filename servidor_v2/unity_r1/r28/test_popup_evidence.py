import tempfile
import unittest
from pathlib import Path
from PIL import Image
from types import SimpleNamespace
import popup_evidence as p

HEADER="level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
def row(text,x=10,y=10,w=40,h=15,n=1):
    return "5\t1\t1\t1\t1\t%d\t%d\t%d\t%d\t%d\t95\t%s\n"%(n,x,y,w,h,text)

class PopupContracts(unittest.TestCase):
    def setUp(self):
        self.img=Image.new("RGB",(960,720),"white")

    def read(self,words):
        def run(img,psm,deadline,name):
            return words.get(name.split("-")[1],HEADER)
        return p.read_popup(SimpleNamespace(read=run),self.img,"Juego nuevo","Continuar",10**12)

    def test_source_geometry_distinguishes_button_from_title(self):
        r=p.popup_regions(960,720)
        self.assertLess(r["warning"][3],r["confirm"][1])
        self.assertLess(r["confirm"][2],r["continue"][0])
        self.assertTrue(r["warning"][0]<=549<r["warning"][2])
        self.assertTrue(r["warning"][1]<=403<r["warning"][3])
        self.assertTrue(r["confirm"][0]<370<r["confirm"][2])
        self.assertTrue(r["confirm"][1]<514<r["confirm"][3])
        self.assertTrue(r["continue"][0]<590<r["continue"][2])

    def test_actual_readings_and_button_coordinates(self):
        result=self.read({"warning":HEADER+row("erased"),
            "confirm":HEADER+row("Juego")+row("nuevo",x=54,n=2),
            "continue":HEADER+row("Continuar",w=100)})
        self.assertEqual(set(result["hits"]),{"warning","confirm","continue"})
        self.assertFalse(result["conflict"])
        box=result["hits"]["confirm"]["bounds"]
        region=p.popup_regions(960,720)["confirm"]
        self.assertGreaterEqual(box[0],region[0])
        self.assertGreaterEqual(box[1],region[1])

    def test_title_or_cancel_alone_does_not_confirm(self):
        result=self.read({"warning":HEADER+row("Juego")+row("nuevo",x=54,n=2),
                           "continue":HEADER+row("Continuar",w=100)})
        self.assertNotIn("confirm",result["hits"])
        self.assertNotIn("warning",result["hits"])

    def test_wrong_button_rejected(self):
        result=self.read({"warning":HEADER+row("erased"),
                          "confirm":HEADER+row("Continuar",w=100)})
        self.assertTrue(result["conflict"])
        self.assertNotIn("confirm",result["hits"])

    def test_missing_ocr_is_not_departure(self):
        result=self.read({"warning":None,"confirm":None,"continue":None})
        self.assertFalse(result["complete"])
        self.assertFalse(result["hits"])
        completed=self.read({})
        self.assertTrue(completed["complete"])
        self.assertFalse(completed["hits"])

    def test_departure_requires_actual_changed_pixels(self):
        self.assertEqual(p.frame_change(self.img,self.img.copy()),0)
        self.assertGreater(p.frame_change(self.img,Image.new("RGB",self.img.size,"black")),10)

    def test_fresh_native_marker_not_stale_or_substring(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"game.log"
            f.write_bytes(b"Save successful\n")
            offset=f.stat().st_size
            self.assertFalse(p.fresh_save_marker(f,offset))
            with f.open("ab") as stream:
                stream.write(b"not Save successful\n")
            self.assertFalse(p.fresh_save_marker(f,offset))
            with f.open("ab") as stream:
                stream.write(b"Save successful\r\n")
            self.assertTrue(p.fresh_save_marker(f,offset))

    def test_seed_cannot_pass_as_native_save(self):
        seed={"save.chop":"seed"}
        self.assertFalse(p.new_save_state(seed,seed))
        self.assertFalse(p.new_save_state(seed,{"save.chop":p.EMPTY_SHA,"save.chop.bak":p.EMPTY_SHA}))
        self.assertFalse(p.new_save_state(seed,{"save.chop":"new","save.chop.bak":"not-empty"}))
        self.assertTrue(p.new_save_state(seed,{"save.chop":"seed","save.chop.bak":p.EMPTY_SHA}))

if __name__=="__main__":
    unittest.main()
