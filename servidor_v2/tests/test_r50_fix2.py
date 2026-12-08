import importlib.util,threading,unittest
from pathlib import Path
from types import SimpleNamespace
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ia_r50_fix2",BASE/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)

class R50Fix2(unittest.TestCase):
    def test_typed_envelope(self):
        raw="あら❤　図書館で新しい本を見つけてしまいました❤"
        plan=ia.r52_interjection_plan(raw)
        self.assertEqual(plan,("Vaya","❤","図書館で新しい本を見つけてしまいました","❤"))
        output=ia.r52_join_interjection(raw,plan,"Encontré un libro nuevo en la biblioteca.")
        self.assertEqual(output,"Vaya❤ Encontré un libro nuevo en la biblioteca.❤")
        self.assertIsNone(ia.r50_quality_reason("ja",raw,output))
        self.assertIn("あら、図書館で新しい本を見つけてしまいました",ia.r52_context_variants(raw))
        for bad in ("\\V[2]❤　橋を渡りましょう❤","あら❤　短い❤","未知❤　図書館で新しい本を見つけました❤"):
            self.assertIsNone(ia.r52_interjection_plan(bad))
        numeric="あっ♥　3冊の本を見つけました♥"
        plan=ia.r52_interjection_plan(numeric)
        self.assertIsNone(ia.r52_join_interjection(numeric,plan,"Encontré 4 libros."))
        self.assertIsNone(ia.r52_join_interjection(numeric,plan,"Encontré libros."))
        self.assertIsNone(ia.r52_join_interjection(numeric,plan,"Encontré 3 libros♥."))
        self.assertEqual(ia.r52_join_interjection(numeric,plan,"Encontré 3 libros."),"Ah♥ Encontré 3 libros.♥")
    def test_real_recovery_controlled_candidates(self):
        raw="あら❤　図書館で新しい本を見つけてしまいました❤"
        body=ia.r52_interjection_plan(raw)[2]
        class Tok:
            def encode(self,text,out_type):return [text]
            def decode(self,hyp):return hyp[0]
        class Model:
            def __init__(self):self.calls=[]
            def translate_batch(self,tokens,**kw):
                self.calls.extend((t[0],kw["beam_size"]) for t in tokens)
                return [SimpleNamespace(hypotheses=[["Encontré un libro nuevo en la biblioteca."] if t[0]==body and kw["beam_size"]==1 else [raw]]) for t in tokens]
        b=ia.NeuralOPUS.__new__(ia.NeuralOPUS);b.lock=threading.RLock()
        model=Model();b.models={"ja":(model,Tok(),Tok())};b.roots={};b.source_end_tokens={"ja":None};b.r49_rpg_japanese=True
        self.assertEqual(b.translate_many("ja",[raw]),["Vaya❤ Encontré un libro nuevo en la biblioteca.❤"])
        self.assertIn((body,1),model.calls)
        b.r49_rpg_japanese=False;model.calls=[]
        self.assertEqual(b.translate_many("ja",[raw]),[None])
        self.assertNotIn((body,1),model.calls)
if __name__=="__main__":unittest.main()
