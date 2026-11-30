import contextlib,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
for part in ("r14","r15"):sys.path.insert(0,str(HERE.parent/part))
from test_r14 import fixture,Client
import loose_catalog as registry
import pilot as r15
import combined as r18
from player import digest
from menu_table import read_menu
RAW=b"- Original\r\nschema: *key,text\r\nexit,  Exit\r\nhiddenFolders,  Show Hidden Folders\r\nother,  Untouched\r\n"
class MenuClient(Client):
    def infer(self,lang,text):
        if text in ("Exit","Show Hidden Folders"):
            self.calls+=1;return {"Exit":"Salir","Show Hidden Folders":"Mostrar carpetas ocultas"}[text]
        return super().infer(lang,text)
class Tests(unittest.TestCase):
    def setUp(self):
        for obj,attr,value in ((registry,"PUBLISHED_PINS",{}),(r15,"PUBLISHED_PINS",registry.PUBLISHED_PINS),(r18,"MENU_PIN",r18.sha(RAW))):
            p=patch.object(obj,attr,value);p.start();self.addCleanup(p.stop)
        self.loads=0
    @contextlib.contextmanager
    def factory(self,source):
        self.loads+=1;yield MenuClient(),"r18-fixture"
    def closed(self,exe):pass
    def fixture(self,d):
        exe,_=fixture(Path(d)/"g")
        target=exe.parent/r18.MENU_SUFFIX;target.write_bytes(RAW)
        return exe,target
    def test_combined_reinstall_and_restore(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.fixture(d)
            initial={p.relative_to(exe.parent).as_posix():digest(p) for p in exe.parent.rglob("*") if p.is_file()}
            self.assertEqual(r18.status(exe)["state"],"available")
            self.assertFalse((exe.parent/"IA Traductora").exists())
            self.assertEqual(r18.install(exe,None,self.factory,self.closed)["rows"],8)
            self.assertEqual(read_menu(target.read_bytes())["exit"],"Salir")
            self.assertEqual(read_menu(target.read_bytes())["hiddenFolders"],"Mostrar carpetas ocultas")
            self.assertTrue((exe.parent/r15.DEST).is_file())
            for i in range(2):
                self.assertEqual(r18.restore(exe,self.closed)["state"],"restored")
                self.assertEqual(target.read_bytes(),RAW)
                self.assertFalse((exe.parent/r15.DEST).exists())
                self.assertEqual(r18.install(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertEqual(self.loads,1)
            r18.restore(exe,self.closed)
            self.assertEqual(initial,{p.relative_to(exe.parent).as_posix():digest(p) for p in exe.parent.rglob("*") if p.is_file() and "IA Traductora" not in p.relative_to(exe.parent).parts})
    def test_existing_translation_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.fixture(d);target.write_bytes(b"other translation")
            self.assertEqual(r18.status(exe)["state"],"conflict")
            self.assertRaises(ValueError,r18.install,exe,None,self.factory,self.closed)
            self.assertEqual(target.read_bytes(),b"other translation")
            self.assertFalse((exe.parent/"IA Traductora").exists())
    def test_interruption_between_files_can_resume_or_restore(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.fixture(d)
            with patch.object(r18,"replace_exact",side_effect=RuntimeError("interruption")):
                self.assertRaises(RuntimeError,r18.install,exe,None,self.factory,self.closed)
            self.assertEqual(r18.status(exe)["state"],"pending");self.assertEqual(target.read_bytes(),RAW)
            self.assertEqual(r18.restore(exe,self.closed)["state"],"restored")
            self.assertFalse((exe.parent/r15.DEST).exists())
            self.assertEqual(r18.install(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertEqual(self.loads,1)
    def test_user_edit_after_install_preserves_both(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.fixture(d);r18.install(exe,None,self.factory,self.closed)
            target.write_bytes(b"user edited")
            self.assertEqual(r18.status(exe)["state"],"conflict")
            self.assertRaises(ValueError,r18.restore,exe,self.closed)
            self.assertEqual(target.read_bytes(),b"user edited")
            self.assertTrue((exe.parent/r15.DEST).is_file())
    def test_prior_r15_install_can_extend_and_restore(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.fixture(d)
            r15.install_pilot(exe,None,self.factory,self.closed)
            self.assertEqual(r18.status(exe)["state"],"pending")
            self.assertEqual(r18.install(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertEqual(self.loads,2)
            self.assertEqual(r18.restore(exe,self.closed)["state"],"restored")
            self.assertEqual(target.read_bytes(),RAW)
    def test_wrong_backup_and_running_game_are_held(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.fixture(d)
            def running(_):raise RuntimeError("UNITY_R15_CLOSE_GAME_FIRST")
            self.assertRaises(RuntimeError,r18.install,exe,None,self.factory,running)
            self.assertFalse((exe.parent/"IA Traductora").exists())
            r18.install(exe,None,self.factory,self.closed)
            (r15.owned_side(exe.parent)/r18.BACKUP).write_bytes(b"wrong")
            self.assertEqual(r18.status(exe)["state"],"conflict")
            self.assertRaises(ValueError,r18.restore,exe,self.closed)
if __name__=="__main__":unittest.main()
