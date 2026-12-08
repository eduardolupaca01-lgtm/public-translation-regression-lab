import importlib.util,unittest
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ia_r56",BASE/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)
class RPGTerms(unittest.TestCase):
    def test_shared_terminology(self):
        for raw,out in (("山札","Mazo"),("手札 (6)","Mano (6)"),("山札 (14)","Mazo (14)"),("捨て札 (0)","Descarte (0)"),("ファイア","Fuego"),("担任","Profesor tutor")):
            self.assertEqual(ia.r50_fixed(raw),out)
            self.assertEqual(ia.r50_surface("ja",raw,"incorrecto"),out)
            self.assertIsNone(ia.r50_quality_reason("ja",raw,out))
            self.assertIsNotNone(ia.r50_quality_reason("ja",raw,"incorrecto"))
        self.assertEqual(ia.r50_fixed("担任教師A"),"Profesor tutor A")
        self.assertIsNone(ia.r56_fixed("山札 (14"))
        self.assertIsNone(ia.r56_fixed("\\V[1]"))
        self.assertEqual(ia.r50_surface("en","山札","Text"),"Text")
    def test_card_context(self):
        raw="山札からカードを引く。"
        self.assertIsNotNone(ia.r56_semantic(raw,"Saca un billete de la montaña."))
        self.assertIsNone(ia.r56_semantic(raw,"Roba una carta del mazo."))
        self.assertIsNone(ia.r56_semantic("山の景色です。","Paisaje de montaña."))
        self.assertIsNotNone(ia.r50_quality_reason("ja","山札 (14)","Mazo (15)"))
if __name__=="__main__":unittest.main()
