import struct,tempfile,unittest,zipfile
from pathlib import Path
from classic_data import extract,REQUIRED,STARTUP_REQUIRED,WORLD_REQUIRED,inspect_world_pak,PAK_HEADER

def pak(value,count=1001,offset=PAK_HEADER):
    return struct.pack('<500I',*([offset]*500))+struct.pack('<HB',count,value)
class TestData(unittest.TestCase):
    def fixture(self,path,extra=None,omit=None,invalid_world=None):
        with zipfile.ZipFile(path,"w") as z:
            names=set(REQUIRED)|{"TEXTURE.%03d"%i for i in range(100)}|{"ANIM0000.VID"}
            for name in sorted(names-{omit}):
                data=pak(229 if name=="CLIMATE.PAK" else 145) if name in WORLD_REQUIRED else b"data"
                if name==invalid_world:data=pak(0)
                z.writestr("DaggerfallGameFiles/arena2/"+name,data)
            z.writestr("DaggerfallGameFiles/arena2/UNKNOWN.PAK",b"unapproved")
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
            self.assertFalse((root/"out/ARENA2/UNKNOWN.PAK").exists())
            self.assertEqual(report["excluded_flat_extension_counts"][".pak"],1)
            self.assertEqual(set(report["world_assets_verified"]),WORLD_REQUIRED)
            for name in WORLD_REQUIRED:
                expected=pak(229 if name=="CLIMATE.PAK" else 145)
                self.assertEqual((root/"out/ARENA2"/name).read_bytes(),expected)
                self.assertEqual(report["world_assets_verified"][name]["decoded_cells"],500500)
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
    def test_missing_world_asset_rejected_before_extraction(self):
        for name in WORLD_REQUIRED:
            with self.subTest(name=name),tempfile.TemporaryDirectory() as d:
                root=Path(d);p=root/"x.zip";self.fixture(p,omit=name)
                with self.assertRaisesRegex(ValueError,name.replace(".","\\.")):
                    extract(p,root/"out")
                self.assertFalse((root/"out").exists())
    def test_invalid_world_start_rejected_before_extraction(self):
        for name in WORLD_REQUIRED:
            with self.subTest(name=name),tempfile.TemporaryDirectory() as d:
                root=Path(d);p=root/"x.zip";self.fixture(p,invalid_world=name)
                with self.assertRaisesRegex(ValueError,"world-pak-start"):
                    extract(p,root/"out")
                self.assertFalse((root/"out").exists())
    def test_world_rle_offsets_and_bounds(self):
        valid=pak(229)
        info=inspect_world_pak(valid,"CLIMATE.PAK")
        self.assertEqual(info["start_samples"],{"109,158":229,"110,158":229})
        for bad in (pak(229,0),pak(229,1002),pak(229,1000),pak(229,offset=0),
                    pak(229,offset=999999),valid[:-1],bytes(len(valid))):
            with self.subTest(size=len(bad)):
                with self.assertRaises(ValueError):inspect_world_pak(bad,"CLIMATE.PAK")
        with self.assertRaises(ValueError):inspect_world_pak(valid,"UNKNOWN.PAK")
    def test_path_traversal_and_duplicate_rejected(self):
        for bad in ("../outside","DaggerfallGameFiles/arena2/arch3d.bsa"):
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);p=root/"x.zip";self.fixture(p,bad)
                self.assertRaises(ValueError,extract,p,root/"out")
                self.assertFalse((root/"out").exists())
if __name__=="__main__":unittest.main()
