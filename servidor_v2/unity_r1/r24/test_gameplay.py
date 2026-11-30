import struct,tempfile,unittest
from pathlib import Path
from qa_audio import configs,audio_environment,config_paths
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
    def test_reflex_overlays_do_not_hide_native_controls(self):
        rng=np.random.default_rng(1234)
        ref=Image.fromarray(rng.integers(0,256,(200,320,3),dtype=np.uint8))
        screen=Image.new("RGB",(320,200),(32,32,32))
        # Simulate arbitrary parchment/background and a selected Average
        # overlay. Four actual source rows and OK remain visible.
        for i in g.REFLEX_ROWS:
            box=(127,148+9*i,193,157+9*i)
            screen.paste(ref.crop(box),box[:2])
        screen.paste(ref.crop(g.REFLEX_OK),g.REFLEX_OK[:2])
        self.assertLess(g.template_score(screen,ref),.66)
        score,threshold,details=g.stage_evidence("reflex",screen,ref)
        self.assertGreaterEqual(score,threshold)
        self.assertEqual(details["matching_rows"],4)
    def test_reflex_requires_distinct_rows_and_ok_not_just_a_screen_change(self):
        rng=np.random.default_rng(46)
        ref=Image.fromarray(rng.integers(0,256,(200,320,3),dtype=np.uint8))
        screen=Image.new("RGB",(320,200),(32,32,32))
        screen.paste(ref.crop(g.REFLEX_OK),g.REFLEX_OK[:2])
        self.assertLess(g.reflex_evidence(screen,ref)[0],.84)
        for i in (0,1,3):
            box=(127,148+9*i,193,157+9*i)
            screen.paste(ref.crop(box),box[:2])
        self.assertGreaterEqual(g.reflex_evidence(screen,ref)[0],.84)
        screen.paste(Image.new("RGB",(39,22)),g.REFLEX_OK[:2])
        self.assertLess(g.reflex_evidence(screen,ref)[0],.84)
    def test_reflex_special_rule_does_not_lower_other_template_thresholds(self):
        rng=np.random.default_rng(72)
        ref=Image.fromarray(rng.integers(0,256,(200,320,3),dtype=np.uint8))
        other=Image.new("RGB",(320,200))
        score,threshold,details=g.stage_evidence("summary",other,ref)
        self.assertEqual(threshold,.66);self.assertLess(score,threshold)
        self.assertEqual(details,{})
    def test_language_evidence_not_single_shared_word(self):
        es="Daggerfall Unity tiene un tutorial actualizado. Te enseñará lo básico de la jugabilidad. ¿Quieres usar este tutorial?"
        en="Daggerfall Unity has an updated tutorial. It teaches the basics of gameplay. Do you want to use the tutorial?"
        anchors=("tutorial actualizado","jugabilidad","quieres usar")
        self.assertTrue(g.evidence_text(es,es,en,anchors))
        self.assertFalse(g.evidence_text(en,es,en,anchors))
        self.assertFalse(g.evidence_text("Daggerfall Unity tutorial",es,en,anchors))
        self.assertFalse(g.evidence_text("tutorial actualizado jugabilidad quieres usar",es,en,anchors))
    def test_audio_config_uses_private_socket_and_sink(self):
        with tempfile.TemporaryDirectory(prefix="r24qa-") as d:
            root=Path(d)
            pulse,alsa=configs(root)
            self.assertIn("module-null-sink sink_name=r24qa",pulse)
            self.assertIn("auth-cookie-enabled=yes",pulse)
            self.assertNotIn("auth-anonymous",pulse)
            self.assertIn("unix:"+str(root/"native"),alsa)
            self.assertIn("type pulse",alsa)
            env=audio_environment({"HOME":d,"PULSE_SERVER":"old","ALSA_CONFIG_PATH":"old"},root)
            self.assertEqual(env["PULSE_SERVER"],"unix:"+str(root/"native"))
            self.assertEqual(env["PULSE_COOKIE"],str(root/"cookie"))
            self.assertEqual(env["ALSA_CONFIG_PATH"],str(root/"alsa.conf"))
            self.assertEqual(env["HOME"],d)
    def test_audio_path_rejects_config_injection(self):
        with tempfile.TemporaryDirectory(prefix="r24qa-") as d:
            for name in ('bad\nload-module','bad"quote','bad space','x'*110):
                with self.subTest(name=name):
                    with self.assertRaises(ValueError):config_paths(Path(d)/name)
    def test_wrong_publisher_source_rejected(self):
        import json
        record=json.loads((g.HERE/"approved_answers.json").read_text())
        self.assertEqual(len(record["messages"]),6)
        with self.assertRaisesRegex(ValueError,"publisher-quest-mismatch"):
            g.approved_plan(b"not publisher data",record)
if __name__=="__main__":unittest.main()
