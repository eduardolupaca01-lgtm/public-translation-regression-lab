"""Durable E1 preparation and runtime-translation queue."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import threading
from functools import wraps
from pathlib import Path

MAX_RUNTIME_PENDING = 2048
MAX_RUNTIME_TEXT_CHARS = 100000


def _synchronized(method):
    @wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


class TranslationStore:
    def __init__(self, path: str | Path):
        self._lock = threading.RLock()
        self.path = Path(path)
        self._closed = False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), timeout=30, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY, game_id TEXT NOT NULL, plan_id TEXT NOT NULL, model_id TEXT NOT NULL,
          line_id TEXT NOT NULL, context TEXT NOT NULL, language TEXT NOT NULL, source TEXT NOT NULL,
          state TEXT NOT NULL CHECK(state IN ('pending','running','done','rejected')),
          priority INTEGER NOT NULL CHECK(priority IN (0,2)), translation TEXT, error TEXT,
          attempts INTEGER NOT NULL DEFAULT 0, lease TEXT, created REAL NOT NULL, updated REAL NOT NULL,
          runtime INTEGER NOT NULL DEFAULT 0 CHECK(runtime IN (0,1)),
          retry_after REAL NOT NULL DEFAULT 0,
          UNIQUE(game_id, plan_id, model_id, line_id, context, language, source)
        );
        CREATE INDEX IF NOT EXISTS jobs_claim ON jobs(game_id, plan_id, model_id, state, priority, created);
        CREATE TABLE IF NOT EXISTS plans (
          game_id TEXT NOT NULL, plan_id TEXT NOT NULL, model_id TEXT NOT NULL,
          initial_total INTEGER NOT NULL, total INTEGER NOT NULL, settled INTEGER NOT NULL DEFAULT 0,
          settled_at REAL, created REAL NOT NULL, PRIMARY KEY(game_id, plan_id, model_id)
        );
        """)
        # Upgrade existing E1 databases without discarding saved translations.
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(jobs)")}
        if "runtime" not in columns:
            self.db.execute("ALTER TABLE jobs ADD COLUMN runtime INTEGER NOT NULL DEFAULT 0 CHECK(runtime IN (0,1))")
        if "retry_after" not in columns:
            self.db.execute("ALTER TABLE jobs ADD COLUMN retry_after REAL NOT NULL DEFAULT 0")
        self.db.execute(
            "CREATE INDEX IF NOT EXISTS jobs_claim_runtime "
            "ON jobs(game_id,plan_id,model_id,state,runtime,priority,retry_after,created)"
        )
        # A process exit leaves no valid worker lease; pending rows are safe to retry.
        self.db.execute("UPDATE jobs SET state='pending', lease=NULL, retry_after=0, updated=? WHERE state='running'", (time.time(),))

    @staticmethod
    def job_id(game_id: str, plan_id: str, model_id: str, line: dict) -> str:
        payload = json.dumps([game_id, plan_id, model_id, line["id"], line["context"], line["language"], line["text"]], ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @_synchronized
    def create_plan(self, game_id: str, plan_id: str, model_id: str, units: list[dict], initial_limit: int = 48) -> dict:
        if not game_id or not plan_id or not model_id or initial_limit < 1:
            raise ValueError("UNITY_E1_PLAN_ARGUMENTS_INVALID")
        ordered = sorted(units, key=lambda r: (r.get("priority", 1), r.get("source_path", "").casefold(), r["context"], r["id"]))
        initial_ids = {self.job_id(game_id, plan_id, model_id, row) for row in ordered[:initial_limit]}
        now = time.time()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute("INSERT OR IGNORE INTO plans(game_id,plan_id,model_id,initial_total,total,created) VALUES(?,?,?,?,?,?)", (game_id, plan_id, model_id, len(initial_ids), len(ordered), now))
            for row in ordered:
                jid = self.job_id(game_id, plan_id, model_id, row)
                priority = 0 if jid in initial_ids else 2
                self.db.execute("""INSERT OR IGNORE INTO jobs
                (id,game_id,plan_id,model_id,line_id,context,language,source,state,priority,created,updated)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", (jid, game_id, plan_id, model_id, row["id"], row["context"], row["language"], row["text"], "pending", priority, now, now))
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return {"game_id": game_id, "plan_id": plan_id, "model_id": model_id, "total": len(ordered), "initial_total": len(initial_ids), "initial_ids": initial_ids}

    @_synchronized
    def enqueue_runtime(self, game_id: str, plan_id: str, model_id: str, language: str, source: str) -> dict:
        """Queue an unseen UI string for the same local OPUS worker, idempotently."""
        if not game_id or not plan_id or not model_id or language not in {"en", "ja"}:
            raise ValueError("UNITY_E1_RUNTIME_INPUT_INVALID")
        if not isinstance(source, str) or not source.strip() or len(source) > MAX_RUNTIME_TEXT_CHARS or "\0" in source:
            raise ValueError("UNITY_E1_RUNTIME_TEXT_INVALID")
        if not any(char.isalpha() for char in source):
            return {"accepted": False, "queued": False, "state": "ignored"}
        context = "runtime"
        line_id = hashlib.sha256((language + "\0" + source).encode("utf-8")).hexdigest()
        line = {"id": line_id, "context": context, "language": language, "text": source}
        jid = self.job_id(game_id, plan_id, model_id, line)
        now = time.time()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            plan = self.db.execute(
                "SELECT total FROM plans WHERE game_id=? AND plan_id=? AND model_id=?",
                (game_id, plan_id, model_id)
            ).fetchone()
            if plan is None:
                raise ValueError("UNITY_E1_RUNTIME_PLAN_NOT_FOUND")

            existing = self.db.execute("SELECT state,error FROM jobs WHERE id=?", (jid,)).fetchone()
            if existing is not None:
                if existing["state"] == "rejected" and str(existing["error"] or "").startswith("OPUS_LOCAL_TEMPORARY_FAILURE"):
                    self.db.execute(
                        "UPDATE jobs SET state='pending',attempts=0,error=NULL,lease=NULL,retry_after=0,updated=? WHERE id=?",
                        (now, jid)
                    )
                    self.db.execute("COMMIT")
                    return {"accepted": True, "queued": True, "state": "pending", "job_id": jid}
                accepted = existing["state"] in {"pending", "running", "done"}
                self.db.execute("COMMIT")
                return {"accepted": accepted, "queued": False, "state": existing["state"], "job_id": jid}

            # If the inventory already has this source pending, let that job finish
            # before creating a duplicate runtime request.
            prepared_pending = self.db.execute(
                """SELECT 1 FROM jobs WHERE game_id=? AND plan_id=? AND model_id=?
                   AND language=? AND source=? AND runtime=0 AND state IN ('pending','running') LIMIT 1""",
                (game_id, plan_id, model_id, language, source)
            ).fetchone()
            if prepared_pending:
                self.db.execute("COMMIT")
                return {"accepted": True, "queued": False, "state": "pending", "job_id": jid}

            prepared_done = self.db.execute(
                """SELECT DISTINCT translation FROM jobs WHERE game_id=? AND plan_id=? AND model_id=?
                   AND language=? AND source=? AND runtime=0 AND state='done'""",
                (game_id, plan_id, model_id, language, source)
            ).fetchall()
            if len(prepared_done) == 1:
                self.db.execute("COMMIT")
                return {"accepted": True, "queued": False, "state": "done", "job_id": jid}

            pending_count = self.db.execute(
                """SELECT count(*) FROM jobs WHERE game_id=? AND plan_id=? AND model_id=?
                   AND runtime=1 AND state IN ('pending','running')""",
                (game_id, plan_id, model_id)
            ).fetchone()[0]
            if pending_count >= MAX_RUNTIME_PENDING:
                self.db.execute("COMMIT")
                return {"accepted": False, "queued": False, "state": "queue-full"}

            cursor = self.db.execute(
                """INSERT OR IGNORE INTO jobs
                (id,game_id,plan_id,model_id,line_id,context,language,source,state,priority,runtime,retry_after,created,updated)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (jid, game_id, plan_id, model_id, line_id, context, language, source,
                 "pending", 2, 1, 0, now, now)
            )
            if cursor.rowcount == 1:
                self.db.execute(
                    "UPDATE plans SET total=total+1 WHERE game_id=? AND plan_id=? AND model_id=?",
                    (game_id, plan_id, model_id)
                )
            self.db.execute("COMMIT")
            return {"accepted": True, "queued": cursor.rowcount == 1, "state": "pending", "job_id": jid}
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    @_synchronized
    def claim(self, game_id: str, plan_id: str, model_id: str) -> dict | None:
        now = time.time()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute(
                """SELECT * FROM jobs WHERE game_id=? AND plan_id=? AND model_id=?
                   AND state='pending' AND retry_after<=?
                   ORDER BY runtime DESC,priority,created,id LIMIT 1""",
                (game_id, plan_id, model_id, now)
            ).fetchone()
            if row is None:
                self.db.execute("COMMIT")
                return None
            lease = hashlib.sha256(f"{row['id']}:{now}:{time.time_ns()}".encode()).hexdigest()
            self.db.execute("UPDATE jobs SET state='running',lease=?,attempts=attempts+1,updated=? WHERE id=? AND state='pending'", (lease, now, row["id"]))
            claimed = dict(row)
            claimed["lease"] = lease
            self.db.execute("COMMIT")
            return claimed
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    @_synchronized
    def finish(self, job_id: str, lease: str, translation: str | None, error: str | None = None) -> bool:
        state = "done" if translation is not None else "rejected"
        now = time.time()
        cur = self.db.execute(
            "UPDATE jobs SET state=?,translation=?,error=?,lease=NULL,retry_after=0,updated=? WHERE id=? AND state='running' AND lease=?",
            (state, translation, error, now, job_id, lease)
        )
        return cur.rowcount == 1

    @_synchronized
    def retry(self, job_id: str, lease: str, error: str, max_attempts: int = 3) -> bool:
        now = time.time()
        row = self.db.execute("SELECT attempts FROM jobs WHERE id=? AND state='running' AND lease=?", (job_id, lease)).fetchone()
        if row is None:
            return False
        state = "pending" if row["attempts"] < max_attempts else "rejected"
        delay = min(2 ** max(row["attempts"] - 1, 0), 8) if state == "pending" else 0
        cur = self.db.execute(
            "UPDATE jobs SET state=?,error=?,lease=NULL,retry_after=?,updated=? WHERE id=? AND state='running' AND lease=?",
            (state, error[:96], now + delay, now, job_id, lease)
        )
        return cur.rowcount == 1

    @_synchronized
    def lookup_prepared(self, game_id: str, plan_id: str, model_id: str, line_id: str, context: str, language: str, source: str) -> str | None:
        row = self.db.execute("SELECT translation FROM jobs WHERE game_id=? AND plan_id=? AND model_id=? AND line_id=? AND context=? AND language=? AND source=? AND state='done'", (game_id, plan_id, model_id, line_id, context, language, source)).fetchone()
        return row["translation"] if row else None

    @_synchronized
    def lookup_prepared_text(self, game_id: str, plan_id: str, model_id: str, language: str, source: str) -> str | None:
        runtime_rows = self.db.execute(
            """SELECT DISTINCT translation FROM jobs WHERE game_id=? AND plan_id=? AND model_id=?
               AND language=? AND source=? AND runtime=1 AND state='done'""",
            (game_id, plan_id, model_id, language, source)
        ).fetchall()
        if len(runtime_rows) == 1:
            return runtime_rows[0]["translation"]
        if len(runtime_rows) > 1:
            return None
        rows = self.db.execute(
            "SELECT DISTINCT translation FROM jobs WHERE game_id=? AND plan_id=? AND model_id=? AND language=? AND source=? AND state='done'",
            (game_id, plan_id, model_id, language, source)
        ).fetchall()
        # If the same source has context-dependent translations, fail closed.
        return rows[0]["translation"] if len(rows) == 1 else None

    @_synchronized
    def progress(self, game_id: str, plan_id: str, model_id: str) -> dict:
        counts = {r["state"]: r["n"] for r in self.db.execute("SELECT state,count(*) n FROM jobs WHERE game_id=? AND plan_id=? AND model_id=? GROUP BY state", (game_id, plan_id, model_id))}
        initial = {r["state"]: r["n"] for r in self.db.execute("SELECT state,count(*) n FROM jobs WHERE game_id=? AND plan_id=? AND model_id=? AND priority=0 GROUP BY state", (game_id, plan_id, model_id))}
        return {"total": sum(counts.values()), "done": counts.get("done", 0), "pending": counts.get("pending", 0), "running": counts.get("running", 0), "rejected": counts.get("rejected", 0), "initial_total": sum(initial.values()), "initial_done": initial.get("done", 0), "initial_rejected": initial.get("rejected", 0), "initial_terminal": initial.get("done", 0) + initial.get("rejected", 0)}

    @_synchronized
    def mark_settled(self, game_id: str, plan_id: str, model_id: str) -> None:
        self.db.execute("UPDATE plans SET settled=1,settled_at=? WHERE game_id=? AND plan_id=? AND model_id=?", (time.time(), game_id, plan_id, model_id))

    @_synchronized
    def is_settled(self, game_id: str, plan_id: str, model_id: str) -> bool:
        row = self.db.execute("SELECT settled FROM plans WHERE game_id=? AND plan_id=? AND model_id=?", (game_id, plan_id, model_id)).fetchone()
        return bool(row and row["settled"])

    @_synchronized
    def close(self) -> None:
        if self._closed:
            return
        self.db.close()
        self._closed = True
