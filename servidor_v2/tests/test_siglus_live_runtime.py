from pathlib import Path
import json
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "worker"))

import siglus_live_runtime as runtime


class FakeMemory:
    def __init__(self):
        self.closed = False
        self.lock = threading.RLock()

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

    def make_runtime(self, root, memory, translate_batch, fake_pipe, *, cli=None, game_engine=None,
                     prewarm=None):
        cache_root, live_root, pipe_name = self.make_session(root)
        patches = [
            patch.object(runtime.os, "name", "nt"),
            patch.object(runtime, "write_cache_snapshot", return_value=12345),
            patch.object(runtime, "run_named_pipe_client", side_effect=fake_pipe),
        ]
        if prewarm is not None:
            patches.append(patch.object(runtime, "prewarm_siglus_scenes", side_effect=prewarm))
        return cache_root, live_root, pipe_name, patches

    def test_status_json_tracks_live_requests_translations_and_rejections(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            memory = FakeMemory()

            def translate_batch(_neural, _memory, items):
                source = items[0]["text"]
                if source == "bad":
                    return [{"id": 1, "error": "QUALITY_REJECTED"}]
                return [{"id": items[0]["id"], "translated": "Hola."}]

            def fake_pipe(_pipe, translate, connect_timeout=30.0):
                self.assertEqual(translate("こんにちは"), "Hola.")
                self.assertIsNone(translate("bad"))

            cache_root, live_root, pipe_name, patches = self.make_runtime(
                root, memory, translate_batch, fake_pipe
            )
            with patches[0], patches[1], patches[2]:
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

            cache_root, live_root, pipe_name, patches = self.make_runtime(
                root, memory, translate_batch, fake_pipe
            )
            with patches[0], patches[1], patches[2]:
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

    def test_scene_choices_are_pretranslated_in_background_without_patching_pcks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            memory = FakeMemory()
            cli = root / "siglus-ssu.exe"
            game_engine = root / "SiglusEngine_SteamEN.exe"
            cli.write_bytes(b"cli")
            game_engine.write_bytes(b"engine")
            submitted = []
            prewarm_started = threading.Event()
            prewarm_finished = threading.Event()

            def translate_batch(_neural, _memory, items):
                source = items[0]["text"]
                submitted.append(source)
                return [{"id": items[0]["id"], "translated": "ES:" + source}]

            def fake_prewarm(**kwargs):
                self.assertEqual(kwargs["only_kinds"], {3})
                self.assertFalse(kwargs["patch_scene_pcks"])
                self.assertEqual(kwargs["cli"], cli)
                self.assertEqual(kwargs["game_engine"], game_engine)
                prewarm_started.set()
                result = kwargs["translate_batch"](
                    kwargs["neural"], kwargs["memory"],
                    [{"id": 101, "text": "Use something she likes"}],
                )
                self.assertEqual(result[0]["translated"],
                                 "ES:Use something she likes")
                kwargs["refresh_snapshot"]()
                prewarm_finished.set()
                return {
                    "complete": True, "scenes_total": 1, "scenes_done": 1,
                    "texts_total": 1, "texts_translated": 1, "rejected": 0,
                }

            def fake_pipe(_pipe, translate, connect_timeout=30.0):
                self.assertTrue(prewarm_started.wait(2))
                self.assertTrue(prewarm_finished.wait(2))
                self.assertEqual(translate("A dialogue line."),
                                 "ES:A dialogue line.")

            cache_root, live_root, pipe_name, patches = self.make_runtime(
                root, memory, translate_batch, fake_pipe, cli=cli,
                game_engine=game_engine, prewarm=fake_prewarm
            )
            with patches[0], patches[1], patches[2], patches[3]:
                runtime.run_siglus_live(
                    pipe_name=pipe_name,
                    cache_root=cache_root,
                    live_root=live_root,
                    nonce=live_root.name,
                    engine=root / "engine",
                    cli=cli,
                    game_engine=game_engine,
                    neural_factory=lambda _engine: types.SimpleNamespace(),
                    memory_factory=lambda _root: memory,
                    translate_batch=translate_batch,
                    quality=lambda *_args: False,
                )

            self.assertEqual(
                submitted,
                ["Use something she likes", "A dialogue line."],
            )
            self.assertTrue(memory.closed)
            status = json.loads((live_root / "status.json").read_text(encoding="ascii"))
            self.assertEqual(status["scenes_total"], 1)
            self.assertEqual(status["texts_total"], 1)

    def test_live_renderer_request_preempts_the_next_background_batch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            memory = FakeMemory()
            cli = root / "siglus-ssu.exe"
            game_engine = root / "SiglusEngine_SteamEN.exe"
            cli.write_bytes(b"cli")
            game_engine.write_bytes(b"engine")
            submitted = []
            first_background_started = threading.Event()
            release_first_background = threading.Event()
            prewarm_finished = threading.Event()

            def translate_batch(_neural, _memory, items):
                source = items[0]["text"]
                submitted.append(source)
                if source == "background choice one":
                    first_background_started.set()
                    if not release_first_background.wait(3):
                        raise RuntimeError("background test timed out")
                return [{"id": items[0]["id"], "translated": "ES:" + source}]

            def fake_prewarm(**kwargs):
                kwargs["translate_batch"](
                    kwargs["neural"], kwargs["memory"],
                    [{"id": 1, "text": "background choice one"}],
                )
                kwargs["translate_batch"](
                    kwargs["neural"], kwargs["memory"],
                    [{"id": 2, "text": "background choice two"}],
                )
                prewarm_finished.set()
                return {
                    "complete": True, "scenes_total": 1, "scenes_done": 1,
                    "texts_total": 2, "texts_translated": 2, "rejected": 0,
                }

            def fake_pipe(_pipe, translate, connect_timeout=30.0):
                self.assertTrue(first_background_started.wait(2))
                results = []
                live_thread = threading.Thread(
                    target=lambda: results.append(translate("visible SELBTN option"))
                )
                live_thread.start()
                # Let the live callback mark itself as waiting while the current
                # bounded background batch finishes.
                time.sleep(0.05)
                release_first_background.set()
                live_thread.join(3)
                self.assertFalse(live_thread.is_alive())
                self.assertEqual(results, ["ES:visible SELBTN option"])
                self.assertTrue(prewarm_finished.wait(3))

            cache_root, live_root, pipe_name, patches = self.make_runtime(
                root, memory, translate_batch, fake_pipe, cli=cli,
                game_engine=game_engine, prewarm=fake_prewarm
            )
            with patches[0], patches[1], patches[2], patches[3]:
                runtime.run_siglus_live(
                    pipe_name=pipe_name,
                    cache_root=cache_root,
                    live_root=live_root,
                    nonce=live_root.name,
                    engine=root / "engine",
                    cli=cli,
                    game_engine=game_engine,
                    neural_factory=lambda _engine: types.SimpleNamespace(),
                    memory_factory=lambda _root: memory,
                    translate_batch=translate_batch,
                    quality=lambda *_args: False,
                )

            self.assertEqual(
                submitted,
                [
                    "background choice one",
                    "visible SELBTN option",
                    "background choice two",
                ],
            )
            self.assertTrue(memory.closed)


if __name__ == "__main__":
    unittest.main()
