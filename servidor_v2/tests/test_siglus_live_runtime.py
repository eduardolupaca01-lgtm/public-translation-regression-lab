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
    def test_prelaunch_rejects_any_untranslated_type3_entry(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache_root = root / "cache"
            cache_root.mkdir()
            game = root / "game"
            game.mkdir()
            game_engine = game / "SiglusEngine_SteamEN.exe"
            cli = root / "siglus-ssu.exe"
            game_engine.write_bytes(b"engine")
            cli.write_bytes(b"cli")
            memory = FakeMemory()
            summary = {
                "complete": True,
                "choice_sources_found": [
                    "Use something she likes",
                    "Use something she dislikes",
                ],
                "texts_total": 3,
                "texts_translated": 2,
                "rejected": 1,
                "patched_scenes": 1,
                "patched_strings": 2,
                "patched_texts": [
                    "Usa algo que le guste",
                    "Usa algo que no le guste",
                ],
            }
            with patch.object(
                runtime, "_ordinary_directory", return_value=True
            ), patch.object(
                runtime, "_ordinary_file", return_value=True
            ), patch.object(
                runtime, "prewarm_siglus_scenes", return_value=summary
            ), patch.object(
                runtime, "restore_siglus_prelaunch",
                return_value={"restored_scenes": 0},
            ):
                with self.assertRaisesRegex(
                    RuntimeError,
                    "IA_SIGLUS_PRELAUNCH_TYPE3_TRANSLATION_INCOMPLETE",
                ):
                    runtime.run_siglus_prelaunch(
                        cache_root=cache_root,
                        engine=root / "model",
                        game_engine=game_engine,
                        cli=cli,
                        patch_root=root / "patches",
                        neural_factory=lambda _engine: object(),
                        memory_factory=lambda _root: memory,
                        translate_batch=lambda *_args: [],
                        quality=lambda *_args: False,
                    )
            self.assertTrue(memory.closed)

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


    def test_live_startup_seeds_known_choices_and_prewarms_scenes_off_thread(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache_root = root / "cache"
            live_parent = cache_root / "live"
            live_root = live_parent / "0123456789abcdef0123456789abcdef"
            live_parent.mkdir(parents=True)
            live_root.mkdir()
            game_engine = root / "SiglusEngine_SteamEN.exe"
            cli = root / "siglus-ssu.exe"
            game_engine.write_bytes(b"engine")
            cli.write_bytes(b"cli")
            memory = FakeMemory()
            seen_batches = []
            preparation = []

            def translate_batch(_neural, _memory, items):
                seen_batches.append([item["text"] for item in items])
                return [
                    {"id": item["id"], "translated": "ES:" + item["text"]}
                    for item in items
                ]

            def fake_pipe(_pipe, translate, connect_timeout=30.0):
                self.assertEqual(translate("こんにちは"), "ES:こんにちは")

            def fake_preparation(**kwargs):
                preparation.append((kwargs["game_engine"], kwargs["cli"]))
                kwargs["on_progress"]({
                    "phase": "complete", "scenes_total": 2, "scenes_done": 2,
                    "texts_total": 50, "texts_done": 50, "texts_translated": 50,
                    "rejected": 0,
                })
                kwargs["refresh_snapshot"]()
                return {
                    "complete": True, "scenes_total": 2, "scenes_done": 2,
                    "texts_total": 50, "texts_translated": 50, "rejected": 0,
                }

            with patch.object(runtime.os, "name", "nt"), \
                 patch.object(runtime, "write_cache_snapshot", return_value=2), \
                 patch.object(runtime, "prewarm_siglus_scenes", side_effect=fake_preparation), \
                 patch.object(runtime, "run_named_pipe_client", side_effect=fake_pipe):
                runtime.run_siglus_live(
                    pipe_name=r"\\.\pipe\ia-siglus-test",
                    cache_root=cache_root,
                    live_root=live_root,
                    nonce=live_root.name,
                    engine=root / "engine",
                    game_engine=game_engine,
                    cli=cli,
                    ui_seed_texts=(
                        "Use something she likes",
                        "Use something she dislikes",
                    ),
                    neural_factory=lambda _engine: types.SimpleNamespace(),
                    memory_factory=lambda _root: memory,
                    translate_batch=translate_batch,
                    quality=lambda *_args: False,
                )

            self.assertEqual(
                seen_batches[0],
                ["Use something she likes", "Use something she dislikes"],
            )
            self.assertEqual(preparation, [(game_engine, cli)])
            status = json.loads((live_root / "status.json").read_text(encoding="ascii"))
            self.assertEqual(status["phase"], "stopped")
            self.assertEqual(status["scenes_total"], 2)
            self.assertEqual(status["scenes_done"], 2)
            self.assertEqual(status["texts_total"], 50)
            self.assertTrue(memory.closed)

if __name__ == "__main__":
    unittest.main()
