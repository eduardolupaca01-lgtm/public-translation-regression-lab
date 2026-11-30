import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import r29_approval as a
import r29_transaction as t
import r29_router as r
class Journal(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"game";self.root.mkdir()
        self.side=self.root/"IA Traductora";self.side.mkdir()
        self.candidate=Path(self.tmp.name)/"candidate";self.candidate.mkdir()
        self.old={"a.bundle":b"old a","b.bundle":b"old b","catalog.json":b"old c","game.exe":b"exe"}
        self.new={"a.bundle":b"new a","b.bundle":b"new b","catalog.json":b"new c"}
        for n,raw in self.old.items():(self.root/n).write_bytes(raw)
        for i,raw in enumerate(self.new.values()):(self.candidate/("%02d-new.bin"%i)).write_bytes(raw)
        self.inv={k:t.sha(v) for k,v in self.old.items()}
        self.targets={k:(self.inv[k],t.sha(v)) for k,v in self.new.items()}
        self.pin="f"*64
    def cache(self):return t.publish_cache(self.root,self.side,self.targets,self.candidate,self.pin,8)
    def state(self,owned=True):return t.state_hashes(t.inventory(self.root),self.inv,self.targets,owned)
    def change(self,install,fn=t.replace):
        return t.transition(self.root,self.side/t.CACHE,self.inv,self.targets,self.pin,install,lambda:None,fn)
    def test_install_restore_reinstall(self):
        self.assertEqual(self.state(False),"available");self.cache()
        for _ in range(2):
            self.assertEqual(self.change(True),"installed");self.assertEqual(self.change(False),"restored")
        self.assertEqual(t.inventory(self.root),self.inv)
    def test_interrupted_publish_recovers(self):
        self.cache();calls=[]
        def fail(path,old,new,side):
            if calls:raise RuntimeError("interrupted")
            calls.append(path);t.replace(path,old,new,side)
        with self.assertRaisesRegex(RuntimeError,"interrupted"):self.change(True,fail)
        self.assertEqual(self.state(),"pending")
        self.assertEqual(self.change(False),"restored")
        self.assertEqual(self.change(True),"installed")
    def test_foreign_drift_preflight(self):
        self.cache();(self.root/"b.bundle").write_bytes(b"foreign")
        with self.assertRaises(ValueError):self.change(True)
        self.assertEqual((self.root/"a.bundle").read_bytes(),self.old["a.bundle"])
    def test_unowned_translated_bytes_rejected(self):
        (self.root/"a.bundle").write_bytes(self.new["a.bundle"])
        with self.assertRaisesRegex(ValueError,"foreign-translation"):self.state(False)
    def test_cache_and_inventory_drift(self):
        self.cache();(self.side/t.CACHE/"00-old.bin").write_bytes(b"bad")
        with self.assertRaises(ValueError):self.change(True)
        self.assertEqual(t.inventory(self.root),self.inv)
        (self.root/"game.exe").unlink()
        with self.assertRaisesRegex(ValueError,"inventory-drift"):self.state()
    def test_closed_guard_precedes_edits(self):
        self.cache()
        def closed():raise RuntimeError("closed")
        with self.assertRaisesRegex(RuntimeError,"closed"):
            t.transition(self.root,self.side/t.CACHE,self.inv,self.targets,self.pin,True,closed)
        self.assertEqual(t.inventory(self.root),self.inv)
    def test_tampered_candidate_never_publishes(self):
        (self.candidate/"01-new.bin").write_bytes(b"bad")
        with self.assertRaises(ValueError):self.cache()
        self.assertFalse((self.side/t.CACHE).exists())
        self.assertEqual(t.inventory(self.root),self.inv)
class Router(unittest.TestCase):
    def test_profile_counts(self):
        self.assertEqual(r.report(r.MONO,"available")["rows"],42)
        self.assertEqual(r.report(a.PROFILE,"available")["rows"],11)
        self.assertFalse(r.report(a.PROFILE,"installed")["full_install"])
        self.assertEqual(r.report("none","unsupported")["rows"],0)
    def test_unknown_install_held(self):
        with patch.object(r,"choose",return_value="none"),patch.object(r.il2cpp,"install") as call:
            with self.assertRaises(ValueError):r.execute("install",Path("foreign.exe"),Path("source.exe"))
            call.assert_not_called()
    def test_mono_dispatch(self):
        with patch.object(r,"choose",return_value=r.MONO),patch.object(r.mono,"status",side_effect=[{"state":"available"},{"state":"installed"}]),patch.object(r.mono,"install") as call:
            self.assertEqual(r.execute("install",Path("dfu.exe"),Path("source.exe"))["state"],"installed")
            call.assert_called_once()
    def test_il2cpp_never_falls_back_to_mono(self):
        with patch.object(r,"choose",return_value=a.PROFILE),patch.object(a,"load",return_value={}),patch.object(r.il2cpp,"status",return_value="conflict"),patch.object(r.mono,"install") as call:
            with self.assertRaises(ValueError):r.execute("install",Path(a.EXE),Path("source.exe"))
            call.assert_not_called()
    def test_failed_native_receipt(self):
        with self.assertRaises(ValueError):a.native_gate({"pass":True})
if __name__=="__main__":unittest.main()
