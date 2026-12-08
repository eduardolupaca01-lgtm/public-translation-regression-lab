import importlib.util,unittest,threading
from pathlib import Path
from types import SimpleNamespace
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ia_r54_fix1",BASE/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)
class R54Fix1(unittest.TestCase):
    def test_fraction_exact_equivalents(self):
        raw="目標の３分の１に達しました。"
        for candidate in ("Alcancé un tercio del objetivo.","Alcancé la tercera parte del objetivo.","Alcancé uno de cada tres objetivos.","Alcancé 1 de cada 3 objetivos.","Alcancé 1/3 del objetivo."):
            out=ia.r55_numeric_surface("ja",raw,candidate)
            self.assertIn("1/3",out);self.assertIsNone(ia.r50_quality_reason("ja",raw,out))
        for bad in ("Alcancé dos tercios del objetivo.","Alcancé la mitad del objetivo.","Alcancé 3/1 del objetivo.","Alcancé 1/2 del objetivo.","Alcancé el objetivo."):
            self.assertEqual(ia.r55_numeric_surface("ja",raw,bad),bad)
            self.assertIsNotNone(ia.r50_quality_reason("ja",raw,bad))
        self.assertEqual(ia.r55_numeric_surface("en",raw,"un tercio"),"un tercio")
        self.assertEqual(ia.r55_fraction_pairs("３分の１"),[(1,3)])
        self.assertIn("目標の1/3に達しました。",ia.r55_variants(raw))
        self.assertEqual(ia.r55_variants("\\V[1]の３分の１"),[])
    def test_zero_and_punctuation(self):
        raw="耐久力が0になると修理が必要です。"
        out=ia.r55_numeric_surface("ja",raw,"Cuando la durabilidad llega a cero, hay que reparar.")
        self.assertIn("0",out);self.assertIsNone(ia.r50_quality_reason("ja",raw,out))
        self.assertEqual(ia.r55_numeric_surface("ja",raw,"Hay que reparar."),"Hay que reparar.")
        self.assertIsNotNone(ia.r50_quality_reason("ja",raw,"Hay que reparar."))
        self.assertEqual(ia.r55_numeric_surface("ja","0と1の値","Cero y uno"),"Cero y uno")
        self.assertIn("任務を終えても旅は続きます。",ia.r55_variants("任務を終えても旅は続きます"))
    def test_neural_acceptance_with_original_key(self):
        class Tok:
            def encode(self,text,out_type):return [text]
            def decode(self,hyp):return hyp[0]
        raw="目標の３分の１に達しました。"
        class Model:
            def translate_batch(self,encoded,**kw):
                return [SimpleNamespace(hypotheses=[["Alcancé un tercio del objetivo."]]) for _ in encoded]
        b=ia.NeuralOPUS.__new__(ia.NeuralOPUS);b.lock=threading.RLock()
        b.models={"ja":(Model(),Tok(),Tok())};b.roots={};b.source_end_tokens={"ja":None}
        b.r49_rpg_japanese=True
        self.assertEqual(b.translate_many("ja",[raw]),["Alcancé 1/3 del objetivo."])
        b.r49_rpg_japanese=False
        self.assertEqual(b.translate_many("ja",[raw]),[None])
if __name__=="__main__":unittest.main()
