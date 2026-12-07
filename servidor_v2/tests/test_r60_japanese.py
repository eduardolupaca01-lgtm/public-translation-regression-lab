import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import IATraductora as ia
def wire(text,names):
    return ia.R60_NAMES_WIRE+json.dumps([text,names],ensure_ascii=False,separators=(",",":"))
class TypedNames(unittest.TestCase):
    def test_quality(self):
        raw="明日は Luna と図書館に行きます。"
        key=wire(raw,["Luna"])
        self.assertIsNone(ia.r50_quality_reason("ja",key,"Mañana iré a la biblioteca con Luna."))
        for out in ("Mañana iré a la biblioteca con Lunana.","¡Luna!","Mañana iré a la biblioteca."):
            self.assertIsNotNone(ia.r50_quality_reason("ja",key,out))
        self.assertIsNone(ia.r60_decode(wire(raw,["Other"])))
    def test_marker_roundtrip(self):
        raw="明日は Luna と Mina に本を渡します。"
        marker,slots=ia.r60_marker_plan(raw,["Luna","Mina"])
        a,b=slots[0][0],slots[1][0]
        self.assertEqual(ia.r60_restore_markers("Entregaré un libro a la persona "+a+" y al personaje "+b+".",slots),"Entregaré un libro a Luna y a Mina.")
        self.assertIsNone(ia.r60_restore_markers("Solo "+a,slots))
        self.assertIsNone(ia.r60_restore_markers(a+" y "+a+" y "+b,slots))
    def test_intro(self):
        text="私は Luna 、25歳の大学3年生です。"
        key=wire(text,["Luna"])
        out=ia.r60_intro(text,["Luna"])
        self.assertEqual(out,"Soy Luna. Tengo 25 años y curso el 3.º año de universidad.")
        self.assertIsNone(ia.r50_quality_reason("ja",key,out))
        self.assertIsNone(ia.r60_intro(text+"明日は休みです。",["Luna"]))
    def test_constrained_candidate_and_marker(self):
        class Fake:
            def __init__(self):self.calls=[]
            def _translate_many_base(self,lang,values,required=None):
                self.calls.append((values,required))
                if required:return ["Mañana iré con Lunana."]
                ids=ia.re.findall(r"970\d{3}",values[0])
                return ["Mañana iré a la biblioteca con la persona "+ids[0]+"."]
        text="明日は Luna と図書館に行きます。";k=wire(text,["Luna"]);f=Fake()
        self.assertEqual(ia.r60_named_neural(f,k,ia.r60_decode(k)),"Mañana iré a la biblioteca con Luna.")
        self.assertEqual(f.calls[0][1],{text:["Luna"]})
    def test_old_sqlite_bad_key_never_reused(self):
        import hashlib,tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"IA Traductora"/".local"/"Rpg").mkdir(parents=True)
            memory=ia.TranslationMemory(root)
            raw="明日は Luna と図書館に行きます。"
            typed=wire(raw,["Luna"])
            old="Mañana iré con Lunana a la biblioteca."
            good="Mañana iré a la biblioteca con Luna."
            key=lambda value:hashlib.sha256(("ja\0"+value).encode()).hexdigest()
            try:
                self.assertTrue(memory.put(key(raw),"ja",raw,old))
                memory.r50_rpg=True
                self.assertIsNone(memory.get(key(typed),"ja",typed))
                self.assertFalse(memory.put(key(typed),"ja",typed,old))
                self.assertTrue(memory.put(key(typed),"ja",typed,good))
                self.assertEqual(memory.get(key(typed),"ja",typed),good)
                self.assertEqual(memory.get(key(raw),"ja",raw),old)
            finally:memory.close()
if __name__=="__main__":unittest.main()
