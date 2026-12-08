import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("ia_r49",Path(__file__).resolve().parents[1]/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)
class R49Numbers(unittest.TestCase):
    def test_battle_ordinal(self):
        src="6戦目から敵が強くなる。"
        out=ia.r49_rpg_numeric_surface("ja",src,"El enemigo se fortalece desde la sexta batalla.")
        self.assertEqual(out,"El enemigo se fortalece desde la batalla 6.")
        self.assertIsNone(ia.native_quality_reason("ja",src,out))
        for wrong in ("Desde la séptima batalla.","Desde la sexta batalla, tres enemigos llegan.","El enemigo se fortalece."):
            self.assertEqual(ia.r49_rpg_numeric_surface("ja",src,wrong),wrong)
            self.assertIsNotNone(ia.native_quality_reason("ja",src,wrong))
    def test_two_people(self):
        src="2人に贈り物を渡します。"
        for candidate in ("Daré un regalo a los dos.","Daré un regalo a ambos.","Daré un regalo a ambas."):
            out=ia.r49_rpg_numeric_surface("ja",src,candidate)
            self.assertIn("2",out);self.assertIsNone(ia.native_quality_reason("ja",src,out))
        for wrong in ("Daré regalos a tres.","Llegaré a las dos.","Daré regalos a los dos y a tres más."):
            self.assertEqual(ia.r49_rpg_numeric_surface("ja",src,wrong),wrong)
    def test_no_change_other_language_or_multiple_numbers(self):
        self.assertEqual(ia.r49_rpg_numeric_surface("en","6th battle","sexta batalla"),"sexta batalla")
        src="6戦目と7戦目"
        self.assertEqual(ia.r49_rpg_numeric_surface("ja",src,"sexta batalla"),"sexta batalla")
if __name__=="__main__":unittest.main()
