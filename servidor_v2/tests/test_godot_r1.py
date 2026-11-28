from contextlib import closing
import shutil
import sqlite3
import sys
from pathlib import Path
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from godot_runtime import GodotService,eligible,acceptable
class Fake:
    def __init__(self):self.calls=[]
    def translate(self,lang,s):
        self.calls.append((lang,s))
        return {"Thank you for your help.":"Gracias por tu ayuda.","おはようございます。":"Buenos días.","You have 3 apples.":"Tienes 4 manzanas."}.get(s,s)
class Contract(unittest.TestCase):
    def test_exact_cache_and_guards(self):
        with tempfile.TemporaryDirectory() as d:
            side=Path(d);f=Fake();s=GodotService(side,"modelA",f,lambda *a:None)
            try:
                self.assertEqual(s.translate("Thank you for your help."),"Gracias por tu ayuda.")
                self.assertEqual(s.translate("おはようございます。"),"Buenos días.")
                self.assertEqual(s.translate("You have 3 apples."),"You have 3 apples.")
                for x in ("res://file.gd","SAVE_KEY","[b]Hello[/b]","Hello %s","{player}"):
                    self.assertFalse(eligible(x));self.assertEqual(s.translate(x),x)
                self.assertFalse(acceptable("3 apples","4 manzanas"))
                self.assertEqual(s.stats()["model_calls"],{"en":2,"ja":1})
                self.assertEqual(s.stats()["accepted"],2)
                self.assertEqual(s.stats()["rejected"],1)
                self.assertEqual(s.stats()["cache_hits"],0)
            finally:s.close()
            f=Fake();s=GodotService(side,"modelA",f,lambda *a:None)
            try:
                self.assertEqual(s.translate("Thank you for your help."),"Gracias por tu ayuda.")
                self.assertEqual(f.calls,[])
                self.assertEqual(s.stats()["cache_hits"],1)
                self.assertEqual(s.stats()["model_calls"],{"en":0,"ja":0})
            finally:s.close()
            f=Fake();s=GodotService(side,"modelB",f,lambda *a:None)
            try:s.translate("Thank you for your help.");self.assertEqual(len(f.calls),1)
            finally:s.close()
    def test_closed_memory_copies_as_one_file_and_reopens(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);side=root/"original";side.mkdir()
            f=Fake();s=GodotService(side,"modelA",f,lambda *a:None)
            try:
                self.assertEqual(s.db.execute("PRAGMA journal_mode").fetchone(),("wal",))
                self.assertEqual(s.translate("Thank you for your help."),"Gracias por tu ayuda.")
                self.assertEqual(s.translate("おはようございます。"),"Buenos días.")
            finally:s.close()
            db=side/"memory-v1.sqlite3"
            self.assertEqual(sorted(p.name for p in side.iterdir()),[db.name])
            with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)) as reader:
                self.assertEqual(reader.execute("PRAGMA journal_mode").fetchone(),("delete",))
                self.assertEqual(reader.execute("SELECT count(*) FROM memory").fetchone(),(2,))
            self.assertEqual(sorted(p.name for p in side.iterdir()),[db.name])
            moved=root/"moved";shutil.copytree(side,moved)
            self.assertEqual(db.read_bytes(),(moved/db.name).read_bytes())
            f=Fake();s=GodotService(moved,"modelA",f,lambda *a:None)
            try:
                self.assertEqual(s.translate("Thank you for your help."),"Gracias por tu ayuda.")
                self.assertEqual(s.translate("おはようございます。"),"Buenos días.")
                self.assertEqual(f.calls,[])
            finally:s.close()
            self.assertEqual(sorted(p.name for p in moved.iterdir()),[db.name])

    def test_busy_reader_preserves_committed_wal(self):
        with tempfile.TemporaryDirectory() as d:
            side=Path(d);db=side/"memory-v1.sqlite3"
            f=Fake();s=GodotService(side,"modelA",f,lambda *a:None)
            try:
                self.assertEqual(s.translate("Thank you for your help."),"Gracias por tu ayuda.")
                with closing(sqlite3.connect(db)) as reader:
                    reader.execute("BEGIN")
                    self.assertEqual(reader.execute("SELECT count(*) FROM memory").fetchone(),(1,))
                    self.assertEqual(s.translate("おはようございます。"),"Buenos días.")
                    s.db.execute("PRAGMA busy_timeout=25")
                    with self.assertRaisesRegex(RuntimeError,"IA_GODOT_MEMORIA_OCUPADA"):
                        s.close()
                    # The reader pins the WAL. Do not delete the journal or
                    # claim a clean close while its snapshot is active.
                    self.assertEqual(reader.execute("SELECT count(*) FROM memory").fetchone(),(1,))
                    self.assertTrue((side/"memory-v1.sqlite3-wal").is_file())
            finally:s.close()
            f=Fake();s=GodotService(side,"modelA",f,lambda *a:None)
            try:
                self.assertEqual(s.translate("Thank you for your help."),"Gracias por tu ayuda.")
                self.assertEqual(s.translate("おはようございます。"),"Buenos días.")
                self.assertEqual(f.calls,[])
            finally:s.close()
            self.assertEqual(sorted(p.name for p in side.iterdir()),[db.name])

if __name__=="__main__":unittest.main()
