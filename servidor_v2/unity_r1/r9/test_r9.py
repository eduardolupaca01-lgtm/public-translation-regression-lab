import tempfile,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from prepare_r9 import assemble,VERSIONS
from native_evidence import REQUIRED_NATIVE,TRANSITIONAL_NATIVE,verify_xml,FAMILIES
class R9Tests(unittest.TestCase):
    def test_fixture_matrix(self):
        with tempfile.TemporaryDirectory() as d:
            for version in VERSIONS:
                dest=Path(d)/version;assemble(dest,version)
                self.assertIn(version,(dest/"ProjectSettings/ProjectVersion.txt").read_text())
                self.assertTrue((dest/"Assets/Runtime/UnityOwnedHost.cs").is_file())
                self.assertTrue((dest/"Assets/Runtime/OwnedRuntime.cs").is_file())
                self.assertTrue((dest/"Assets/Tests/NativeR9Tests.cs").is_file())
                self.assertRaises(ValueError,assemble,dest,version)
    def write(self,p,exclude=None,failed=None):
        root=ET.Element("test-run")
        for name in REQUIRED_NATIVE:
            if name==exclude:continue
            ET.SubElement(root,"test-case",fullname=name,result="Skipped" if name==failed else "Passed")
        ET.ElementTree(root).write(p)
    def test_missing_native_never_passes(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"result.xml";self.write(path,exclude=next(iter(REQUIRED_NATIVE)))
            self.assertRaises(ValueError,verify_xml,[path])
            self.assertRaises(ValueError,verify_xml,[])
    def test_skipped_native_never_passes(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"result.xml";self.write(p,failed=next(iter(REQUIRED_NATIVE)))
            self.assertRaises(ValueError,verify_xml,[p])
    def test_complete_evidence_contract(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"result.xml";self.write(p)
            self.assertEqual(verify_xml([p])["passed"],len(REQUIRED_NATIVE))
            self.assertRaises(ValueError,verify_xml,[p,p])
    def test_transitional_evidence_cannot_certify_modern_profile(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"result.xml";root=ET.Element("test-run")
            for name in TRANSITIONAL_NATIVE:ET.SubElement(root,"test-case",fullname=name,result="Passed")
            ET.ElementTree(root).write(p)
            self.assertEqual(verify_xml([p],TRANSITIONAL_NATIVE)["passed"],len(TRANSITIONAL_NATIVE))
            self.assertRaises(ValueError,verify_xml,[p])
    def test_legacy_and_preview_remain_listed(self):
        self.assertIn("1.x",FAMILIES);self.assertIn("7000.x-preview",FAMILIES)
if __name__=="__main__":unittest.main()
