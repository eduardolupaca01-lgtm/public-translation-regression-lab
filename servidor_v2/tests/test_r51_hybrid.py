import hashlib,importlib.util,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ia_r51",BASE/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)
class Hybrid(unittest.TestCase):
    def test_verified_profile_and_rpg_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            before=b'<div id="uiLayer"></div><script src="js/boot.js?v=1.00"></script>'
            adapter=b"synthetic fixture"
            after=before.replace(b'<script',b'<script src="js/ia-hybrid-r51.js?v=51.4"></script>\n<script',1)
            side=root/"IA Traductora";engine=side/".local"/"Rpg"/"engine";engine.mkdir(parents=True)
            sha=lambda b:hashlib.sha256(b).hexdigest()
            files={"package.json":b'{"main":"www/index.html"}',"nw.dll":b"fixture","www/index.html":after,"www/data/mv/System.json":b"\xef\xbb\xbf{}","www/js/ia-hybrid-r51.js":adapter}
            for p in ("js/lib/phaser.min.js","js/lib/mv/Game_Message.js","js/lib/mv/Game_Interpreter.js","js/mv/bridge.js","data/bundle.js","js/core/ui.js","js/core/storage.js","js/boot.js"):files["www/"+p]=b"fixture"
            files["IA Traductora/install/hybrid/index.original.html"]=before
            files["IA Traductora/install/hybrid/receipt.json"]=json.dumps(dict(schema="ia-rpg-hybrid-v1",build="RPG-HYBRID-R51-FIX4-20261206",before_sha256=sha(before),after_sha256=sha(after),adapter_sha256=sha(adapter),worker_sha256="a"*64)).encode()
            files["IA Traductora/owner-v1.json"]=json.dumps(dict(schema="ia-traductora-owner-v1",worker_sha256="a"*64)).encode()
            for p,b in files.items():
                f=root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
            session="b"*32
            self.assertEqual(ia.hybrid_game_root(root,engine,session),(root,root/"www"))
            model=Mock()
            with unittest.mock.patch.object(ia,"NeuralOPUS",return_value=model):
                service=ia.Service(root,engine,hybrid_session=session)
                self.assertTrue(model.r49_rpg_japanese);self.assertTrue(service.memory.r50_rpg)
                service.hybrid_parent=123
                descriptor=ia.publish(service,24123)
                self.assertEqual(descriptor.name,"hybrid-"+session+".json")
                self.assertEqual(json.loads(descriptor.read_text())["session"],session)
                self.assertFalse((root/"www"/"data"/"IATraductora").exists(),"hybrid descriptor belongs only to sidecar")
                service.close()
            (root/"www/index.html").write_bytes(before)
            with self.assertRaises(ValueError):ia.hybrid_game_root(root,engine,session)
if __name__=="__main__":unittest.main()
