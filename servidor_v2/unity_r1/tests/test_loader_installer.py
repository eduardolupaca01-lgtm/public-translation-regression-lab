import io
import hashlib
import json
import tempfile
import shutil
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from unity_r1.loader_installer import (
    PLUGIN_RELATIVE, LOADER_MARKER_RELATIVE, INSTALL_MANIFEST_RELATIVE,
    install_bepinex5, restore_bepinex5, _extract_archive, _sha,
)


def plugin_bytes():
    return b"MZ" + (b"\0" * 510)


def fake_loader_zip():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("BepInEx/core/BepInEx.dll", b"bepinex-core-fixture")
        archive.writestr("winhttp.dll", b"doorstop-fixture")
        archive.writestr("doorstop_config.ini", b"[UnityDoorstop]\nenabled=true\n")
    return buffer.getvalue()


def certified_profile():
    return {"state":"certified","installable":True,
            "key":"platform=windows;unity=2022.3.17f1;backend=mono;arch=x64;loader=bepinex@5.4.23.6"}


class LoaderInstallerTests(unittest.TestCase):
    def test_existing_exact_loader_installs_plugin_and_restores_only_owned_files(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bepinex = root / "BepInEx"
            (bepinex / "core").mkdir(parents=True)
            (bepinex / "core" / "BepInEx.dll").write_bytes(b"existing-core")
            (root / "winhttp.dll").write_bytes(b"injector-fixture")
            (bepinex / "UnityR1.loader.json").write_text(
                json.dumps({"schema":"unity-r1-loader-marker-v1","loader":"bepinex","version":"5.4.23.6"}), encoding="utf-8")
            result = install_bepinex5(root, "x64", plugin_bytes(), certified_profile(), expected_plugin_sha256=hashlib.sha256(plugin_bytes()).hexdigest())
            self.assertEqual(result["schema"], "unity-r1-loader-install-v1")
            plugin = root / PLUGIN_RELATIVE
            self.assertEqual(plugin.read_bytes(), plugin_bytes())
            self.assertTrue((root / INSTALL_MANIFEST_RELATIVE).is_file())
            self.assertFalse(restore_bepinex5(root)["restored"])
            restored = restore_bepinex5(root, game_closed=True)
            self.assertTrue(restored["restored"])
            self.assertFalse(plugin.exists())
            self.assertTrue((bepinex / "core" / "BepInEx.dll").exists())
            self.assertTrue((bepinex / "UnityR1.loader.json").exists())

    def test_fresh_loader_install_verifies_archive_and_restores_all_owned_files(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive = fake_loader_zip()
            fake_manifest = {
                "schema":"unity-r1-loader-assets-v1", "version":"5.4.23.6",
                "assets":{"windows-x64":{"url":"https://example.invalid/bepinex.zip","sha256":_sha(archive)}}
            }
            with patch("unity_r1.loader_installer._manifest", return_value=fake_manifest):
                result = install_bepinex5(root, "x64", plugin_bytes(), certified_profile(), expected_plugin_sha256=hashlib.sha256(plugin_bytes()).hexdigest(), fetcher=lambda _url: archive)
            self.assertTrue(result["loader_installed_by_r1"])
            self.assertTrue((root / "BepInEx" / "core" / "BepInEx.dll").exists())
            self.assertTrue((root / PLUGIN_RELATIVE).exists())
            self.assertEqual(json.loads((root / LOADER_MARKER_RELATIVE).read_text())["version"], "5.4.23.6")
            restored = restore_bepinex5(root, game_closed=True)
            self.assertTrue(restored["restored"])
            self.assertFalse((root / "BepInEx").exists())
            self.assertFalse((root / "IA Traductora").exists())

    def test_archive_path_traversal_is_rejected(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("../outside.txt", b"bad")
            archive.writestr("BepInEx/core/BepInEx.dll", b"core")
            archive.writestr("winhttp.dll", b"doorstop")
            archive.writestr("doorstop_config.ini", b"config")
        with self.assertRaisesRegex(ValueError, "ARCHIVE_PATH_INVALID"):
            _extract_archive(buffer.getvalue())

    def test_unverified_existing_loader_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "BepInEx").mkdir()
            (root / "winhttp.dll").write_bytes(b"injector-fixture")
            with self.assertRaisesRegex(ValueError, "EXISTING_LOADER_VERSION_UNVERIFIED"):
                install_bepinex5(root, "x64", plugin_bytes(), certified_profile(), expected_plugin_sha256=hashlib.sha256(plugin_bytes()).hexdigest())
            self.assertFalse((root / PLUGIN_RELATIVE).exists())

    def test_modified_plugin_blocks_entire_restore(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bepinex = root / "BepInEx"
            (bepinex / "core").mkdir(parents=True)
            (bepinex / "core" / "BepInEx.dll").write_bytes(b"existing-core")
            (root / "winhttp.dll").write_bytes(b"injector-fixture")
            (bepinex / "UnityR1.loader.json").write_text(
                json.dumps({"schema":"unity-r1-loader-marker-v1","loader":"bepinex","version":"5.4.23.6"}), encoding="utf-8")
            install_bepinex5(root, "x64", plugin_bytes(), certified_profile(), expected_plugin_sha256=hashlib.sha256(plugin_bytes()).hexdigest())
            plugin = root / PLUGIN_RELATIVE
            plugin.write_bytes(b"changed")
            result = restore_bepinex5(root, game_closed=True)
            self.assertFalse(result["restored"])
            self.assertTrue((bepinex / "core" / "BepInEx.dll").exists())
            self.assertEqual(plugin.read_bytes(), b"changed")

    def test_restore_rejects_symlinked_parent_without_touching_external_file(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "game"
            root.mkdir()
            bepinex = root / "BepInEx"
            (bepinex / "core").mkdir(parents=True)
            (bepinex / "core" / "BepInEx.dll").write_bytes(b"existing-core")
            (root / "winhttp.dll").write_bytes(b"injector-fixture")
            (bepinex / "UnityR1.loader.json").write_text(
                json.dumps({"schema":"unity-r1-loader-marker-v1","loader":"bepinex","version":"5.4.23.6"}), encoding="utf-8")
            install_bepinex5(root, "x64", plugin_bytes(), certified_profile(),
                             expected_plugin_sha256=hashlib.sha256(plugin_bytes()).hexdigest())
            external = Path(td) / "external"
            external.mkdir()
            external_plugin = external / "UnityR1.Mono.dll"
            external_plugin.write_bytes(plugin_bytes())
            plugin_parent = (root / PLUGIN_RELATIVE).parent
            shutil.rmtree(plugin_parent)
            try:
                plugin_parent.symlink_to(external, target_is_directory=True)
            except OSError as exc:
                self.skipTest("directory symlinks unavailable: " + str(exc))
            result = restore_bepinex5(root, game_closed=True)
            self.assertFalse(result["restored"])
            self.assertIn(PLUGIN_RELATIVE, result["conflicts"])
            self.assertEqual(external_plugin.read_bytes(), plugin_bytes())
            self.assertTrue((root / INSTALL_MANIFEST_RELATIVE).is_file())

    def test_restore_rolls_back_if_a_file_delete_fails_midway(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bepinex = root / "BepInEx"
            (bepinex / "core").mkdir(parents=True)
            (bepinex / "core" / "BepInEx.dll").write_bytes(b"existing-core")
            (root / "winhttp.dll").write_bytes(b"injector-fixture")
            marker = bepinex / "UnityR1.loader.json"
            marker.write_text(
                json.dumps({"schema":"unity-r1-loader-marker-v1","loader":"bepinex","version":"5.4.23.6"}), encoding="utf-8")
            install_bepinex5(root, "x64", plugin_bytes(), certified_profile(),
                             expected_plugin_sha256=hashlib.sha256(plugin_bytes()).hexdigest())
            plugin = root / PLUGIN_RELATIVE
            manifest_path = root / INSTALL_MANIFEST_RELATIVE
            def fail_on_manifest(path):
                if (path.name == "loader-install.json" and path.parent.name == "UnityR1"
                        and path.parent.parent.name == ".local"):
                    raise PermissionError("simulated manifest delete failure")
                path.unlink()
            # Inject at Unity R1's owned-file boundary instead of patching OS-specific
            # pathlib internals; this behaves identically on Windows, macOS and Linux.
            with patch("unity_r1.loader_installer._unlink_owned_file", side_effect=fail_on_manifest):
                result = restore_bepinex5(root, game_closed=True)
            self.assertFalse(result["restored"])
            self.assertEqual(plugin.read_bytes(), plugin_bytes())
            self.assertTrue(marker.is_file())
            self.assertTrue(manifest_path.is_file())

    def test_low_level_installer_rejects_pilot_without_verified_copy_proof(self):
        pilot_profile = {
            "state":"pilot-eligible", "installable":False, "pilot_available":True,
            "key":"platform=windows;unity=2022.3.17f1;backend=mono;arch=x64;loader=bepinex@5.4.23.6",
        }
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, "PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED"):
                install_bepinex5(Path(td), "x64", plugin_bytes(), pilot_profile,
                                 expected_plugin_sha256=hashlib.sha256(plugin_bytes()).hexdigest(),
                                 allow_pilot=True)

    def test_plugin_hash_mismatch_is_rejected_before_install(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, "PLUGIN_HASH_MISMATCH"):
                install_bepinex5(Path(td), "x64", plugin_bytes(), certified_profile(),
                                 expected_plugin_sha256="0" * 64)

    def test_invalid_profile_and_plugin_payload_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaisesRegex(ValueError, "PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED"):
                install_bepinex5(root, "x64", plugin_bytes(), {"state":"detected-not-certified","installable":False}, expected_plugin_sha256=hashlib.sha256(plugin_bytes()).hexdigest())
            with self.assertRaisesRegex(ValueError, "PLUGIN_PAYLOAD_INVALID"):
                install_bepinex5(root, "x64", b"not-a-pe", certified_profile(), expected_plugin_sha256=hashlib.sha256(b"not-a-pe").hexdigest())


if __name__ == "__main__":
    unittest.main()
