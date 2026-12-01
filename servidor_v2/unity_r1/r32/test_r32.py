import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import r32_approval as a
import r32_transaction as t
import r32_il2cpp as i
import r32_router as r
from source_audit import blob,manifest
from r32_errors import code,parser_code
from types import SimpleNamespace
class Contracts(unittest.TestCase):
    def test_gate_never_accepts_boolean_only(self):
        for fn in (a.coverage_gate,lambda x:a.native_gate(x,(960,720)),a.validate):
            with self.assertRaises(ValueError):fn({"pass":True})
    def test_exact_native_resources(self):
        self.assertEqual(len(a.TARGETS),3)
        self.assertEqual(a.PROOF["files"][0]["new"],a.TABLE_NEW)
        self.assertEqual(a.PROOF["catalog_sha256"],a.CATALOG_NEW)
    def test_legacy_restore_requires_owned_receipt(self):
        old={k:v[0] for k,v in a.previous.TARGETS.items()}
        prior={k:v[1] for k,v in a.previous.TARGETS.items()}
        current={k:v[1] for k,v in a.TARGETS.items()}
        self.assertEqual(i.classify(prior,{"inventory":old},True,False),"legacy")
        self.assertEqual(i.classify(old,{"inventory":old},True,False),"available")
        self.assertEqual(i.classify(current,{"inventory":old},True,True),"installed")
        with self.assertRaises(ValueError):i.classify(prior,{"inventory":old},False,False)
    def test_unknown_profile_held(self):
        with patch.object(r,"choose",return_value="none"),patch.object(r.il2cpp,"install") as call:
            with self.assertRaises(ValueError):r.execute("install",Path("foreign.exe"),Path("source.exe"))
            call.assert_not_called()
    def test_legacy_allows_restore_not_install(self):
        exe=Path(a.EXE)
        with patch.object(r,"choose",return_value=a.PROFILE),patch.object(a,"load",return_value={}),patch.object(i,"status",return_value="legacy"),patch.object(i,"install") as call:
            with self.assertRaises(ValueError):r.execute("install",exe,exe)
            call.assert_not_called()
        with patch.object(r,"choose",return_value=a.PROFILE),patch.object(a,"load",return_value={}),patch.object(i,"status",side_effect=["legacy","available"]),patch.object(i,"restore") as call:
            self.assertEqual(r.execute("restore",exe)["state"],"available")
            call.assert_called_once()
    def test_stable_manifest_and_scope(self):
        self.assertEqual(len(manifest()),318)
        self.assertEqual(len(blob(b"fixture")),40)
        self.assertEqual(r.report(a.PROFILE,"installed")["rows"],20)
        self.assertFalse(r.report(a.PROFILE,"installed")["full_install"])
    def test_recovery_after_partial_write_and_repeat_cache(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"game";root.mkdir()
            side=root/"IA Traductora";side.mkdir();candidate=Path(d)/"new";candidate.mkdir()
            original={"a":b"original a","b":b"original b","c":b"original c","game.exe":b"fixture"}
            translated={k:("translated "+k).encode() for k in ("a","b","c")}
            inv={k:t.sha(v) for k,v in original.items()}
            targets={k:(inv[k],t.sha(v)) for k,v in translated.items()}
            for k,v in original.items():(root/k).write_bytes(v)
            for j,v in enumerate(translated.values()):(candidate/("%02d-new.bin"%j)).write_bytes(v)
            pin="a"*64;t.publish_cache(root,side,targets,candidate,pin,18);cache=side/t.CACHE
            def action(install,replace=t.replace):
                return t.transition(root,cache,inv,targets,pin,install,lambda:None,replace)
            calls=[]
            def interrupt(path,before,after,side):
                if calls:raise RuntimeError("simulated-stop")
                calls.append(path);t.replace(path,before,after,side)
            with self.assertRaisesRegex(RuntimeError,"simulated-stop"):action(True,interrupt)
            self.assertEqual(t.state_hashes(t.inventory(root),inv,targets,True),"pending")
            self.assertEqual(action(False),"restored")
            for _ in range(2):
                self.assertEqual(action(True),"installed");self.assertEqual(action(False),"restored")
            self.assertEqual(t.inventory(root),inv)
            self.assertEqual(t.check_cache(cache,targets,pin)["neural_calls"],18)
    def test_journal_count_bounds(self):
        for n in (-1,19,True):
            with self.assertRaises(ValueError):t.metadata("a"*64,n)
    def test_package_identity_and_individual_file_hash_are_distinct(self):
        package=i.old.pilot.MODEL_PIN
        binary=t.sha(b"fixture-model-file")
        self.assertNotEqual(package,binary)
        doc={"base":{"plan":{"model_sha256":binary}},"plan":{"model_sha256":binary}}
        self.assertEqual(i.verify_model_identity(package,binary,doc),"r15-file-"+package)
        with self.assertRaisesRegex(ValueError,"MODEL_PACKAGE_PIN"):
            i.verify_model_identity(binary,binary,doc)
        with self.assertRaisesRegex(ValueError,"MODEL_FILE_PIN"):
            i.verify_model_identity(package,package,doc)
        doc["plan"]["model_sha256"]="f"*64
        with self.assertRaisesRegex(ValueError,"MODEL_PLAN_PIN"):
            i.verify_model_identity(package,binary,doc)

    def test_verified_context_factory_reads_exact_file_before_client(self):
        binary=b"fixture model"
        pin=t.sha(binary)
        doc={"base":{"plan":{"model_sha256":pin}},"plan":{"model_sha256":pin}}
        called=[]
        def extract(source,dest,expected,payload_pin):
            self.assertIsNone(expected)
            self.assertEqual(payload_pin,i.old.pilot.PAYLOAD_PIN)
            p=dest/"models/opus_en_es/model.bin";p.parent.mkdir(parents=True)
            p.write_bytes(binary)
            return i.old.pilot.MODEL_PIN
        def client(engine):
            called.append(engine)
            self.assertEqual((engine/"models/opus_en_es/model.bin").read_bytes(),binary)
            return SimpleNamespace()
        with i.verified_context_client(Path("source.exe"),doc,extract,client) as (model,identity):
            self.assertEqual(identity,"r15-file-"+i.old.pilot.MODEL_PIN)
            self.assertEqual(len(called),1)
        self.assertFalse(called[0].exists())
        doc["plan"]["model_sha256"]="0"*64;doc["base"]["plan"]["model_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"MODEL_FILE_PIN"):
            with i.verified_context_client(Path("source.exe"),doc,extract,client):pass
        self.assertEqual(len(called),1)

    def test_diagnostics_are_fixed_and_never_leak_paths(self):
        self.assertEqual(code(ValueError("UNITY_R32_MODEL_FILE_PIN")),"UNITY_R32_MODEL_FILE_PIN")
        self.assertEqual(code(ValueError("private path /data/model")),"UNITY_R32_OPERATION_HELD")
        self.assertEqual(parser_code("traceback with path"),"UNITY_R32_PARSER_EXIT")
        self.assertEqual(parser_code("UNITY_R32_PARSER_PREPARE\n"),"UNITY_R32_PARSER_PREPARE")

if __name__=="__main__":unittest.main()
