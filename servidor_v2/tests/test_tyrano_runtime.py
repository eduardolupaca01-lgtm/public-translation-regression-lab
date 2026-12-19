import hashlib,json,sys,tempfile,unittest,subprocess,shutil,threading
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from tyrano_runtime import *
from web_runtime import make_web_handler
class TyranoTests(unittest.TestCase):
    def fixture(self,root):
        raw=b'<html><head><script src="tyrano/tyrano.js"></script></head><body></body></html>'
        (root/"index.html").write_bytes(raw)
        (root/"web-copy-v1.json").write_text(json.dumps(dict(schema=SCHEMA,index_sha256=hashlib.sha256(raw).hexdigest())))
        (root/"tyrano").mkdir();(root/"tyrano"/"tyrano.js").write_text("/* test */")
        scenes=root/"data"/"scenario";scenes.mkdir(parents=True)
        (scenes/"first.ks").write_text('Hello there.[p]\n[glink text="Choose a path" target="*branch"]\n[iscript]\nDo not translate code\n[endscript]\n*branch\n#Name\n')
        return scenes
    def test_catalog_and_route_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();scenes=self.fixture(root)
            _,_,found=tyrano_profile(root);self.assertEqual(found,scenes)
            items=catalog_tyrano(root,scenes)
            self.assertEqual([x["text"] for x in items["items"]],["Choose a path","Hello there."])
            for path in ("web-copy-v1.json","IA Traductora/.local/Rpg/engine/IATraductora.exe","data/../index.html","data/scenario/first.ks/../","data/bad.exe"):
                with self.assertRaises((ValueError,OSError)):tyrano_path(root,path)
            self.assertEqual(tyrano_path(root,"data/scenario/first.ks"),scenes/"first.ks")
            (root/"index.html").write_text("changed")
            with self.assertRaises(ValueError):tyrano_profile(root)
    def test_http_profile_and_original(self):
        from test_worker import ia, FakeNeural
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();scenes=self.fixture(root)
            engine=root/"IA Traductora"/".local"/"Rpg"/"engine";engine.mkdir(parents=True)
            scenario=scenes/"first.ks";before=scenario.read_bytes()
            service=ia.Service(root,engine,neural=FakeNeural(),web_mode=True)
            self.assertTrue(service.tyrano)
            server=ia.ThreadingHTTPServer(("127.0.0.1",0),make_web_handler(service,ia.make_handler))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            origin="http://127.0.0.1:"+str(server.server_port)
            try:
                with urlopen(origin+"/") as r:
                    self.assertIn(b"/__ia/adapter.js",r.read());self.assertIn("'unsafe-eval'",r.headers["Content-Security-Policy"])
                with urlopen(origin+"/data/scenario/first.ks") as r:self.assertEqual(r.read(),before)
                req=Request(origin+"/__ia/translate_batch",data=json.dumps(dict(source="en",target="es",texts=["Good morning."])).encode(),headers={"X-IA-Token":service.token,"Content-Type":"application/json","Origin":origin})
                with urlopen(req) as r:self.assertEqual(json.load(r)["results"][0]["translated"],"Buen día")
                for route in ("/web-copy-v1.json","/data/%2e%2e/index.html","/IA%20Traductora/.local/Rpg/engine/IATraductora.exe"):
                    with self.assertRaises(HTTPError) as e:urlopen(origin+route)
                    self.assertEqual(e.exception.code,404);e.exception.close()
                self.assertEqual(scenario.read_bytes(),before)
            finally:
                server.shutdown();thread.join(5);server.server_close();service.close()
    def test_legacy_inventory_is_scoped_and_verified(self):
        from test_worker import ia, FakeNeural
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();scenes=self.fixture(root)
            additions={"icon.png":b"icon","custom_ui/menu.html":b"<p>menu</p>",
                       "data/model/legacy.assetbundle":b"opaque", "root.resource":b"opaque"}
            for name,body in additions.items():
                f=root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(body)
            names=["tyrano/tyrano.js","data/scenario/first.ks",*additions]
            manifest=root/ASSETS_FILE
            raw=json.dumps(dict(schema="ia-tyrano-assets-v2",assets=names)).encode()
            manifest.write_bytes(raw)
            receipt=root/"web-copy-v1.json";r=json.loads(receipt.read_text())
            r["tyrano_assets_sha256"]=hashlib.sha256(raw).hexdigest()
            receipt.write_text(json.dumps(r))
            self.assertEqual(load_tyrano_assets(root),set(names))
            (root/"data"/"unlisted.txt").write_text("not in inventory")
            for name in ["data/../index.html","data/native.node","IA Traductora/x.js","web-copy-v1.json",ASSETS_FILE,"data/save/slot.json"]:
                self.assertFalse(safe_v2_name(name),name)
            with self.assertRaises(ValueError):tyrano_path(root,"data/unlisted.txt",set(names))
            engine=root/"IA Traductora"/".local"/"Rpg"/"engine";engine.mkdir(parents=True)
            service=ia.Service(root,engine,neural=FakeNeural(),web_mode=True)
            server=ia.ThreadingHTTPServer(("127.0.0.1",0),make_web_handler(service,ia.make_handler))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            origin="http://127.0.0.1:"+str(server.server_port)
            try:
                for name,body in additions.items():
                    with urlopen(origin+"/"+name) as res:
                        self.assertEqual(res.read(),body)
                        if name.endswith((".assetbundle",".resource")):
                            self.assertEqual(res.headers["Content-Type"],"application/octet-stream")
                for path in ["data/unlisted.txt","web-copy-v1.json",ASSETS_FILE,"package.json"]:
                    with self.assertRaises(HTTPError) as err:urlopen(origin+"/"+path)
                    self.assertEqual(err.exception.code,404);err.exception.close()
            finally:
                server.shutdown();thread.join(5);server.server_close();service.close()
            manifest.write_bytes(raw+b" ")
            with self.assertRaisesRegex(ValueError,"IA_TYRANO_INVENTARIO_CAMBIADO"):tyrano_profile(root)
    @unittest.skipUnless(shutil.which("node"),"Node.js not installed")
    def test_native_tags_and_branch_metadata(self):
        script=TYRANO_ADAPTER.replace("__IA_WEB_TOKEN__",json.dumps("a"*64))
        fixture=Path(__file__).with_name("tyrano_tags_fixture.cjs")
        result=subprocess.run(["node",str(fixture)],input=script,text=True,capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn("TYRANO_TAG_PASS",result.stdout)
if __name__=="__main__":unittest.main()
