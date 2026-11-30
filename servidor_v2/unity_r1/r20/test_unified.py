import contextlib,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
for part in ("r14","r15","r18","r19_catalog"):sys.path.insert(0,str(HERE.parent/part))
from test_r14 import fixture
from test_combined import RAW,MenuClient
import loose_catalog as registry
import combined as r18
import pilot as r15
import extended as e
import unified as r20
from player import digest
class Client(MenuClient):
    def infer(self,lang,text):
        if text=="You cannot carry that much gold.":
            self.calls+=1;return "No puedes llevar tanto oro."
        return super().infer(lang,text)
class Tests(unittest.TestCase):
    def setUp(self):
        pins={};rules={k:e.RULES[k] for k in (*registry.SELECTED,"cannotCarryGold")}
        for obj,attr,value in ((registry,"PUBLISHED_PINS",pins),(r15,"PUBLISHED_PINS",pins),(r18,"MENU_PIN",r18.sha(RAW)),(e,"RULES",rules),(r20,"ROWS",9)):
            p=patch.object(obj,attr,value);p.start();self.addCleanup(p.stop)
        self.loads=0
    @contextlib.contextmanager
    def factory(self,source):
        self.loads+=1;yield Client(),"test"
    def closed(self,exe):pass
    def make(self,d):
        exe,pins=fixture(Path(d)/"g");root=exe.parent;table=root/registry.CATALOG
        rows=registry.read_table(table);rows["cannotCarryGold"]="You cannot carry that much gold."
        table.write_bytes(registry.encode_table(rows));pins["catalog"]=digest(table)
        registry.PUBLISHED_PINS[registry.inspect(exe)["arch"]]=dict(pins)
        target=root/r18.MENU_SUFFIX;target.write_bytes(RAW)
        return exe,target
    def original(self,exe):
        return {p.relative_to(exe.parent).as_posix():digest(p) for p in exe.parent.rglob("*") if p.is_file() and "IA Traductora" not in p.relative_to(exe.parent).parts}
    def test_fresh_install_restore_reinstall(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.make(d);before=self.original(exe)
            self.assertEqual(r20.status(exe)["state"],"available");self.assertFalse((exe.parent/"IA Traductora").exists())
            self.assertEqual(r20.install(exe,None,self.factory,self.closed)["rows"],9)
            csv=exe.parent/r20.DEST;first=csv.read_bytes()
            self.assertEqual(registry.read_table(csv)["cannotCarryGold"],"No puedes llevar tanto oro.")
            self.assertEqual(r20.restore(exe,self.closed)["state"],"restored")
            self.assertEqual(before,self.original(exe));self.assertEqual(target.read_bytes(),RAW)
            self.assertEqual(r20.install(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertEqual(first,csv.read_bytes());self.assertEqual(self.loads,1)
    def test_upgrade_r18_in_place_and_restore_original(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.make(d);before=self.original(exe)
            r18.install(exe,None,self.factory,self.closed)
            self.assertEqual(r20.status(exe)["state"],"pending")
            old_csv=(exe.parent/r20.DEST).read_bytes()
            self.assertEqual(r20.install(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertNotEqual(old_csv,(exe.parent/r20.DEST).read_bytes())
            self.assertEqual(len(registry.read_table(exe.parent/r20.DEST)),7)
            self.assertEqual(self.loads,2)
            self.assertEqual(r20.restore(exe,self.closed)["state"],"restored")
            self.assertEqual(before,self.original(exe))
    def test_upgrade_failure_preserves_earlier_install(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.make(d);r18.install(exe,None,self.factory,self.closed)
            before=self.original(exe)
            with patch.object(e,"prepare",return_value=({},{"key":"failed"})):
                self.assertRaises(ValueError,r20.install,exe,None,self.factory,self.closed)
            self.assertEqual(before,self.original(exe))
            self.assertEqual(r20.status(exe)["state"],"pending")
    def test_interruption_recover_and_restore(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.make(d);before=self.original(exe)
            with patch.object(r18,"replace_exact",side_effect=RuntimeError("interrupt")):
                self.assertRaises(RuntimeError,r20.install,exe,None,self.factory,self.closed)
            self.assertEqual(r20.status(exe)["state"],"pending")
            self.assertEqual(r20.restore(exe,self.closed)["state"],"restored")
            self.assertEqual(before,self.original(exe))
            self.assertEqual(r20.install(exe,None,self.factory,self.closed)["state"],"installed")
            self.assertEqual(self.loads,1)
    def test_foreign_and_modified_files_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.make(d);csv=exe.parent/r20.DEST;csv.write_bytes(b"foreign")
            self.assertEqual(r20.status(exe)["state"],"conflict")
            self.assertRaises(ValueError,r20.install,exe,None,self.factory,self.closed)
            self.assertEqual(csv.read_bytes(),b"foreign");csv.unlink()
            r20.install(exe,None,self.factory,self.closed);before=target.read_bytes();csv.write_bytes(b"modified")
            self.assertRaises(ValueError,r20.restore,exe,self.closed)
            self.assertEqual(target.read_bytes(),before);self.assertEqual(csv.read_bytes(),b"modified")
    def test_sorted_plan_load_reconstructs_exact_csv_order(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.make(d);r20.install(exe,None,self.factory,self.closed)
            side=r15.owned_side(exe.parent);plan=json.loads((side/r20.PLAN).read_text())
            original=(exe.parent/r20.DEST).read_bytes()
            sorted_plan=json.loads(json.dumps(plan,sort_keys=True))
            self.assertEqual(r20.checked_plan(exe,sorted_plan)[1],original)
    def test_closed_guard_and_forged_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            exe,target=self.make(d)
            def block(_):raise RuntimeError("UNITY_R15_CLOSE_GAME_FIRST")
            self.assertRaises(RuntimeError,r20.install,exe,None,self.factory,block)
            self.assertFalse((exe.parent/"IA Traductora").exists())
            r20.install(exe,None,self.factory,self.closed)
            (r15.owned_side(exe.parent)/r20.RECEIPT).write_bytes(b"forged")
            self.assertEqual(r20.status(exe)["state"],"conflict")
            self.assertRaises(ValueError,r20.restore,exe,self.closed)
if __name__=="__main__":unittest.main()
