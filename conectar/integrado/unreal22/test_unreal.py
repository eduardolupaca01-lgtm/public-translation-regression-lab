import unittest,tempfile,threading
from pathlib import Path
from translate import Work,replace,good,key
from pak_patch import build_patch
from container_index import PakIndex
from session import Owned,PATCH_NAME
class Tests(unittest.TestCase):
    def test_patch(self):
        entries={"../../../Dice/Content/Local/A.locres":b"synthetic locres","../../../Dice/Content/Scenario/B.tab":b"synthetic dialog"}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.pak";p.write_bytes(build_patch(entries))
            r=PakIndex(p);self.assertEqual(set(r.resources),set(entries))
            for n,v in entries.items():self.assertEqual(r.read(n),v)
    def test_controls(self):
        s="#VOICE(abc)  Hello world\r\n<em>Attack</em> {0}"
        out=replace(s,{"Hello world":"Hola mundo","Attack":"Atacar"}.get)
        self.assertEqual(out,"#VOICE(abc)  Hola mundo\r\n<em>Atacar</em> {0}")
        self.assertFalse(good("Hello","\ufffd"))
    def test_queue(self):
        with tempfile.TemporaryDirectory() as d:
            w=Work(Path(d),Path(d)/"worker.exe")
            w.add("Unknown original phrase","scene");w.add("Options","menu",True)
            self.assertEqual(w.translated("Options"),"Opciones")
            self.assertEqual(w.count()["pending"],1)
            self.assertEqual(w.details()[0]["reason"],"PENDING_OPUS")
    def test_runtime_priority(self):
        with tempfile.TemporaryDirectory() as d:
            w=Work(Path(d),Path(d)/"worker.exe")
            for i in range(10):w.add("A queued gameplay phrase "+str(i),"table",True)
            w.add("Visible NPC dialogue now","runtime/UMG",True,urgent=True)
            first=w._take()[0]
            self.assertEqual(w.tasks[first],"Visible NPC dialogue now")
    def test_owned(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);exe=p/"game.exe";paks=p/"Paks";paks.mkdir();side=p/"side";side.mkdir()
            owned=Owned(side,exe,paks);owned.create(PATCH_NAME,b"translation");self.assertTrue((paks/PATCH_NAME).exists())
            with self.assertRaises(ValueError):owned.create(PATCH_NAME,b"other")
            self.assertEqual((paks/PATCH_NAME).read_bytes(),b"translation")
            owned=Owned(side,exe,paks);owned.cleanup();self.assertFalse((paks/PATCH_NAME).exists())
            (paks/PATCH_NAME).write_bytes(b"foreign")
            with self.assertRaises(ValueError):owned.create(PATCH_NAME,b"translation")
            owned.cleanup();self.assertEqual((paks/PATCH_NAME).read_bytes(),b"foreign")
    def test_modified_ownership(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);paks=p/"Paks";paks.mkdir();side=p/"side";side.mkdir()
            owned=Owned(side,p/"game.exe",paks);owned.create(PATCH_NAME,b"translation")
            (paks/PATCH_NAME).write_bytes(b"modified")
            with self.assertRaises(ValueError):owned.cleanup()
            self.assertEqual((paks/PATCH_NAME).read_bytes(),b"modified")
if __name__=="__main__":unittest.main()
