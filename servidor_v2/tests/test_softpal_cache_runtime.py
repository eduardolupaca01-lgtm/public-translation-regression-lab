"""The first screen must use already-cached Spanish without waiting for OPUS."""
import hashlib
import json
import sqlite3
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"worker"))
from softpal_cache_runtime import apply_cache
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
            ("Good evening.","Buenas noches."),
            ("Open the","Abre la"),
            ("door.","puerta."),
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
        self.assertIn(b"Abre la <br> puerta.",patched)
        self.assertEqual(patched[:len(self.fixture.text)],self.fixture.text)
        receipt=json.loads((self.root/".ia-softpal-install-v1").read_text("utf8"))
        self.assertEqual(receipt["state"],"installed")
        self.assertEqual(receipt["translated"],2)
        report=json.loads((self.engine.parent/"batch"/"cache.result.json").read_text("utf8"))
        self.assertEqual(report["schema"],"ia-softpal-cache-result-v1")
        self.assertEqual(report["applied"],2)
        self.assertEqual(report["cache_rows"],3)
        self.assertEqual(report["reason"],"applied")
        self.assertEqual(apply_cache(self.root,self.engine),2)
    def test_bad_cache_output_does_not_destroy_scenario(self):
        db=sqlite3.connect(self.database)
        db.execute("DELETE FROM translations WHERE original='door.'")
        db.commit()
        db.close()
        self.assertEqual(apply_cache(self.root,self.engine),1)
        scenario=(self.root/"data"/"script.src").read_bytes()
        self.assertEqual(scenario[24:28],self.fixture.patched[24:28])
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

if __name__=="__main__":unittest.main()
