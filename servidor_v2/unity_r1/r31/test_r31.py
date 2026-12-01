import io,json,tempfile,unittest,zipfile
from pathlib import Path
from types import SimpleNamespace
import matrix as m
import native_boot as boot
import evidence as ev

class Contract(unittest.TestCase):
    def test_exact_manifest_counts_and_startup_selection(self):
        rows=m.matrix()
        self.assertEqual(len(rows),64)
        self.assertEqual(len({r["version"] for r in rows}),28)
        self.assertEqual(sum(r["backend"]=="mono" for r in rows),36)
        self.assertEqual(len(m.BOOT_KEYS),12)
        self.assertEqual(len(set(m.BOOT_KEYS)),12)
    def test_zip_paths_and_case_aliases(self):
        for names in (["../escape"],["A","a"]):
            data=io.BytesIO()
            with zipfile.ZipFile(data,"w") as z:
                for name in names:z.writestr(name,b"x")
            with zipfile.ZipFile(data) as z,self.assertRaises(ValueError):
                m.zip_index(z)
    def test_scene_paths_require_two_actual_scene_files_or_container(self):
        def files(names):
            return {name:SimpleNamespace(file_size=64) for name in names}
        ok=files(["a/Game_Data/level0","a/Game_Data/level1","a/Other_Data/level0"])
        self.assertEqual(set(m.scene_entries(ok,"Game.exe")),{"level0","level1"})
        with self.assertRaises(ValueError):m.scene_entries(files(["Game_Data/level0"]),"Game.exe")
        with self.assertRaises(ValueError):m.scene_entries(files(["a/Game_Data/level0","b/Game_Data/level0",
                                                                  "a/Game_Data/level1"]),"Game.exe")
        self.assertEqual(set(m.scene_entries(files(["Game_Data/data.unity3d"]),"Game.exe")),{"data.unity3d"})
    def test_r30_gate_rejects_assertion_only(self):
        with self.assertRaises(ValueError):ev.r30_gate({"pass":True},(960,720))
    def test_r30_gate_keeps_all_native_receipts(self):
        sessions=[]
        for label in ("original","translated","restored"):
            s={"label":label,"pass":True,"player_stopped":True}
            if label!="restored":
                s["actions"]=list(ev.ACTIONS)
                s["extended_receipts"]=[{"stage":x,"whole_words_on_same_frame":True} for x in ev.STAGES]
            sessions.append(s)
        doc={"schema":"unity-r30-native-v1","resolution":[960,720],"r29_run":"46533088247",
             "save_files":2,"original_files":85,"pass":True,"originals_unchanged":True,
             "save_preserved":True,"resource_proof":dict(ev.RESOURCE),"sessions":sessions}
        self.assertTrue(ev.r30_gate(doc,(960,720))["native_contextual_text_certified"])
        sessions[1]["extended_receipts"].pop()
        with self.assertRaises(ValueError):ev.r30_gate(doc,(960,720))
    def test_engine_log_requires_exact_version_and_detects_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"player.log"
            p.write_text("Initialize engine version: 5.0.0f4 (fixture)\n",encoding="utf8")
            self.assertTrue(boot.log_evidence(p,"5.0.0f4")["engine_version_seen"])
            self.assertFalse(boot.log_evidence(p,"5.6.2f1")["engine_version_seen"])
            p.write_text("Initialize engine version: 5.0.0f4\nNullReferenceException\n",encoding="utf8")
            self.assertTrue(boot.log_evidence(p,"5.0.0f4")["fatal"])
    def test_aggregation_never_promotes_startup_to_translation(self):
        rows=[dict(x) for x in m.matrix()]
        starts=[dict(next(x for x in rows if m.identity(x)==k)) for k in m.BOOT_KEYS]
        report=ev.summarize(rows,starts,[])
        self.assertEqual(report["native_startups"],12)
        self.assertEqual(report["new_native_translation_profiles"],0)
        self.assertFalse(report["all_versions_certified"])
        self.assertFalse(report["production_install_enabled"])
    def test_missing_shard_cannot_be_a_pass(self):
        with tempfile.TemporaryDirectory() as d,self.assertRaisesRegex(ValueError,"missing-evidence"):
            ev.collect(Path(d),m.SCHEMA,16,m.matrix())
    def test_untrusted_duplicate_shard_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"bad.json").write_text(json.dumps({"schema":m.SCHEMA,"pass":True,"shard":0,"cases":[]}))
            with self.assertRaises(ValueError):ev.collect(root,m.SCHEMA,16,m.matrix())

if __name__=="__main__":unittest.main()
