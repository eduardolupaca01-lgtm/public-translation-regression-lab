import tempfile, sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from PIL import Image, ImageDraw
from tyrano_ui_images import paint, selected_assets, group_key, UIImageWorker, font_at, OCR, normalized

class FixtureOCR:
    def __init__(self,labels):self.labels=iter(labels)
    def recognize(self,image,folder):return next(self.labels,None)
    def close(self):pass

class TestUI(unittest.TestCase):
    def test_only_recognized_ui_paths(self):
        assets={"data/image/button/save.png","data/image/button/save2.png",
                "data/image/scene/bg.png","data/image/custom/next_button_normal.png",
                "data/image/custom/other.png","data/image/button/portrait.png"}
        refs=assets-{"data/image/button/portrait.png"}
        self.assertEqual(selected_assets(assets,refs),["data/image/button/save.png","data/image/button/save2.png","data/image/custom/next_button_normal.png"])
        self.assertEqual(group_key("data/image/button/save.png"),group_key("data/image/button/save2.png"))
        self.assertEqual(group_key("data/image/custom/next_button_normal.png"),group_key("data/image/custom/next_button_shine.png"))
    def image(self):
        im=Image.new("RGBA",(160,45),(32,45,69,255));d=ImageDraw.Draw(im)
        font=font_at(18);bb=d.textbbox((0,0),"SAVE",font=font)
        x=(160-(bb[2]-bb[0]))//2;y=10
        d.text((x,y),"SAVE",font=font,fill=(255,255,255,255))
        return im,(x+bb[0],y+bb[1],x+bb[2],y+bb[3])
    def test_paint_keeps_native_geometry_and_pixels(self):
        im,box=self.image();out=paint(im,box,"GUARDAR")
        self.assertIsNotNone(out)
        self.assertEqual(im.size,out.size)
        self.assertNotEqual(im.tobytes(),out.tobytes())
        self.assertEqual(im.crop((0,0,160,8)).tobytes(),out.crop((0,0,160,8)).tobytes())
        self.assertEqual(im.crop((0,38,160,45)).tobytes(),out.crop((0,38,160,45)).tobytes())
    def test_adjacent_icon_not_erased(self):
        im,box=self.image();ImageDraw.Draw(im).rectangle((22,13,36,24),fill=(14,220,35,255))
        self.assertIsNone(paint(im,box,"GUARDAR"))
    def test_pair_publish_and_reject_partial(self):
        for label2,want in [("SAVE",2),("LOAD",0)]:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp).resolve()
                (root/"IA Traductora/.local/Rpg").mkdir(parents=True)
                (root/"data/image/button").mkdir(parents=True)
                assets={"data/image/button/save.png","data/image/button/save2.png"}
                img,box=self.image()
                for n in assets:img.save(root/n)
                originals={n:(root/n).read_bytes() for n in assets}
                worker=UIImageWorker(root,assets,set(),None,ocr=FixtureOCR([("SAVE",box),(label2,box)]))
                worker.run()
                self.assertEqual(worker.snapshot()["ready"],want)
                self.assertEqual(originals,{n:(root/n).read_bytes() for n in assets})
                if want:
                    with Image.open(worker.file("data/image/button/save.png")) as rendered:self.assertEqual(rendered.size,img.size)
    @unittest.skipUnless(sys.platform=="win32","Windows WinRT OCR")
    def test_windows_ocr_on_synthetic_button(self):
        with tempfile.TemporaryDirectory() as tmp:
            img=Image.new("RGBA",(300,75),(0,0,0,255))
            ImageDraw.Draw(img).text((75,20),"SAVE",font=font_at(30),fill=(255,255,255,255))
            engine=OCR()
            try:
                try:found=engine.recognize(img,Path(tmp))
                except OSError:self.skipTest("Windows OCR language unavailable")
                self.assertIsNotNone(found)
                self.assertEqual(normalized(found[0]),"SAVE")
            finally:engine.close()
    def test_animated_and_background_excluded(self):
        self.assertEqual(selected_assets({"data/image/button/background.png","data/image/room/door.png"},set()),[])
if __name__=="__main__":unittest.main()
