import tempfile
import unittest
from pathlib import Path

from unity_r1.probe import inspect_game, pe_architecture, binary_architecture
from unity_r1.profiles import evaluate_profile, profile_key


def make_pe(path: Path, machine=0x8664):
    data = bytearray(512)
    data[:2] = b"MZ"
    data[0x3C:0x40] = (128).to_bytes(4, "little")
    data[128:132] = b"PE\0\0"
    data[132:134] = machine.to_bytes(2, "little")
    magic = 0x10B if machine in (0x14C, 0x01C0, 0x01C2, 0x01C4) else 0x20B
    data[152:154] = magic.to_bytes(2, "little")
    data.extend(b"Unity 2022.3.17f1\0")
    path.write_bytes(data)


def make_elf(path: Path, machine=62, elf_class=2, endian=1, version=b"Unity 2021.3.5f1"):
    data = bytearray(128)
    data[:4] = b"\x7fELF"
    data[4] = elf_class
    data[5] = endian
    data[6] = 1
    data[18:20] = machine.to_bytes(2, "little" if endian == 1 else "big")
    data.extend(version + b"\0")
    path.write_bytes(data)


def make_macho(path: Path, cpu=0x01000007, version=b"Unity 2022.3.17f1"):
    data = bytearray(128)
    data[:4] = b"\xcf\xfa\xed\xfe"
    data[4:8] = cpu.to_bytes(4, "little")
    data.extend(version + b"\0")
    path.write_bytes(data)


def make_fat_macho(path: Path):
    data = bytearray(8 + 2 * 20)
    data[:4] = b"\xca\xfe\xba\xbe"
    data[4:8] = (2).to_bytes(4, "big")
    data[8:12] = (0x01000007).to_bytes(4, "big")
    data[28:32] = (0x0100000C).to_bytes(4, "big")
    data.extend(b"Unity 6000.0.10f1\0")
    path.write_bytes(data)


class ProbeTests(unittest.TestCase):
    def test_pe_architectures(self):
        with tempfile.TemporaryDirectory() as td:
            for machine, expected in ((0x14C, "x86"), (0x8664, "x64"), (0xAA64, "arm64"), (0x01C4, "arm32")):
                path = Path(td) / f"{expected}.exe"
                make_pe(path, machine)
                self.assertEqual(pe_architecture(path)[0], expected)

    def test_elf_architectures(self):
        with tempfile.TemporaryDirectory() as td:
            for machine, expected in ((3, "x86"), (62, "x64"), (40, "arm32"), (183, "arm64")):
                path = Path(td) / f"{expected}.bin"
                make_elf(path, machine)
                self.assertEqual(binary_architecture(path)[0], expected)

    def test_macho_and_universal_architectures(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "Game"
            make_macho(path)
            self.assertEqual(binary_architecture(path)[0], "x64")
            make_macho(path, cpu=12)
            self.assertEqual(binary_architecture(path)[0], "arm32")
            make_fat_macho(path)
            self.assertEqual(binary_architecture(path)[0], "universal")

    def test_detects_unity_version_mono_and_loader_without_running_game(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Sample.exe"
            make_pe(exe)
            data = root / "Sample_Data"
            (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.CoreModule.dll").write_bytes(b"mono")
            (root / "UnityPlayer.dll").write_bytes(b"UnityPlayer 2022.3.17f1")
            (root / "BepInEx" / "plugins").mkdir(parents=True)
            report = inspect_game(exe)
            self.assertEqual(report["unity_version"], "2022.3.17f1")
            self.assertEqual(report["backend"], "mono")
            self.assertEqual(report["architecture"], "x64")
            self.assertEqual(report["platform"], "windows")
            self.assertEqual(report["loaders"][0]["id"], "bepinex")
            self.assertFalse(report["installable"])
            self.assertEqual(report["compatibility"], "detected-not-certified")

    def test_detects_linux_unity_player(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Game.x86_64"
            make_elf(exe)
            data = root / "Game_Data"
            (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.CoreModule.dll").write_bytes(b"mono")
            (root / "UnityPlayer.so").write_bytes(b"Unity 2021.3.5f1")
            report = inspect_game(exe)
            self.assertEqual(report["platform"], "linux")
            self.assertEqual(report["architecture"], "x64")
            self.assertEqual(report["unity_version"], "2021.3.5f1")
            self.assertEqual(report["backend"], "mono")

    def test_detects_macos_app_bundle(self):
        with tempfile.TemporaryDirectory() as td:
            app = Path(td) / "Demo.app"
            exe = app / "Contents" / "MacOS" / "Demo"
            exe.parent.mkdir(parents=True)
            make_macho(exe)
            data = app / "Contents" / "Resources" / "Data"
            (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.CoreModule.dll").write_bytes(b"mono")
            (data / "globalgamemanagers").write_bytes(b"Unity 2022.3.17f1")
            report = inspect_game(app)
            self.assertEqual(report["platform"], "macos")
            self.assertEqual(report["architecture"], "x64")
            self.assertEqual(report["unity_version"], "2022.3.17f1")
            self.assertEqual(report["backend"], "mono")

    def test_detects_exact_bepinex6_bleeding_edge_loader_for_il2cpp(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Game.exe"
            make_pe(exe)
            data = root / "Game_Data"
            (data / "il2cpp_data" / "Metadata").mkdir(parents=True)
            (data / "il2cpp_data" / "Metadata" / "global-metadata.dat").write_bytes(b"metadata")
            (root / "GameAssembly.dll").write_bytes(b"native")
            (root / "UnityPlayer.dll").write_bytes(b"Unity 2022.3.17f1")
            bepinex = root / "BepInEx"
            (bepinex / "core").mkdir(parents=True)
            (bepinex / "core" / "BepInEx.Unity.IL2CPP.dll").write_bytes(b"il2cpp")
            (bepinex / "LogOutput.log").write_text(
                "BepInEx 6.0.0-be.793 - Unity IL2CPP", encoding="utf-8"
            )
            report = inspect_game(exe)
            self.assertEqual(report["backend"], "il2cpp")
            self.assertEqual(report["loaders"][0]["version"], "6.0.0-be.793")
            profile = evaluate_profile(report)
            self.assertEqual(profile["state"], "pilot-eligible")
            self.assertTrue(profile["pilot_available"])
            self.assertFalse(profile["installable"])

    def test_detects_old_version_without_whitelist(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); exe = root / "Old.exe"; make_pe(exe)
            data = root / "Old_Data"; (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.dll").write_bytes(b"mono")
            (data / "globalgamemanagers").write_bytes(b"Unity 5.6.7f1")
            report = inspect_game(exe)
            self.assertEqual(report["unity_version"], "5.6.7f1")
            self.assertEqual(report["generation"], "legacy")
            self.assertEqual(report["backend"], "mono")

    def test_il2cpp_and_ambiguous_backend(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); exe = root / "Game.exe"; make_pe(exe)
            data = root / "Game_Data"; (data / "il2cpp_data" / "Metadata").mkdir(parents=True)
            (data / "il2cpp_data" / "Metadata" / "global-metadata.dat").write_bytes(b"meta")
            (root / "GameAssembly.dll").write_bytes(b"native")
            (root / "UnityPlayer.dll").write_bytes(b"Unity 6000.0.10f1")
            self.assertEqual(inspect_game(exe)["backend"], "il2cpp")
            (data / "Managed").mkdir()
            (data / "Managed" / "UnityEngine.dll").write_bytes(b"mono")
            self.assertEqual(inspect_game(exe)["backend"], "ambiguous")

    def test_version_parser_covers_old_intermediate_lts_and_current_formats(self):
        versions = ["1.6.0f1", "2.6.0f1", "3.5.7f1", "4.7.2f1", "5.6.7f1", "2017.4.40f1", "2018.4.36f1", "2019.4.40f1", "2020.3.48f1", "2021.3.45f1", "2022.3.0c1", "2022.3.0x", "2022.3.17f1", "2023.2.20f1", "2024.1.0f1", "6000.0.10f1", "6000.3.28f1", "6000.6.11f1", "10000.1.2f1", "2022.3.0b12"]
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for index, version in enumerate(versions):
                game=root/f"Game{index}"; game.mkdir()
                exe=game/"Game.exe"; make_pe(exe)
                data=game/"Game_Data"; (data/"Managed").mkdir(parents=True)
                (data/"Managed"/"UnityEngine.dll").write_bytes(b"mono")
                (data/"globalgamemanagers").write_bytes(("Unity "+version).encode("utf-16le"))
                report=inspect_game(exe)
                self.assertEqual(report["unity_version"],version)

    def test_large_player_files_are_still_scanned_for_version_metadata(self):
        from unity_r1.probe import _read_version
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "large-player.bin"
            with path.open("wb") as stream:
                stream.truncate(64 * 1024 * 1024 + 1)
                stream.seek(64 * 1024 * 1024 - 32)
                stream.write(b"Unity 10000.1.2f1\\0")
            self.assertIn("10000.1.2f1", _read_version(path))

    def test_version_parser_keeps_base_version_and_ignores_unity_suffix(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Game.exe"
            make_pe(exe)
            data = root / "Game_Data"
            (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.dll").write_bytes(b"mono")
            (data / "globalgamemanagers").write_bytes("Unity 2022.3.0f1-Sunflower".encode("utf-16le"))
            report = inspect_game(exe)
            self.assertEqual(report["unity_version"], "2022.3.0f1")

    def test_profile_detection_never_certifies_automatically(self):
        report = {"platform":"windows", "unity_version":"5.3.8f1", "version_confidence":"exact", "backend":"mono", "architecture":"x86", "executable_sha256":"a"*64, "loaders":[]}
        profile = evaluate_profile(report)
        self.assertEqual(profile["state"], "pilot-eligible")
        self.assertFalse(profile["installable"])
        self.assertTrue(profile["pilot_available"])
        self.assertEqual(profile_key(report), "platform=windows;unity=5.3.8f1;backend=mono;arch=x86;loader=bepinex@5.4.23.6")

    def test_identified_linux_arm32_and_il2cpp_profiles_are_not_misreported_as_unknown(self):
        cases = [
            {"platform":"linux","unity_version":"2022.3.17f1","version_confidence":"exact",
             "backend":"mono","architecture":"arm32","executable_sha256":"c"*64,"loaders":[]},
            {"platform":"windows","unity_version":"2022.3.17f1","version_confidence":"exact",
             "backend":"il2cpp","architecture":"x64","executable_sha256":"d"*64,"loaders":[]},
            {"platform":"macos","unity_version":"2022.3.17f1","version_confidence":"exact",
             "backend":"mono","architecture":"arm64","executable_sha256":"e"*64,"loaders":[]},
        ]
        for report in cases:
            profile = evaluate_profile(report)
            self.assertEqual(profile["state"], "detected-not-supported-by-current-adapter")
            self.assertFalse(profile["pilot_available"])
            self.assertFalse(profile["installable"])

    def test_ambiguous_version_evidence_never_allows_install(self):
        report = {"platform":"windows","unity_version":"2022.3.17f1",
                  "version_confidence":"exact-with-secondary-conflicts",
                  "backend":"mono","architecture":"x64","loaders":[]}
        key = profile_key(report)
        self.assertFalse(evaluate_profile(report, {key})["installable"])

    def test_only_exact_bepinex_version_can_match_initial_profile(self):
        base = {"platform":"windows","unity_version":"2022.3.17f1","version_confidence":"exact","backend":"mono","architecture":"x64","executable_sha256":"b"*64,"loaders":[{"id":"bepinex","version":"5.4.23.6"}]}
        key = profile_key(base)
        self.assertTrue(evaluate_profile(base, {key})["installable"])
        base["loaders"][0]["version"] = "5.4.23.5"
        self.assertFalse(evaluate_profile(base, {key})["installable"])

    def test_rejects_non_executable_or_missing_data(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); exe = root / "not-unity.exe"; exe.write_text("no")
            with self.assertRaisesRegex(ValueError, "EXECUTABLE_FORMAT"):
                inspect_game(exe)


    def test_version_parser_handles_compound_release_suffixes(self):
        versions = ["2022.3.0f1c1", "6000.0.10f1p2", "2022.3.0b12"]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for index, version in enumerate(versions):
                game = root / f"Compound{index}"
                game.mkdir()
                exe = game / "Game.exe"
                make_pe(exe)
                data = game / "Game_Data"
                (data / "Managed").mkdir(parents=True)
                (data / "Managed" / "UnityEngine.dll").write_bytes(b"mono")
                (data / "globalgamemanagers").write_bytes(("Unity " + version).encode("utf-16le"))
                report = inspect_game(exe)
                self.assertEqual(report["unity_version"], version)
                self.assertEqual(report["version_confidence"], "exact")

    def test_authoritative_game_metadata_wins_over_secondary_binary_strings(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Game.exe"
            make_pe(exe)
            data = root / "Game_Data"
            (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.CoreModule.dll").write_bytes(b"mono")
            (data / "globalgamemanagers").write_bytes(b"Unity 2022.3.17f1")
            (root / "UnityPlayer.dll").write_bytes(b"Unity 2021.3.45f1")
            report = inspect_game(exe)
            self.assertEqual(report["unity_version"], "2022.3.17f1")
            self.assertEqual(report["version_confidence"], "exact")
            self.assertEqual(report["authoritative_version_source"], "Game_Data/globalgamemanagers")
            self.assertTrue(any(item["role"] == "secondary" for item in report["version_evidence"]))

    def test_missing_version_without_verified_loader_keeps_mono_evidence_but_blocks_install(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Game.exe"
            make_pe(exe)
            exe.write_bytes(exe.read_bytes().replace(b"Unity 2022.3.17f1", b"No Unity version"))
            data = root / "Game_Data"
            (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.dll").write_bytes(b"mono")
            report = inspect_game(exe)
            self.assertIsNone(report["unity_version"])
            self.assertEqual(report["version_confidence"], "unknown-or-ambiguous")
            self.assertIn("unity-version-not-found", report["detection_reasons"])
            profile = evaluate_profile(report)
            self.assertEqual(profile["state"], "incomplete-evidence")
            self.assertFalse(profile["pilot_available"])
            self.assertFalse(profile["installable"])

    def test_conflicting_authoritative_versions_are_explicitly_reported(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Game.exe"
            make_pe(exe)
            data = root / "Game_Data"
            (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.dll").write_bytes(b"mono")
            (data / "globalgamemanagers").write_bytes(b"Unity 2022.3.17f1 Unity 2021.3.45f1")
            (data / "boot.config").write_text("Unity 2020.3.48f1", encoding="utf-8")
            report = inspect_game(exe)
            self.assertIsNone(report["unity_version"])
            self.assertEqual(report["version_confidence"], "authoritative-conflict")
            self.assertIn("unity-version-authoritative-conflict", report["detection_reasons"])
            self.assertFalse(evaluate_profile(report)["pilot_available"])

    def test_boot_config_only_is_secondary_version_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Game.exe"
            make_pe(exe)
            exe.write_bytes(exe.read_bytes().replace(b"Unity 2022.3.17f1", b"No Unity version"))
            data = root / "Game_Data"
            (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.dll").write_bytes(b"mono")
            (data / "boot.config").write_text("Unity 2021.3.45f1", encoding="utf-8")
            report = inspect_game(exe)
            self.assertEqual(report["unity_version"], "2021.3.45f1")
            self.assertEqual(report["version_confidence"], "secondary-only")
            self.assertIsNone(report["authoritative_version_source"])
            profile = evaluate_profile(report)
            self.assertTrue(profile["pilot_available"])
            self.assertFalse(profile["installable"])

    def test_renamed_executable_finds_product_named_data_directory(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Launcher.exe"
            make_pe(exe)
            data = root / "Spooky Milk Life Reborn_Data"
            (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.CoreModule.dll").write_bytes(b"mono")
            (data / "globalgamemanagers").write_bytes(b"Unity 2022.3.17f1")
            report = inspect_game(exe)
            self.assertEqual(report["backend"], "mono")
            self.assertEqual(report["unity_version"], "2022.3.17f1")
            self.assertEqual(Path(report["data_directory"]).name, "Spooky Milk Life Reborn_Data")

    def test_ambiguous_product_data_directories_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Launcher.exe"
            make_pe(exe)
            for name in ("ProductA_Data", "ProductB_Data"):
                data = root / name
                (data / "Managed").mkdir(parents=True)
                (data / "Managed" / "UnityEngine.CoreModule.dll").write_bytes(b"mono")
                (data / "globalgamemanagers").write_bytes(b"Unity 2022.3.17f1")
            with self.assertRaisesRegex(ValueError, "DATA_DIRECTORY_AMBIGUOUS"):
                inspect_game(exe)

    def test_external_data_evidence_paths_are_relative(self):
        with tempfile.TemporaryDirectory() as td:
            app = Path(td) / "Game.app"
            macos = app / "Contents" / "MacOS"
            data = app / "Contents" / "Resources" / "Data"
            macos.mkdir(parents=True)
            (data / "Managed").mkdir(parents=True)
            exe = macos / "Launcher"
            make_macho(exe)
            (data / "Managed" / "UnityEngine.dll").write_bytes(b"mono")
            (data / "globalgamemanagers").write_bytes(b"Unity 2022.3.17f1")
            report = inspect_game(app)
            evidence = report["authoritative_version_source"]
            self.assertTrue(evidence.startswith("../"))
            self.assertNotIn(str(Path(td)), evidence)
            self.assertFalse(Path(evidence).is_absolute())

if __name__ == "__main__": unittest.main()
