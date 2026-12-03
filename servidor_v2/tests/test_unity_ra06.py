import sqlite3
import tempfile
import unittest
from pathlib import Path
from test_unity_ra04 import ra, Neural, native_quality_reason, GAME, PLAN, MODEL, unit


class TestUnityRA06(unittest.TestCase):
    def test_committed_wal_backup_and_recovered_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            side=Path(tmp)
            u=unit()
            m=ra.Memory(side,MODEL,GAME,native_quality_reason)
            try:
                self.assertTrue(m.put(u,"Empezar","authored"))
                m.db.commit()
                self.assertTrue(m.snapshot())
                # Uncommitted changes are deliberately not part of the backup.
                self.assertTrue(m.put(u,"Comenzar","authored"))
                self.assertTrue(m.snapshot())
                m.db.rollback()
            finally:m.close()
            primary=side/"translation-memory-v1.sqlite3"
            damaged=b"broken database; preserve these bytes"
            primary.write_bytes(damaged)
            m=ra.Memory(side,MODEL,GAME,native_quality_reason)
            try:
                self.assertEqual(m.cache_state,"recovered")
                self.assertEqual(m.get(u),("Empezar","authored"))
                self.assertTrue(m.put(u,"Comenzar","authored"))
                m.db.commit()
                self.assertTrue(m.snapshot())
            finally:m.close()
            self.assertEqual(primary.read_bytes(),damaged)
            m=ra.Memory(side,MODEL,GAME,native_quality_reason)
            try:
                self.assertEqual(m.cache_state,"recovered")
                self.assertEqual(m.get(u),("Comenzar","authored"))
            finally:m.close()

    def test_damaged_without_owned_backup_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            side=Path(tmp)
            p=side/"translation-memory-v1.sqlite3"
            damaged=b"damaged"
            p.write_bytes(damaged)
            with self.assertRaisesRegex(ValueError,"CACHE_RECOVERY_UNAVAILABLE"):
                ra.Memory(side,MODEL,GAME,native_quality_reason)
            self.assertEqual(p.read_bytes(),damaged)
            self.assertFalse((side/"translation-memory-v1.recovered.sqlite3").exists())

    def test_foreign_backup_and_schema_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            side=Path(tmp)
            m=ra.Memory(side,MODEL,GAME,native_quality_reason)
            try:
                p=side/"translation-memory-v1.backup.sqlite3"
                p.write_bytes(b"foreign backup")
                self.assertFalse(m.snapshot())
                self.assertEqual(p.read_bytes(),b"foreign backup")
            finally:m.close()
        with tempfile.TemporaryDirectory() as tmp:
            side=Path(tmp)
            p=side/"translation-memory-v1.sqlite3"
            db=sqlite3.connect(p)
            db.execute("CREATE TABLE foreign_data (value TEXT)")
            db.execute("INSERT INTO foreign_data VALUES ('keep')")
            db.commit();db.close()
            raw=p.read_bytes()
            with self.assertRaisesRegex(ValueError,"CACHE_SCHEMA"):
                ra.Memory(side,MODEL,GAME,native_quality_reason)
            self.assertEqual(p.read_bytes(),raw)

    def test_foreign_status_does_not_stop_translation_service(self):
        with tempfile.TemporaryDirectory() as tmp:
            side=Path(tmp)
            s=ra.Service(side,GAME,PLAN,MODEL,[],lambda:Neural({}),native_quality_reason)
            try:
                p=side/"translation-status-v1.json"
                p.write_text('{"foreign":true}',encoding="utf8")
                self.assertFalse(ra.publish_status_safely(p,s))
                self.assertEqual(s.status()["status_write_errors"],1)
                self.assertFalse(s.failed)
                self.assertEqual(p.read_text(encoding="utf8"),'{"foreign":true}')
            finally:s.close()

if __name__=="__main__":
    unittest.main()
