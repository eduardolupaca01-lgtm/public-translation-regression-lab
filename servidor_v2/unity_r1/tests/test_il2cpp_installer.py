import hashlib
import tempfile
import unittest
from pathlib import Path
from unity_r1.il2cpp_installer import (
    IL2CPP_LOADER_VERSION, IL2CPP_PLUGIN_RELATIVE,
    install_bepinex6_il2cpp_plugin, restore_bepinex6_il2cpp_plugin,
)


def make_loader(root: Path, platform="windows", version=IL2CPP_LOADER_VERSION):
    core = root / "BepInEx" / "core"
    core.mkdir(parents=True)
    (core / "BepInEx.Unity.IL2CPP.dll").write_bytes(b"il2cpp-runtime")
    (core / "BepInEx.Core.dll").write_bytes(b"bepinex-core")
    (root / "BepInEx" / "LogOutput.log").write_text("BepInEx {} - Unity IL2CPP\n".format(version), encoding="utf-8")
    if platform == "windows":
        (root / "winhttp.dll").write_bytes(b"doorstop")
    else:
        (root / "libdoorstop.so").write_bytes(b"doorstop")


def pilot_profile(platform="windows", version=IL2CPP_LOADER_VERSION):
    return {
        "key": "platform={};unity=2022.3.17f1;backend=il2cpp;arch=x64;loader=bepinex@{}".format(platform, version),
        "state": "pilot-eligible", "installable": False, "pilot_available": True,
    }


class Il2CppInstallerTests(unittest.TestCase):
    def test_plugin_only_install_and_restore_leave_loader_untouched(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_loader(root)
            plugin = b"MZ" + b"\0" * 510
            digest = hashlib.sha256(plugin).hexdigest()
            manifest = install_bepinex6_il2cpp_plugin(
                root, "windows", "x64", plugin, pilot_profile(),
                expected_plugin_sha256=digest, allow_pilot=True, selected_copy_confirmed=True
            )
            target = root / IL2CPP_PLUGIN_RELATIVE
            self.assertEqual(manifest["loader_version"], IL2CPP_LOADER_VERSION)
            self.assertFalse(manifest["loader_installed_by_r1"])
            self.assertTrue(target.is_file())
            self.assertEqual(target.read_bytes(), plugin)
            restored = restore_bepinex6_il2cpp_plugin(root, game_closed=True)
            self.assertTrue(restored["restored"])
            self.assertFalse(target.exists())
            self.assertTrue((root / "BepInEx" / "core" / "BepInEx.Unity.IL2CPP.dll").exists())
            self.assertTrue((root / "BepInEx" / "core" / "BepInEx.Core.dll").exists())
            self.assertTrue((root / "winhttp.dll").exists())

    def test_linux_il2cpp_loader_layout_supports_plugin_only_install(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_loader(root, platform="linux")
            plugin = b"MZ" + b"\0" * 510
            digest = hashlib.sha256(plugin).hexdigest()
            manifest = install_bepinex6_il2cpp_plugin(
                root, "linux", "x64", plugin, pilot_profile(platform="linux"),
                expected_plugin_sha256=digest, allow_pilot=True, selected_copy_confirmed=True
            )
            self.assertEqual(manifest["loader_version"], IL2CPP_LOADER_VERSION)
            target = root / IL2CPP_PLUGIN_RELATIVE
            self.assertTrue(target.is_file())
            restored = restore_bepinex6_il2cpp_plugin(root, game_closed=True)
            self.assertTrue(restored["restored"])
            self.assertFalse(target.exists())
            self.assertTrue((root / "libdoorstop.so").exists())
            self.assertTrue((root / "BepInEx" / "core" / "BepInEx.Unity.IL2CPP.dll").exists())

    def test_install_is_idempotent_for_matching_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_loader(root)
            plugin = b"MZ" + b"\0" * 510
            args = (root, "windows", "x64", plugin, pilot_profile())
            kwargs = {"expected_plugin_sha256": hashlib.sha256(plugin).hexdigest(), "allow_pilot": True, "selected_copy_confirmed": True}
            install_bepinex6_il2cpp_plugin(*args, **kwargs)
            self.assertEqual(install_bepinex6_il2cpp_plugin(*args, **kwargs)["state"], "already-installed")

    def test_wrong_loader_version_is_rejected_without_writes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_loader(root, version="6.0.0-be.792")
            plugin = b"MZ" + b"\0" * 510
            with self.assertRaisesRegex(ValueError, "LOADER_VERSION_UNVERIFIED"):
                install_bepinex6_il2cpp_plugin(
                    root, "windows", "x64", plugin, pilot_profile(),
                    expected_plugin_sha256=hashlib.sha256(plugin).hexdigest(),
                    allow_pilot=True, selected_copy_confirmed=True
                )
            self.assertFalse((root / IL2CPP_PLUGIN_RELATIVE).exists())

    def test_missing_loader_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            plugin = b"MZ" + b"\0" * 510
            with self.assertRaisesRegex(ValueError, "LOADER_DIRECTORY_UNSAFE"):
                install_bepinex6_il2cpp_plugin(
                    root, "windows", "x64", plugin, pilot_profile(),
                    expected_plugin_sha256=hashlib.sha256(plugin).hexdigest(),
                    allow_pilot=True, selected_copy_confirmed=True
                )

    def test_hash_mismatch_and_unsupported_architecture_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_loader(root)
            plugin = b"MZ" + b"\0" * 510
            with self.assertRaisesRegex(ValueError, "PLUGIN_HASH_MISMATCH"):
                install_bepinex6_il2cpp_plugin(
                    root, "windows", "x64", plugin, pilot_profile(),
                    expected_plugin_sha256="a" * 64, allow_pilot=True, selected_copy_confirmed=True
                )
            with self.assertRaisesRegex(ValueError, "PLATFORM_OR_ARCHITECTURE_UNSUPPORTED"):
                install_bepinex6_il2cpp_plugin(
                    root, "windows", "x86", plugin, pilot_profile(),
                    expected_plugin_sha256=hashlib.sha256(plugin).hexdigest(),
                    allow_pilot=True, selected_copy_confirmed=True
                )

    def test_modified_plugin_blocks_restore(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_loader(root)
            plugin = b"MZ" + b"\0" * 510
            install_bepinex6_il2cpp_plugin(
                root, "windows", "x64", plugin, pilot_profile(),
                expected_plugin_sha256=hashlib.sha256(plugin).hexdigest(),
                allow_pilot=True, selected_copy_confirmed=True
            )
            target = root / IL2CPP_PLUGIN_RELATIVE
            target.write_bytes(b"modified")
            restored = restore_bepinex6_il2cpp_plugin(root, game_closed=True)
            self.assertFalse(restored["restored"])
            self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()
