import unittest
from unity_r1.profiles import SUPPORTED_IL2CPP_LOADER_VERSION, evaluate_profile, profile_key


def report(platform="windows", backend="il2cpp", architecture="x64", loader_version=SUPPORTED_IL2CPP_LOADER_VERSION):
    loaders = [] if loader_version is None else [{"id": "bepinex", "version": loader_version}]
    return {
        "platform": platform, "unity_version": "2022.3.17f1", "version_confidence": "exact",
        "backend": backend, "architecture": architecture, "loaders": loaders,
        "executable_sha256": "a" * 64,
    }


class UnityR1ProfileTests(unittest.TestCase):
    def test_windows_and_linux_il2cpp_x64_with_exact_loader_are_pilot_eligible(self):
        for platform in ("windows", "linux"):
            result = evaluate_profile(report(platform=platform))
            self.assertEqual(result["state"], "pilot-eligible")
            self.assertTrue(result["pilot_available"])
            self.assertFalse(result["installable"])

    def test_il2cpp_without_exact_loader_is_not_installable(self):
        for version in (None, "6.0.0-be.792", "5.4.23.6"):
            result = evaluate_profile(report(loader_version=version))
            self.assertEqual(result["state"], "detected-not-supported-by-current-adapter")
            self.assertFalse(result["pilot_available"])

    def test_macos_and_arm_il2cpp_remain_detection_only(self):
        for value in (report(platform="macos"), report(architecture="arm64")):
            result = evaluate_profile(value)
            self.assertEqual(result["state"], "detected-not-supported-by-current-adapter")
            self.assertFalse(result["pilot_available"])

    def test_mono_without_loader_remains_pilot_eligible(self):
        result = evaluate_profile(report(backend="mono", platform="windows", loader_version=None))
        self.assertTrue(result["pilot_available"])
        self.assertIn("loader=bepinex@5.4.23.6", result["key"])

    def test_il2cpp_without_loader_key_does_not_claim_loader_is_installed(self):
        self.assertIn("loader=bepinex@unknown", profile_key(report(loader_version=None)))


if __name__ == "__main__":
    unittest.main()
