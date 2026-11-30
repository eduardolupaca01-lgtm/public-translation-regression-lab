import tempfile,unittest,json
from pathlib import Path
from windows_acceptance import make_player_project,build_args,player_args,verify_receipt
class WindowsAcceptanceTests(unittest.TestCase):
    def test_build_both_backends(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture";make_player_project(p,"2021.3.45f1")
            self.assertTrue((p/"Assets/Player/WindowsPlayerFixture.cs").is_file())
            self.assertTrue((p/"Assets/Editor/WindowsFixtureBuild.cs").is_file())
            for backend in ("mono","il2cpp"):
                args=build_args(Path("Unity.exe"),p,backend,p/"Game.exe",p/"editor.log")
                self.assertIn(backend,args);self.assertIn("WindowsFixtureBuild.Build",args)
            self.assertNotIn("-nographics",player_args(p/"Game.exe","a","b",p/"receipt.json",False))
    def test_receipt_not_claimed_without_all_native_checks(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"evidence.json";self.assertRaises(RuntimeError,verify_receipt,p,"2021.3.45f1","mono",False)
            data={"schema":"ia-unity-r12-player-evidence-v1","unity":"2021.3.45f1","backend":"mono","reopened":False,
                  "first_view_spanish":True,"original_controls":True,"choice_action":True,"glyph_geometry":True,"complete_rich_text":True,"dynamic_values":True,"dynamic_restore":True,"framebuffer_visible":True}
            p.write_text(json.dumps(data));self.assertEqual(verify_receipt(p,"2021.3.45f1","mono",False),data)
            self.assertRaises(RuntimeError,verify_receipt,p,"2021.3.45f1","il2cpp",False)
            for key in ("glyph_geometry","dynamic_values","dynamic_restore","framebuffer_visible"):
                modified=dict(data);modified[key]=False;p.write_text(json.dumps(modified))
                self.assertRaises(RuntimeError,verify_receipt,p,"2021.3.45f1","mono",False)
            modified=dict(data);del modified["framebuffer_visible"];p.write_text(json.dumps(modified))
            self.assertRaises(RuntimeError,verify_receipt,p,"2021.3.45f1","mono",False)
if __name__=="__main__":unittest.main()
