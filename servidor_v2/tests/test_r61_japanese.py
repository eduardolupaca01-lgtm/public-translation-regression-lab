import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import IATraductora as ia
class AliasRecovery(unittest.TestCase):
    def test_exact_aliases_and_collision(self):
        text="明日は Nora と Mika に本を渡します。田中も来ます。"
        src,slots=ia.r61_alias_plan(text,["Nora","Mika"])
        self.assertNotIn("Nora",src);self.assertNotIn("Mika",src)
        self.assertIn("田中",src)
        self.assertNotIn("Tanaka",[s[0] for s in slots])
        a,b=slots[0][0],slots[1][0]
        self.assertEqual(ia.r61_restore_aliases("Entregaré un libro a "+a+" y a "+b+".",slots),
                         "Entregaré un libro a Nora y a Mika.")
        self.assertIsNone(ia.r61_restore_aliases("Entregaré un libro a "+a+".",slots))
        self.assertIsNone(ia.r61_restore_aliases(a+" "+a+" "+b,slots))
        self.assertIsNone(ia.r61_restore_aliases("Nora y "+a+" y "+b,slots))
    def test_alias_after_bad_direct(self):
        class Fake:
            def __init__(self):self.calls=[]
            def _translate_many_base(self,lang,values,required=None):
                self.calls.append(values[0])
                if "Nora" in values[0]:return ["Mañana iré con Norana a la biblioteca."]
                if required:return ["Mañana iré a la biblioteca con "+required[values[0]][0]+"."]
                return [None]
        raw="明日は Nora と図書館に行きます。";names=["Nora"]
        wire=ia.R60_NAMES_WIRE+json.dumps([raw,names],ensure_ascii=False,separators=(",",":"))
        f=Fake()
        self.assertEqual(ia.r60_named_neural(f,wire,ia.r60_decode(wire)),"Mañana iré a la biblioteca con Nora.")
        self.assertEqual(len(f.calls),2)
        self.assertIsNone(ia.r50_quality_reason("ja",wire,"Mañana iré a la biblioteca con Nora."))
        legacy="IA_RPG_NAMES_V1:"+wire[len(ia.R60_NAMES_WIRE):]
        self.assertNotEqual(legacy,wire)
        self.assertEqual(ia.r60_decode(legacy),ia.r60_decode(wire))
        self.assertIsNotNone(ia.r50_quality_reason("ja",legacy,"Mañana iré con Norana."))
    def test_repeated_alias_keeps_count(self):
        source,slots=ia.r61_alias_plan(" Nora は Nora の本を読みます。",["Nora"])
        alias=slots[0][0]
        self.assertIsNone(ia.r61_restore_aliases(alias+" lee su libro.",slots))
        self.assertEqual(ia.r61_restore_aliases(alias+" lee el libro de "+alias+".",slots),
                         "Nora lee el libro de Nora.")
    def test_alternative_alias_profile_and_case(self):
        text="明日は Nora と図書館に行きます。"
        source,slots=ia.r61_alias_plan(text,["Nora"],1)
        alias=slots[0][0]
        self.assertIn(" "+alias+" ",source)
        self.assertIsNone(ia.r61_restore_aliases("Voy con "+alias.lower()+".",slots))
        class Fake:
            def __init__(self):self.calls=[]
            def _translate_many_base(self,lang,values,required=None):
                self.calls.append(values[0])
                if "田中" in values[0]:return [None]
                return ["Mañana iré a la biblioteca con "+required[values[0]][0]+"."]
        f=Fake()
        self.assertEqual(ia.r61_alias_neural(f,text,["Nora"]),"Mañana iré a la biblioteca con Nora.")
        self.assertEqual(len(f.calls),2)
if __name__=="__main__":unittest.main()
