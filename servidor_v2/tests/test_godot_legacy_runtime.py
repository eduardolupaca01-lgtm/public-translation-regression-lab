"""Production legacy protocol regressions; no inference substitutes in release."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from godot_legacy_runtime import LegacyMailbox, SCHEMA, atomic_record, read_record, verify_original, OVERRIDE
from godot_runtime import GodotService, sha

class Fake:
    def translate(self,lang,source):
        return {"Thank you.":"Gracias.","おはようございます。":"Buenos días."}.get(source,source)

class LegacyProtocol(unittest.TestCase):
    def test_auth_sequence_and_cache(self):
        with tempfile.TemporaryDirectory() as d:
            side=Path(d)
            svc=GodotService(side,"legacy-model",Fake(),lambda *a:None)
            m=LegacyMailbox(side,svc)
            try:
                self.assertFalse(m.serve_one())
                self.assertEqual(len(m.token),64)
                for seq,source,target in ((1,"Thank you.","Gracias."),(2,"おはようございます。","Buenos días."),(3,"Thank you.","Gracias.")):
                    atomic_record(m.folder/"request.json",dict(schema=SCHEMA,token=m.token,seq=seq,source=source))
                    self.assertTrue(m.serve_one())
                    reply=read_record(m.folder/"reply.json")
                    self.assertEqual((reply["seq"],reply["source"],reply["text"]),(seq,source,target))
                    (m.folder/"reply.json").unlink()
                self.assertEqual(svc.stats()["model_calls"],{"en":1,"ja":1})
                self.assertEqual(svc.stats()["cache_hits"],1)
                atomic_record(m.folder/"request.json",dict(schema=SCHEMA,token=m.token,seq=2,source="Thank you."))
                with self.assertRaises(ValueError):m.serve_one()
                self.assertEqual(m.seq,3)
            finally:
                svc.close();m.close()
            self.assertFalse(m.folder.exists())
            self.assertEqual(sorted(p.name for p in side.iterdir()),["memory-v1.sqlite3"])
    def test_reject_malformed_or_foreign_without_translation(self):
        samples=[b"",b'{"schema":',b"{}",b'{"seq":1,"seq":2}',b"x"*65537]
        with tempfile.TemporaryDirectory() as d:
            side=Path(d);svc=GodotService(side,"legacy-model",Fake(),lambda *a:None)
            try:
                for raw in samples:
                    m=LegacyMailbox(side,svc)
                    try:
                        (m.folder/"request.json").write_bytes(raw)
                        with self.assertRaises(ValueError):m.serve_one()
                        self.assertFalse((m.folder/"reply.json").exists())
                    finally:m.close()
                m=LegacyMailbox(side,svc)
                try:
                    atomic_record(m.folder/"request.json",dict(schema=SCHEMA,token="0"*64,seq=1,source="Thank you."))
                    with self.assertRaises(ValueError):m.serve_one()
                finally:m.close()
                self.assertEqual(svc.stats()["model_calls"],{"en":0,"ja":0})
            finally:svc.close()
    def test_original_manifest_and_extra_pack_identity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);side=root/"IA Traductora Godot";side.mkdir()
            exe=root/"Game.exe";exe.write_bytes(b"synthetic exe; do not execute")
            pack=root/"data.pck";pack.write_bytes(b"synthetic pack")
            extra=root/"Dialogs.pck";extra.write_bytes(b"synthetic extra")
            (root/"override.cfg").write_bytes(OVERRIDE)
            target=dict(kind="external-pck",launcher=exe.name,pack=pack.name,launcher_sha256=sha(exe),pack_sha256=sha(pack),extras_sha256={extra.name:sha(extra)})
            (side/"owner-v1.json").write_text(json.dumps(dict(target=target)),encoding="utf8")
            self.assertEqual(verify_original(root,side,exe.name),[str(exe),"-main_pack",str(pack)])
            with self.assertRaises(ValueError):verify_original(root,side,"../Game.exe")
            extra.write_bytes(b"changed extra")
            with self.assertRaises(ValueError):verify_original(root,side,exe.name)

if __name__=="__main__":unittest.main()
