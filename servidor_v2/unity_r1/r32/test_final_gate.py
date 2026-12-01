import copy
import tempfile
import unittest
from pathlib import Path
import final_gate as g
import r32_memory as memory

class FinalGateContracts(unittest.TestCase):
    def inputs(self):
        run="123";commit="a"*40;preview="b"*64;worker="c"*64
        hashes={"catalog":"d"*64,"menu":"e"*64,"quest":"f"*64}
        build={"schema":"unity-r32-integration-v1","run":run,"commit":commit,
            "pass":True,"restored":True,"cached_reinstall_twice":True,"prior_base_run":"46362976831",
            "stable_source_blobs":318,"r31_run":"46546873550","r30_run":"46541930993",
            "r30_plan_sha256":g.PLAN,"profiles":g.PROFILES[:],"il2cpp_rows":20,"fresh_neural_calls":18,
            "original_files":85,"universal_release":False,"all_versions_certified":False,
            "preview_sha256":preview,"worker_sha256":worker,"resource_sha256":dict(g.TARGETS)}
        fake=[{"role":r,"answer":"Controlled answer "+r} for r in memory.ROLES]
        build["context_memory"]=memory.compare(fake,copy.deepcopy(fake),lambda row,answer:answer)
        bridge={"schema":"unity-r26-bridge-v1","run":run,"commit":commit,"profile":g.PROFILES[0],
                "gui_pass":True,"preview_sha256":preview,
                "proof":{"schema":"unity-r26-frozen-hashes-v1","worker_sha256":worker,
                         "cached_reinstall_twice":True,"installed_sha256":dict(hashes),"original_menu_sha256":"0"*64}}
        mono={"schema":"unity-r26-frozen-native-v1","backend":"mono","unity":"2019.4.40f1","arch":"x64",
              "pass":True,"restored":True,"originals_unchanged":True,"exact_frozen_output_installed":True,
              "all_versions_certified":False,"preview_sha256":preview,"frozen_output_sha256":dict(hashes),
              "sessions":[{"label":"translated","pass":True,"player_stopped":True,
                           "spanish_ids":[1010,1013,1015,1020,1030]},
                          {"label":"restored","pass":True,"player_stopped":True,
                           "observed_ids":[1010],"spanish_ids":[]}]}
        links=[{"schema":"unity-r32-native-link-v1","run":run,"commit":commit,
                "preview_sha256":preview,"resolution":r,"pass":True,"original_files":85,
                "save_files":2,"actual_native_sessions":3,"exact_resource_hashes_linked":True,
                "same_private_executable_on_native_runner":False} for r in ([960,720],[1024,768])]
        return build,bridge,mono,links,run,commit

    def test_exact_fixture_acceptance_keeps_release_held(self):
        v=g.verify(*self.inputs())
        self.assertTrue(v["pass"])
        self.assertFalse(v["all_versions_certified"])
        self.assertFalse(v["binary_published"])

    def test_boolean_only_report_is_rejected(self):
        with self.assertRaises(ValueError):g.verify({"pass":True},{},{},[],"123","a"*40)

    def test_wrong_resource_and_worker_hashes_rejected(self):
        for field in ("resource_sha256","worker_sha256"):
            a=self.inputs()
            a[0][field]="0"*64
            with self.assertRaises(ValueError):g.verify(*a)

    def test_missing_or_mismatched_native_receipt_rejected(self):
        for change in ("missing","resolution","preview","run","pass","save"):
            a=self.inputs()
            links=a[3]
            if change=="missing":links.pop()
            elif change=="resolution":links[1]["resolution"]=[960,720]
            elif change=="preview":links[1]["preview_sha256"]="0"*64
            elif change=="run":links[1]["run"]="124"
            elif change=="pass":links[1]["pass"]=False
            else:links[1]["save_files"]=0
            with self.assertRaises(ValueError):g.verify(*a)

    def test_partial_mono_or_changed_native_bytes_rejected(self):
        a=self.inputs();a[2]["sessions"][0]["spanish_ids"].pop()
        with self.assertRaises(ValueError):g.verify(*a)
        a=self.inputs();a[2]["frozen_output_sha256"]["quest"]="0"*64
        with self.assertRaises(ValueError):g.verify(*a)

    def test_context_memory_audit_required(self):
        a=self.inputs();del a[0]["context_memory"]
        with self.assertRaises(ValueError):g.verify(*a)
        a=self.inputs();a[0]["context_memory"]["divergent_answers_installed"]=True
        with self.assertRaises(ValueError):g.verify(*a)

    def test_duplicate_keys_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json";p.write_text('{"pass":false,"pass":true}',encoding="utf8")
            with self.assertRaisesRegex(ValueError,"DUPLICATE_KEY"):g.read(p)

if __name__=="__main__":unittest.main()
