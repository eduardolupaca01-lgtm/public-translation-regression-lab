"""Synthetic fixtures only, never included game data."""
import tempfile, json, hashlib, unittest, threading, urllib.request, urllib.error
from pathlib import Path
from yofu_profile import *
from launch import Session, Catalog, Bridge, fragments, replace
from collections import Counter
class DummyGame:
    html=b'<html><head></head><body><script src="./assets/index-CRb7ILt1.js"></script></body></html>'
class Tests(unittest.TestCase):
    def test_controls(self):
        src="A {b:blue word}\n{c:red:phrase} {rb:word:reading} {ht} {id}"
        mem={"A":"Artículo","blue word":"palabra azul","phrase":"frase","word":"término"}
        self.assertEqual(list(fragments(src)),list(mem))
        self.assertEqual(replace(src,mem.get),"Artículo {b:palabra azul}\n{c:red:frase} {rb:término:reading} {ht} {id}")
        self.assertEqual(replace("{b:blue word}",lambda _: "mal:control"),"{b:blue word}")
    def test_overlay_and_recovery(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);patch=root/"patch";patch.mkdir();side=root/"side";side.mkdir()
            (patch/"assets").mkdir();(patch/"assets"/"index-CRb7ILt1.js").write_bytes(b"foreign-original")
            token="a"*32;tx=Session(patch,side,lambda:None)
            initial={"session":token,"memory":{"Good morning":"Buenos días"}}
            tx.apply(DummyGame(),token,b"synthetic bundle",b"synthetic runtime",initial)
            self.assertIn(b"ia-yofu-"+token.encode(),(patch/"index.html").read_bytes())
            tx.write({"session":token,"memory":{"Good morning":"Buenos días","Yes":"Sí"}})
            # A modified foreign file is never deleted in recovery.
            p=patch/"assets"/f"ia-yofu-{token}.js";p.write_bytes(b"edit")
            with self.assertRaises(ValueError):tx.recover()
            self.assertEqual(p.read_bytes(),b"edit")
            p.write_bytes(b"synthetic bundle");tx.recover()
            self.assertEqual((patch/"assets"/"index-CRb7ILt1.js").read_bytes(),b"foreign-original")
            self.assertFalse((patch/"index.html").exists())
            (patch/"index.html").write_bytes(b"foreign-index")
            with self.assertRaises(ValueError):tx.apply(DummyGame(),token,b"test",b"test",initial)
            self.assertEqual((patch/"index.html").read_bytes(),b"foreign-index")
    def test_inventory(self):
        class Fixture:
            bundle=b'const x={children:"New Game"}'
            def files(self):return ["data/scenarios/index.json","data/database/index.json","assets/tilemaps/map.json","data/i18n/ui.en.json"]
            def read(self,k):
                d={"data/scenarios/index.json":{"prologue":[{"cmd":"text","text":"Good morning!","name":"Abigail","id":"text_001","voice":"a.ogg"},{"cmd":"choice","choices":[{"text":"Go home","goto":"scene_2","commands":[{"cmd":"warning","text":"Be careful!"}]}]}]},
                "data/database/index.json":{"switches":[{"name":"internal_flag"}],"items":[{"name":"Blue potion","desc":"Heals health","id":"item_001"}]},
                "assets/tilemaps/map.json":{"properties":[{"name":"pages","value":json.dumps([{"name":"Village","commands":[{"cmd":"text","text":"Welcome!"}]}])}]},
                "data/i18n/ui.en.json":{"start":"Start"}}
                return json.dumps(d[k]).encode()
        r,n,c=inventory(Fixture())
        self.assertTrue({"Good morning!","Go home","Be careful!","Blue potion","Heals health","Village","Welcome!","Start","New Game"}<=r.keys())
        self.assertIn("Abigail",n);self.assertNotIn("Abigail",r);self.assertNotIn("text_001",r);self.assertNotIn("scene_2",r);self.assertNotIn("internal_flag",r)
        self.assertEqual(r["Good morning!"],0)
    def test_bridge(self):
        with tempfile.TemporaryDirectory() as td:
            token="b"*32;cat=Catalog(Path(td),Path("unused"),{"New Game":0},set(),{"ui":1},token)
            b=Bridge(cat,token)
            try:
                def post(origin,url=b.url):
                    req=urllib.request.Request(url,data=json.dumps({"texts":["New Game","Yes"],"diag":{"visible":2,"applied":1}}).encode(),headers={"Origin":origin,"Content-Type":"application/json"})
                    return urllib.request.urlopen(req,timeout=3)
                with post("app://game") as res:
                    d=json.load(res);self.assertEqual(d["memory"]["New Game"],"Nueva partida");self.assertEqual(d["memory"]["Yes"],"Sí");self.assertEqual(res.headers["Access-Control-Allow-Origin"],"app://game")
                with self.assertRaises(urllib.error.HTTPError) as err:post("https://example.com")
                self.assertEqual(err.exception.code,403)
                with self.assertRaises(urllib.error.HTTPError):post("app://game",b.url.replace(token,"c"*32))
            finally:b.close()
    def test_anchor_reject(self):
        with self.assertRaises(ValueError):adapt(b"foreign code")
if __name__=="__main__":unittest.main(verbosity=2)
