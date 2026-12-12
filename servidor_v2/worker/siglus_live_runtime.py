"""SIGLUS LIVE runtime sidecar: verified OPUS, persistent memory and local IPC."""
from __future__ import annotations

import json
import os
import re
import tempfile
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


def _write_status(root: Path, nonce: str, phase: str, *, warmed: int = 0,
                  requests: int = 0, translated: int = 0, rejected: int = 0,
                  error: str | None = None) -> None:
    if not _valid_nonce(nonce):
        return
    payload = {
        "schema": "ia-siglus-live-runtime-v1",
        "nonce": nonce,
        "phase": phase,
        "time": int(time.time()),
        "warmed": max(0, min(int(warmed), 10000)),
        "requests": max(0, min(int(requests), 1000000)),
        "translated": max(0, min(int(translated), 1000000)),
        "rejected": max(0, min(int(rejected), 1000000)),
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
                    memory_factory, translate_batch, quality) -> None:
    """Load OPUS and a game-scoped cache before accepting native requests.

    The native hook never waits for inference. It serves validated warm-cache
    hits immediately and submits misses to a background IPC thread.
    """
    if os.name != "nt" or not _valid_nonce(nonce):
        raise ValueError("IA_SIGLUS_LIVE_ARGUMENTOS_INVALIDOS")
    _ordinary_directory(cache_root)
    _ordinary_directory(cache_root / "live")
    _ordinary_directory(live_root)
    if live_root.parent != cache_root / "live" or live_root.name != nonce:
        raise ValueError("IA_SIGLUS_LIVE_ROOT_MISMATCH")
    neural = None
    memory = None
    try:
        os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE")
        neural = neural_factory(engine)
        neural.siglus_diagnostics = True

        # Do not load OPUS on the game's startup path. The 25-second
        # prewarm phase has already populated persistent memory; any cache
        # miss is translated on this sidecar thread after the game resumes.
        # Both Japanese and English models therefore remain lazy-loaded here.
        memory = memory_factory(cache_root)
        warmed = write_cache_snapshot(memory, live_root, nonce, quality)
        stats = {"requests": 0, "translated": 0, "rejected": 0}

        def publish(phase: str, error: str | None = None) -> None:
            _write_status(
                live_root, nonce, phase, warmed=warmed,
                requests=stats["requests"], translated=stats["translated"],
                rejected=stats["rejected"], error=error,
            )

        publish("ready")

        def translate_one(source: str) -> str | None:
            stats["requests"] += 1
            try:
                rows = translate_batch(neural, memory, [{"id": 1, "text": source}])
                if not rows or rows[0].get("error"):
                    stats["rejected"] += 1
                    publish("ready")
                    return None
                output = rows[0].get("translated")
                if not isinstance(output, str) or not output or output == source:
                    stats["rejected"] += 1
                    publish("ready")
                    return None
                stats["translated"] += 1
                publish("ready")
                return output
            except Exception:
                stats["rejected"] += 1
                publish("ready")
                return None

        run_named_pipe_client(pipe_name, translate_one, connect_timeout=30.0)
        publish("stopped")
    except Exception:
        # Diagnostics intentionally contain only stable codes, never game text,
        # model paths or raw exception messages.
        error = "IA_SIGLUS_LIVE_WORKER_FAILED"
        if "stats" in locals():
            _write_status(
                live_root, nonce, "failed", warmed=warmed,
                requests=stats["requests"], translated=stats["translated"],
                rejected=stats["rejected"], error=error,
            )
        else:
            _write_status(live_root, nonce, "failed", error=error)
        raise RuntimeError(error) from None
    finally:
        if memory is not None:
            memory.close()
