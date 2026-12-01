"""R37 recognition matrix. These are read-only detection tests, not install certification."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for part in ("r2", "r8", "r35"):
    sys.path.insert(0, str(ROOT / part))

from unity_pipeline import version_profile
from fixtures import make_game
from player import inspect
from r35_family import diagnose

CASES = (
    ("1.0.0f1", "legacy"),
    ("2.0.0f1", "legacy"),
    ("3.5.7f1", "legacy"),
    ("4.5.0f1", "legacy"),
    ("4.6.0f1", "classic"),
    ("5.6.7f1", "classic"),
    ("2017.4.40f1", "transitional"),
    ("2018.4.36f1", "transitional"),
    ("2019.4.40f1", "transitional"),
    ("2020.3.12f1", "transitional"),
    ("2021.3.45f1", "modern"),
    ("2022.3.62f1", "modern"),
    ("2023.2.20f1", "modern"),
    ("6000.0.62f1", "modern"),
    ("6000.3.17f1", "modern"),
    ("6000.6.0f1", "modern"),
    ("7000.0.0a1", "preview"),
)

class VersionMatrixTests(unittest.TestCase):
    def test_all_declared_generation_groups(self):
        for version, expected in CASES:
            with self.subTest(version=version):
                profile = version_profile(version)
                self.assertEqual(profile["group"], expected)
                self.assertEqual(profile["version"], version)
                self.assertIn("candidate_surfaces", profile)
                self.assertFalse(profile["native_certified"])

    def test_prerelease_is_not_eligible_for_install(self):
        for version in ("6000.3.17a1", "6000.3.17b1", "7000.0.0a1"):
            with self.subTest(version=version):
                self.assertTrue(version_profile(version)["prerelease"])

    def test_unknown_future_family_is_classified_not_guessed(self):
        profile = version_profile("2024.1.0f1")
        self.assertEqual(profile["group"], "unclassified")
        self.assertEqual(profile["candidate_surfaces"], ())
        self.assertFalse(profile["native_certified"])

    def test_malformed_versions_are_rejected(self):
        for version in ("6000.3.17", "6000.3.17x1", "../6000.3.17f1", ""):
            with self.subTest(version=version):
                with self.assertRaises(ValueError):
                    version_profile(version)

    def test_current_user_version_is_recognized_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            exe, _ = make_game(
                Path(temp) / "unity-6000-3",
                backend="mono",
                version="6000.3.17f1",
                arch="x64",
            )
            before = {p.relative_to(exe.parent).as_posix(): p.read_bytes()
                      for p in exe.parent.rglob("*") if p.is_file()}
            found = inspect(exe)
            profile = found["profile"]
            self.assertEqual(found["version"], "6000.3.17f1")
            self.assertEqual(found["backend"], "mono")
            self.assertEqual(found["arch"], "x64")
            self.assertEqual(profile["group"], "modern")
            self.assertIn("UI-Toolkit-if-present", profile["candidate_surfaces"])
            after = {p.relative_to(exe.parent).as_posix(): p.read_bytes()
                     for p in exe.parent.rglob("*") if p.is_file()}
            self.assertEqual(before, after)

    def test_detection_matrix_covers_backend_and_architecture_pairs(self):
        cases = (
            ("3.5.7f1", "mono", "x86"),
            ("5.6.7f1", "mono", "x64"),
            ("2017.4.40f1", "il2cpp", "x86"),
            ("2022.3.62f1", "mono", "x64"),
            ("6000.3.17f1", "mono", "x64"),
            ("6000.6.0f1", "il2cpp", "x64"),
        )
        with tempfile.TemporaryDirectory() as temp:
            for index, (version, backend, arch) in enumerate(cases):
                with self.subTest(version=version, backend=backend, arch=arch):
                    exe, _ = make_game(
                        Path(temp) / str(index),
                        backend=backend,
                        version=version,
                        arch=arch,
                    )
                    found = inspect(exe)
                    self.assertEqual(found["version"], version)
                    self.assertEqual(found["backend"], backend)
                    self.assertEqual(found["arch"], arch)

    def test_modern_game_without_owner_pin_stays_non_installable(self):
        with tempfile.TemporaryDirectory() as temp:
            exe, _ = make_game(
                Path(temp) / "bunnyhero-like",
                backend="mono",
                version="6000.3.17f1",
                arch="x64",
            )
            report = diagnose(exe)
            self.assertEqual(report["group"], "modern")
            self.assertEqual(report["route"], "owner-pin-required")
            self.assertEqual(report["reason"], "independent-owner-approval-required")
            self.assertFalse(report["owner_sidecar_install_enabled"])
            self.assertFalse(report["automatic_game_patch_enabled"])
            self.assertFalse(report["native_render_certified"])

    def test_preview_and_unclassified_profiles_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            for index, version in enumerate(("7000.0.0a1", "2024.1.0f1")):
                with self.subTest(version=version):
                    exe, _ = make_game(
                        Path(temp) / str(index),
                        backend="mono",
                        version=version,
                        arch="x64",
                    )
                    report = diagnose(exe)
                    self.assertEqual(report["route"], "hold")
                    self.assertFalse(report["owner_sidecar_install_enabled"])
                    self.assertFalse(report["automatic_game_patch_enabled"])

if __name__ == "__main__":
    unittest.main()
