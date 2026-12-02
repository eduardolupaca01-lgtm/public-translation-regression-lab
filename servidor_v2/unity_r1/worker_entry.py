from __future__ import annotations

import argparse
import hashlib
import json
import os
import queue
import sys
import threading
import time
from pathlib import Path

from unity_r1.diagnostics import diagnose_error
from unity_r1.engine_adapter import UnityR1EngineAdapter
from unity_r1.il2cpp_installer import restore_bepinex6_il2cpp_plugin
from unity_r1.loader_installer import restore_bepinex5
from unity_r1.server_adapter import SharedOpusAdapter


def _worker_path() -> None:
    """Make the Server-owned OPUS module importable in source and frozen builds."""
    if getattr(sys, "frozen", False):
        return
    server_dir = Path(__file__).resolve().parents[1]
    worker_dir = server_dir / "worker"
    if str(server_dir) not in sys.path:
        sys.path.insert(0, str(server_dir))
    if str(worker_dir) not in sys.path:
        sys.path.insert(0, str(worker_dir))


def model_identity(engine_root: str | Path) -> str:
    """Stable cache identity for the exact two local OPUS model packages."""
    root = Path(engine_root).expanduser().resolve(strict=True)
    digest = hashlib.sha256()
    for model_dir in ("opus_en_es", "opus_ja_es"):
        base = root / "models" / model_dir
        if base.is_symlink() or not base.is_dir():
            raise ValueError("UNITY_E1_UNSAFE_DIRECTORY")
        for filename in ("model.bin", "config.json", "source.spm", "target.spm"):
            path = base / filename
            if path.is_symlink() or not path.is_file() or path.stat().st_size <= 0:
                raise ValueError("UNITY_E1_LOADER_ASSET_MISSING")
            relative = f"{model_dir}/{filename}".encode("utf-8")
            digest.update(len(relative).to_bytes(4, "big"))
            digest.update(relative)
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
    return "opus-local:" + digest.hexdigest()


class ServerOwnedOpus:
    """Adapter over the Server's local NeuralOPUS instance; no remote fallback."""
    engine_id = "opus-local"
    is_local = True

    def __init__(self, neural, model_id: str, quality_validator=None):
        if not isinstance(model_id, str) or not model_id.strip():
            raise ValueError("UNITY_E1_OPUS_MODEL_ID_REQUIRED")
        if not callable(getattr(neural, "translate", None)):
            raise ValueError("UNITY_E1_SHARED_OPUS_CONTRACT_INVALID")
        if quality_validator is None:
            _worker_path()
            from IATraductora import native_quality_reason
            quality_validator = native_quality_reason
        if not callable(quality_validator):
            raise ValueError("UNITY_E1_SHARED_OPUS_CONTRACT_INVALID")
        self.neural = neural
        self.model_id = model_id
        self.quality_validator = quality_validator

    def translate(self, source_language: str, source_text: str) -> str:
        return self.neural.translate(source_language, source_text)

    def validate_translation(self, source_language: str, source_text: str, translated: str) -> bool:
        return self.quality_validator(source_language, source_text, translated) is None


def _emit(event: str, **fields) -> None:
    payload = {"event": event, **fields}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return True
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def inspect_game(executable: str | Path) -> int:
    adapter = UnityR1EngineAdapter()
    try:
        report = adapter.detect(executable)
        compatibility = adapter.compatibility_report(report)
        _emit(
            "inspection",
            state=compatibility.get("state"),
            plugin_filename=adapter.plugin_filename(report),
            compatibility=compatibility,
        )
        return 0
    except Exception as exc:
        _emit("error", diagnostic=adapter.diagnose(exc, phase="detection"))
        return 1


def restore_game(executable: str | Path, *, game_closed_confirmed: bool) -> int:
    adapter = UnityR1EngineAdapter()
    if not game_closed_confirmed:
        _emit(
            "error",
            diagnostic=adapter.diagnose(
                ValueError("UNITY_E1_GAME_MUST_BE_CLOSED"), phase="restoration"
            ),
        )
        return 2
    try:
        report = adapter.detect(executable)
        root = report["game_root"]
        if report.get("backend") == "il2cpp":
            result = restore_bepinex6_il2cpp_plugin(root, game_closed=True)
        else:
            result = restore_bepinex5(root, game_closed=True)
        _emit("restored", report=result, compatibility=adapter.compatibility_report(report))
        return 0 if result.get("restored") else 1
    except Exception as exc:
        _emit("error", diagnostic=adapter.diagnose(exc, phase="restoration"))
        return 1


def _require_pilot_confirmation(args) -> None:
    if not args.pilot_confirmed or not args.pilot_copy_confirmed or not args.original_exe:
        raise ValueError("UNITY_E1_PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED")


def run_session(args) -> int:
    _worker_path()
    adapter = UnityR1EngineAdapter()
    session = None
    pending = None
    running = None
    game_exited = False
    try:
        _require_pilot_confirmation(args)
        engine_root = Path(args.engine_root).expanduser().resolve(strict=True)
        plugin_path = Path(args.plugin_dll).expanduser().resolve(strict=True)
        plugin_bytes = plugin_path.read_bytes()
        actual_hash = hashlib.sha256(plugin_bytes).hexdigest()
        if actual_hash != args.plugin_sha256:
            raise ValueError("UNITY_E1_PLUGIN_HASH_MISMATCH")

        from IATraductora import NeuralOPUS, native_quality_reason

        model_id = model_identity(engine_root)
        neural = NeuralOPUS(engine_root, pilot_threads=2)
        neural.check_inference()
        opus = SharedOpusAdapter(
            ServerOwnedOpus(neural, model_id, quality_validator=native_quality_reason)
        )
        session = adapter.create_session(
            args.game_exe,
            args.store_path,
            opus,
            model_id,
            pilot_confirmed=True,
            pilot_copy_confirmed=True,
            pilot_copy_of=args.original_exe,
        )
        pending = adapter.prepare(session, plugin_bytes, actual_hash)
        _emit(
            "ready",
            progress=pending.progress(),
            compatibility=session.compatibility_report(),
            diagnostics=adapter.diagnostics(session),
        )

        commands: queue.Queue = queue.Queue()

        def read_commands():
            for line in sys.stdin:
                try:
                    value = json.loads(line)
                    if isinstance(value, dict):
                        commands.put(value)
                except (ValueError, TypeError):
                    commands.put({"command": "invalid"})
            commands.put({"command": "stdin-closed"})

        threading.Thread(target=read_commands, name="unity-r1-host-commands", daemon=True).start()
        last_progress = 0.0

        while True:
            if not _pid_alive(args.parent_pid):
                if running is not None and running.poll() is None:
                    try:
                        running.terminate()
                    except Exception:
                        pass
                if not session.closed:
                    try:
                        adapter.restore(session, game_closed=True)
                    except Exception:
                        pass
                _emit("host-disconnected")
                return 2

            if running is None and not game_exited:
                progress = pending.progress()
                if not progress.get("gate_active", False):
                    running = pending.launch_if_ready()
                    if running is not None:
                        _emit("launched", pid=running.pid, progress=progress)

            if running is not None and not game_exited:
                code = running.poll()
                if code is not None:
                    try:
                        running.wait()
                    except Exception as exc:
                        _emit("error", diagnostic=adapter.diagnose(exc, phase="shutdown"))
                    game_exited = True
                    _emit("game-exited", exit_code=code, diagnostics=adapter.diagnostics(session))

            try:
                command = commands.get(timeout=0.2)
            except queue.Empty:
                command = None

            if command is not None:
                name = command.get("command")
                if name == "play-now":
                    if running is None and not game_exited:
                        try:
                            running = pending.play_now()
                            _emit("launched", pid=running.pid, manual=True, progress=pending.progress())
                        except Exception as exc:
                            _emit("error", diagnostic=adapter.diagnose(exc, phase="launch"))
                    elif game_exited:
                        _emit("error", diagnostic=adapter.diagnose(
                            ValueError("UNITY_E1_SESSION_CLOSED"), phase="launch"
                        ))
                elif name == "cancel":
                    if running is not None:
                        _emit("error", diagnostic=adapter.diagnose(
                            RuntimeError("UNITY_E1_GAME_ALREADY_LAUNCHED"), phase="shutdown"
                        ))
                    else:
                        result = pending.cancel()
                        _emit("cancelled", report=result, diagnostics=adapter.diagnostics(session))
                        return 0 if result.get("restored") else 1
                elif name == "restore":
                    if running is not None and not game_exited:
                        _emit("error", diagnostic=adapter.diagnose(
                            RuntimeError("UNITY_E1_GAME_STILL_RUNNING"), phase="restoration"
                        ))
                    else:
                        result = adapter.restore(session, game_closed=True)
                        _emit("restored", report=result, diagnostics=adapter.diagnostics(session))
                        return 0 if result.get("restored") else 1
                elif name == "status":
                    _emit("status", diagnostics=adapter.diagnostics(session))
                elif name in {"quit", "stdin-closed"}:
                    if running is not None and not game_exited:
                        _emit("error", diagnostic=adapter.diagnose(
                            RuntimeError("UNITY_E1_GAME_STILL_RUNNING"), phase="shutdown"
                        ))
                    else:
                        if not session.closed:
                            session.close()
                        _emit("closed")
                        return 0
                else:
                    _emit("error", diagnostic=adapter.diagnose(
                        ValueError("UNITY_E1_RUNTIME_INPUT_INVALID"), phase="runtime"
                    ))

            now = time.monotonic()
            if now - last_progress >= 0.75:
                try:
                    _emit(
                        "progress",
                        progress=pending.progress(),
                        diagnostics=adapter.diagnostics(session),
                    )
                except Exception as exc:
                    _emit("error", diagnostic=adapter.diagnose(exc, phase="runtime"))
                last_progress = now

    except Exception as exc:
        diagnostic = adapter.diagnose(exc, phase="preparation")
        if session is not None:
            try:
                if not session.closed:
                    session.close()
                session.restore(game_closed=True)
            except Exception:
                pass
        _emit("error", diagnostic=diagnostic)
        return 1


def build_parser():
    parser = argparse.ArgumentParser(description="Unity R1 Server-owned OPUS runtime")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inspect", action="store_true")
    mode.add_argument("--session", action="store_true")
    mode.add_argument("--restore", action="store_true")
    parser.add_argument("--game-exe", required=True)
    parser.add_argument("--original-exe")
    parser.add_argument("--engine-root")
    parser.add_argument("--store-path")
    parser.add_argument("--plugin-dll")
    parser.add_argument("--plugin-sha256")
    parser.add_argument("--parent-pid", type=int, default=0)
    parser.add_argument("--pilot-confirmed", action="store_true")
    parser.add_argument("--pilot-copy-confirmed", action="store_true")
    parser.add_argument("--game-closed-confirmed", action="store_true")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.inspect:
        return inspect_game(args.game_exe)
    if args.restore:
        return restore_game(args.game_exe, game_closed_confirmed=args.game_closed_confirmed)
    required = (args.original_exe, args.engine_root, args.store_path, args.plugin_dll, args.plugin_sha256)
    if any(not value for value in required) or args.parent_pid <= 0:
        _emit("error", diagnostic=UnityR1EngineAdapter().diagnose(
            ValueError("UNITY_E1_RUNTIME_INPUT_INVALID"), phase="preparation"
        ))
        return 2
    return run_session(args)


if __name__ == "__main__":
    raise SystemExit(main())
