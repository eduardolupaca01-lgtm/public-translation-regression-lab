import io,json,struct,tempfile,unittest,zipfile
from pathlib import Path
from types import SimpleNamespace
import matrix as m
import native_boot as boot
import evidence as ev
import legacy_windows as lw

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

    def test_legacy_scene_selection_uses_actual_numbering_and_validated_headers(self):
        def files(names):return {name:SimpleNamespace(file_size=64,filename=name) for name in names}
        data=files(["fixture_Data/mainData","fixture_Data/level1","fixture_Data/level2",
                    "fixture_Data/boot.assets","fixture_Data/unrelated.dll","Other_Data/level0"])
        with self.assertRaisesRegex(ValueError,"two-scenes-not-found"):
            m.scene_entries(data,"fixture.exe","2017.1.0f1")
        out=m.scene_entries(data,"fixture.exe",m.LEGACY_SCENE_VERSION,
                lambda e:e.filename.endswith("boot.assets"))
        self.assertEqual(set(out),{"maindata","level1","level2","boot.assets"})
        self.assertNotIn("unrelated.dll",out)

    def test_legacy_header_is_a_real_serialized_candidate_not_binary_guess(self):
        header=bytearray(64)
        struct.pack_into(">IIII",header,0,16,64,14,40)
        header[16]=0;header[20:29]=b"5.0.0f4\0"
        # bytearray slice assignment changes length: reported file size is
        # still the measured archive size, not the bounded header length.
        self.assertTrue(m.legacy_serialized_head(bytes(header),64,"5.0.0f4"))
        self.assertFalse(m.legacy_serialized_head(bytes(header),65,"5.0.0f4"))
        self.assertFalse(m.legacy_serialized_head(bytes(header),64,"5.6.2f1"))
        self.assertFalse(m.legacy_serialized_head(b"MZ"+b"\0"*62,64,"5.0.0f4"))

    def test_legacy_single_file_is_not_two_scene_evidence(self):
        a=SimpleNamespace(name="first")
        b=SimpleNamespace(name="second")
        def objects(separate):
            for i,name in enumerate(sorted(m.EXPECTED),1):
                source=b if separate and name=="SecondRoot" else a
                obj=SimpleNamespace(type=SimpleNamespace(name="GameObject"),
                    assets_file=source,path_id=i,read_typetree=lambda n=name:{"m_Name":n},
                    get_raw_data=lambda:b"fixture",save_typetree=lambda tree:b"fixture")
                yield "maindata",obj
        with self.assertRaisesRegex(ValueError,"two-serialized-scenes"):
            m.check_scene_objects(objects(False),True)
        result=m.check_scene_objects(objects(True),True)
        self.assertTrue(result["distinct_root_serialized_files"])
        self.assertFalse(result["native_text_certified"])

    def legacy_dialog(self):
        return {"hwnd":20,"pid":10,"title":"fixture Configuration","class":"#32770",
            "client":(580,360),"visible":True,"minimized":False,"controls":[
            {"hwnd":21,"pid":10,"root":20,"class":"Button","title":"&Play!",
             "enabled":True,"visible":True},
            {"hwnd":22,"pid":10,"root":20,"class":"Button","title":"Quit",
             "enabled":True,"visible":True}]}

    def test_selector_requires_real_unique_owned_button(self):
        d=self.legacy_dialog()
        self.assertEqual(lw.selector(d,10)["hwnd"],21)
        self.assertIsNone(lw.selector(d,11))
        d["controls"][0]["root"]=99
        self.assertIsNone(lw.selector(d,10))
        d["controls"][0]["root"]=20
        d["controls"][0]["enabled"]=False
        self.assertIsNone(lw.selector(d,10))
        d["controls"][0]["enabled"]=True
        d["controls"].append(dict(d["controls"][0],hwnd=23))
        self.assertIsNone(lw.selector(d,10))

    def test_selector_and_small_hidden_or_foreign_windows_never_prove_startup(self):
        dialog=self.legacy_dialog()
        dialog["client"]=(800,600)
        player={"pid":10,"hwnd":30,"class":"UnityWndClass","title":"fixture",
                "client":(800,600),"visible":True,"minimized":False}
        rows=[dialog,dict(player,hwnd=31,pid=11),dict(player,hwnd=32,visible=False),
              dict(player,hwnd=33,minimized=True),dict(player,hwnd=34,client=(320,200)),
              dict(player,hwnd=35,**{"class":"OtherWindow"}),player]
        self.assertEqual([r["hwnd"] for r in lw.player_windows(rows,10,True)],[30])
        self.assertEqual(lw.player_windows([dialog],10,False),[])

    def test_alternative_graphics_modes_are_exact_failed_cases_only(self):
        row={"version":"5.0.0f4","variant":"win-x86-mono-legacy"}
        self.assertEqual([n for n,_ in boot.launch_modes(row)],
                         ["d3d11-warp","d3d11-native","d3d9-native"])
        self.assertEqual(len(boot.launch_modes(dict(row,variant="win-x64-mono-legacy"))),1)
        for row in m.matrix():
            for _,flags in boot.launch_modes(row):
                self.assertNotIn("-batchmode",flags)
                self.assertNotIn("-nographics",flags)

    def test_retry_does_not_mask_script_crash(self):
        value={"stopped":True,"pass":False,"failure":"RuntimeError:r31-native-start-timeout",
               "engine_log":{"fatal":False}}
        self.assertTrue(boot.may_retry(value))
        self.assertFalse(boot.may_retry(dict(value,engine_log={"fatal":True,"graphics_failure":False})))
        self.assertTrue(boot.may_retry(dict(value,engine_log={"fatal":True,"graphics_failure":True})))
        self.assertFalse(boot.may_retry(dict(value,stopped=False)))

if __name__=="__main__":unittest.main()
