import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from final_gate import SCHEMA, verify


class R48FinalBuildGateTests(unittest.TestCase):
    def fixture(self, root):
        exe = root / "Servidor-R47-Unity-R48.exe"
        worker = root / "UnityRuntime.exe"
        staged = root / "staged-UnityRuntime.exe"
        exe.write_bytes(b"MZ" + b"E" * (1024 * 1024))
        worker.write_bytes(b"MZ" + b"W" * 4096)
        staged.write_bytes(worker.read_bytes())
        exe_sha = hashlib.sha256(exe.read_bytes()).hexdigest()
        worker_sha = hashlib.sha256(worker.read_bytes()).hexdigest()
        validation = {
            "pass": True,
            "exe_sha256": exe_sha,
            "worker_sha256": worker_sha,
            "commit": "abcdef012345",
            "run_id": "46650000000",
            "native_render_inventory_certified": False,
            "native_render_runtime_certified": False,
            "all_versions_certified": False,
            "arbitrary_game_install_certified": False,
        }
        validation_path = root / "r36-validation.json"
        validation_path.write_text(json.dumps(validation), encoding="utf-8")
        smoke = {
            "schema": "ia-unity-r47-diagnostic-v1",
            "read_only": True,
            "game_executed": False,
            "game_files_modified": False,
            "translation_performed": False,
            "install_allowed": False,
            "native_render_certified": False,
            "coverage_complete": False,
            "inventory_error": None,
            "counts": {"files_scanned": 8, "text_entries": 3},
            "adapter": {
                "decision": "exact_profile_evidence_incomplete",
                "route": "r36-mono",
                "install_allowed": False,
            },
        }
        smoke_path = root / "r47-smoke.json"
        smoke_path.write_text(json.dumps(smoke), encoding="utf-8")
        return exe, worker, staged, validation_path, smoke_path

    def test_valid_build_writes_sha_and_final_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            args = self.fixture(root)
            output = root / "r48-validation.json"
            result = verify(*args, "abcdef012345", "46650000000", output)
            self.assertEqual(result["schema"], SCHEMA)
            self.assertEqual(result["status"], "passed")
            self.assertFalse(result["all_unity_versions_certified"])
            self.assertFalse(result["native_render_certified"])
            self.assertEqual(json.loads(output.read_text())["exe_sha256"], result["exe_sha256"])
            self.assertIn(result["exe_sha256"], (root / "SHA256.txt").read_text())

    def test_mismatched_worker_or_staged_worker_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            exe, worker, staged, validation, smoke = self.fixture(root)
            staged.write_bytes(b"MZ" + b"X" * 4096)
            with self.assertRaisesRegex(ValueError, "WORKER_MISMATCH"):
                verify(exe, worker, staged, validation, smoke, "abcdef012345", "46650000000", root / "out.json")

    def test_wrong_commit_and_run_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            args = self.fixture(root)
            with self.assertRaisesRegex(ValueError, "COMMIT_MISMATCH"):
                verify(*args, "wrong", "46650000000", root / "out.json")
            with self.assertRaisesRegex(ValueError, "RUN_MISMATCH"):
                verify(*args, "abcdef012345", "wrong", root / "out.json")

    def test_universal_or_native_certification_claim_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            exe, worker, staged, validation, smoke = self.fixture(root)
            data = json.loads(validation.read_text())
            data["all_versions_certified"] = True
            validation.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "UNSUPPORTED_CERTIFICATION_FLAG"):
                verify(exe, worker, staged, validation, smoke, "abcdef012345", "46650000000", root / "out.json")

    def test_r47_smoke_must_remain_read_only_and_non_installing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            exe, worker, staged, validation, smoke = self.fixture(root)
            data = json.loads(smoke.read_text())
            data["game_files_modified"] = True
            smoke.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "R47_SMOKE_SAFETY_FLAGS"):
                verify(exe, worker, staged, validation, smoke, "abcdef012345", "46650000000", root / "out.json")

    def test_r47_smoke_requires_exact_profile_route(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            exe, worker, staged, validation, smoke = self.fixture(root)
            data = json.loads(smoke.read_text())
            data["adapter"]["route"] = "diagnostic_only"
            smoke.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "PROFILE_ROUTE"):
                verify(exe, worker, staged, validation, smoke, "abcdef012345", "46650000000", root / "out.json")


    def test_partial_or_empty_inventory_cannot_certify_delivery(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            exe, worker, staged, validation, smoke = self.fixture(root)
            valid = json.loads(smoke.read_text())
            for changes, expected in (
                ({"inventory_error": "UNITY_R40_INVALID_WORKER_TIMEOUT"}, "INVENTORY_FAILED"),
                ({"counts": {"files_scanned": 1, "text_entries": 0}}, "INVENTORY_EMPTY"),
            ):
                with self.subTest(expected=expected):
                    smoke.write_text(json.dumps(dict(valid, **changes)), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, expected):
                        verify(exe, worker, staged, validation, smoke,
                               "abcdef012345", "46650000000", root / "out.json")


if __name__ == "__main__":
    unittest.main()
