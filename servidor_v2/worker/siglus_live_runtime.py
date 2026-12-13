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
from siglus_live_preparation import prewarm_siglus_scenes, restore_siglus_prelaunch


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
                    game_engine: Path | None = None, cli: Path | None = None,
                    ui_seed_texts: tuple[str, ...] = ()) -> None:
    """Start the live hook immediately, then prewarm scenes in the background.

    Known UI choices are written to the persistent memory before the native
    pipe becomes ready. Original Scene*.pck files are only read; extraction,
    map exports, checkpoints and translation memory stay in the external cache.
    """
    if (os.name != "nt" or not isinstance(pipe_name, str) or
            not pipe_name.startswith("\\\\.\\pipe\\") or not _valid_nonce(nonce)):
        raise ValueError("IA_SIGLUS_LIVE_ARGUMENTOS_INVALIDOS")
    _ordinary_directory(cache_root)
    _ordinary_directory(cache_root / "live")
    _ordinary_directory(live_root)
    if live_root.parent != cache_root / "live" or live_root.name != nonce:
        raise ValueError("IA_SIGLUS_LIVE_ROOT_MISMATCH")
    if (game_engine is None) != (cli is None):
        raise ValueError("IA_SIGLUS_LIVE_PREWARM_ARGUMENTOS_INVALIDOS")
    if game_engine is not None and cli is not None:
        _ordinary_file(game_engine)
        _ordinary_file(cli)

    neural = None
    memory = None
    state_lock = threading.RLock()
    stop_event = threading.Event()
    counters = {
        "requests": 0, "translated": 0, "rejected": 0, "error": None,
        "warmed": 0, "scenes_total": 0, "scenes_done": 0,
        "texts_total": 0, "texts_done": 0, "terminal": False,
    }
    prewarm_thread = None

    def publish(phase: str, error: str | None = None) -> None:
        # Serialize the complete status write, not just the counter snapshot.
        # Otherwise a prewarm callback can capture "ready", lose the race to
        # the pipe shutdown write, and replace the final "stopped" status with
        # stale data after the session has already ended.
        with state_lock:
            if counters["terminal"] and phase not in ("stopped", "failed"):
                return
            if phase in ("stopped", "failed"):
                counters["terminal"] = True
            if error is not None:
                counters["error"] = error
            snapshot = dict(counters)
            _write_status(
                live_root, nonce, phase,
                warmed=snapshot["warmed"],
                requests=snapshot["requests"],
                translated=snapshot["translated"],
                rejected=snapshot["rejected"],
                scenes_total=snapshot["scenes_total"],
                scenes_done=snapshot["scenes_done"],
                texts_total=snapshot["texts_total"],
                texts_done=snapshot["texts_done"],
                error=snapshot["error"],
            )

    try:
        os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE")
        neural = neural_factory(engine)
        neural.siglus_diagnostics = True
        memory = memory_factory(cache_root)

        # Seed the exact screenshot-confirmed UI strings before the game can
        # render its first choice. These are deterministic dictionary entries,
        # not a full-game translation pass in the installer.
        seed_id = 1
        for offset in range(0, len(ui_seed_texts), 6):
            batch = [
                {"id": seed_id + index, "text": source}
                for index, source in enumerate(ui_seed_texts[offset:offset + 6])
            ]
            seed_id += len(batch)
            try:
                results = translate_batch(neural, memory, batch)
                with state_lock:
                    for result in results:
                        if isinstance(result, dict) and result.get("translated"):
                            counters["translated"] += 1
                        else:
                            counters["rejected"] += 1
            except Exception:
                with state_lock:
                    counters["rejected"] += len(batch)
                # A bad seed batch must not prevent the native hook from
                # starting; live capture remains available as a fallback.
                continue

        counters["warmed"] = write_cache_snapshot(memory, live_root, nonce, quality)
        publish("ready")

        def refresh_snapshot() -> int:
            count = write_cache_snapshot(memory, live_root, nonce, quality)
            with state_lock:
                counters["warmed"] = count
            publish("prewarming")
            return count

        def report_preparation(info: dict) -> None:
            with state_lock:
                counters["scenes_total"] = int(info.get("scenes_total", 0))
                counters["scenes_done"] = int(info.get("scenes_done", 0))
                counters["texts_total"] = int(info.get("texts_total", 0))
                counters["texts_done"] = int(info.get("texts_done", 0))
                counters["rejected"] = max(
                    counters["rejected"], int(info.get("rejected", 0))
                )
            phase = "ready" if info.get("phase") == "complete" else "prewarming"
            publish(phase)

        def prepare_scenes() -> None:
            try:
                summary = prewarm_siglus_scenes(
                    cli=cli,
                    game_engine=game_engine,
                    cache_root=cache_root,
                    live_root=live_root,
                    nonce=nonce,
                    memory=memory,
                    neural=neural,
                    translate_batch=translate_batch,
                    quality=quality,
                    stop_event=stop_event,
                    refresh_snapshot=refresh_snapshot,
                    on_progress=report_preparation,
                )
                with state_lock:
                    counters["scenes_total"] = int(summary.get("scenes_total", 0))
                    counters["scenes_done"] = int(summary.get("scenes_done", 0))
                    counters["texts_total"] = int(summary.get("texts_total", 0))
                    counters["texts_done"] = int(summary.get("texts_total", 0))
                    counters["rejected"] = max(
                        counters["rejected"], int(summary.get("rejected", 0))
                    )
                publish("ready" if summary.get("complete") else "prewarming")
            except Exception:
                publish("ready", "IA_SIGLUS_LIVE_PREWARM_FAILED")

        if game_engine is not None and cli is not None:
            prewarm_thread = threading.Thread(
                target=prepare_scenes, name="SIGLUS-Scene-Prewarm", daemon=True
            )
            prewarm_thread.start()

        def translate_one(source: str) -> str | None:
            with state_lock:
                counters["requests"] += 1
            try:
                rows = translate_batch(neural, memory, [{"id": 1, "text": source}])
            except Exception:
                with state_lock:
                    counters["rejected"] += 1
                publish("prewarming" if prewarm_thread and prewarm_thread.is_alive() else "ready",
                        "IA_SIGLUS_LIVE_TRANSLATION_FAILED")
                return None
            if not rows or rows[0].get("error"):
                with state_lock:
                    counters["rejected"] += 1
                publish("prewarming" if prewarm_thread and prewarm_thread.is_alive() else "ready",
                        "IA_SIGLUS_LIVE_TRANSLATION_REJECTED")
                return None
            output = rows[0].get("translated")
            if not isinstance(output, str) or not output or output == source:
                with state_lock:
                    counters["rejected"] += 1
                publish("prewarming" if prewarm_thread and prewarm_thread.is_alive() else "ready",
                        "IA_SIGLUS_LIVE_TRANSLATION_REJECTED")
                return None
            with state_lock:
                counters["translated"] += 1
                counters["error"] = None
            publish("prewarming" if prewarm_thread and prewarm_thread.is_alive() else "ready")
            return output

        run_named_pipe_client(pipe_name, translate_one, connect_timeout=30.0)
        publish("stopped")
    except Exception:
        publish("failed", "IA_SIGLUS_LIVE_WORKER_FAILED")
        raise RuntimeError("IA_SIGLUS_LIVE_WORKER_FAILED") from None
    finally:
        stop_event.set()
        if prewarm_thread is not None:
            prewarm_thread.join(timeout=30)
        if memory is not None and (prewarm_thread is None or not prewarm_thread.is_alive()):
            memory.close()

def run_siglus_prelaunch(*, cache_root, engine, game_engine, cli, patch_root,
                          neural_factory, memory_factory, translate_batch,
                          quality, on_progress=None):
    """Translate SELBTN text-map entries and patch Scene*.pck before launch.

    This is invoked by SIGLUS IA.exe before creating the game process. The
    installer never translates or modifies game resources; the IA runtime
    creates reversible Scene*.pck backups and applies its own local output.
    """
    cache_root = Path(cache_root)
    game_engine = Path(game_engine)
    cli = Path(cli)
    patch_root = Path(patch_root)
    if (not _ordinary_directory(cache_root) or
            not _ordinary_file(game_engine) or
            not _ordinary_file(cli)):
        raise ValueError("IA_SIGLUS_PRELAUNCH_INPUT_INVALID")
    patch_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not _ordinary_directory(patch_root):
        raise ValueError("IA_SIGLUS_PRELAUNCH_PATCH_ROOT_INVALID")
    restore_siglus_prelaunch(
        patch_root=patch_root, game_root=game_engine.parent
    )

    live_root = cache_root / "live-prelaunch"
    live_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not _ordinary_directory(live_root):
        raise ValueError("IA_SIGLUS_PRELAUNCH_CACHE_INVALID")

    os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE")
    memory = memory_factory(cache_root)
    neural = None
    stop_event = threading.Event()
    try:
        neural = neural_factory(engine)

        def report(progress):
            if on_progress:
                on_progress(progress)

        summary = prewarm_siglus_scenes(
            cli=cli,
            game_engine=game_engine,
            cache_root=cache_root,
            live_root=live_root,
            nonce="0123456789abcdef0123456789abcdef",
            memory=memory,
            neural=neural,
            translate_batch=translate_batch,
            quality=quality,
            stop_event=stop_event,
            refresh_snapshot=lambda: 0,
            on_progress=report,
            only_kinds={3},
            patch_scene_pcks=True,
            patch_root=patch_root,
        )
        required_source_options = {
            "Use something she likes",
            "Use something she dislikes",
        }
        choice_sources_found = set(summary.get("choice_sources_found", []))
        if not required_source_options.issubset(choice_sources_found):
            raise RuntimeError("IA_SIGLUS_PRELAUNCH_SELBTN_SOURCE_NOT_EXTRACTED")
        texts_total = int(summary.get("texts_total", 0))
        texts_translated = int(summary.get("texts_translated", 0))
        rejected = int(summary.get("rejected", 0))
        if rejected > 0 or texts_translated != texts_total:
            raise RuntimeError("IA_SIGLUS_PRELAUNCH_TYPE3_TRANSLATION_INCOMPLETE")
        required_options = {
            "Usa algo que le guste",
            "Usa algo que no le guste",
        }
        patched_texts = set(summary.get("patched_texts", []))
        if (not summary.get("complete") or
                int(summary.get("patched_scenes", 0)) < 1 or
                int(summary.get("patched_strings", 0)) < 2 or
                not required_options.issubset(patched_texts)):
            raise RuntimeError("IA_SIGLUS_PRELAUNCH_OPTIONS_NOT_PATCHED")
        return summary
    except Exception:
        restore_siglus_prelaunch(
            patch_root=patch_root, game_root=game_engine.parent
        )
        raise
    finally:
        close_memory = getattr(memory, "close", None)
        if callable(close_memory):
            close_memory()
        close_neural = getattr(neural, "close", None)
        if callable(close_neural):
            close_neural()

