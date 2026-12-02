import io
import json
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from pack import build


class UnityPackageAssetsTests(unittest.TestCase):
    def _inputs(self, root):
        bootstrap = root / "bootstrap.exe"
        worker = root / "IATraductora.exe"
        plugin = root / "IATraductora.js"
        models = root / "models"
        unity = root / "unity"
        bootstrap.write_bytes(b"MZ" + b"\0" * 128)
        worker.write_bytes(b"worker")
        plugin.write_bytes(b"plugin")
        for model in ("opus_ja_es", "opus_en_es"):
            folder = models / model
            folder.mkdir(parents=True)
            for name in ("model.bin", "source.spm", "target.spm", "config.json",
                         "shared_vocabulary.json", "source_vocabulary.json",
                         "target_vocabulary.json", "OPUS_LICENSE.txt"):
                (folder / name).write_bytes((model + ":" + name).encode())
        runtime = unity / "UnityR1Runtime.exe"
        mono = unity / "UnityE1.Mono.dll"
        il2cpp = unity / "UnityE1.IL2CPP.dll"
        runtime.parent.mkdir(parents=True)
        runtime.write_bytes(b"MZ" + b"runtime")
        mono.write_bytes(b"MZ" + b"mono")
        il2cpp.write_bytes(b"MZ" + b"il2cpp")
        return bootstrap, worker, plugin, models, runtime, mono, il2cpp

    def _manifest(self, executable):
        raw = executable.read_bytes()
        length = struct.unpack("<Q", raw[-56:-48])[0]
        archive = raw[-56-length:-56]
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            return json.loads(package.read("manifest.json")), package.namelist()

    def test_all_unity_assets_are_added_to_manifest_and_archive(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bootstrap, worker, plugin, models, runtime, mono, il2cpp = self._inputs(root)
            output = root / "Servidor.exe"
            build(bootstrap, worker, plugin, models, output,
                  unity_runtime=runtime, unity_mono=mono, unity_il2cpp=il2cpp)
            manifest, names = self._manifest(output)
            expected = {
                "unity/UnityR1Runtime.exe",
                "unity/mono/UnityE1.Mono.dll",
                "unity/il2cpp/UnityE1.IL2CPP.dll",
            }
            self.assertTrue(expected.issubset(set(names)))
            self.assertTrue(expected.issubset(set(manifest["files"])))
            self.assertEqual(manifest["schema"], "ia-traductora-package-v1")

    def test_partial_unity_package_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bootstrap, worker, plugin, models, runtime, mono, il2cpp = self._inputs(root)
            with self.assertRaisesRegex(ValueError, "IA_UNITY_R1_PACKAGE_INCOMPLETE"):
                build(bootstrap, worker, plugin, models, root / "Servidor.exe",
                      unity_runtime=runtime, unity_mono=mono)

    def test_unity_assets_must_be_windows_pe_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bootstrap, worker, plugin, models, runtime, mono, il2cpp = self._inputs(root)
            mono.write_bytes(b"not-a-pe")
            with self.assertRaisesRegex(ValueError, "IA_UNITY_R1_ASSET_PE_INVALIDO"):
                build(bootstrap, worker, plugin, models, root / "Servidor.exe",
                      unity_runtime=runtime, unity_mono=mono, unity_il2cpp=il2cpp)


if __name__ == "__main__":
    unittest.main()
