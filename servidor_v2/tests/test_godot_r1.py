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

class GodotExportRetry(unittest.TestCase):
    def test_safe_save_retry_recreates_source_and_discards_failed_output(self):
        from unittest.mock import patch
        import godot_exported_probe as probe
        for embedded in (False,True):
            with self.subTest(embedded=embedded),tempfile.TemporaryDirectory() as folder:
                work=Path(folder)
                template=work/"official-template.exe"
                template.write_bytes(b"official synthetic test placeholder")
                attempts=[]
                source="extends Node\n"
                def editor_run(command,timeout):
                    project=Path(command[command.index("--path")+1])
                    launcher=Path(command[-1])
                    attempts.append((project,launcher))
                    self.assertEqual((project/"probe.gd").read_text("utf8"),source)
                    self.assertFalse((project/".godot").exists())
                    self.assertFalse(launcher.exists())
                    # Even apparently complete output from a failed save
                    # must not be accepted or reused by the next attempt.
                    (project/".godot").mkdir()
                    with launcher.open("wb") as out:
                        out.write(b"MZ"+bytes([len(attempts)]))
                        out.truncate(10000000)
                    if not embedded:(launcher.parent/"Game.pck").write_bytes(b"GDPC")
                    if len(attempts)==1:
                        return "savepack: end\nERROR: Safe save failed.\n"
                    return "savepack: end\n"
                with patch.object(probe,"run",side_effect=editor_run),patch.object(probe.time,"sleep") as backoff:
                    result=probe.export(work/"editor.exe",template,work,embedded,script=source,version="4.2")
                self.assertEqual(len(attempts),2)
                self.assertNotEqual(attempts[0][0],attempts[1][0])
                self.assertNotEqual(attempts[0][1],attempts[1][1])
                self.assertEqual(result,attempts[1][1])
                with result.open("rb") as inp:self.assertEqual(inp.read(3),b"MZ\x02")
                self.assertTrue(attempts[0][1].exists())
                backoff.assert_called_once_with(2)
                self.assertEqual((result.parent/"Game.pck").exists(),not embedded)
    def test_safe_save_nonzero_and_exhausted_attempts_fail_closed(self):
        from unittest.mock import patch
        import godot_exported_probe as probe
        with tempfile.TemporaryDirectory() as folder:
            work=Path(folder)
            with patch.object(probe,"run",side_effect=RuntimeError("command result mismatch: ERROR: Safe save failed.")) as run,patch.object(probe.time,"sleep") as backoff:
                with self.assertRaisesRegex(RuntimeError,"three isolated attempts"):
                    probe.export(work/"editor.exe",work/"template.exe",work,False,script="extends Node\n",version="4.2")
            self.assertEqual(run.call_count,3)
            self.assertEqual(backoff.call_count,2)
            paths=[Path(c.args[0][-1]) for c in run.call_args_list]
            self.assertEqual(len(set(paths)),3)
    def test_ordinary_errors_and_missing_output_are_not_retried(self):
        from unittest.mock import patch
        import godot_exported_probe as probe
        for output,reason in (("Parse Error\nSafe save failed.","Parse Error"),
                              ("SCRIPT ERROR","SCRIPT ERROR"),
                              ("savepack: end","Export did not create original exe")):
            with self.subTest(output=output),tempfile.TemporaryDirectory() as folder:
                work=Path(folder)
                with patch.object(probe,"run",return_value=output) as run,patch.object(probe.time,"sleep") as backoff:
                    with self.assertRaisesRegex(RuntimeError,reason):
                        probe.export(work/"editor.exe",work/"template.exe",work,False,script="extends Node\n",version="4.2")
                run.assert_called_once()
                backoff.assert_not_called()

if __name__=="__main__":unittest.main()
