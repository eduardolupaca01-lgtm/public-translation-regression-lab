import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
for part in ("r2", "r5", "r8"):
    sys.path.insert(0, str(HERE.parent / part))

import unity_runtime

MODEL = "9" * 64
EXE_SHA = "8" * 64


class RuntimePreparationIntegrationTests(unittest.TestCase):
    def test_r8_prepare_flag_builds_session_and_attaches_it_to_bridge(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exe = root / "Game.exe"
            exe.write_bytes(b"fixture-executable")
            engine = root / "engine"
            engine.mkdir()
            calls = {}
            prepared = object()

            class FakeClient:
                pass

            class FakeBridge:
                def __init__(self, game_root, client, model, preparation=None):
                    calls["bridge"] = {
                        "game_root": game_root,
                        "client": client,
                        "model": model,
                        "preparation": preparation,
                    }
                    self.token = "a" * 64

                def start(self):
                    return 12345

                def close(self, timeout=90):
                    calls["closed"] = timeout

            def client_factory(_engine):
                calls["client_loaded"] = True
                return FakeClient()

            def factory(*args, **kwargs):
                calls["preparation"] = (args, kwargs)
                calls["prepared_after_client"] = calls.get("client_loaded", False)
                return prepared

            info = {
                "route": "owner-adapter-required",
                "version": "6000.3.17f1",
                "backend": "mono",
                "arch": "x64",
            }
            output = io.StringIO()
            source = io.StringIO("IA_UNITY_START_V1\n")
            with (
                patch.object(unity_runtime, "sidecar", return_value=root),
                patch.object(unity_runtime, "operation_lock", side_effect=lambda _path: contextlib.nullcontext()),
                patch.object(unity_runtime, "verify_installed", return_value=(engine, {})),
                patch.object(unity_runtime, "model_identity", return_value=MODEL),
                patch.object(unity_runtime.player, "inspect", return_value=info),
                patch.object(unity_runtime.player, "digest", return_value=EXE_SHA),
                patch.object(unity_runtime, "Bridge", FakeBridge),
            ):
                result = unity_runtime.run_session(
                    exe,
                    "b" * 64,
                    "c" * 64,
                    source,
                    output,
                    client_factory=client_factory,
                    prepare=True,
                    preparation_factory=factory,
                )

            self.assertEqual(result, 0)
            self.assertTrue(calls["prepared_after_client"])
            args, kwargs = calls["preparation"]
            self.assertEqual(args, (
                exe.parent,
                "6000.3.17f1",
                "mono",
                "x64",
                MODEL,
            ))
            self.assertEqual(kwargs, {"executable_sha256": EXE_SHA})
            self.assertIs(calls["bridge"]["preparation"], prepared)
            self.assertEqual(calls["bridge"]["model"], MODEL)
            self.assertEqual(calls["closed"], 90)
            message = json.loads(output.getvalue())
            self.assertEqual(message["schema"], "ia-unity-mailbox-v1")
            self.assertEqual(message["port"], 12345)
            self.assertEqual(message["token"], "a" * 64)

    def test_r8_prepare_rejects_unknown_profile_before_model_load(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exe = root / "Unknown.exe"
            exe.write_bytes(b"fixture")
            engine = root / "engine"
            engine.mkdir()
            loaded = []
            with (
                patch.object(unity_runtime, "sidecar", return_value=root),
                patch.object(unity_runtime, "operation_lock", side_effect=lambda _path: contextlib.nullcontext()),
                patch.object(unity_runtime, "verify_installed", return_value=(engine, {})),
                patch.object(unity_runtime, "model_identity", return_value=MODEL),
                patch.object(unity_runtime.player, "inspect", return_value={
                    "route": "hold",
                    "version": None,
                    "backend": "unknown",
                    "arch": "x64",
                }),
            ):
                with self.assertRaisesRegex(ValueError, "UNITY_R52_PROFILE_HELD"):
                    unity_runtime.run_session(
                        exe,
                        "b" * 64,
                        "c" * 64,
                        io.StringIO("IA_UNITY_START_V1\n"),
                        io.StringIO(),
                        client_factory=lambda _engine: loaded.append(True),
                        prepare=True,
                        preparation_factory=lambda *_args, **_kwargs: loaded.append("prepare"),
                    )
            self.assertEqual(loaded, [])


if __name__ == "__main__":
    unittest.main()
