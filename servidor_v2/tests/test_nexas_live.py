import base64, hashlib, json, os, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from nexas_live import catalog_index, clean_translation, key, process_request, native_parts, native_payload, encode_native
from nexas_runtime import scan, verified_inputs, split_text
class FakeModel:
    def translate_many(self,lang,lines):return ["¡Mañana nos veremos otra vez!"]*len(lines)
class Memory:
    def __init__(self):self.data={}
    def get(self,s):return self.data.get(s)
    def put_many(self,rows):self.data.update(rows)
class LiveTests(unittest.TestCase):
    def test_live_pipeline(self):
        raw=b"@v00000001 We will meet again tomorrow."
        script=SimpleNamespace(strings=[raw])
        index=catalog_index({"synthetic.bin":(script,{0:split_text(raw)})})
        self.assertEqual(list(index),["We will meet again tomorrow."])
        memory=Memory();quality=lambda a,b,c:None
        with tempfile.TemporaryDirectory() as d:
            ident=hashlib.sha256(raw).hexdigest();p=Path(d)/(ident+".json")
            p.write_text(json.dumps({"id":ident,"raw":base64.b64encode(raw).decode()}))
            r=process_request(p,index,FakeModel(),memory,quality)
            self.assertEqual(r["code"],"translated")
            self.assertEqual(r["text"],"¡Mañana nos veremos otra vez!")
            self.assertEqual(process_request(p,index,FakeModel(),memory,quality)["code"],"cached")
            p.write_text(json.dumps({"id":ident,"raw":"AAAA"}))
            self.assertEqual(process_request(p,index,FakeModel(),memory,quality)["code"],"unknown")
            self.assertEqual(process_request(p,{},FakeModel(),memory,quality)["code"],"unknown")
        self.assertIsNone(clean_translation("test","bad\x00",quality))
        self.assertIsNone(clean_translation("test","bad",lambda *_:"reject"))
    def test_native_replacement_preserves_tags(self):
        parts=native_parts("@vA12345678 Hello there@n Again.")
        translations={"Hello there":"¡Hola, señor!","Again.":"Otra vez."}
        data=base64.b64decode(native_payload(parts,translations,True))
        self.assertEqual(data,b"@vA12345678 "+encode_native("¡Hola, señor!",True)+b"@n Otra vez.")
        self.assertEqual(base64.b64decode(native_payload(parts,translations,False)),b"@vA12345678 Hola, senor!@n Otra vez.")
        self.assertIsNone(native_parts("Hello @unknown data"))
        self.assertIsNone(native_parts("protected image.bmp"))
    def test_unprefixed_visible_prose(self):
        raw=b"A synthetic story title."
        scripts=SimpleNamespace(strings=[raw,b"some_asset.bmp",b"ASSET_001"])
        idx=catalog_index({"synthetic.bin":(scripts,{})})
        self.assertIn(raw.decode(),idx)
        self.assertNotIn("some_asset.bmp",idx)
        self.assertNotIn("ASSET_001",idx)
    @unittest.skipUnless(os.getenv("IA_NEXAS_SAMPLE"),"private local sample not supplied")
    def test_real_catalog(self):
        root=Path(os.environ["IA_NEXAS_SAMPLE"])
        entries,_=verified_inputs(SimpleNamespace(exe=root/"Majikoi.exe",script=root/"Script.pac",config=root/"Config.pac"))
        _,cat=scan(entries);idx=catalog_index(cat)
        self.assertGreater(len(idx),10000)
        count=0
        for script,rows in cat.values():
            for i in rows:
                self.assertIn(key(script.strings[i].decode("cp932")),idx)
                count+=1
        self.assertGreater(count,10000)
if __name__=="__main__":unittest.main()
