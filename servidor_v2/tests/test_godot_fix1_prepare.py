"""Deterministic Godot-only tests; no fake model is shipped."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import threading
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from godot_runtime import GodotService, handler, sha
from godot_prepare import checked_plan, prepare_batch, run_prepare

PAIRS={"Thank you for your help.":"Gracias por tu ayuda.","おはようございます。":"Buenos días.","Continue please":"Continúa, por favor."}
class Fake:
    def __init__(self):self.calls=[]
    def translate_many(self,lang,sources):
        self.calls.append((lang,list(sources)))
        return [PAIRS.get(s,s) for s in sources]
    def translate(self,lang,s):
        return self.translate_many(lang,[s])[0]

class GodotFix1Preparation(unittest.TestCase):
    def test_batch_cache_and_rejections(self):
        with tempfile.TemporaryDirectory() as d:
            side=Path(d);model=Fake();service=GodotService(side,"model",model,lambda *a:None)
            try:
                prepare_batch(service,list(PAIRS)+["Unchanged source"])
                self.assertEqual(service.stats()["model_calls"],{"en":3,"ja":1})
                self.assertEqual(service.stats()["accepted"],3)
                self.assertEqual(service.stats()["rejected"],1)
                self.assertEqual(len(model.calls),2)
                self.assertEqual(dict(service.db.execute("SELECT source,target FROM memory")),PAIRS)
                prepare_batch(service,list(PAIRS))
                self.assertEqual(service.stats()["cache_hits"],3)
                self.assertEqual(len(model.calls),2)
                self.assertEqual(service.prepared_snapshot()["pairs"],{})
                (side/"prepared-v1.json").write_text(json.dumps({"schema":"ia-godot-prepared-v1","model":"model"}),"utf8")
                self.assertEqual(service.prepared_snapshot()["pairs"],PAIRS)
                service.db.execute("INSERT INTO memory VALUES(?,?,?)",("other-model","Other text","Otro texto"))
                service.db.execute("INSERT INTO memory VALUES(?,?,?)",("model","3 apples","4 manzanas"))
                service.db.commit()
                self.assertEqual(service.prepared_snapshot()["pairs"],PAIRS)
                self.assertEqual(len(model.calls),2)
                server=ThreadingHTTPServer(("127.0.0.1",0),handler(service))
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                try:
                    url=f"http://127.0.0.1:{server.server_port}/prepared"
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(urllib.request.Request(url,data=b"{}",method="POST"),timeout=5)
                    self.assertEqual(ctx.exception.code,403)
                    request=urllib.request.Request(url,data=b"{}",headers={"Authorization":"Bearer "+service.token},method="POST")
                    with urllib.request.urlopen(request,timeout=5) as response:
                        self.assertEqual(json.load(response)["pairs"],PAIRS)
                    request=urllib.request.Request(url,data=b'{"source":"Other text"}',headers={"Authorization":"Bearer "+service.token},method="POST")
                    with self.assertRaises(urllib.error.HTTPError) as ctx:urllib.request.urlopen(request,timeout=5)
                    self.assertEqual(ctx.exception.code,400)
                finally:
                    server.shutdown();thread.join(5);server.server_close()
            finally:service.close()
            model=Fake();service=GodotService(side,"model",model,lambda *a:None)
            try:
                self.assertEqual(service.prepared_snapshot()["pairs"],PAIRS)
                self.assertEqual(model.calls,[])
            finally:service.close()

    def test_prepare_owned_plan_no_game_launch_and_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);side=root/"IA Traductora Godot";engine=side/"engine";engine.mkdir(parents=True)
            hook=root/"ia_godot_bridge";hook.mkdir()
            (hook/"bridge.gd").write_bytes(b"test adapter")
            (root/"override.cfg").write_bytes(b"test activation")
            (root/"Game.exe").write_bytes(b"synthetic original; never execute")
            (engine/"IATraductora.exe").write_bytes(b"synthetic worker")
            for lang in ("en","ja"):
                folder=engine/"models"/("opus_"+lang+"_es");folder.mkdir(parents=True)
                for n in ("model.bin","source.spm","target.spm","config.json"):(folder/n).write_bytes(b"synthetic QA")
            files={p.relative_to(engine).as_posix():sha(p) for p in engine.rglob("*") if p.is_file()}
            target=sha(root/"Game.exe")
            owner={"schema":"ia-servidor-godot-r1","bridge_sha256":sha(hook/"bridge.gd"),"override_sha256":sha(root/"override.cfg"),
                   "engine_sha256":files,"target":{"kind":"embedded-pck","pack_sha256":target}}
            (side/"owner-v1.json").write_text(json.dumps(owner),"utf8")
            nonce="a"*32
            plan={"schema":"ia-godot-prepare-v1","target_sha256":target,"sources":list(PAIRS),"resources":1,"ignored":2,"limited":False}
            path=side/f"prepare-{nonce}.json";path.write_text(json.dumps(plan),"utf8")
            self.assertEqual(checked_plan(plan,target),list(PAIRS))
            for bad in (dict(plan,sources=["Hello %s"]),dict(plan,sources=["Next scene"]*2),dict(plan,target_sha256="0"*64)):
                with self.assertRaises(ValueError):checked_plan(bad,target)
            model=Fake()
            with self.assertRaisesRegex(ValueError,"BLOQUEADA"):run_prepare(root,engine,nonce,lambda _:model,lambda *a:None)
            (root/".ia-godot-install.lock").touch()
            (side/"active.lock").touch()
            with self.assertRaisesRegex(ValueError,"CERRAR_JUEGO"):run_prepare(root,engine,nonce,lambda _:model,lambda *a:None)
            (side/"active.lock").unlink()
            run_prepare(root,engine,nonce,lambda _:model,lambda *a:None)
            result=json.loads((side/f"prepare-result-{nonce}.json").read_text("utf8"))
            self.assertEqual((result["accepted"],result["cache_hits"],result["rejected"]),(3,0,0))
            self.assertFalse((side/"active.lock").exists())
            self.assertEqual(sha(root/"Game.exe"),target)
            self.assertFalse(list(side.glob("session-*.json")))
            self.assertFalse((side/"memory-v1.sqlite3-wal").exists())
            second="b"*32
            (side/f"prepare-{second}.json").write_text(json.dumps(plan),"utf8")
            again=Fake()
            run_prepare(root,engine,second,lambda _:again,lambda *a:None)
            self.assertEqual(again.calls,[])
            result=json.loads((side/f"prepare-result-{second}.json").read_text("utf8"))
            self.assertEqual((result["accepted"],result["cache_hits"],result["rejected"]),(0,3,0))

if __name__=="__main__":unittest.main()
