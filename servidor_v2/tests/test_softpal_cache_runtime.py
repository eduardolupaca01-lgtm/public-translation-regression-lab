"""The first screen must use already-cached Spanish without waiting for OPUS."""
import hashlib
import json
import sqlite3
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"worker"))
from softpal_cache_runtime import apply_cache, _bounded_record, _prose_reference, POLICY
from test_softpal_finalize import PublishTests

class CacheTests(unittest.TestCase):
    def setUp(self):
        self.fixture=PublishTests("test_commit_updates_only_referenced_script_words")
        self.fixture.setUp()
        self.root=self.fixture.root
        self.engine=self.root/"IA Traductora"/".local"/"SoftPAL"/"engine"
        self.engine.mkdir(parents=True)
        self.cache=self.engine.parent/"cache"
        self.cache.mkdir()
        self.database=self.cache/"translation-memory-v2.sqlite3"
        db=sqlite3.connect(self.database)
        db.executescript("""
        CREATE TABLE translations(
            key_sha256 TEXT PRIMARY KEY,
            schema_version INTEGER NOT NULL,
            source TEXT NOT NULL,
            original TEXT NOT NULL,
            translated TEXT NOT NULL
        );
        """)
        for source,translation in [
            ("Good evening, friend.","Buenas noches."),
            ("Open the","Abre la"),
            ("front door.","puerta."),
        ]:
            key=hashlib.sha256(("en\\0"+source).encode("utf8")).hexdigest()
            db.execute("INSERT INTO translations VALUES(?,?,?,?,?)",
                (key,2,"en",source,translation))
        db.commit()
        db.close()
    def tearDown(self):
        self.fixture.tearDown()
    def test_saved_spanish_in_native_game_before_launch(self):
        count=apply_cache(self.root,self.engine)
        self.assertEqual(count,2)
        patched=(self.root/"data"/"TEXT.DAT").read_bytes()
        self.assertIn(b"Buenas noches.",patched)
        self.assertIn(b"Abre la  <br> puerta.",patched)
        self.assertEqual(len(patched),len(self.fixture.text))
        self.assertEqual((self.root/"data"/"script.src").read_bytes(),self.fixture.patched)
        for at in self.fixture.offsets:
            self.assertEqual(patched[at:at+4],self.fixture.text[at:at+4])
            end=self.fixture.text.index(b"\0",at+4)
            self.assertEqual(patched[end],0)
        receipt=json.loads((self.root/".ia-softpal-install-v1").read_text("utf8"))
        self.assertEqual(receipt["state"],"installed")
        self.assertEqual(receipt["translated"],2)
        self.assertEqual(receipt["patch_policy"],POLICY)
        report=json.loads((self.engine.parent/"batch"/"cache.result.json").read_text("utf8"))
        self.assertEqual(report["schema"],"ia-softpal-cache-result-v1")
        self.assertEqual(report["applied"],2)
        self.assertEqual(report["cache_rows"],3)
        self.assertEqual(report["reason"],"applied")
        self.assertEqual(apply_cache(self.root,self.engine),2)
    def test_bad_cache_output_does_not_destroy_scenario(self):
        db=sqlite3.connect(self.database)
        db.execute("DELETE FROM translations WHERE original='front door.'")
        db.commit()
        db.close()
        self.assertEqual(apply_cache(self.root,self.engine),1)
        scenario=(self.root/"data"/"script.src").read_bytes()
        self.assertEqual(scenario,self.fixture.patched)
    def test_edited_game_resource_blocks_stale_cache(self):
        (self.root/"data"/"TEXT.DAT").write_bytes(self.fixture.text+b"external")
        with self.assertRaises(ValueError):
            apply_cache(self.root,self.engine)
        receipt=json.loads((self.root/".ia-softpal-install-v1").read_text("utf8"))
        self.assertEqual(receipt["state"],"ready")
    def test_cache_missing_does_not_touch_game(self):
        self.database.unlink()
        self.assertEqual(apply_cache(self.root,self.engine),0)
        report=json.loads((self.engine.parent/"batch"/"cache.result.json").read_text("utf8"))
        self.assertEqual(report["applied"],0)
        self.assertEqual(report["cache_rows"],0)
        self.assertEqual(report["reason"],"no-valid-cached-translations")
        self.assertEqual((self.root/"data"/"TEXT.DAT").read_bytes(),self.fixture.text)

    def test_reject_oversize_added_control_and_unknown_operand(self):
        self.assertIsNone(_bounded_record(b"Hi!", "Buenos dias!"))
        self.assertIsNone(_bounded_record(b"Hello there.", "Hola @a."))
        self.assertIsNone(_bounded_record(b"Hi <br> long source", "Hola <br> una frase muy larga"))
        self.assertIsNotNone(_bounded_record(b"Hello there.", "Hola!"))
        self.assertFalse(_prose_reference(self.fixture.patched,self.fixture.ref_offsets[0]+8))
        self.assertTrue(_prose_reference(self.fixture.patched,self.fixture.ref_offsets[0]))

    def test_legacy_migration_and_baseline_preserve_memory(self):
        from softpal_finalize import commit
        self.assertEqual(commit(self.root),2)
        self.assertGreater(len((self.root/"data"/"TEXT.DAT").read_bytes()),len(self.fixture.text))
        self.assertEqual(apply_cache(self.root,self.engine),2)
        self.assertEqual(len((self.root/"data"/"TEXT.DAT").read_bytes()),len(self.fixture.text))
        self.assertEqual((self.root/"data"/"script.src").read_bytes(),self.fixture.patched)
        self.assertEqual(apply_cache(self.root,self.engine,baseline=True),0)
        self.assertEqual((self.root/"data"/"TEXT.DAT").read_bytes(),self.fixture.text)
        self.assertEqual(json.loads((self.root/".ia-softpal-install-v1").read_text())["state"],"ready")
        self.assertTrue(self.database.is_file())
        self.assertEqual(apply_cache(self.root,self.engine),2)

if __name__=="__main__":unittest.main()
