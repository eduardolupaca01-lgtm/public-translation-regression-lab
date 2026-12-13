"""SIGLUS LIVE runtime sidecar: verified OPUS, persistent memory and local IPC."""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path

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
        "schema": "ia-siglus-live-runtime-v1",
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
                    legacy_cache_schema: str = "",
                    legacy_excluded_sources=()) -> None:
    """Translate every live-captured SIGLUS string through one on-demand OPUS path.

    Dialogues, names, backlog and UI text exposed by the renderer use the same
    pipe, model, quality gate and persistent memory. SELBTN records that the
    renderer does not expose are prepared by the separate reversible prelaunch
    step; this sidecar keeps the live text path FIFO and on demand.
    """
    if (os.name != "nt" or not isinstance(pipe_name, str) or
            not pipe_name.startswith("\\\\.\\pipe\\") or not _valid_nonce(nonce)):
        raise ValueError("IA_SIGLUS_LIVE_ARGUMENTOS_INVALIDOS")
    _ordinary_directory(cache_root)
    _ordinary_directory(cache_root / "live")
    _ordinary_directory(live_root)
    if live_root.parent != cache_root / "live" or live_root.name != nonce:
        raise ValueError("IA_SIGLUS_LIVE_ROOT_MISMATCH")

    os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE")
    state_lock = threading.RLock()
    counters = {"requests": 0, "translated": 0, "rejected": 0,
                "error": None, "warmed": 0, "terminal": False}
    memory = None
    neural = None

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
                error=counters["error"],
            )

    try:
        neural = neural_factory(engine)
        neural.siglus_diagnostics = True
        memory = memory_factory(cache_root)
        counters["warmed"] = write_cache_snapshot(
            memory, live_root, nonce, quality,
            legacy_cache_schema=legacy_cache_schema,
            legacy_excluded_sources=legacy_excluded_sources,
        )
        publish("ready")

        def translate_one(source: str) -> str | None:
            with state_lock:
                counters["requests"] += 1
            try:
                rows = translate_batch(neural, memory, [{"id": 1, "text": source}])
            except Exception:
                with state_lock:
                    counters["rejected"] += 1
                publish("ready", "IA_SIGLUS_LIVE_TRANSLATION_FAILED")
                return None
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

        run_named_pipe_client(pipe_name, translate_one, connect_timeout=30.0)
        publish("stopped")
    except Exception:
        publish("failed", "IA_SIGLUS_LIVE_WORKER_FAILED")
        raise RuntimeError("IA_SIGLUS_LIVE_WORKER_FAILED") from None
    finally:
        if memory is not None:
            close_memory = getattr(memory, "close", None)
            if callable(close_memory):
                close_memory()
        if neural is not None:
            close_neural = getattr(neural, "close", None)
            if callable(close_neural):
                close_neural()
