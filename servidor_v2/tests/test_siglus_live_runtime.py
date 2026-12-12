from pathlib import Path
import json
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "worker"))

import siglus_live_runtime as runtime


class FakeMemory:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class SiglusLiveRuntimeStatusTests(unittest.TestCase):
    def test_status_json_tracks_real_pipe_requests_translations_and_rejections(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache_root = root / "cache"
            live_parent = cache_root / "live"
            live_root = live_parent / "0123456789abcdef0123456789abcdef"
            live_parent.mkdir(parents=True)
            live_root.mkdir()
            memory = FakeMemory()

            def translate_batch(_neural, _memory, items):
                source = items[0]["text"]
                if source == "bad":
                    return [{"id": 1, "error": "QUALITY_REJECTED"}]
                return [{"id": 1, "translated": "Hola."}]

            def fake_pipe(_pipe, translate, connect_timeout=30.0):
                self.assertEqual(translate("こんにちは"), "Hola.")
                self.assertIsNone(translate("bad"))

            with patch.object(runtime.os, "name", "nt"), \
                 patch.object(runtime, "write_cache_snapshot", return_value=12345), \
                 patch.object(runtime, "run_named_pipe_client", side_effect=fake_pipe):
                runtime.run_siglus_live(
                    pipe_name=r"\\.\pipe\ia-siglus-test",
                    cache_root=cache_root,
                    live_root=live_root,
                    nonce=live_root.name,
                    engine=root / "engine",
                    neural_factory=lambda _engine: types.SimpleNamespace(),
                    memory_factory=lambda _root: memory,
                    translate_batch=translate_batch,
                    quality=lambda *_args: False,
                )

            status = json.loads((live_root / "status.json").read_text(encoding="ascii"))
            self.assertEqual(status["phase"], "stopped")
            self.assertEqual(status["warmed"], 12345)
            self.assertEqual(status["requests"], 2)
            self.assertEqual(status["translated"], 1)
            self.assertEqual(status["rejected"], 1)
            self.assertEqual(status["error"], "IA_SIGLUS_LIVE_TRANSLATION_REJECTED")
            self.assertTrue(memory.closed)


if __name__ == "__main__":
    unittest.main()
