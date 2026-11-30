import json,tempfile,unittest
from pathlib import Path
from prepare_transitional import assemble,VERSIONS
class TransitionalTests(unittest.TestCase):
    def test_profiles_do_not_require_modern_ui_or_tmp(self):
        with tempfile.TemporaryDirectory() as d:
            for version in VERSIONS:
                p=Path(d)/version;assemble(p,version)
                deps=json.loads((p/"Packages/manifest.json").read_text())["dependencies"]
                self.assertNotIn("com.unity.textmeshpro",deps)
                self.assertNotIn("com.unity.modules.uielements",deps)
                self.assertIn(version,(p/"ProjectSettings/ProjectVersion.txt").read_text())
                s=(p/"Assets/Runtime/NativeSlots.cs").read_text()
                self.assertTrue(s.startswith("#define IA_UNITY_R5_NATIVE\n"))
                self.assertTrue((p/"Assets/Runtime/DialoguePager.cs").is_file())
                self.assertTrue((p/"Assets/Tests/TransitionalNativeTests.cs").is_file())
                self.assertRaises(ValueError,assemble,p,version)
    def test_unsupported_profile_does_not_create_folder(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"unknown";self.assertRaises(ValueError,assemble,p,"5.6.7f1");self.assertFalse(p.exists())
if __name__=="__main__":unittest.main()
