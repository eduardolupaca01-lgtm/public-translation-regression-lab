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
    def make_session(self, root):
        cache_root = root / "cache"
        live_parent = cache_root / "live"
        live_root = live_parent / "0123456789abcdef0123456789abcdef"
        live_parent.mkdir(parents=True)
        live_root.mkdir()
        pipe_name = chr(92) * 2 + "." + chr(92) + "pipe" + chr(92) + "ia-siglus-test"
        return cache_root, live_root, pipe_name

    def test_status_json_tracks_live_requests_translations_and_rejections(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache_root, live_root, pipe_name = self.make_session(root)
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
                    pipe_name=pipe_name,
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
            self.assertEqual(status["scenes_total"], 0)
            self.assertEqual(status["texts_total"], 0)
            self.assertTrue(memory.closed)

    def test_dialogue_and_selbtn_use_the_same_on_demand_opus_callback(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache_root, live_root, pipe_name = self.make_session(root)
            memory = FakeMemory()
            submitted = []

            def translate_batch(_neural, _memory, items):
                source = items[0]["text"]
                submitted.append(source)
                return [{"id": items[0]["id"], "translated": "ES:" + source}]

            def fake_pipe(_pipe, translate, connect_timeout=30.0):
                self.assertEqual(translate("Use something she likes"),
                                 "ES:Use something she likes")
                self.assertEqual(translate("A dialogue line."),
                                 "ES:A dialogue line.")
                self.assertEqual(translate("Use something she dislikes"),
                                 "ES:Use something she dislikes")

            with patch.object(runtime.os, "name", "nt"), \
                 patch.object(runtime, "write_cache_snapshot", return_value=0), \
                 patch.object(runtime, "run_named_pipe_client", side_effect=fake_pipe):
                runtime.run_siglus_live(
                    pipe_name=pipe_name,
                    cache_root=cache_root,
                    live_root=live_root,
                    nonce=live_root.name,
                    engine=root / "engine",
                    neural_factory=lambda _engine: types.SimpleNamespace(),
                    memory_factory=lambda _root: memory,
                    translate_batch=translate_batch,
                    quality=lambda *_args: False,
                )

            self.assertEqual(
                submitted,
                [
                    "Use something she likes",
                    "A dialogue line.",
                    "Use something she dislikes",
                ],
            )
            self.assertTrue(memory.closed)

    def test_live_runtime_has_no_ui_seed_or_scene_pretranslation_parameters(self):
        parameters = runtime.run_siglus_live.__code__.co_varnames
        self.assertNotIn("ui_seed_texts", parameters)
        self.assertNotIn("game_engine", parameters)
        self.assertNotIn("cli", parameters)
        self.assertNotIn("prewarm_siglus_scenes", vars(runtime))
        self.assertNotIn("run_siglus_prelaunch", vars(runtime))


if __name__ == "__main__":
    unittest.main()
