import io
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import pack


class SiglusPackageTests(unittest.TestCase):
    def _make_models(self, root):
        for language in pack.MODELS:
            folder = root / language
            folder.mkdir(parents=True)
            for name in (*pack.SUFFIX, "OPUS_LICENSE.txt"):
                (folder / name).write_bytes(b"fixture-" + name.encode("ascii"))

    def test_siglus_cli_and_licenses_are_packaged(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bootstrap = root / "bootstrap.exe"
            worker = root / "IATraductora.exe"
            plugin = root / "IATraductora.js"
            cli = root / "siglus-ssu.exe"
            siglus_worker = root / "IATraductoraSiglus.exe"
            models = root / "models"
            output = root / "Servidor.exe"
            for file in (bootstrap, worker, plugin, cli, siglus_worker):
                file.write_bytes(b"MZ-fixture-" + file.name.encode("ascii"))
            self._make_models(models)
            license_file = Path(__file__).resolve().parents[1] / "siglus" / "LICENSE.txt"
            pack.build(
                bootstrap,
                worker,
                plugin,
                models,
                output,
                siglus_worker=siglus_worker,
                siglus_cli=cli,
                siglus_license=license_file,
            )
            data = output.read_bytes()
            footer = data[-56:]
            archive_size = struct.unpack("<Q", footer[:8])[0]
            archive_bytes = data[-56 - archive_size : -56]
            with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
                names = set(archive.namelist())
                self.assertIn("siglus/IATraductoraSiglus.exe", names)
                self.assertIn("siglus/siglus-ssu.exe", names)
                self.assertIn("siglus/LICENSE.txt", names)
                self.assertIn("siglus/NOTICE.txt", names)
                self.assertIn(b"SiglusSceneScriptUtility 0.5.10", archive.read("siglus/NOTICE.txt"))
                self.assertIn(b"UNICODE LICENSE V3", archive.read("siglus/LICENSE.txt"))

    def test_siglus_cli_requires_license_pair(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bootstrap = root / "bootstrap.exe"
            worker = root / "IATraductora.exe"
            plugin = root / "IATraductora.js"
            cli = root / "siglus-ssu.exe"
            for file in (bootstrap, worker, plugin, cli):
                file.write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError, "IA_SIGLUS_PAQUETE_INCOMPLETO"):
                pack.build(
                    bootstrap,
                    worker,
                    plugin,
                    root / "missing-models",
                    root / "out.exe",
                    siglus_cli=cli,
                )


if __name__ == "__main__":
    unittest.main()
