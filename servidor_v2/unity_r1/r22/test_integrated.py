import contextlib,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import integrated as r
from quest_locale import SUFFIX,DEST
import test_unified as fixtures

RAW=b"Quest: _TUTOR__\r\nDisplayName: Tutorial\r\nQRC:\r\n\r\nQuestLogEntry: [1010]\r\n<ce> Learn to play.\r\n<ce>\r\n<ce> Press F6 in 10 seconds.\r\n\r\nQBN:\r\nstart timer _test_\r\n"

class Client(fixtures.Client):
    def infer(self,lang,text):
        answers={"Learn to play.":"Aprende a jugar.","Press F6 in 10 seconds.":"Pulsa F6 en 10 segundos."}
        if text in answers:
            self.calls+=1
            return answers[text]
        return super().infer(lang,text)

class Tests(unittest.TestCase):
    def setUp(self):
        fixtures.Tests.setUp(self)
        for obj,name,value in ((r.quest,"RULES",{1010:("jugar","segundo")}),(r,"verify_source",r.quest.parse)):
            p=patch.object(obj,name,value);p.start();self.addCleanup(p.stop)
    def make(self,d):
        exe,_=fixtures.Tests.make(self,d)
        source=exe.parent/SUFFIX
        source.parent.mkdir(parents=True,exist_ok=True);source.write_bytes(RAW)
        return exe
    def original(self,exe):return fixtures.Tests.original(self,exe)
    def closed(self,_):pass
    @contextlib.contextmanager
    def factory(self,source):
        self.loads+=1;yield Client(),"test"

    def test_fresh_install_restore_and_reopen_one_model(self):
        with tempfile.TemporaryDirectory() as d:
            exe=self.make(d);before=self.original(exe);target=exe.parent/DEST
            self.assertEqual(r.status(exe)["state"],"available")
            self.assertEqual(r.install(exe,None,self.factory,self.closed)["state"],"installed")
            first=target.read_bytes()
            self.assertIn(b"Pulsa F6 en 10 segundos.",first);self.assertNotIn(b"QBN:",first)
            self.assertEqual(self.loads,1)
            self.assertEqual(r.restore(exe,self.closed)["state"],"restored")
            self.assertEqual(before,self.original(exe))
            self.assertEqual(r.install(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertEqual(first,target.read_bytes());self.assertEqual(self.loads,1)

    def test_upgrade_r20_preserves_exact_originals(self):
        with tempfile.TemporaryDirectory() as d:
            exe=self.make(d);before=self.original(exe)
            r.base.install(exe,None,self.factory,self.closed)
            self.assertEqual(r.status(exe)["state"],"pending")
            self.assertEqual(r.install(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertEqual(r.restore(exe,self.closed)["state"],"restored")
            self.assertEqual(before,self.original(exe));self.assertEqual(self.loads,2)

    def test_failed_quest_preparation_never_modifies_r20_install(self):
        with tempfile.TemporaryDirectory() as d:
            exe=self.make(d);r.base.install(exe,None,self.factory,self.closed);before=self.original(exe)
            with patch.object(r.quest,"prepare",return_value=({},{"1010":"failed"})):
                self.assertRaises(ValueError,r.install,exe,None,self.factory,self.closed)
            self.assertEqual(before,self.original(exe));self.assertEqual(r.status(exe)["state"],"pending")

    def test_interrupted_final_publish_recovers(self):
        with tempfile.TemporaryDirectory() as d:
            exe=self.make(d);before=self.original(exe);original_write=r._write_new
            def interrupt(path,data):
                if Path(path).name==Path(DEST).name and Path(path).parent.name=="Quests":raise RuntimeError("interrupt")
                return original_write(path,data)
            with patch.object(r,"_write_new",side_effect=interrupt):
                self.assertRaises(RuntimeError,r.install,exe,None,self.factory,self.closed)
            self.assertEqual(r.status(exe)["state"],"pending")
            self.assertEqual(r.install(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertEqual(r.restore(exe,self.closed)["state"],"restored")
            self.assertEqual(before,self.original(exe));self.assertEqual(self.loads,1)

    def test_foreign_and_edited_quest_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            exe=self.make(d);target=exe.parent/DEST;target.parent.mkdir()
            target.write_bytes(b"foreign");before=self.original(exe)
            self.assertEqual(r.status(exe)["state"],"conflict")
            self.assertRaises(ValueError,r.install,exe,None,self.factory,self.closed)
            self.assertEqual(before,self.original(exe));target.unlink()
            r.install(exe,None,self.factory,self.closed)
            target.write_bytes(b"edited");before=self.original(exe)
            self.assertRaises(ValueError,r.restore,exe,self.closed)
            self.assertEqual(before,self.original(exe))

    def test_forged_receipt_and_modified_original(self):
        with tempfile.TemporaryDirectory() as d:
            exe=self.make(d);r.install(exe,None,self.factory,self.closed)
            side=r.base.old.owned_side(exe.parent)
            receipt=side/r.RECEIPT;good=receipt.read_bytes();receipt.write_bytes(b"forged")
            self.assertEqual(r.status(exe)["state"],"conflict")
            self.assertRaises(ValueError,r.restore,exe,self.closed)
            receipt.write_bytes(good)
            (exe.parent/SUFFIX).write_bytes(RAW.replace(b"Learn to play.",b"Unverified text."))
            self.assertEqual(r.status(exe)["state"],"conflict")
            self.assertRaises(ValueError,r.restore,exe,self.closed)

    def test_closed_guard_and_invalid_target_directory(self):
        with tempfile.TemporaryDirectory() as d:
            exe=self.make(d)
            def block(_):raise RuntimeError("UNITY_R15_CLOSE_GAME_FIRST")
            self.assertRaises(RuntimeError,r.install,exe,None,self.factory,block)
            self.assertFalse((exe.parent/"IA Traductora").exists())
            (exe.parent/DEST).parent.write_bytes(b"not a directory")
            self.assertEqual(r.status(exe)["state"],"conflict")
            self.assertRaises(ValueError,r.install,exe,None,self.factory,self.closed)

if __name__=="__main__":unittest.main()
