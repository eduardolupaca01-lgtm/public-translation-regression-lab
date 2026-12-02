import json
import tempfile
import unittest
from pathlib import Path

from unity_e1.acceptance import REQUIRED_CHECKS, load_certified_profiles, validate_acceptance_receipt
from unity_e1.profiles import profile_key


def valid_receipt():
    report = {
        "platform":"windows", "unity_version":"2022.3.17f1", "version_confidence":"exact",
        "backend":"mono", "architecture":"x64", "loaders":[{"id":"bepinex","version":"5.4.23.6"}],
        "executable_sha256":"a"*64,
    }
    return {
        "schema":"unity-e1-real-game-acceptance-v2",
        "profile_key":profile_key(report),
        "game_profile":report,
        "game_build_sha256":"a"*64,
        "plugin_sha256":"b"*64,
        "server_commit":"c"*40,
        "opus_model_id":"opus-local-verified",
        "checks":{name:True for name in REQUIRED_CHECKS},
        "evidence":{"test_run_url":"https://github.com/example/repo/actions/runs/123","operator":"QA"},
    }


class AcceptanceReceiptTests(unittest.TestCase):
    def test_complete_real_game_receipt_certifies_exact_profile(self):
        receipt = valid_receipt()
        result = validate_acceptance_receipt(receipt)
        self.assertTrue(result["valid"])
        self.assertEqual(result["profile_key"], receipt["profile_key"])

    def test_missing_any_real_game_check_keeps_profile_uncertified(self):
        receipt = valid_receipt()
        receipt["checks"]["restore_verified"] = False
        result = validate_acceptance_receipt(receipt)
        self.assertFalse(result["valid"])
        self.assertIn("restore_verified", result["missing"])

    def test_missing_runtime_same_surface_check_keeps_profile_uncertified(self):
        receipt = valid_receipt()
        receipt["checks"]["runtime_same_surface_replaced"] = False
        result = validate_acceptance_receipt(receipt)
        self.assertFalse(result["valid"])
        self.assertIn("runtime_same_surface_replaced", result["missing"])

    def test_synthetic_or_wrong_game_hash_cannot_certify(self):
        receipt = valid_receipt()
        receipt["game_build_sha256"] = "d"*64
        self.assertEqual(validate_acceptance_receipt(receipt)["reason"], "GAME_HASH_PROFILE_MISMATCH")

    def test_bare_profile_key_does_not_certify_without_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "compatibility_profiles.json"
            receipt = valid_receipt()
            path.write_text(json.dumps({
                "schema":"unity-e1-compatibility-registry-v1",
                "certified_profiles":[receipt["profile_key"]],
                "acceptance_receipts":[]
            }), encoding="utf-8")
            self.assertEqual(load_certified_profiles(path), set())

    def test_only_valid_receipts_are_loaded(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "compatibility_profiles.json"
            good = valid_receipt()
            bad = valid_receipt()
            bad["checks"]["real_opus_inference"] = False
            path.write_text(json.dumps({
                "schema":"unity-e1-compatibility-registry-v1",
                "acceptance_receipts":[good,bad]
            }), encoding="utf-8")
            self.assertEqual(load_certified_profiles(path), {good["profile_key"]})


if __name__ == "__main__":
    unittest.main()
