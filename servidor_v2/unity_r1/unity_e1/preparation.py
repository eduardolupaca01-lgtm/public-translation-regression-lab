"""48-first preparation plus asynchronous on-demand runtime translation."""
from __future__ import annotations

import hashlib
import json
import time
import threading
from dataclasses import dataclass

from .presentation import valid_translation

INITIAL_LIMIT = 48
GATE_SECONDS = 25


def make_plan_id(game_id: str, inventory: dict, model_id: str) -> str:
    canonical = json.dumps({"game": game_id, "model": model_id, "units": [(r["id"], r["context"], r["language"], r["text"]) for r in inventory["units"]]}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class PreparationGate:
    store: object
    game_id: str
    plan_id: str
    model_id: str
    started: float
    max_wait: float = GATE_SECONDS
    skipped: bool = False
    timed_out: bool = False

    @property
    def active(self) -> bool:
        if self.store.is_settled(self.game_id, self.plan_id, self.model_id):
            return False
        if self.skipped or self.timed_out:
            return False
        return True

    def tick(self, now: float | None = None) -> dict:
        progress = self.store.progress(self.game_id, self.plan_id, self.model_id)
        if progress["initial_terminal"] >= progress["initial_total"]:
            self.store.mark_settled(self.game_id, self.plan_id, self.model_id)
        elif (self.started + self.max_wait) <= (time.monotonic() if now is None else now):
            self.timed_out = True
        return {**progress, "gate_active": self.active, "gate_reason": "already-settled" if self.store.is_settled(self.game_id, self.plan_id, self.model_id) else "user-skip" if self.skipped else "timeout" if self.timed_out else "preparing"}

    def play_now(self) -> dict:
        self.skipped = True
        return self.tick()


class TransientOpusError(RuntimeError):
    """Temporary local-worker failure; the durable job may be retried."""


class PreparationSession:
    def __init__(self, store, translator, game_id: str, inventory: dict, model_id: str, *, clock=time.monotonic, max_wait: float = GATE_SECONDS):
        self.store, self.translator = store, translator
        self.game_id, self.model_id = game_id, model_id
        self.plan_id = make_plan_id(game_id, inventory, model_id)
        self.plan = store.create_plan(game_id, self.plan_id, model_id, inventory["units"], INITIAL_LIMIT)
        self.clock = clock
        self.gate = PreparationGate(store, game_id, self.plan_id, model_id, clock(), max_wait)

    def enqueue_runtime_text(self, language: str, source: str) -> dict:
        """Add an unseen string to the same durable queue used by the local OPUS worker."""
        return self.store.enqueue_runtime(self.game_id, self.plan_id, self.model_id, language, source)

    def process_one(self) -> bool:
        job = self.store.claim(self.game_id, self.plan_id, self.model_id)
        if job is None:
            self.gate.tick()
            return False
        try:
            translated = self.translator.translate(job["language"], job["source"])
            if not valid_translation(job["source"], translated):
                self.store.finish(job["id"], job["lease"], None, "quality-rejected")
            else:
                self.store.finish(job["id"], job["lease"], translated)
        except TransientOpusError as exc:
            self.store.retry(job["id"], job["lease"], str(exc).upper().replace(" ", "-")[:96] or "OPUS-RETRY")
        except Exception as exc:
            code = str(exc).upper().replace(" ", "-")[:96] or "WORKER-ERROR"
            self.store.finish(job["id"], job["lease"], None, code)
        self.gate.tick()
        return True

    def drain(self, limit: int = 100000) -> int:
        done = 0
        while done < limit and self.process_one():
            done += 1
        return done

    def progress(self) -> dict:
        return self.gate.tick(self.clock())

    def play_now(self) -> dict:
        return self.gate.play_now()


class BackgroundWorker:
    """Run preparation and observed-text jobs independently of the startup gate."""
    def __init__(self, session: PreparationSession, idle_sleep: float = 0.1):
        self.session = session
        self.idle_sleep = idle_sleep
        self._stop = threading.Event()
        self._thread = None
        self.error = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        def run():
            try:
                while not self._stop.is_set():
                    if not self.session.process_one():
                        self._stop.wait(self.idle_sleep)
            except Exception as exc:
                self.error = type(exc).__name__
        self._thread = threading.Thread(target=run, name="unity-e1-preparation", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 10.0) -> bool:
        self._stop.set()
        if self._thread is None:
            return True
        self._thread.join(timeout)
        return not self._thread.is_alive()

    @property
    def alive(self) -> bool:
        return bool(self._thread and self._thread.is_alive())
