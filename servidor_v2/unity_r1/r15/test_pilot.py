import contextlib,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r14"))
from test_r14 import fixture,Client
import loose_catalog as registry
import pilot
from player import digest
from closed_game import ensure_closed
from opus_source import extract_models

class PilotTests(unittest.TestCase):
    def setUp(self):
        self.patch=patch.object(registry,"PUBLISHED_PINS",{});self.patch.start();self.addCleanup(self.patch.stop)
        # pilot imports the registry; both modules must see the test-only pins.
        self.patch2=patch.object(pilot,"PUBLISHED_PINS",registry.PUBLISHED_PINS);self.patch2.start();self.addCleanup(self.patch2.stop)
        self.loads=0
    @contextlib.contextmanager
    def factory(self,source):
        self.loads+=1;yield Client(),"r15-fixture"
    def closed(self,exe):pass
    def test_readonly_unknown_and_registered(self):
        with tempfile.TemporaryDirectory() as d:
            exe,pins=fixture(Path(d)/"g")
            self.assertEqual(pilot.status(exe)["state"],"available")
            self.assertFalse((exe.parent/"IA Traductora").exists())
            registry.PUBLISHED_PINS.clear()
            self.assertEqual(pilot.status(exe)["state"],"unsupported")
            self.assertFalse((exe.parent/"IA Traductora").exists())
    def test_install_reopen_restore_reinstall_no_model_reload(self):
        with tempfile.TemporaryDirectory() as d:
            exe,pins=fixture(Path(d)/"g")
            before={p.relative_to(exe.parent).as_posix():digest(p) for p in exe.parent.rglob("*") if p.is_file()}
            for _ in range(2):
                self.assertEqual(pilot.install_pilot(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertEqual(self.loads,1)
            self.assertEqual(pilot.restore_pilot(exe,self.closed)["state"],"restored")
            self.assertEqual(pilot.restore_pilot(exe,self.closed)["state"],"restored")
            self.assertEqual(pilot.install_pilot(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertEqual(self.loads,1)
            self.assertEqual(pilot.restore_pilot(exe,self.closed)["state"],"restored")
            self.assertEqual({p.relative_to(exe.parent).as_posix():digest(p) for p in exe.parent.rglob("*") if p.is_file() and "IA Traductora" not in p.relative_to(exe.parent).parts},before)
    def test_interrupted_publication_recovers(self):
        with tempfile.TemporaryDirectory() as d:
            exe,_=fixture(Path(d)/"g")
            with patch.object(pilot,"publish_locked",side_effect=RuntimeError("interruption")):
                self.assertRaises(RuntimeError,pilot.install_pilot,exe,None,self.factory,self.closed)
            self.assertEqual(pilot.status(exe)["state"],"pending")
            self.assertEqual(pilot.install_pilot(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertEqual(self.loads,1)
    def test_foreign_or_edited_file_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            exe,_=fixture(Path(d)/"g");target=exe.parent/pilot.DEST
            target.write_bytes(b"foreign")
            self.assertEqual(pilot.status(exe)["state"],"conflict")
            self.assertRaises(ValueError,pilot.install_pilot,exe,None,self.factory,self.closed)
            self.assertEqual(self.loads,0);self.assertEqual(target.read_bytes(),b"foreign")
            target.unlink();pilot.install_pilot(exe,None,self.factory,self.closed)
            target.write_bytes(b"edited")
            self.assertEqual(pilot.status(exe)["state"],"conflict")
            self.assertRaises(ValueError,pilot.restore_pilot,exe,self.closed)
            self.assertEqual(target.read_bytes(),b"edited")
    def test_running_guard_before_any_write(self):
        with tempfile.TemporaryDirectory() as d:
            exe,_=fixture(Path(d)/"g")
            def block(_):raise RuntimeError("UNITY_R15_CLOSE_GAME_FIRST")
            self.assertRaises(RuntimeError,pilot.install_pilot,exe,None,self.factory,block)
            self.assertFalse((exe.parent/"IA Traductora").exists())
    def test_semantic_wrong_answer_held(self):
        class Wrong(Client):
            def infer(self,lang,text):return "Hola" if text=="Save Game" else super().infer(lang,text)
        @contextlib.contextmanager
        def factory(source):yield Wrong(),"wrong-model"
        with tempfile.TemporaryDirectory() as d:
            exe,_=fixture(Path(d)/"g")
            self.assertRaises(ValueError,pilot.install_pilot,exe,None,factory,self.closed)
            self.assertFalse((exe.parent/pilot.DEST).exists())
    def test_no_unpinned_payload(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"source.exe";p.write_bytes(b"MZ"+b"\0"*100)
            self.assertRaises(ValueError,extract_models,p,root/"out",None)
            self.assertRaises(ValueError,extract_models,p,root/"out",None,payload_pin="0"*64)
    @unittest.skipUnless(os.name=="nt","Windows actual process snapshot")
    def test_actual_running_process_detected(self):
        with self.assertRaisesRegex(RuntimeError,"CLOSE_GAME_FIRST"):ensure_closed(sys.executable)
if __name__=="__main__":unittest.main()
