import unittest
from final_gate import validate_report

EXE = "a" * 64
WORKER = "b" * 64


class R52FinalGateTests(unittest.TestCase):
    def test_accepts_r48_pe_and_r52_worker_import_receipts(self):
        result = validate_report({
            "status": "passed",
            "exe_sha256": EXE,
            "worker_sha256": WORKER,
            "native_render_certified": False,
            "all_unity_versions_certified": False,
        }, "UNITY_R52_PREPARATION_IMPORT_PASS")
        self.assertEqual(result["schema"], "ia-unity-r52-final-delivery-v1")
        self.assertEqual(result["status"], "passed")
        self.assertTrue(result["manual_game_test_required"])
        self.assertFalse(result["native_render_certified"])

    def test_rejects_missing_r52_import_receipt(self):
        with self.assertRaisesRegex(ValueError, "UNITY_R52_WORKER_IMPORT_NOT_PASSED"):
            validate_report({
                "status": "passed",
                "exe_sha256": EXE,
                "worker_sha256": WORKER,
            }, "UNITY_R47_IMPORT_PASS")

    def test_rejects_failed_r48_gate(self):
        with self.assertRaisesRegex(ValueError, "UNITY_R52_R48_GATE_NOT_PASSED"):
            validate_report({
                "status": "failed",
                "exe_sha256": EXE,
                "worker_sha256": WORKER,
            }, "UNITY_R52_PREPARATION_IMPORT_PASS")


if __name__ == "__main__":
    unittest.main()
