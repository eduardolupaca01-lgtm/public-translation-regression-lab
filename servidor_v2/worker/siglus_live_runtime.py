"""SIGLUS LIVE runtime sidecar: shared OPUS, persistent memory and on-demand UI translation."""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path

from siglus_live_preparation import prewarm_siglus_scenes
from siglus_live_protocol import run_named_pipe_client, write_cache_snapshot


def _valid_nonce(value: str) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value) is not None


def _ordinary_directory(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        raise ValueError("IA_SIGLUS_LIVE_ROOT_INVALIDO")
    if getattr(path.stat(), "st_file_attributes", 0) & 0x400:
        raise ValueError("IA_SIGLUS_LIVE_ROOT_REPARSE_POINT")


def _ordinary_file(path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise ValueError("IA_SIGLUS_LIVE_FILE_INVALIDO")
    if getattr(path.stat(), "st_file_attributes", 0) & 0x400:
        raise ValueError("IA_SIGLUS_LIVE_FILE_REPARSE_POINT")


def _write_status(root: Path, nonce: str, phase: str, *, warmed: int = 0,
                  requests: int = 0, translated: int = 0, rejected: int = 0,
                  scenes_total: int = 0, scenes_done: int = 0,
                  texts_total: int = 0, texts_done: int = 0,
                  error: str | None = None) -> None:
    if not _valid_nonce(nonce):
        return
    payload = {
        "schema": "ia-siglus-live-runtime-v2",
        "nonce": nonce,
        "phase": phase,
        "time": int(time.time()),
        "warmed": max(0, min(int(warmed), 250000)),
        "requests": max(0, min(int(requests), 1000000)),
        "translated": max(0, min(int(translated), 1000000)),
        "rejected": max(0, min(int(rejected), 1000000)),
        "scenes_total": max(0, min(int(scenes_total), 10000)),
        "scenes_done": max(0, min(int(scenes_done), 10000)),
        "texts_total": max(0, min(int(texts_total), 1000000)),
        "texts_done": max(0, min(int(texts_done), 1000000)),
        "error": error if isinstance(error, str) and re.fullmatch(r"IA_[A-Z0-9_]{1,80}", error) else None,
    }
    target = root / "status.json"
    if target.is_symlink():
        return
    raw = (json.dumps(payload, ensure_ascii=True, separators=(",", ":")) + "\n").encode("ascii")
    fd, temporary = tempfile.mkstemp(prefix=".status-", dir=root)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def run_siglus_live(*, pipe_name: str, cache_root: Path, live_root: Path,
                    nonce: str, engine: Path, neural_factory,
                    memory_factory, translate_batch, quality,
                    cli: Path | None = None, game_engine: Path | None = None,
                    legacy_cache_schema: str = "",
                    legacy_excluded_sources=()) -> None:
    """Serve visible text immediately and prewarm scene choices in the background.

    Scene*.pck files are read only. Their type-3 choices and the two confirmed
    SELBTN labels are extracted into cache maps and translated through the same
    OPUS instance and SQLite memory as dialogue and renderer-captured UI text.
    Live requests take priority between background batches. No prelaunch wait,
    Scene*.pck patch, or selection-index change is performed.
    """
    if (os.name != "nt" or not isinstance(pipe_name, str) or
            not pipe_name.startswith("\\\\.\\pipe\\") or not _valid_nonce(nonce)):
        raise ValueError("IA_SIGLUS_LIVE_ARGUMENTOS_INVALIDOS")
    _ordinary_directory(cache_root)
    _ordinary_directory(cache_root / "live")
    _ordinary_directory(live_root)
    if live_root.parent != cache_root / "live" or live_root.name != nonce:
        raise ValueError("IA_SIGLUS_LIVE_ROOT_MISMATCH")
    if (cli is None) != (game_engine is None):
        raise ValueError("IA_SIGLUS_LIVE_PREWARM_ARGUMENTOS_INVALIDOS")
    if cli is not None:
        if not isinstance(cli, Path):
            cli = Path(cli)
        if not isinstance(game_engine, Path):
            game_engine = Path(game_engine)
        _ordinary_file(cli)
        _ordinary_file(game_engine)

    os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE")
    state_lock = threading.RLock()
    inference_lock = threading.Lock()
    live_waiting = threading.Event()
    stop_event = threading.Event()
    counters = {
        "requests": 0, "translated": 0, "rejected": 0,
        "error": None, "warmed": 0, "terminal": False,
        "scenes_total": 0, "scenes_done": 0,
        "texts_total": 0, "texts_done": 0,
    }
    memory = None
    neural = None
    prewarm_thread = None
    failure = False

    def publish(phase: str, error: str | None = None) -> None:
        with state_lock:
            if counters["terminal"] and phase not in ("stopped", "failed"):
                return
            if phase in ("stopped", "failed"):
                counters["terminal"] = True
            if error is not None:
                counters["error"] = error
            _write_status(
                live_root, nonce, phase,
                warmed=counters["warmed"],
                requests=counters["requests"],
                translated=counters["translated"],
                rejected=counters["rejected"],
                scenes_total=counters["scenes_total"],
                scenes_done=counters["scenes_done"],
                texts_total=counters["texts_total"],
                texts_done=counters["texts_done"],
                error=counters["error"],
            )

    def refresh_snapshot() -> int:
        if memory is None:
            return 0
        # Snapshot serialization touches the same persistent memory as live
        # requests. Yield to visible renderer text before starting a background
        # snapshot, and re-check after taking the shared inference lock.
        while not stop_event.is_set():
            if live_waiting.is_set():
                stop_event.wait(0.005)
                continue
            if not inference_lock.acquire(timeout=0.1):
                continue
            try:
                if live_waiting.is_set():
                    continue
                warmed = write_cache_snapshot(
                    memory, live_root, nonce, quality,
                    legacy_cache_schema=legacy_cache_schema,
                    legacy_excluded_sources=legacy_excluded_sources,
                )
                with state_lock:
                    counters["warmed"] = warmed
                return warmed
            finally:
                inference_lock.release()
        with state_lock:
            return counters["warmed"]

    def translate_live(source: str) -> str | None:
        with state_lock:
            counters["requests"] += 1
        live_waiting.set()
        try:
            with inference_lock:
                rows = translate_batch(neural, memory, [{"id": 1, "text": source}])
        except Exception:
            with state_lock:
                counters["rejected"] += 1
            publish("ready", "IA_SIGLUS_LIVE_TRANSLATION_FAILED")
            return None
        finally:
            live_waiting.clear()
        if not rows or not isinstance(rows[0], dict) or rows[0].get("error"):
            with state_lock:
                counters["rejected"] += 1
            publish("ready", "IA_SIGLUS_LIVE_TRANSLATION_REJECTED")
            return None
        output = rows[0].get("translated")
        if not isinstance(output, str) or not output or output == source:
            with state_lock:
                counters["rejected"] += 1
            publish("ready", "IA_SIGLUS_LIVE_TRANSLATION_REJECTED")
            return None
        with state_lock:
            counters["translated"] += 1
            counters["error"] = None
        publish("ready")
        return output

    def translate_prewarm(_neural, _memory, items):
        # A background batch is bounded; visible renderer requests win before
        # the next batch and never wait for the whole scene inventory.
        while not stop_event.is_set():
            if live_waiting.is_set():
                stop_event.wait(0.005)
                continue
            if not inference_lock.acquire(timeout=0.1):
                continue
            try:
                if live_waiting.is_set():
                    continue
                return translate_batch(neural, memory, items)
            finally:
                inference_lock.release()
        return [
            {"id": item.get("id"), "error": "IA_SIGLUS_LIVE_PREWARM_CANCELLED"}
            for item in items
        ]

    def on_prewarm_progress(info: dict) -> None:
        if stop_event.is_set() or not isinstance(info, dict):
            return
        with state_lock:
            for key in ("scenes_total", "scenes_done", "texts_total", "texts_done"):
                value = info.get(key)
                if isinstance(value, int) and not isinstance(value, bool):
                    counters[key] = max(0, value)
            if info.get("phase") == "complete":
                counters["error"] = None
        phase = info.get("phase")
        publish("ready" if phase in ("complete", "partial") else "prewarming",
                "IA_SIGLUS_LIVE_PREWARM_PARTIAL" if phase == "partial" else None)

    def run_prewarm() -> None:
        try:
            summary = prewarm_siglus_scenes(
                cli=cli,
                game_engine=game_engine,
                cache_root=cache_root,
                live_root=live_root,
                nonce=nonce,
                memory=memory,
                neural=neural,
                translate_batch=translate_prewarm,
                quality=quality,
                stop_event=stop_event,
                refresh_snapshot=refresh_snapshot,
                on_progress=on_prewarm_progress,
                only_kinds={3},
                patch_scene_pcks=False,
            )
            with state_lock:
                counters["scenes_total"] = int(summary.get("scenes_total", counters["scenes_total"]))
                counters["scenes_done"] = int(summary.get("scenes_done", counters["scenes_done"]))
                counters["texts_total"] = int(summary.get("texts_total", counters["texts_total"]))
                counters["texts_done"] = max(
                    counters["texts_done"],
                    int(summary.get("texts_translated", 0)) + int(summary.get("rejected", 0)),
                )
                counters["error"] = None if summary.get("complete") else "IA_SIGLUS_LIVE_PREWARM_PARTIAL"
            if not stop_event.is_set():
                publish("ready")
        except Exception:
            if not stop_event.is_set():
                publish("ready", "IA_SIGLUS_LIVE_PREWARM_FAILED")

    try:
        neural = neural_factory(engine)
        neural.siglus_diagnostics = True
        memory = memory_factory(cache_root)
        counters["warmed"] = refresh_snapshot()
        publish("ready")
        if cli is not None and game_engine is not None:
            prewarm_thread = threading.Thread(
                target=run_prewarm, name="siglus-scene-prewarm", daemon=True
            )
            prewarm_thread.start()

        # The worker starts accepting live requests immediately. The game-side
        # queue buffers them while this process loads OPUS and opens the pipe.
        run_named_pipe_client(pipe_name, translate_live, connect_timeout=30.0)
    except Exception:
        failure = True
        publish("failed", "IA_SIGLUS_LIVE_WORKER_FAILED")
    finally:
        stop_event.set()
        if prewarm_thread is not None:
            prewarm_thread.join(timeout=30.0)
        prewarm_alive = prewarm_thread is not None and prewarm_thread.is_alive()
        # Never close a shared SQLite/model object while a prewarm thread still
        # owns it. The daemon worker process exits with the game-side pipe.
        if not prewarm_alive:
            if memory is not None:
                close_memory = getattr(memory, "close", None)
                if callable(close_memory):
                    try:
                        close_memory()
                    except Exception:
                        pass
            if neural is not None:
                close_neural = getattr(neural, "close", None)
                if callable(close_neural):
                    try:
                        close_neural()
                    except Exception:
                        pass
    if failure:
        raise RuntimeError("IA_SIGLUS_LIVE_WORKER_FAILED") from None
    publish("stopped")
