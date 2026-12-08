import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import IATraductora as ia
class JapaneseCoverage(unittest.TestCase):
    def test_half_year_equivalence(self):
        raw="開館まであと半年です。"
        value="Faltan 6 meses para la apertura."
        out=ia.r63_half_year_surface("ja",raw,value)
        self.assertEqual(out,"Faltan seis meses para la apertura.")
        self.assertIsNone(ia.quality_reason("ja",raw,out))
        for bad in ("Faltan 5 meses.","Faltan 6,5 meses.","Faltan 6 meses y 2 días."):
            self.assertEqual(ia.r63_half_year_surface("ja",raw,bad),bad)
        self.assertEqual(ia.r63_half_year_surface("ja","半年と2日です。",value),value)
    def test_colloquial_question_preserves_number(self):
        raw="作業を2倍にするって事っスか…"
        self.assertEqual(ia.r63_colloquial_variants(raw),["作業を2倍にするということですか…"])
        self.assertEqual(ia.r63_colloquial_variants("これはスイッチです。"),[])
        self.assertEqual(ia.r63_colloquial_variants("作業を\\V[1]倍にするって事っスか…"),[])
if __name__=="__main__":unittest.main()
