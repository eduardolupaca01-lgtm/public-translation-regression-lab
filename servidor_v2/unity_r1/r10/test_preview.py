import tempfile,unittest,struct,hashlib,sys
from pathlib import Path
from stage_preview import stage,PINS,blob
from combine_preview import combine,payload,sha,MAGIC
HERE=Path(__file__).resolve().parent
class PreviewTests(unittest.TestCase):
    def test_overlay_originals_and_gate(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);worker=root/"fixture.exe";worker.write_bytes(b"MZ"+b"\0"*2048)
            source=HERE.parents[1];dest=root/"staged"
            before={n:(source/"cmd/servidor"/n).read_bytes() for n in PINS}
            stage(source,dest,worker)
            self.assertTrue((dest/"cmd/servidor/unity_r10_runtime.exe").is_file())
            self.assertIn('label=="UNITY"',(dest/"cmd/servidor/ui_windows.go").read_text())
            self.assertIn("ui.unityActive=section==4",(dest/"cmd/servidor/ui_renpy_windows.go").read_text())
            self.assertEqual(before,{n:(source/"cmd/servidor"/n).read_bytes() for n in PINS})
    def test_overlay_refuses_changed_source(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/"base";(source/"cmd/servidor").mkdir(parents=True)
            for n in PINS:(source/"cmd/servidor"/n).write_text("changed")
            worker=root/"fixture.exe";worker.write_bytes(b"MZ"+b"\0"*2048)
            with self.assertRaises(ValueError):stage(source,root/"out",worker)
            self.assertFalse((root/"out").exists())
    def test_payload_exact_and_pin(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);old=root/"old.exe";new=root/"new.exe";out=root/"out.exe"
            blob=b"archive-fixture"*100
            old.write_bytes(b"MZold"+blob+struct.pack("<Q",len(blob))+hashlib.sha256(blob).digest()+MAGIC)
            new.write_bytes(b"MZnew-preview")
            pin=sha(old);combine(new,old,out,pin)
            self.assertEqual(out.read_bytes(),new.read_bytes()+old.read_bytes()[5:])
            self.assertEqual(sha(old),pin)
            with self.assertRaises(ValueError):combine(new,old,root/"bad.exe","0"*64)
if __name__=="__main__":unittest.main()
