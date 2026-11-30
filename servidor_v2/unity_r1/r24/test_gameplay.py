import struct,unittest
import gameplay as g
from PIL import Image
import numpy as np

class GameplayContracts(unittest.TestCase):
    def test_headerless_and_bounded_img(self):
        raw=bytes([2])*64000
        self.assertEqual(g.indexed_image(raw)[:3],(320,200,raw))
        pixels=bytes(range(12))
        raw=struct.pack("<hhhhHH",0,0,4,3,0,12)+pixels
        self.assertEqual(g.indexed_image(raw),(4,3,pixels,b""))
        with self.assertRaises(ValueError):g.indexed_image(raw[:-1])
    def test_race_point_is_real_map_pixel(self):
        a=np.zeros((200,320),np.uint8);a[90:115,150:175]=2
        x,y=g.race_point(a.tobytes());self.assertEqual(a[y,x],2)
        with self.assertRaises(ValueError):g.race_point(bytes(64000))
    def test_center_and_scale(self):
        self.assertEqual(g.screen_geometry((10,20,970,740)),(10,80,3))
        self.assertEqual(g.panel_geometry((184,144)),(68,28))
        with self.assertRaises(ValueError):g.screen_geometry((0,0,320,200))
    def test_template_identity_and_foreign_screen(self):
        rng=np.random.default_rng(42)
        ref=Image.fromarray(rng.integers(0,256,(144,184,3),dtype=np.uint8))
        screen=Image.new("RGB",(320,200));screen.paste(ref,(68,28))
        self.assertGreater(g.template_score(screen,ref),.99)
        foreign=Image.fromarray(rng.integers(0,256,(200,320,3),dtype=np.uint8))
        self.assertLess(g.template_score(foreign,ref),.25)
    def test_real_pair_position_and_rejection(self):
        rng=np.random.default_rng(24)
        l=Image.fromarray(rng.integers(0,256,(16,32,3),dtype=np.uint8))
        r=Image.fromarray(rng.integers(0,256,(16,32,3),dtype=np.uint8))
        screen=Image.new("RGB",(320,200),(80,80,80))
        screen.paste(l,(112,123));screen.paste(r,(176,123))
        score,point=g.find_button_pair(screen,l,r)
        self.assertGreater(score,.99);self.assertEqual(point,(128,131))
        screen.paste(Image.new("RGB",(32,16),(80,80,80)),(176,123))
        score,_=g.find_button_pair(screen,l,r);self.assertLess(score,.84)
    def test_reversed_pair_does_not_certify(self):
        rng=np.random.default_rng(99)
        l=Image.fromarray(rng.integers(0,256,(16,32,3),dtype=np.uint8))
        r=Image.fromarray(rng.integers(0,256,(16,32,3),dtype=np.uint8))
        screen=Image.new("RGB",(320,200))
        screen.paste(r,(112,140));screen.paste(l,(176,140))
        self.assertLess(g.find_button_pair(screen,l,r)[0],.84)
    def test_language_evidence_not_single_shared_word(self):
        es="Daggerfall Unity tiene un tutorial actualizado. Te enseñará lo básico de la jugabilidad. ¿Quieres usar este tutorial?"
        en="Daggerfall Unity has an updated tutorial. It teaches the basics of gameplay. Do you want to use the tutorial?"
        anchors=("tutorial actualizado","jugabilidad","quieres usar")
        self.assertTrue(g.evidence_text(es,es,en,anchors))
        self.assertFalse(g.evidence_text(en,es,en,anchors))
        self.assertFalse(g.evidence_text("Daggerfall Unity tutorial",es,en,anchors))
        self.assertFalse(g.evidence_text("tutorial actualizado jugabilidad quieres usar",es,en,anchors))
    def test_wrong_publisher_source_rejected(self):
        import json
        record=json.loads((g.HERE/"approved_answers.json").read_text())
        self.assertEqual(len(record["messages"]),6)
        with self.assertRaisesRegex(ValueError,"publisher-quest-mismatch"):
            g.approved_plan(b"not publisher data",record)
if __name__=="__main__":unittest.main()
