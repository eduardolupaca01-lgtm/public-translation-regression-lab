import tempfile,unittest,zipfile
from pathlib import Path
from classic_data import extract,REQUIRED,STARTUP_REQUIRED
class TestData(unittest.TestCase):
    def fixture(self,path,extra=None,omit=None):
        with zipfile.ZipFile(path,"w") as z:
            names=set(REQUIRED)|{"TEXTURE.%03d"%i for i in range(100)}|{"ANIM0000.VID"}
            for name in sorted(names-{omit}):z.writestr("DaggerfallGameFiles/arena2/"+name,b"data")
            for name in ("ANIMTEST.CFA","ANIMTEST.RCI","PANEL.GFX"):
                z.writestr("DaggerfallGameFiles/arena2/"+name,b"asset-"+name.encode())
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
            self.assertEqual(set(report["startup_assets_verified"]),STARTUP_REQUIRED)
            for name in STARTUP_REQUIRED:
                self.assertEqual((root/"out/ARENA2"/name).read_bytes(),b"data")
            for name in ("ANIMTEST.CFA","ANIMTEST.RCI","PANEL.GFX"):
                self.assertEqual((root/"out/ARENA2"/name).read_bytes(),b"asset-"+name.encode())
            self.assertFalse((root/"out/ARENA2/auxiliary").exists())
    def test_missing_startup_asset_rejected_before_launch(self):
        for name in sorted(STARTUP_REQUIRED):
            with self.subTest(name=name),tempfile.TemporaryDirectory() as d:
                root=Path(d);p=root/"x.zip";self.fixture(p,omit=name)
                with self.assertRaisesRegex(ValueError,name.replace(".","\\.")):
                    extract(p,root/"out")
                self.assertFalse((root/"out").exists())
    def test_path_traversal_and_duplicate_rejected(self):
        for bad in ("../outside","DaggerfallGameFiles/arena2/arch3d.bsa"):
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);p=root/"x.zip";self.fixture(p,bad)
                self.assertRaises(ValueError,extract,p,root/"out")
                self.assertFalse((root/"out").exists())
if __name__=="__main__":unittest.main()
