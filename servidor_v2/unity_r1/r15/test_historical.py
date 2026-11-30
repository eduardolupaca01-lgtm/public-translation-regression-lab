import sys,tempfile,unittest,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r8"))
from fixtures import make_game
from historical_probe import examine
class HistoricalTests(unittest.TestCase):
    def test_old_layout_without_unityplayer(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);game=root/"old"
            exe,_=make_game(game,version="5.6.7f1",arch="x86")
            (game/"UnityPlayer.dll").unlink()
            runtime=game/"MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll"
            legacy=game/"Game_Data/Mono/mono.dll";legacy.parent.mkdir()
            runtime.rename(legacy)
            archive=root/"old.zip"
            with zipfile.ZipFile(archive,"w") as z:
                for f in game.rglob("*"):
                    if f.is_file():z.write(f,"Archive/"+f.relative_to(game).as_posix())
            output=root/"metadata";output.mkdir()
            reports=examine(archive,output)
            self.assertEqual(len(reports),1)
            self.assertEqual((reports[0]["version"],reports[0]["arch"],reports[0]["backend"]),("5.6.7f1","x86","mono"))
            self.assertTrue(reports[0]["guitext_era_candidate"]);self.assertFalse(reports[0]["native_certified"])
    def test_untrusted_archive_path_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archive=root/"bad.zip";out=root/"metadata";out.mkdir()
            with zipfile.ZipFile(archive,"w") as z:z.writestr("../unsafe",b"x")
            self.assertRaises(ValueError,examine,archive,out);self.assertEqual(list(out.iterdir()),[])
if __name__=="__main__":unittest.main()
