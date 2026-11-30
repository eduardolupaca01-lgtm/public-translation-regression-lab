import tempfile,unittest,zipfile,json,hashlib
from pathlib import Path
from source_kit import build
class KitTests(unittest.TestCase):
    def test_source_only_complete_and_hashes(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"kit.zip";build(out)
            with zipfile.ZipFile(out) as z:
                m=json.loads(z.read("source-sha256.json"))
                self.assertEqual(set(z.namelist()),set(m)|{"source-sha256.json"})
                self.assertTrue(all(n.endswith((".py",".cs",".md")) for n in m))
                self.assertTrue(all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in m.items()))
                self.assertIn("servidor_v2/unity_r1/r13/local_qa.py",m)
                self.assertIn("servidor_v2/unity_r1/r9/WindowsPlayerFixture.cs",m)
            self.assertRaises(ValueError,build,out)
if __name__=="__main__":unittest.main()
