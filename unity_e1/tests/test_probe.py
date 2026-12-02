import tempfile
import unittest
from pathlib import Path

from unity_e1.probe import inspect_game, pe_architecture
from unity_e1.profiles import evaluate_profile, profile_key


def make_pe(path: Path, machine=0x8664):
    data = bytearray(512)
    data[:2] = b"MZ"
    data[0x3C:0x40] = (128).to_bytes(4, "little")
    data[128:132] = b"PE\0\0"
    data[132:134] = machine.to_bytes(2, "little")
    magic = 0x10B if machine == 0x14C else 0x20B
    data[152:154] = magic.to_bytes(2, "little")
    data.extend(b"Unity 2022.3.17f1\0")
    path.write_bytes(data)


class ProbeTests(unittest.TestCase):
    def test_pe_architectures(self):
        with tempfile.TemporaryDirectory() as td:
            for machine, expected in ((0x14C, "x86"), (0x8664, "x64"), (0xAA64, "arm64")):
                path = Path(td) / f"{expected}.exe"
                make_pe(path, machine)
                self.assertEqual(pe_architecture(path)[0], expected)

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
            self.assertEqual(report["loaders"][0]["id"], "bepinex")
            self.assertFalse(report["installable"])
            self.assertEqual(report["compatibility"], "detected-not-certified")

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
        versions = ["3.5.7f1", "4.7.2f1", "5.6.7f1", "2017.4.40f1", "2018.4.36f1", "2019.4.40f1", "2020.3.48f1", "2021.3.45f1", "2022.3.17f1", "6000.0.10f1"]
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

    def test_profile_detection_never_certifies_automatically(self):
        report = {"platform":"windows", "unity_version":"5.3.8f1", "backend":"mono", "architecture":"x86", "loaders":[]}
        profile = evaluate_profile(report)
        self.assertEqual(profile["state"], "detected-not-certified")
        self.assertFalse(profile["installable"])
        self.assertEqual(profile_key(report), "platform=windows;unity=5.3.8f1;backend=mono;arch=x86;loader=none")

    def test_rejects_non_executable_or_missing_data(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); exe = root / "not-unity.exe"; exe.write_text("no")
            with self.assertRaisesRegex(ValueError, "DATA_DIRECTORY"):
                inspect_game(exe)


if __name__ == "__main__": unittest.main()
