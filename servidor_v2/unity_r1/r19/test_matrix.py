import hashlib,tempfile,unittest,zipfile
from pathlib import Path
from real_matrix import load_manifest,examine
class MatrixTests(unittest.TestCase):
    def test_manifest_spans_nine_generations_and_two_architectures(self):
        rows=load_manifest()
        self.assertEqual(len(rows),20)
        self.assertEqual(len({r["version"].split(".")[0] for r in rows}),9)
        self.assertEqual({r["arch"] for r in rows},{"x86","x64"})
        self.assertEqual(sum(r["backend"]=="il2cpp" for r in rows),10)
        self.assertEqual(sum(r["backend"]=="mono" for r in rows),10)
    def test_zip_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"bad.zip"
            with zipfile.ZipFile(p,"w") as z:z.writestr("../outside",b"bad")
            row={"size":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
            self.assertRaises(ValueError,examine,p,root/"out",row)
            self.assertFalse((root/"out").exists())
    def test_hash_failure_before_extract(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"bad.zip";p.write_bytes(b"wrong")
            self.assertRaises(ValueError,examine,p,root/"out",{"size":5,"sha256":"0"*64})
            self.assertFalse((root/"out").exists())
if __name__=="__main__":unittest.main()
