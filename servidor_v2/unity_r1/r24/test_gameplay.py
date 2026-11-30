import struct,tempfile,unittest
from pathlib import Path
from qa_audio import configs,audio_environment,config_paths
from native_dialogue import centered_message,tile_references,find_parchment,text_crop,yellow_ink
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
    def test_known_say_message_read_from_exact_quest(self):
        raw=b"Quest: _BRISIEN\nQRC:\nMessage:  1025\n<ce> You wake and look.\n<ce> The cave.\n\nQBN:\n say 1025 \n"
        self.assertEqual(centered_message(raw,"_BRISIEN",1025),"You wake and look. The cave.")
        for bad in (raw.replace(b"say 1025",b"prompt 1025"),raw.replace(b"Message:  1025",b"Message:  1010"),
                    raw.replace(b"<ce> The cave.",b"<lt> The cave.")):
            with self.assertRaises(ValueError):centered_message(bad,"_BRISIEN",1025)
        with self.assertRaises(ValueError):centered_message(raw,"_TUTOR__",1025)
    def test_original_parchment_corners_ignore_game_world(self):
        rng=np.random.default_rng(343)
        pal=rng.integers(10,240,(256,3),dtype=np.uint8)
        raw=rng.integers(1,255,(9,22,22),dtype=np.uint8)
        refs=tile_references(raw.tobytes(),pal.tobytes())
        image=np.zeros((200,320,3),dtype=np.uint8)
        # Same 154x132 native centered panel as the failure evidence.
        x,y=83,34
        for i,cx,cy in ((0,x,y),(2,x+132,y),(6,x,y+110),(8,x+132,y+110)):
            image[cy:cy+22,cx:cx+22]=pal[raw[i]]
        score,box,_=find_parchment(Image.fromarray(image),refs)
        self.assertGreaterEqual(score,.99);self.assertEqual(box,(83,34,237,166))
        image[y:y+22,x:x+22]=0
        self.assertLess(find_parchment(Image.fromarray(image),refs)[0],.80)
    def test_text_crop_excludes_native_choices(self):
        image=Image.new("RGB",(960,600))
        self.assertEqual(text_crop(image,(83,34,237,166)).size,(408,342))
        self.assertEqual(text_crop(image,(83,34,237,166),(128,145)).size,(408,279))
    def test_yellow_glyphs_not_brown_background(self):
        image=np.zeros((80,200,3),dtype=np.uint8);image[:]=(154,113,61)
        image[18:40,35:90]=(243,239,44)
        ink=yellow_ink(Image.fromarray(image))
        self.assertIsNotNone(ink)
        self.assertEqual(ink.size,(158,92))
        self.assertIsNone(yellow_ink(Image.new("RGB",(200,80),(154,113,61))))
    def test_actual_fix5_spanish_reading_passes_only_exact_spacing_repair(self):
        import json
        record=json.loads((g.HERE/"approved_answers.json").read_text(encoding="utf8"))
        expected=" ".join(record["messages"]["1010"])
        other="Daggerfall Unity has an updated tutorial. It will teach you the basics of gameplay. Make sure to take notes on the info it presents. Do you want to use this tutorial?"
        observed="Daggerfall Unity tiene un tutorial actualizado, Te\nenseñará lo básico de lajugabilidad. Asegúrese de\ntomar notas sobre la información que presenta ¿Quieres\nusar este tutorial?\n"
        anchors=("tutorial actualizado","jugabilidad","quieres usar")
        self.assertEqual(round(g.coverage(observed,expected),4),.9231)
        result=g.text_evidence(observed,expected,other,anchors)
        self.assertTrue(result["accepted"],result)
        self.assertEqual(result["ordered_token_recall"],1.0)
        self.assertEqual(result["missing_anchors"],[])
        self.assertEqual(result["spacing_repairs"],[{"kind":"split","observed":"lajugabilidad","words":["la","jugabilidad"]}])
        # No arbitrary substring or misspelled substitute for the required word.
        for bad in ("lajugabilidadextra","nojugabilidad","lajugabilidat"):
            changed=observed.replace("lajugabilidad",bad)
            self.assertFalse(g.evidence_text(changed,expected,other,anchors))
        self.assertFalse(g.evidence_text(other,expected,other,anchors))
    def test_spacing_repairs_preserve_all_characters_and_reject_ambiguity(self):
        original=["pulsa","f","6","para","abrirel","inventario"]
        expected=["pulsa","f6","para","abrir","el","inventario"]
        repaired,edits=g.repair_word_spacing(original,expected)
        self.assertEqual(repaired,expected)
        self.assertEqual("".join(repaired),"".join(original))
        self.assertEqual({x["kind"] for x in edits},{"split","join"})
        self.assertEqual(g.repair_word_spacing(["abc"],["a","bc","ab","c"])[0],["abc"])
        self.assertEqual(g.repair_word_spacing(["abc"],["abc","a","bc"])[0],["abc"])
        self.assertEqual(g.repair_word_spacing(["la","jugabilidadextra"],["la","jugabilidad"])[0],["la","jugabilidadextra"])
    def test_aligned_anchor_and_language_gate_still_required(self):
        expected="Ahora pulsa F6 para abrir el inventario. Equipa tu armadura y tu mejor arma."
        other="Now press F6 to open your inventory. Equip your armor and best weapon."
        anchors=("F6","inventario","armadura")
        self.assertTrue(g.evidence_text("Ahora pulsa F 6 para abrirel inventario. Equipa tu armadura y tu mejor arma.",expected,other,anchors))
        self.assertFalse(g.evidence_text("F6 inventario armadura",expected,other,anchors))
        self.assertFalse(g.evidence_text(other,expected,other,anchors))
        self.assertFalse(g.evidence_text(expected.replace("armadura","armadurax"),expected,other,anchors))
    def test_wrong_publisher_source_rejected(self):
        import json
        record=json.loads((g.HERE/"approved_answers.json").read_text())
        self.assertEqual(len(record["messages"]),6)
        with self.assertRaisesRegex(ValueError,"publisher-quest-mismatch"):
            g.approved_plan(b"not publisher data",record)
if __name__=="__main__":unittest.main()
