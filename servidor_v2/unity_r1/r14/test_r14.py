import sys,tempfile,unittest,struct
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r8"))
from fixtures import make_game
from player import digest,serialized_version
from loose_catalog import *
from unittest.mock import patch
import loose_catalog as registry
from release_probe import CATALOG,GAME_ASSEMBLY,EXE,DATA,VERSION
class Client:
    def __init__(self):self.calls=0
    def infer(self,lang,text):
        self.calls+=1
        return {"Save Game":"Guardar partida","Load Game":"Cargar partida","Game saved.":"Partida guardada.","Game loaded.":"Partida cargada.","You have no arrows.":"No tienes flechas.","just died.":"acaba de morir."}[text]
def fixture(root):
    exe,_=make_game(root,version=VERSION)
    new=root/EXE;exe.rename(new);(root/"Game_Data").rename(root/DATA)
    p=root/CATALOG;p.parent.mkdir(parents=True)
    p.write_bytes(encode_table({"saveGame":"Save Game","loadGame":"Load Game","gameSaved":"Game saved.","gameLoaded":"Game loaded.","youHaveNoArrows":"You have no arrows.","thingJustDied":"%s just died.","other":"Untouched"}))
    pins={"exe":digest(new),"assembly":digest(root/GAME_ASSEMBLY),"catalog":digest(p)}
    registry.PUBLISHED_PINS[registry.inspect(new)["arch"]]=dict(pins)
    return new,pins
class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.patch=patch.object(registry,"PUBLISHED_PINS",{});self.patch.start();self.addCleanup(self.patch.stop)
    def test_unknown_release_cannot_self_authorize(self):
        with tempfile.TemporaryDirectory() as d:
            exe,pins=fixture(Path(d)/"g");registry.PUBLISHED_PINS.clear()
            with self.assertRaisesRegex(ValueError,"unregistered-release"):
                prepare(exe,pins,Client(),"r14-test")
            self.assertFalse((exe.parent/DEST).exists())
    def test_exact_new_file_and_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            exe,pins=fixture(Path(d)/"g");c=Client()
            plan=prepare(exe,pins,c,"r14-test");calls=c.calls
            self.assertEqual(len(plan["rows"]),6);self.assertEqual(plan["rows"]["thingJustDied"],"%s acaba de morir.")
            self.assertEqual(prepare(exe,pins,c,"r14-test"),plan);self.assertEqual(c.calls,calls)
            self.assertEqual(publish(exe,plan),"installed")
            self.assertEqual(publish(exe,plan),"already-installed")
            self.assertEqual(read_table(exe.parent/DEST),plan["rows"])
            self.assertEqual(restore(exe,plan),"restored")
            self.assertEqual(digest(exe.parent/CATALOG),pins["catalog"])
            self.assertEqual(digest(exe),pins["exe"])
            self.assertFalse((exe.parent/DEST).exists())
            self.assertTrue((sidecar(exe.parent)/"unity-r2.sqlite3").is_file())
            self.assertEqual(publish(exe,plan),"installed")
            self.assertEqual(restore(exe,plan),"restored")
    def test_existing_translation_not_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            exe,pins=fixture(Path(d)/"g");plan=prepare(exe,pins,Client(),"r14-test")
            dst=exe.parent/DEST;dst.write_bytes(b"existing-language")
            self.assertRaises(ValueError,publish,exe,plan);self.assertEqual(dst.read_bytes(),b"existing-language")
    def test_user_modified_patch_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            exe,pins=fixture(Path(d)/"g");plan=prepare(exe,pins,Client(),"r14-test");publish(exe,plan)
            dst=exe.parent/DEST;dst.write_bytes(b"edited-by-user")
            self.assertRaises(ValueError,restore,exe,plan);self.assertEqual(dst.read_bytes(),b"edited-by-user")
    def test_missing_or_invalid_answer_never_publishes(self):
        class Bad(Client):
            def infer(self,lang,text):return "just died." if text=="just died." else super().infer(lang,text)
        with tempfile.TemporaryDirectory() as d:
            exe,pins=fixture(Path(d)/"g")
            self.assertRaises(RuntimeError,prepare,exe,pins,Bad(),"r14-test")
            self.assertFalse((exe.parent/DEST).exists())
    def test_changed_release_and_key_not_authorized(self):
        with tempfile.TemporaryDirectory() as d:
            exe,pins=fixture(Path(d)/"g")
            self.assertRaises(ValueError,prepare,exe,pins,Client(),"x",["other"])
            (exe.parent/GAME_ASSEMBLY).write_bytes(b"changed")
            self.assertRaises(ValueError,prepare,exe,pins,Client(),"x")
    def test_csv_roundtrip_and_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"table.csv";rows={"key":"Texto, con \"comillas\"\r\nOtra línea","Ma'am":"Señora"}
            p.write_bytes(encode_table(rows));self.assertEqual(read_table(p),rows)
            p.write_text("Key,Value\nx,one\nx,two\n")
            self.assertRaises(ValueError,read_table,p)
    def test_legacy_header_versions(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"mainData"
            for fmt in (7,8):
                data=b"\0"*64;meta=b"\0"+b"3.5.7f1\0"+b"\0"*12
                p.write_bytes(struct.pack(">IIII",len(meta),16+len(data)+len(meta),fmt,16)+data+meta)
                self.assertEqual(serialized_version(p),"3.5.7f1")
            p.write_bytes(struct.pack(">IIII",999,32,7,16)+b"\0"*16)
            self.assertIsNone(serialized_version(p))
if __name__=="__main__":unittest.main()
