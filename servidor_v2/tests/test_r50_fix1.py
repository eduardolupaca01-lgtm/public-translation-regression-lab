import importlib.util, threading, unittest
from pathlib import Path
from types import SimpleNamespace
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ia_r50_fix1",BASE/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)
class R50Fix1(unittest.TestCase):
    def test_preserve_order_and_quantity(self):
        src="120センチの旗♥が風で揺れます❤"
        raw="La bandera de 120 centímetros ondea al viento."
        out=ia.r51_restore_ornaments("ja",src,raw)
        self.assertEqual(ia.r51_ornament_signature(out),("♥","❤"))
        self.assertTrue(out.endswith("❤"))
        self.assertIsNone(ia.r50_quality_reason("ja",src,out))
        self.assertIsNotNone(ia.r50_quality_reason("ja",src,raw))
        self.assertEqual(ia.r51_restore_ornaments("ja",src,"La bandera de 121 centímetros ondea."),"La bandera de 121 centímetros ondea.")
        self.assertEqual(ia.r51_restore_ornaments("ja",src,"La bandera de 120 centímetros♡ ondea al viento♡"),"La bandera de 120 centímetros♥ ondea al viento❤")
        self.assertEqual(ia.r51_restore_ornaments("en",src,raw),raw)
        self.assertIsNone(ia.r51_ornament_plan("\\V[2]♥進む"))
        self.assertIsNone(ia.r51_ornament_plan("こんにちは。\n進もう♥"))
    def test_context_recovery_not_fragment_reinference(self):
        src="あっ❤　宝箱を見つけました❤"
        plain=ia.r51_ornament_plan(src)[0].strip()
        self.assertIn(plain,ia.r50_variants(src))
        class Tok:
            def encode(self,text,out_type):return [text]
            def decode(self,hyp):return hyp[0]
        class Model:
            def __init__(self):self.calls=[]
            def translate_batch(self,tokens,**kw):
                self.calls.extend(t[0] for t in tokens)
                return [SimpleNamespace(hypotheses=[["Ah, encontré un cofre."] if t[0]==plain else [src]]) for t in tokens]
        b=ia.NeuralOPUS.__new__(ia.NeuralOPUS);b.lock=threading.RLock()
        model=Model();b.models={"ja":(model,Tok(),Tok())};b.roots={};b.source_end_tokens={"ja":None};b.r49_rpg_japanese=True
        out=b.translate_many("ja",[src])[0]
        self.assertIsInstance(out,str);self.assertIn("cofre",out)
        self.assertEqual(ia.r51_ornament_signature(out),("❤","❤"))
        self.assertIsNone(ia.r50_quality_reason("ja",src,out))
        self.assertIn(plain,model.calls)
if __name__=="__main__":unittest.main()
