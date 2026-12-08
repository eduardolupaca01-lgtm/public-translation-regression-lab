import sys,unittest,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import IATraductora as ia
import godot_japanese as gj
from godot_runtime import GodotService
class Recovery(unittest.TestCase):
    def test_future_quantity(self):
        raw="開館まであと半年になろうとしていた"
        out=ia.r64_fixed(raw)
        self.assertEqual(out,"Faltaba aproximadamente medio año para la apertura.")
        self.assertIsNone(ia.r50_quality_reason("ja",raw,out))
        self.assertIsNotNone(ia.r64_time_reason(raw,"Ya han pasado seis meses desde la apertura."))
        self.assertEqual(ia.r64_fixed("2回"),"2 veces")
        self.assertEqual(ia.r64_fixed("1人"),"1 persona")
    def test_kana_and_decorated_sentences(self):
        self.assertEqual(gj.romanize("ミナ"),"Mina")
        self.assertEqual(gj.romanize("けんた"),"Kenta")
        self.assertEqual(gj.romanize("フレイラ"),"Fureira")
        self.assertIsNone(gj.romanize("東京"))
        class Model:
            def translate(self,lang,s):
                return {"明日は休みです。":"Mañana es festivo.","公園に行きます":"Iré al parque"}.get(s,s)
        def valid(lang,src,out):return gj.reason(ia.native_quality_reason,lang,src,out,{"ミナ":"Mina"})
        self.assertEqual(gj.recover(Model(),"「明日は休みです。公園に行きます♥」",{"ミナ":"Mina"},valid),
                         "「Mañana es festivo. Iré al parque♥」")
        self.assertIsNone(gj.recover(Model(),"「明日は休みです。未知の文です♥」",{"ミナ":"Mina"},valid))
        self.assertEqual(gj.recover(Model(),"ミナ",{"ミナ":"Mina"},valid),"Mina")
        self.assertEqual(gj.recover(Model(),"俺の名前は健太(けんた)",{},valid),"Me llamo Kenta.")
    def test_versioned_profile_preserves_database(self):
        with tempfile.TemporaryDirectory() as d:
            side=Path(d);sha="a"*64
            (side/"owner-v1.json").write_text(json.dumps({"target":{"pack_sha256":sha}}))
            (side/"auto-prepare-v6.json").write_text(json.dumps({"schema":"ia-godot-prepare-v1","target_sha256":sha,"speaker_names":["ミナ"]}))
            class Model:
                def translate(self,lang,s):return "Mañana es festivo." if s=="明日は休みです。" else s
            service=GodotService(side,"model",Model(),ia.native_quality_reason)
            try:
                self.assertNotEqual(service.identity,"model")
                service.db.execute("INSERT INTO memory VALUES(?,?,?)",("model","ミナ","Otra persona"));service.db.commit()
                self.assertEqual(service.translate("ミナ"),"Mina")
                self.assertEqual(service.translate("「明日は休みです。♥"),"「Mañana es festivo.♥")
                self.assertEqual(service.db.execute("SELECT target FROM memory WHERE model='model'").fetchone()[0],"Otra persona")
            finally:service.close()
if __name__=="__main__":unittest.main()
