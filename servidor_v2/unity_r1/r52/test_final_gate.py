import unittest
from final_gate import validate_report

EXE = "a" * 64
WORKER = "b" * 64


class R52FinalGateTests(unittest.TestCase):
    def test_accepts_r48_and_r52_import_receipts(self):
        commit = "c" * 40
        run_id = "46790052981"
        result = validate_report({
            "status": "passed",
            "exe_sha256": EXE,
            "worker_sha256": WORKER,
            "commit": commit,
            "run_id": run_id,
            "native_render_certified": False,
            "all_unity_versions_certified": False,
        }, "UNITY_R52_PREPARATION_IMPORT_PASS")
        self.assertEqual(result["schema"], "ia-unity-r52-final-delivery-v1")
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["commit"], commit)
        self.assertEqual(result["run_id"], run_id)
        self.assertTrue(result["manual_game_test_required"])
        self.assertFalse(result["native_render_certified"])

    def test_rejects_missing_import_receipt(self):
        with self.assertRaisesRegex(ValueError, "UNITY_R52_WORKER_IMPORT_NOT_PASSED"):
            validate_report({
                "status": "passed",
                "exe_sha256": EXE,
                "worker_sha256": WORKER,
            }, "UNITY_R47_IMPORT_PASS")

    def test_rejects_missing_provenance(self):
        base = {
            "status": "passed",
            "exe_sha256": EXE,
            "worker_sha256": WORKER,
            "commit": "c" * 40,
            "run_id": "46790052981",
        }
        for field in ("commit", "run_id"):
            with self.subTest(field=field):
                report = dict(base)
                report.pop(field)
                with self.assertRaisesRegex(ValueError, "UNITY_R52_" + ("COMMIT_MISSING" if field == "commit" else "RUN_ID_MISSING")):
                    validate_report(report, "UNITY_R52_PREPARATION_IMPORT_PASS")

    def test_rejects_failed_r48_gate(self):
        with self.assertRaisesRegex(ValueError, "UNITY_R52_R48_GATE_NOT_PASSED"):
            validate_report({
                "status": "failed",
                "exe_sha256": EXE,
                "worker_sha256": WORKER,
            }, "UNITY_R52_PREPARATION_IMPORT_PASS")


if __name__ == "__main__":
    unittest.main()
