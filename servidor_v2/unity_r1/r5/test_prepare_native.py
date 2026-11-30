import tempfile,unittest,json
from pathlib import Path
from prepare_native import assemble,VERSIONS
class NativeFixtureTests(unittest.TestCase):
    def test_all_profiles_use_exact_version(self):
        with tempfile.TemporaryDirectory() as d:
            for v in VERSIONS:
                p=Path(d)/v;assemble(p,v)
                self.assertEqual((p/"ProjectSettings/ProjectVersion.txt").read_text().strip(),"m_EditorVersion: "+v)
                self.assertIn("#define IA_UNITY_R5_TMP",(p/"Assets/Runtime/NativeSlots.cs").read_text())
                self.assertIn("com.unity.ugui",json.loads((p/"Packages/manifest.json").read_text())["dependencies"])
                self.assertRaises(ValueError,assemble,p,v)
    def test_reject_unknown_sdk(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"unknown"
            self.assertRaises(ValueError,assemble,p,"0.0.0f1");self.assertFalse(p.exists())
if __name__=="__main__":unittest.main()
