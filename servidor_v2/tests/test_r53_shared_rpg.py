import importlib.util,threading,unittest
from pathlib import Path
from types import SimpleNamespace
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ia_r53",BASE/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)
class SharedRPG(unittest.TestCase):
    def test_strict_percent(self):
        for candidate in ("La probabilidad es del 48 por ciento.","La probabilidad es del cuarenta y ocho por ciento."):
            out=ia.r53_percent_surface("ja","成功率は48%です。",candidate)
            self.assertIn("48%",out)
            self.assertIsNone(ia.r50_quality_reason("ja","成功率は48%です。",out))
        for bad in ("La probabilidad es del 49%.","La probabilidad es del 48.","La probabilidad es del 48% y del 49%."):
            self.assertIsNotNone(ia.r50_quality_reason("ja","成功率は48%です。",bad))
        self.assertEqual(ia.r53_percent_surface("ja","%1の攻撃","Ataque de %1"),"Ataque de %1")
        self.assertIsNone(ia.r53_recovery_plan("\\V[2]成功率は48%です。"))
        self.assertEqual(ia.r53_percent_surface("en","48% chance","48 por ciento"),"48 por ciento")
    def test_quotes_and_kanji_ratio(self):
        original="「（こんにちは。） 」"
        plan=ia.r53_recovery_plan(original)
        self.assertEqual(plan[0],"こんにちは。")
        self.assertEqual(ia.r53_restore(original,plan,"Hola."),"「（Hola.） 」")
        self.assertIsNone(ia.r53_recovery_plan("「こんにちは。」「また明日。」"))
        raw="目標の七割に達しました。"
        p=ia.r53_recovery_plan(raw)
        self.assertIn("70%",p[0])
        self.assertEqual(ia.r53_restore(raw,p,"Alcancé el 70% del objetivo."),"Alcancé el setenta por ciento del objetivo.")
        self.assertIsNone(ia.r53_restore(raw,p,"Alcancé el 60% del objetivo."))
        self.assertIsNone(ia.r53_recovery_plan("七割五分です。"))
        self.assertIsNone(ia.r53_ratio_number("七割りにする"))
        self.assertIsNone(ia.r53_recovery_plan("〔名前〕に話す。"))
    def test_neural_route_not_other_engines(self):
        class Tok:
            def encode(self,text,out_type):return [text]
            def decode(self,hyp):return hyp[0]
        raw="「こんにちは。」"
        class Model:
            def translate_batch(self,tokens,**kwargs):
                return [SimpleNamespace(hypotheses=[["Hola." if t[0]=="こんにちは。" else "こんにちは。"]]) for t in tokens]
        b=ia.NeuralOPUS.__new__(ia.NeuralOPUS);b.lock=threading.RLock()
        b.models={"ja":(Model(),Tok(),Tok())};b.roots={};b.source_end_tokens={"ja":None}
        b.r49_rpg_japanese=True
        self.assertEqual(b.translate_many("ja",[raw]),["「Hola.」"])
        b.r49_rpg_japanese=False
        self.assertEqual(b.translate_many("ja",[raw]),[None])
if __name__=="__main__":unittest.main()
