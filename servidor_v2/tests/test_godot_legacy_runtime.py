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

    def test_embedded_original_manifest_and_no_external_pack(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);side=root/"IA Traductora Godot";side.mkdir()
            exe=root/"Game.exe";exe.write_bytes(b"synthetic combined original; do not execute")
            (root/"override.cfg").write_bytes(OVERRIDE)
            target=dict(kind="embedded-pck",launcher=exe.name,pack=exe.name,launcher_sha256=sha(exe),pack_sha256=sha(exe))
            def owner():
                (side/"owner-v1.json").write_text(json.dumps(dict(target=target)),encoding="utf8")
            owner()
            self.assertEqual(verify_original(root,side,exe.name),[str(exe)])
            extra=root/"data.pck";extra.write_bytes(b"foreign")
            with self.assertRaises(ValueError):verify_original(root,side,exe.name)
            extra.unlink()
            target["pack_sha256"]="0"*64;owner()
            with self.assertRaises(ValueError):verify_original(root,side,exe.name)
            target["pack_sha256"]=sha(exe);owner()
            exe.write_bytes(b"changed")
            with self.assertRaises(ValueError):verify_original(root,side,exe.name)


class LegacyWindowsArchitecture(unittest.TestCase):
    def test_pe_machine_and_optional_header_are_both_required(self):
        import struct
        from godot_legacy_windows_probe import require_pe_arch
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"original.exe"
            def fixture(machine,magic,offset=64,signature=b"PE\0\0"):
                raw=bytearray(90)
                raw[:2]=b"MZ"
                struct.pack_into("<I",raw,60,offset)
                raw[64:68]=signature
                struct.pack_into("<H",raw,68,machine)
                struct.pack_into("<H",raw,84,2)
                struct.pack_into("<H",raw,88,magic)
                path.write_bytes(raw)
            for arch,machine,magic in (("x86",0x014c,0x010b),("x64",0x8664,0x020b)):
                fixture(machine,magic)
                self.assertEqual(require_pe_arch(path,arch),machine)
                with self.assertRaisesRegex(RuntimeError,"architecture differs"):
                    require_pe_arch(path,"x64" if arch=="x86" else "x86")
                fixture(machine,0x020b if arch=="x86" else 0x010b)
                with self.assertRaisesRegex(RuntimeError,"architecture differs"):
                    require_pe_arch(path,arch)
            fixture(0x014c,0x010b,offset=0xffffffff)
            with self.assertRaisesRegex(RuntimeError,"Invalid PE offset"):require_pe_arch(path,"x86")
            fixture(0x014c,0x010b,signature=b"BAD!")
            with self.assertRaisesRegex(RuntimeError,"Invalid PE header"):require_pe_arch(path,"x86")
            path.write_bytes(b"MZ")
            with self.assertRaisesRegex(RuntimeError,"not PE"):require_pe_arch(path,"x86")
            with self.assertRaises(ValueError):require_pe_arch(path,"arm64")

class LegacyNativeControlsReceipt(unittest.TestCase):
    def test_requires_native_receipt_not_console(self):
        from godot_legacy_windows_probe import native_receipt
        observed={
            "Thank you for your help.":"Gracias por tu ayuda.",
            "おはようございます。":"Buenos días.",
            "Next scene":"Siguiente escena",
            "Continue please":"Continúa, por favor.",
        }
        proof={
            "accepted":4,"applied":9,"button_clicks":1,"action_clicks":1,"menu_id":42,
            "action_text":observed["Continue please"],
            "toggle_text":observed["おはようございます。"],
            "menu_text":observed["Thank you for your help."],
            "popup_action":observed["Continue please"],
            "popup_greeting":observed["おはようございます。"],
            "popup_next":observed["Next scene"],
            "unmarked_duplicate":"Continue please","typewriter_text":"Next scene",
            "protected_state":"unchanged",
        }
        record=dict(schema="ia-godot-r13-native-controls-v1",translations=observed,proof=proof)
        self.assertEqual(native_receipt(json.dumps(record),controls=True),observed)
        with self.assertRaises(RuntimeError):native_receipt(json.dumps(observed),controls=True)
        for key in proof:
            bad=dict(proof);bad.pop(key)
            with self.subTest(missing=key),self.assertRaises(RuntimeError):
                native_receipt(json.dumps(dict(record,proof=bad)),controls=True)
        for key,value in (
            ("accepted",3),("applied",8),("applied",9.5),("action_clicks",True),("action_clicks",2),
            ("menu_id",17),("popup_next","Next scene"),("popup_action","Continue please"),
            ("protected_state","changed"),("unmarked_duplicate","Continúa"),("typewriter_text","Siguiente escena"),
        ):
            bad=dict(proof);bad[key]=value
            with self.subTest(invalid=key),self.assertRaises(RuntimeError):
                native_receipt(json.dumps(dict(record,proof=bad)),controls=True)
        invalid=dict(observed);invalid["Next scene"]="Next scene"
        bad=dict(proof);bad["popup_next"]="Next scene"
        with self.assertRaisesRegex(RuntimeError,"Actual Spanish semantic check failed"):
            native_receipt(json.dumps(dict(record,translations=invalid,proof=bad)),controls=True)
        previous=dict(observed);previous.pop("Continue please")
        self.assertEqual(native_receipt(json.dumps(previous)),previous)
        with self.assertRaises(RuntimeError):native_receipt(json.dumps(record))


if __name__=="__main__":unittest.main()
