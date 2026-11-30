import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import qa_profile as q


class ProfileContracts(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.user=Path(self.tmp.name)/"qa-user"
        self.local=self.user/"AppData"/"Local"
        self.local.mkdir(parents=True)
        self.profile=q.profile_path(self.local,self.user,True)

    def test_authored_save_schema_and_no_overwrite(self):
        self.assertEqual(q.validate_save(q.seed_payload()),
                         {"_locationId":q.BEACH,"_itemStacks":[]})
        state=q.write_seed(self.profile)
        self.assertEqual(q.snapshot(self.profile),state)
        with self.assertRaisesRegex(ValueError,"preexisting-save"):
            q.write_seed(self.profile)
        self.assertEqual(q.snapshot(self.profile),state)

    def test_backup_also_blocks_seed(self):
        path=self.profile/"save.chop.bak"
        path.write_bytes(b"old backup")
        with self.assertRaisesRegex(ValueError,"preexisting-save"):
            q.write_seed(self.profile)
        self.assertFalse((self.profile/"save.chop").exists())
        self.assertEqual(path.read_bytes(),b"old backup")

    def test_wrong_profile_and_nonhosted_environment_rejected(self):
        other=self.user/"Other"
        other.mkdir()
        with self.assertRaisesRegex(ValueError,"profile-identity"):
            q.profile_path(other,self.user)
        with patch.object(q,"hosted_windows",return_value=False):
            with self.assertRaisesRegex(RuntimeError,"github-hosted"):
                q.provision(b"")
        self.assertFalse(q.snapshot(self.profile))

    def test_catalog_must_resolve_actual_beach_guid(self):
        graph=SimpleNamespace(string_keys={q.BEACH:0},buckets=[[3]],
            location=lambda n:{"entry":n,"internal_id":q.BEACH_ASSET})
        self.assertEqual(q.require_location(graph),3)
        graph.location=lambda n:{"entry":n,"internal_id":"Assets/Other.asset"}
        with self.assertRaisesRegex(ValueError,"beach-address"):
            q.require_location(graph)
        graph.string_keys={}
        with self.assertRaisesRegex(ValueError,"beach-key"):
            q.require_location(graph)

    def test_empty_malformed_save_not_valid_preservation(self):
        for raw in (b"",b"{}",b'{"_locationId":"invalid","_itemStacks":[]}'):
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                q.validate_save(raw)


if __name__=="__main__":
    unittest.main()
