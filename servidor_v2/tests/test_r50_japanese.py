import importlib.util,hashlib,sqlite3,tempfile,threading,unittest
from pathlib import Path
from types import SimpleNamespace
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ia_r50",BASE/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)
class R50Japanese(unittest.TestCase):
    def test_fixed_and_context(self):
        self.assertEqual(ia.r50_fixed("補正なし。"),"Sin modificadores.")
        self.assertEqual(ia.r50_fixed("味方の防御力が上昇する。"),"Aumenta la defensa del aliado.")
        src="2周目やチャレンジを楽しみたい時おすすめ。"
        self.assertEqual(ia.r50_fixed(src),"Recomendado para la partida 2 o si buscas un reto.")
        self.assertEqual(ia.r50_fixed("2周目やチャレンジを楽しみたい時におすすめ。"),ia.r50_fixed(src))
        self.assertEqual(ia.r50_fixed("2周目やチャレンジを楽しみたい時はこの難易度がおすすめ。"),ia.r50_fixed(src))
        self.assertIsNone(ia.r50_fixed("これは別の文章です。"))
        src="2周目のプレイです。"
        self.assertEqual(ia.r50_surface("ja",src,"Es la segunda partida."),"Es la partida 2.")
        self.assertEqual(ia.r50_surface("ja",src,"Es la tercera partida."),"Es la tercera partida.")
        self.assertIsNotNone(ia.r50_quality_reason("ja",src,"Es la semana 2."))
        self.assertIsNone(ia.r50_quality_reason("ja",src,"Es la partida 2."))
        self.assertIn("2回目のプレイです。",ia.r50_variants(src))
        self.assertFalse(any("のプレイのプレイ" in x for x in ia.r50_variants(src)))
    def test_semantic_cache_isolation(self):
        src="今日はいい天気です。";bad="Me encanta la tos fea.";good="Hoy hace buen tiempo."
        self.assertIsNone(ia.native_quality_reason("ja",src,bad))
        self.assertIsNotNone(ia.r50_quality_reason("ja",src,bad))
        self.assertIsNone(ia.r50_quality_reason("ja","咳が出る。","Tengo tos."))
        self.assertIsNotNone(ia.r50_quality_reason("ja",src,"Es un pastelito."))
        self.assertIsNone(ia.r50_quality_reason("ja","ケーキを食べる。","Como un pastel."))
        self.assertIsNone(ia.r50_quality_reason("en","I have a cough.","Tengo tos."))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"IA Traductora"/".local"/"Rpg").mkdir(parents=True)
            mem=ia.TranslationMemory(root);key=hashlib.sha256(("ja\0"+src).encode()).hexdigest()
            self.assertTrue(mem.put(key,"ja",src,bad))
            self.assertEqual(mem.get(key,"ja",src),bad)
            mem.r50_rpg=True
            self.assertIsNone(mem.get(key,"ja",src))
            self.assertFalse(mem.put(key,"ja",src,bad))
            self.assertEqual(mem.db.execute("select count(*) from translations").fetchone()[0],1)
            self.assertTrue(mem.put(key,"ja",src,good))
            self.assertEqual(mem.get(key,"ja",src),good)
            mem.close()
    def test_decorated_and_variant_inference(self):
        class Tokenizer:
            def encode(self,text,out_type):return [text]
            def decode(self,hyp):return hyp[0]
        class Model:
            def translate_batch(self,encoded,**kw):
                return [SimpleNamespace(hypotheses=[[{"おはよう。":"Buenos días.","進みましょう。":"Avancemos."}.get(t[0],"Me encanta la tos fea.")]]) for t in encoded]
        b=ia.NeuralOPUS.__new__(ia.NeuralOPUS);b.lock=threading.RLock()
        b.models={"ja":(Model(),Tokenizer(),Tokenizer())};b.roots={};b.source_end_tokens={"ja":None};b.r49_rpg_japanese=True
        raw="おはよう。♥進みましょう。"
        self.assertEqual(b.translate_many("ja",[raw]),["Buenos días.♥Avancemos."])
        self.assertIsNone(ia.r50_decoration_parts("\\V[2]♥進む"))
        self.assertEqual(ia.r50_variants("2人と3人に渡す。"),[])
if __name__=="__main__":unittest.main()
