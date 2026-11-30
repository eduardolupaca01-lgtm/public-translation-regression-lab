import tempfile,unittest,zipfile
from pathlib import Path
from classic_data import extract,REQUIRED
class TestData(unittest.TestCase):
    def fixture(self,path,extra=None):
        with zipfile.ZipFile(path,"w") as z:
            names=set(REQUIRED)|{"TEXTURE.%03d"%i for i in range(100)}|{"ANIM0000.VID"}
            for name in sorted(names):z.writestr("DaggerfallGameFiles/arena2/"+name,b"data")
            z.writestr("DaggerfallGameFiles/arena2/old.exe",b"not executed")
            z.writestr("DaggerfallGameFiles/arena2/auxiliary/extra.dat",b"not selected")
            if extra:z.writestr(extra,b"bad")
    def test_data_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"x.zip";self.fixture(p)
            report=extract(p,root/"out")
            self.assertFalse(report["executables_extracted"]);self.assertFalse(report["native_gameplay_certified"])
            self.assertFalse((root/"out/ARENA2/OLD.EXE").exists())
            self.assertTrue((root/"out/ARENA2/ARCH3D.BSA").is_file())
            self.assertFalse((root/"out/ARENA2/auxiliary").exists())
    def test_path_traversal_and_duplicate_rejected(self):
        for bad in ("../outside","DaggerfallGameFiles/arena2/arch3d.bsa"):
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);p=root/"x.zip";self.fixture(p,bad)
                self.assertRaises(ValueError,extract,p,root/"out")
                self.assertFalse((root/"out").exists())
if __name__=="__main__":unittest.main()
