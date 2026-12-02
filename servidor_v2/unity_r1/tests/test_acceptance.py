import json
import tempfile
import unittest
from pathlib import Path
from unity_e1.acceptance import REQUIRED_CHECKS, load_certified_profiles, validate_acceptance_receipt
from unity_e1.profiles import profile_key


def valid_receipt(backend="mono", platform="windows", architecture="x64"):
    loader_version = "5.4.23.6" if backend == "mono" else "6.0.0-be.793"
    report = {
        "platform": platform, "unity_version": "2022.3.17f1", "version_confidence": "exact",
        "backend": backend, "architecture": architecture,
        "loaders": [{"id": "bepinex", "version": loader_version}], "executable_sha256": "a" * 64,
    }
    checks = {name: True for name in REQUIRED_CHECKS}
    if backend == "mono":
        checks.update({"mono_plugin_loaded": True, "mono_update_pumped": True})
        adapter_id = "unity-e1-mono"
    else:
        checks.update({"il2cpp_interop_initialized": True, "il2cpp_runner_pumped": True})
        adapter_id = "unity-e1-il2cpp"
    return {
        "schema": "unity-e1-real-game-acceptance-v3", "adapter_id": adapter_id,
        "profile_key": profile_key(report), "game_profile": report,
        "game_build_sha256": "a" * 64, "plugin_sha256": "b" * 64,
        "server_commit": "c" * 40, "opus_model_id": "opus-local-verified", "checks": checks,
        "ui_surface_results": {
            "ugui": "passed", "textmeshpro": "passed", "textmesh": "not-present",
            "ngui": "not-present", "ui_toolkit": "not-present", "imgui": "not-present",
        },
        "evidence": {"test_run_url": "https://github.com/example/repo/actions/runs/123", "operator": "QA"},
    }


class AcceptanceReceiptTests(unittest.TestCase):
    def test_complete_real_mono_game_receipt_certifies_exact_profile(self):
        receipt = valid_receipt()
        result = validate_acceptance_receipt(receipt)
        self.assertTrue(result["valid"])
        self.assertEqual(result["profile_key"], receipt["profile_key"])

    def test_complete_real_il2cpp_game_receipt_certifies_exact_profile(self):
        receipt = valid_receipt(backend="il2cpp", platform="linux")
        result = validate_acceptance_receipt(receipt)
        self.assertTrue(result["valid"])
        self.assertEqual(result["profile_key"], receipt["profile_key"])

    def test_missing_restore_check_keeps_profile_uncertified(self):
        receipt = valid_receipt()
        receipt["checks"]["restore_verified"] = False
        result = validate_acceptance_receipt(receipt)
        self.assertFalse(result["valid"])
        self.assertIn("restore_verified", result["missing"])

    def test_missing_surface_evidence_keeps_profile_uncertified(self):
        receipt = valid_receipt()
        del receipt["ui_surface_results"]["ui_toolkit"]
        result = validate_acceptance_receipt(receipt)
        self.assertFalse(result["valid"])
        self.assertIn("ui_toolkit", result["missing"])

    def test_wrong_game_hash_cannot_certify(self):
        receipt = valid_receipt()
        receipt["game_build_sha256"] = "d" * 64
        self.assertEqual(validate_acceptance_receipt(receipt)["reason"], "GAME_HASH_PROFILE_MISMATCH")

    def test_bare_profile_key_does_not_certify_without_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "compatibility_profiles.json"
            receipt = valid_receipt()
            path.write_text(json.dumps({
                "schema": "unity-e1-compatibility-registry-v1",
                "certified_profiles": [receipt["profile_key"]], "acceptance_receipts": []
            }), encoding="utf-8")
            self.assertEqual(load_certified_profiles(path), set())

    def test_only_valid_receipts_are_loaded(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "compatibility_profiles.json"
            good, bad = valid_receipt(), valid_receipt()
            bad["checks"]["real_opus_inference"] = False
            path.write_text(json.dumps({
                "schema": "unity-e1-compatibility-registry-v1", "acceptance_receipts": [good, bad]
            }), encoding="utf-8")
            self.assertEqual(load_certified_profiles(path), {good["profile_key"]})


if __name__ == "__main__":
    unittest.main()
