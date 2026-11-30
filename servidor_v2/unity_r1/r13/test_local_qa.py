import json,tempfile,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from activation import classify
from local_qa import VERSIONS,available_editors,select_editor,build_fixture,profile,test_args,diagnose,validate_result,prepare_activation_probe,activation_args,activation_receipt,run_activation
from native_evidence import REQUIRED_NATIVE,TRANSITIONAL_NATIVE
class ActivationTests(unittest.TestCase):
    def test_methods_and_incomplete(self):
        self.assertEqual(classify({}),"HOLD_NO_ACTIVATION")
        self.assertEqual(classify({"UNITY_LICENSE":"secret"}),"HOLD_INCOMPLETE_CREDENTIALS")
        self.assertEqual(classify({"UNITY_SERIAL":"secret","UNITY_EMAIL":"email"}),"HOLD_INCOMPLETE_CREDENTIALS")
        pair={"UNITY_EMAIL":"email","UNITY_PASSWORD":"secret"}
        self.assertEqual(classify(dict(pair,UNITY_LICENSE="opaque")),"PERSONAL_CONFIGURED")
        self.assertEqual(classify(dict(pair,UNITY_SERIAL="opaque")),"PRO_SERIAL_CONFIGURED")
        self.assertEqual(classify(dict(pair,UNITY_SERIAL="opaque",UNITY_LICENSE="opaque")),"HOLD_MIXED_ACTIVATION")
        self.assertEqual(classify({"UNITY_LICENSING_SERVER":"https://example.invalid"}),"FLOATING_CONFIGURED")
        self.assertEqual(classify(dict(pair,UNITY_LICENSING_SERVER="opaque")),"HOLD_MIXED_ACTIVATION")
        self.assertEqual(classify(pair),"HOLD_MISSING_LICENSE_OR_SERIAL")
    def test_presence_only_no_secret_values(self):
        a=classify({"UNITY_LICENSE":"private-value","UNITY_EMAIL":"private-address","UNITY_PASSWORD":"private-password"})
        self.assertNotIn("private",a)
class LocalTests(unittest.TestCase):
    def test_discovery_and_exact_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);p=base/"2022.3.62f1"/"Editor"/"Unity.exe";p.parent.mkdir(parents=True);p.touch()
            self.assertEqual(available_editors(base),{"2022.3.62f1":p})
            self.assertEqual(select_editor("2022.3.62f1",base=base),p.resolve())
            self.assertRaises(ValueError,select_editor,"2019.4.40f1",None,base)
    def test_six_fixtures_pin_exact_editor(self):
        with tempfile.TemporaryDirectory() as d:
            for v in VERSIONS:
                p=build_fixture(Path(d)/v,v)
                test=(p/"Assets/Tests/EditorVersionTests.cs").read_text()
                self.assertIn(v,test);self.assertNotIn("__EXACT_VERSION__",test)
                self.assertIn(v,(p/"ProjectSettings/ProjectVersion.txt").read_text())
    def test_activation_probe_is_minimal_and_never_certifies_rendering(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);project=prepare_activation_probe(root/"probe","2022.3.62f1")
            self.assertEqual(json.loads((project/"Packages/manifest.json").read_text()),{"dependencies":{}})
            self.assertTrue((project/"Assets/Editor/ActivationProbe.cs").is_file())
            receipt=root/"activation.txt";log=root/"editor.log"
            args=activation_args(Path("Unity.exe"),project,receipt,log)
            self.assertIn("R13ActivationProbe.Run",args);self.assertIn("-nographics",args)
            self.assertFalse(activation_receipt(receipt,"2022.3.62f1"))
            receipt.write_text("IA_UNITY_EDITOR_ACTIVE_V1\n2022.3.62f1\n")
            self.assertTrue(activation_receipt(receipt,"2022.3.62f1"))
            self.assertFalse(activation_receipt(receipt,"2021.3.45f1"))
            receipt.write_text("IA_UNITY_EDITOR_ACTIVE_V1\n2022.3.62f1\nextra")
            self.assertFalse(activation_receipt(receipt,"2022.3.62f1"))
    def test_activation_missing_process_is_hold(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=run_activation(root/"nonexistent-editor.exe","2022.3.62f1",root)
            self.assertEqual(report["state"],"HOLD_EDITOR_LAUNCH")
            self.assertFalse(report["activated_editor_executed"]);self.assertFalse(report["native"])
    def test_real_test_arguments(self):
        args=test_args(Path("Unity.exe"),Path("project"),Path("results.xml"),Path("editor.log"))
        self.assertIn("-runTests",args);self.assertIn("PlayMode",args)
        self.assertNotIn("-nographics",args);self.assertNotIn("-quit",args)
        self.assertNotIn("-serial",args);self.assertNotIn("-password",args)
    def test_diagnostics_are_distinct(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"editor.log"
            self.assertEqual(diagnose(p),"HOLD_EDITOR_DID_NOT_WRITE_LOG")
            for line,expected in [("No valid Unity Editor license found.","HOLD_EDITOR_ACTIVATION"),
              ("Assets/Foo.cs(1,1): error CS0246: type not found","HOLD_NATIVE_COMPILATION"),
              ("An error occurred while resolving packages","HOLD_PACKAGE_RESOLUTION"),
              ("Failed to initialize graphics","HOLD_GRAPHICS_DEVICE"),("test output","HOLD_EDITOR_NO_TEST_RESULTS")]:
                p.write_text(line);self.assertEqual(diagnose(p),expected)
    def test_strict_native_result_no_false_pass(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"results.xml";v="2022.3.62f1"
            names=set(REQUIRED_NATIVE)|{"R13EditorVersionTests.ExactEditorVersion"}
            def create(extra=None,root_result="Passed",omit=None):
                root=ET.Element("test-run",result=root_result,total=str(len(names)-(omit is not None)+(extra is not None)))
                for n in names:
                    if n!=omit:ET.SubElement(root,"test-case",fullname=n,result="Passed")
                if extra:ET.SubElement(root,"test-case",fullname="Other",result=extra)
                ET.ElementTree(root).write(p)
            create();self.assertEqual(validate_result(p,v)["passed"],len(names))
            for params in ({"extra":"Skipped"},{"extra":"Failed"},{"root_result":"Failed"},{"omit":"R13EditorVersionTests.ExactEditorVersion"}):
                create(**params);self.assertRaises(ValueError,validate_result,p,v)
            create();self.assertRaises(ValueError,validate_result,p,"2019.4.40f1")
if __name__=="__main__":unittest.main()
