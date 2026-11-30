import tempfile,unittest,zipfile,json,hashlib,subprocess,sys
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
                self.assertIn("servidor_v2/unity_r1/r13/ActivationProbe.cs",m)
                extracted=Path(d)/"extracted";z.extractall(extracted)
            self.assertRaises(ValueError,build,out)
            script=extracted/"servidor_v2/unity_r1/r13/local_qa.py"
            result=Path(d)/"prepared"
            subprocess.run([sys.executable,str(script),"--version","2022.3.62f1","--out",str(result),"--prepare-only"],cwd=extracted,check=True,timeout=60)
            report=json.loads((result/"report.json").read_text())
            self.assertEqual(report["state"],"PREPARED_ONLY");self.assertFalse(report["native"])
            self.assertTrue((result/"fixture/Assets/Runtime/DynamicText.cs").is_file())
if __name__=="__main__":unittest.main()
