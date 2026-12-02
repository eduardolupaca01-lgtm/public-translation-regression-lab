import tempfile
import unittest
from pathlib import Path

from worker_entry import ServerOwnedOpus, model_identity


class FakeNeural:
    def translate(self, language, source):
        return source + " translated"


class ServerIntegrationTests(unittest.TestCase):
    def test_server_owned_opus_uses_native_validation(self):
        neural = FakeNeural()
        bridge = ServerOwnedOpus(
            neural,
            "opus-local:test-model",
            quality_validator=lambda language, source, output: None if output.endswith(" translated") else "bad",
        )
        self.assertEqual(bridge.engine_id, "opus-local")
        self.assertIs(bridge.is_local, True)
        self.assertEqual(bridge.model_id, "opus-local:test-model")
        self.assertEqual(bridge.translate("en", "Hello"), "Hello translated")
        self.assertTrue(bridge.validate_translation("en", "Hello", "Hello translated"))
        self.assertFalse(bridge.validate_translation("en", "Hello", "bad"))

    def test_model_identity_is_stable_and_changes_with_model_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for model in ("opus_en_es", "opus_ja_es"):
                folder = root / "models" / model
                folder.mkdir(parents=True)
                for name in ("model.bin", "config.json", "source.spm", "target.spm"):
                    (folder / name).write_bytes((model + name).encode("utf-8"))
            first = model_identity(root)
            second = model_identity(root)
            self.assertEqual(first, second)
            (root / "models" / "opus_en_es" / "model.bin").write_bytes(b"changed")
            self.assertNotEqual(first, model_identity(root))

    def test_model_identity_rejects_missing_model_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for model in ("opus_en_es", "opus_ja_es"):
                folder = root / "models" / model
                folder.mkdir(parents=True)
                for name in ("model.bin", "config.json", "source.spm", "target.spm"):
                    (folder / name).write_bytes(b"x")
            (root / "models" / "opus_ja_es" / "target.spm").unlink()
            with self.assertRaisesRegex(ValueError, "LOADER_ASSET_MISSING"):
                model_identity(root)


if __name__ == "__main__":
    unittest.main()
