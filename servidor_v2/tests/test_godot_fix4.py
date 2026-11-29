import json
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from godot_runtime import GodotService,eligible,acceptable
from godot_auto_prepare import load_auto_preparation

class Model:
    def __init__(self):self.calls=[]
    def translate(self,lang,s):
        self.calls.append(s)
        return {"PLAY":"JUGAR","OPTIONS":"OPCIONES","Next scene":"Siguiente escena",
                "Thank you for your help.":"Gracias por tu ayuda."}.get(s,s)

class Fix4Tests(unittest.TestCase):
    def test_menu_source_target_guard(self):
        self.assertTrue(acceptable("PLAY","JUGAR"))
        self.assertTrue(acceptable("OPTIONS","OPCIONES"))
        for s in ("SAVE_KEY","INTERNAL","MENU_START","1234","res://file.gd"):
            self.assertFalse(eligible(s))
        self.assertFalse(acceptable("PLAY","SAVE_KEY"))
        self.assertFalse(acceptable("Next scene","JUGAR"))
        self.assertFalse(acceptable("PLAY","PLAY"))
        self.assertTrue(eligible("Buy courses/upgrades to improve skills."))
        self.assertFalse(eligible("Open res://script.gd"))
        self.assertFalse(eligible("folder/file.txt"))

    def test_background_preserves_priority_and_reuses_committed_memory(self):
        with tempfile.TemporaryDirectory() as d:
            side=Path(d);target="a"*64
            (side/"owner-v1.json").write_text(json.dumps({"target":{"kind":"external-pck","pack_sha256":target}}))
            plan={"schema":"ia-godot-prepare-v1","target_sha256":target,"sources":["PLAY","OPTIONS","Next scene"],"resources":1,"ignored":0,"limited":False}
            path=side/"auto-prepare-v1.json"
            path.write_text(json.dumps(plan))
            model=Model();service=GodotService(side,"modelA",model,lambda *a:None)
            try:
                auto=load_auto_preparation(service,"a"*32)
                self.assertIsNotNone(auto)
                with service.priority_lock:
                    service.live_waiters=1;service.last_live=0
                self.assertFalse(auto.step())
                self.assertEqual(model.calls,[])
                with service.priority_lock:
                    service.live_waiters=0
                self.assertTrue(auto.step())
                self.assertEqual(model.calls,["PLAY"])
                self.assertEqual(service.translate("Thank you for your help."),"Gracias por tu ayuda.")
                self.assertFalse(auto.step())
                with service.priority_lock:service.last_live=0
                self.assertTrue(auto.step());self.assertTrue(auto.step())
                self.assertEqual(auto.done,3)
                self.assertEqual(auto.ready,3)
                record=json.loads((side/"auto-progress-v1.json").read_text())
                self.assertEqual((record["done"],record["total"],record["ready"],record["state"]),(3,3,3,"done"))
                self.assertEqual(service.prepared_snapshot(require_marker=False)["pairs"]["PLAY"],"JUGAR")
                self.assertEqual(service.prepared_snapshot()["pairs"],{})
                self.assertEqual(service.translate("OPTIONS"),"OPCIONES")
                self.assertEqual(model.calls.count("OPTIONS"),1)
                auto.close()
            finally:service.close()
            service=GodotService(side,"modelA",Model(),lambda *a:None)
            try:
                auto=load_auto_preparation(service,"b"*32)
                self.assertIsNotNone(auto)
                self.assertEqual((auto.done,auto.initial_done,auto.ready),(3,3,3))
                with service.priority_lock:service.last_live=0
                while auto.step():pass
                self.assertEqual(auto.done,3)
                self.assertEqual(service.neural.calls,[])
                auto.close()
                plan["target_sha256"]="b"*64
                path.write_text(json.dumps(plan))
                self.assertIsNone(load_auto_preparation(service,"c"*32))
            finally:service.close()

if __name__=="__main__":unittest.main()
