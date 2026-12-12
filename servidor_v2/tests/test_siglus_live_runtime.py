import json
import sys
import tempfile
import unittest
from pathlib import Path

WORKER = Path(__file__).resolve().parents[1] / "worker"
sys.path.insert(0, str(WORKER))

from siglus_live_runtime import _write_status


class SiglusLiveRuntimeStatusTests(unittest.TestCase):
    def test_status_persists_warm_and_live_translation_counters(self):
        nonce = "0123456789abcdef0123456789abcdef"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_status(
                root, nonce, "ready", warmed=23, requests=8,
                translated=6, rejected=2,
            )
            payload = json.loads((root / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["schema"], "ia-siglus-live-runtime-v1")
        self.assertEqual(payload["nonce"], nonce)
        self.assertEqual(payload["phase"], "ready")
        self.assertEqual(payload["warmed"], 23)
        self.assertEqual(payload["requests"], 8)
        self.assertEqual(payload["translated"], 6)
        self.assertEqual(payload["rejected"], 2)

    def test_status_never_persists_raw_exception_messages(self):
        nonce = "fedcba9876543210fedcba9876543210"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_status(
                root, nonce, "failed", requests=1, rejected=1,
                error="raw traceback with private path",
            )
            payload = json.loads((root / "status.json").read_text(encoding="utf-8"))
        self.assertIsNone(payload["error"])

    def test_invalid_nonce_does_not_create_status_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_status(root, "../invalid", "ready", requests=1)
            self.assertFalse((root / "status.json").exists())


if __name__ == "__main__":
    unittest.main()
