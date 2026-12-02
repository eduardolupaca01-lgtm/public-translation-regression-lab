"""Unity R52 static preparation queue and persistent startup gate.

This module only prepares text extracted by the bounded R40/R51 readers.
It does not request translation when a game control becomes visible.
The existing R8/R5 worker consumes the persistent R2 SQLite queue.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import secrets
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
R2_DIR = HERE.parent / "r2"
if str(R2_DIR) not in sys.path:
    sys.path.insert(0, str(R2_DIR))

from unity_pipeline import Queue, controls
from segmented_queue import count_context

SCHEMA = "ia-unity-r52-preparation-plan-v1"
PROGRESS_SCHEMA = "ia-unity-r52-progress-v1"
SETTLED_SCHEMA = "ia-unity-r52-initial-settled-v1"
INITIAL_LIMIT = 48
GATE_SECONDS = 25
MAX_CANDIDATES = 100000
SHA256 = re.compile(r"^[0-9a-f]{64}$")
KANA = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff]")
LANGUAGE_MARKUP = re.compile(
    r"<[^<>\r\n]+>|\{[^{}\r\n]+\}|%(?:\d+\$)?[sdif]|\[[A-Za-z0-9 _-]{1,32}\]"
)
SPANISH_STRONG = frozenset({
    "abrir", "ahora", "anterior", "ayuda", "batalla", "cargar", "comprar",
    "continuar", "dialogo", "diálogo", "equipo", "guardar", "hablar",
    "habilidad", "habilidades", "iniciar", "inventario", "juego", "jugar",
    "misión", "misiones", "objeto", "objetos", "opciones", "partida",
    "personaje", "personajes", "puerta", "salir", "siguiente", "tienda",
    "volver", "vender",
})
SPANISH_COMMON = frozenset({
    "al", "con", "de", "del", "el", "ella", "en", "es", "la", "las",
    "lo", "los", "para", "por", "que", "se", "si", "su", "una", "uno",
    "y",
})

ENGLISH_STRONG = frozenset({
    "attack", "back", "buy", "cancel", "choose", "close", "confirm",
    "continue", "credits", "defend", "door", "equip", "exit", "fight",
    "game", "go", "gold", "hello", "health", "help", "inventory", "items",
    "journal", "key", "level", "load", "mana", "map", "menu", "mission",
    "missions", "new", "next", "open", "options", "pause", "play", "press",
    "previous", "purchase", "quest", "quit", "resume", "return", "save",
    "select", "sell", "settings", "shop", "skill", "skills", "start", "stop",
    "talk", "title", "trade", "unequip", "use", "welcome", "yes",
})
ENGLISH_COMMON = frozenset({
    "a", "after", "all", "am", "an", "and", "are", "as", "at", "be", "been",
    "before", "but", "by", "can", "could", "did", "do", "does", "for", "from",
    "had", "has", "have", "he", "her", "here", "him", "his", "how", "i", "if",
    "in", "into", "is", "it", "its", "me", "my", "of", "on", "or", "our",
    "out", "please", "she", "so", "that", "the", "their", "them", "then",
    "there", "they", "this", "those", "to", "up", "us", "was", "we", "were",
    "what", "when", "where", "which", "who", "will", "with", "you", "your",
})
OTHER_LANGUAGE_COMMON = frozenset({
    "bonjour", "merci", "salut", "avec", "dans", "des", "du", "est", "les",
    "pour", "vous", "je", "nous", "une", "un", "mais",
    "ciao", "grazie", "sono", "per", "non", "il", "lo", "gli", "che",
    "ola", "olá", "obrigado", "obrigada", "voce", "você", "nao", "não",
    "muito", "bem", "esta", "está", "com",
    "danke", "bitte", "nicht", "und", "ist", "der", "die", "das", "ein",
    "eine", "mit", "für", "ich", "spiel",
    "hallo", "het", "een", "van", "zijn",
})


def _canonical(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _is_link(path):
    try:
        checker = getattr(path, "is_junction", None)
        if checker is not None:
            return path.is_symlink() or bool(checker())
        return path.is_symlink()
    except OSError:
        return True


def sidecar_directory(game_root, create=True):
    """Return the same owned cache directory used by the R2 queue."""
    root = Path(game_root).expanduser()
    if _is_link(root):
        raise ValueError("UNITY_R52_LINKED_GAME_ROOT")
    try:
        root = root.resolve(strict=True)
    except OSError:
        raise ValueError("UNITY_R52_GAME_ROOT_UNAVAILABLE") from None
    if not root.is_dir() or _is_link(root):
        raise ValueError("UNITY_R52_GAME_ROOT_INVALID")
    current = root
    for name in ("IA Traductora", ".local", "Unity"):
        current = current / name
        if _is_link(current):
            raise ValueError("UNITY_R52_LINKED_SIDECAR")
        if current.exists():
            if not current.is_dir():
                raise ValueError("UNITY_R52_SIDECAR_NOT_DIRECTORY")
        elif create:
            current.mkdir()
        else:
            return current
    return current


def _atomic_json(path, value):
    path = Path(path)
    if not path.parent.is_dir() or _is_link(path):
        raise ValueError("UNITY_R52_STATE_PATH_INVALID")
    if path.exists() and not path.is_file():
        raise ValueError("UNITY_R52_STATE_PATH_INVALID")
    temporary = path.parent / ("." + path.name + "." + secrets.token_hex(12) + ".tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _read_json(path, maximum=16384):
    path = Path(path)
    if _is_link(path) or not path.is_file():
        return None
    try:
        if path.stat().st_size > maximum:
            return None
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return None
    return value if isinstance(value, dict) else None


def guess_source_language(text, declared="und"):
    """Accept explicit EN/JA metadata or high-confidence Japanese/English text.

    Han-only and other Latin-script languages remain unresolved; script alone
    is not enough evidence to send a string to the English OPUS model.
    """
    if declared in ("en", "ja"):
        return declared
    if not isinstance(text, str) or not text.strip():
        return None
    plain = LANGUAGE_MARKUP.sub("", text)
    if KANA.search(plain):
        return "ja"
    words = {
        word.casefold()
        for word in re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]+", plain)
    }
    if words & SPANISH_STRONG or len(words & SPANISH_COMMON) >= 2:
        return None
    if words & OTHER_LANGUAGE_COMMON:
        return None
    if words & ENGLISH_STRONG:
        return "en"
    if len(words & ENGLISH_COMMON) >= 2:
        return "en"
    return None

def _source_path(occurrence):
    location = occurrence.get("source_location") or occurrence.get("context") or ""
    if not isinstance(location, str):
        return ""
    return location.split("#", 1)[0].replace("\\", "/").casefold()


def build_candidates(inventory, resource_plan=None):
    """Create deterministic, conservative candidates from R40 extracted units."""
    units = inventory.get("translation_units")
    if not isinstance(units, list):
        raise ValueError("UNITY_R52_TRANSLATION_UNITS_MISSING")
    raw_by_path = (resource_plan or {}).get("by_path", {})
    by_path = {
        str(path).replace("\\", "/").casefold(): meta
        for path, meta in raw_by_path.items()
        if isinstance(path, str) and isinstance(meta, dict)
    }
    excluded = {
        "custom_component_candidate": 0,
        "language_unresolved": 0,
        "invalid_source": 0,
        "invalid_markup": 0,
        "duplicate_unit": 0,
    }
    candidates_by_id = {}
    for unit in units:
        if not isinstance(unit, dict):
            excluded["invalid_source"] += 1
            continue
        source = unit.get("text")
        if not isinstance(source, str) or not source.strip() or len(source) > 100000:
            excluded["invalid_source"] += 1
            continue
        occurrences = unit.get("occurrences") or []
        kinds = [
            row.get("source_kind")
            for row in occurrences
            if isinstance(row, dict) and isinstance(row.get("source_kind"), str)
        ]
        if not kinds and isinstance(unit.get("source_kind"), str):
            kinds = [unit["source_kind"]]
        if kinds and all(kind == "unity_custom_component_candidate" for kind in kinds):
            excluded["custom_component_candidate"] += 1
            continue
        language = guess_source_language(source, unit.get("source_language", "und"))
        if language not in ("en", "ja"):
            excluded["language_unresolved"] += 1
            continue
        try:
            controls(source)
        except (ValueError, TypeError):
            excluded["invalid_markup"] += 1
            continue
        context_group = unit.get("context_group") or "unknown"
        if not isinstance(context_group, str):
            context_group = "unknown"
        context_group = context_group[:512]
        unit_id = _sha(_canonical([language, context_group, source]))
        tier = 9
        for occurrence in occurrences:
            if not isinstance(occurrence, dict):
                continue
            meta = by_path.get(_source_path(occurrence))
            if meta is None:
                continue
            value = meta.get("tier", 9)
            if type(value) is int and 0 <= value <= 9:
                tier = min(tier, value)
        source_kind = next(
            (kind for kind in kinds if kind != "unity_custom_component_candidate"),
            "unity_extracted_text",
        )
        candidate = {
            "unit_id": unit_id,
            "language": language,
            "text": source,
            "source_sha256": _sha(source.encode("utf-8")),
            "context_group": context_group,
            "source_kind": source_kind,
            "resource_tier": tier,
        }
        if unit_id in candidates_by_id:
            excluded["duplicate_unit"] += 1
            if tier < candidates_by_id[unit_id]["resource_tier"]:
                candidates_by_id[unit_id]["resource_tier"] = tier
        else:
            candidates_by_id[unit_id] = candidate
    candidates = sorted(
        candidates_by_id.values(),
        key=lambda row: (row["resource_tier"], row["unit_id"]),
    )
    if len(candidates) > MAX_CANDIDATES:
        raise ValueError("UNITY_R52_CANDIDATE_LIMIT")
    return candidates, excluded


def inventory_fingerprint(inventory, executable_sha256=None):
    if executable_sha256 is not None and not SHA256.fullmatch(executable_sha256):
        raise ValueError("UNITY_R52_EXECUTABLE_SHA_INVALID")
    rows = []
    for row in inventory.get("files", []):
        if not isinstance(row, dict):
            continue
        path = row.get("path")
        if not isinstance(path, str):
            continue
        size = row.get("size", 0)
        rows.append([
            path.replace("\\", "/"),
            size if type(size) is int and size >= 0 else 0,
            row.get("sha256") if isinstance(row.get("sha256"), str) else "",
            row.get("parse_state") if isinstance(row.get("parse_state"), str) else "",
        ])
    rows.sort(key=lambda item: item[0].casefold())
    return _sha(_canonical({
        "schema": "ia-unity-r52-game-inventory-v1",
        "executable_sha256": executable_sha256 or "",
        "files_scanned": int((inventory.get("counts") or {}).get("files_scanned", 0) or 0),
        "files": rows,
    }))




def prepared_queue_id(model_identity, context, line_id, language, source):
    """Return the exact SQLite identity used by R5 Bridge for an owner Line."""
    if (not isinstance(model_identity, str) or not model_identity
            or not isinstance(context, str) or not context
            or not isinstance(line_id, str) or not line_id
            or language not in ("en", "ja")
            or not isinstance(source, str) or not source):
        return None
    policy = count_context(source, language)
    identity = [context, line_id] + ([policy] if policy else [])
    queue_context = json.dumps(
        identity, ensure_ascii=False, separators=(",", ":")
    )
    return _sha(_canonical([queue_context, language, source, model_identity, "es"]))


def is_prepared_request(plan, context, line_id, language, source):
    """Reject a first-view request unless its exact bytes were pre-enqueued."""
    key = prepared_queue_id(plan.get("model"), context, line_id, language, source)
    if key is None:
        return False
    return any(job.get("queue_id") == key for job in plan.get("jobs", []))

def build_plan(
    queue,
    inventory,
    resource_plan,
    model_identity,
    *,
    executable_sha256=None,
    initial_limit=INITIAL_LIMIT,
):
    """Persist every static candidate in R2 SQLite; first 48 receive top priority."""
    if not isinstance(model_identity, str) or not model_identity or len(model_identity) > 128:
        raise ValueError("UNITY_R52_MODEL_IDENTITY_INVALID")
    if type(initial_limit) is not int or not 1 <= initial_limit <= 512:
        raise ValueError("UNITY_R52_INITIAL_LIMIT_INVALID")
    candidates, excluded = build_candidates(inventory, resource_plan)
    game_sha = inventory_fingerprint(inventory, executable_sha256)
    candidate_identity = [
        [row["unit_id"], row["language"], row["source_sha256"], row["resource_tier"]]
        for row in candidates
    ]
    plan_sha = _sha(_canonical({
        "schema": SCHEMA,
        "game_sha256": game_sha,
        "model": model_identity,
        "initial_limit": initial_limit,
        "candidates": candidate_identity,
    }))
    jobs = []
    initial_total = min(initial_limit, len(candidates))
    for index, candidate in enumerate(candidates):
        initial = index < initial_total
        # R2 Queue.claim orders priority ascending: 0 is first, 2 is background.
        priority = 0 if initial else 2
        # Match the exact R5 LocalStore/Bridge identity. An owner-authored
        # Line(unit_id, context_group, language, text) then hits this same
        # persistent row instead of creating a duplicate first-view job.
        line_id = candidate["unit_id"]
        line_context = candidate["context_group"]
        policy = count_context(candidate["text"], candidate["language"])
        identity = [line_context, line_id] + ([policy] if policy else [])
        queue_context = json.dumps(
            identity, ensure_ascii=False, separators=(",", ":")
        )
        queue_id = queue.enqueue(
            queue_context,
            candidate["language"],
            candidate["text"],
            model_identity,
            priority=priority,
        )
        jobs.append({
            "unit_id": line_id,
            "line_id": line_id,
            "context": line_context,
            "language": candidate["language"],
            "policy": policy or "",
            "queue_id": queue_id,
            "initial": initial,
            "resource_tier": candidate["resource_tier"],
        })
    return {
        "schema": SCHEMA,
        "game_sha256": game_sha,
        "plan_sha256": plan_sha,
        "model": model_identity,
        "initial_limit": initial_limit,
        "total": len(jobs),
        "initial_total": initial_total,
        "jobs": jobs,
        "initial_lines": [
            {"id": row["unit_id"], "context": row["context_group"], "language": row["language"], "text": row["text"]}
            for row in candidates[:initial_total]
        ],
        "excluded": excluded,
        "inventory_complete": inventory.get("complete") is True,
        "files_scanned": int((inventory.get("counts") or {}).get("files_scanned", 0) or 0),
    }


def progress_snapshot(queue, plan):
    """Read queue state without performing inference or enqueueing new text."""
    model = plan["model"]
    states = dict(queue.db.execute(
        "SELECT id,state FROM queue WHERE model=?", (model,)
    ).fetchall())
    jobs = plan["jobs"]
    initial = [job for job in jobs if job["initial"]]
    settled_states = {"done", "rejected"}
    done = sum(states.get(job["queue_id"]) in settled_states for job in jobs)
    ready = sum(states.get(job["queue_id"]) == "done" for job in jobs)
    rejected = sum(states.get(job["queue_id"]) == "rejected" for job in jobs)
    initial_done = sum(states.get(job["queue_id"]) in settled_states for job in initial)
    initial_ready = sum(states.get(job["queue_id"]) == "done" for job in initial)
    initial_rejected = sum(states.get(job["queue_id"]) == "rejected" for job in initial)
    total = len(jobs)
    return {
        "total": total,
        "done": done,
        "ready": ready,
        "rejected": rejected,
        "pending": max(0, total - done),
        "initial_total": len(initial),
        "initial_done": initial_done,
        "initial_ready": initial_ready,
        "initial_rejected": initial_rejected,
        "state": "done" if done == total else "working",
    }


class InitialGate:
    """25-second gate; remember only that the initial group has settled.

    A settled group may include rejected entries. Progress keeps ready and
    rejected counts separate so the UI never describes a rejection as ready.
    Skip and timeout release this launch without writing the settled marker.
    """
    def __init__(
        self,
        marker_path,
        plan,
        initial_done=0,
        *,
        max_wait=GATE_SECONDS,
        clock=time.monotonic,
        started_at=None,
    ):
        if type(max_wait) not in (int, float) or not 1 <= max_wait <= 120:
            raise ValueError("UNITY_R52_GATE_TIMEOUT_INVALID")
        self.marker_path = Path(marker_path)
        self.plan = plan
        self.max_wait = float(max_wait)
        self.clock = clock
        self.started_at = clock() if started_at is None else float(started_at)
        self.active = True
        self.reason = ""
        initial_total = int(plan.get("initial_total", 0))
        if self._marker_matches() and initial_done >= initial_total:
            self.active = False
            self.reason = "already-settled"
        elif initial_total == 0:
            self._mark_settled()
            self.active = False
            self.reason = "no-candidates"
        elif initial_done >= initial_total:
            self._mark_settled()
            self.active = False
            self.reason = "initial-settled"

    def _marker_matches(self):
        marker = _read_json(self.marker_path, 4096)
        return bool(
            marker
            and marker.get("schema") == SETTLED_SCHEMA
            and marker.get("settled") is True
            and marker.get("game_sha256") == self.plan.get("game_sha256")
            and marker.get("plan_sha256") == self.plan.get("plan_sha256")
            and marker.get("model") == self.plan.get("model")
            and marker.get("initial_total") == self.plan.get("initial_total")
        )

    def _mark_settled(self):
        _atomic_json(self.marker_path, {
            "schema": SETTLED_SCHEMA,
            "settled": True,
            "game_sha256": self.plan["game_sha256"],
            "plan_sha256": self.plan["plan_sha256"],
            "model": self.plan["model"],
            "initial_total": self.plan["initial_total"],
        })

    @property
    def remaining_seconds(self):
        return max(0, int(math.ceil(self.max_wait - (self.clock() - self.started_at))))

    def tick(self, progress):
        if not self.active:
            return False
        if int(progress.get("initial_done", 0)) >= int(self.plan.get("initial_total", 0)):
            self._mark_settled()
            self.active = False
            self.reason = "initial-settled"
        elif progress.get("state") == "error":
            self.active = False
            self.reason = "preparation-error"
        elif self.clock() - self.started_at >= self.max_wait:
            self.active = False
            self.reason = "timeout"
        return self.active

    def skip(self):
        if self.active:
            self.active = False
            self.reason = "user-skip"
        return self.active

    def fail(self):
        if self.active:
            self.active = False
            self.reason = "preparation-error"
        return self.active

    def status(self):
        return {
            "active": self.active,
            "reason": self.reason,
            "remaining_seconds": self.remaining_seconds,
        }


def publish_progress(path, plan, progress, gate, *, phase="preparing"):
    """Publish text-free progress for the in-game startup overlay and F10."""
    record = {
        "schema": PROGRESS_SCHEMA,
        "game_sha256": plan["game_sha256"],
        "plan_sha256": plan["plan_sha256"],
        "model": plan["model"],
        "phase": phase,
        "files_scanned": plan.get("files_scanned", 0),
        "inventory_complete": bool(plan.get("inventory_complete", False)),
        "total": progress["total"],
        "done": progress["done"],
        "ready": progress["ready"],
        "rejected": progress["rejected"],
        "pending": progress["pending"],
        "initial_total": progress["initial_total"],
        "initial_done": progress["initial_done"],
        "initial_ready": progress["initial_ready"],
        "initial_rejected": progress["initial_rejected"],
        "gate_active": gate.active,
        "gate_reason": gate.reason,
        "remaining_seconds": gate.remaining_seconds,
        "excluded": dict(plan.get("excluded", {})),
    }
    _atomic_json(path, record)
    return record


def scan_inventory(
    root,
    unity_version,
    backend,
    architecture,
    *,
    parse_unity_objects=True,
    worker_timeout=45,
):
    """Run the existing R40 readers with the R51 resource-priority planner."""
    if not isinstance(unity_version, str) or not unity_version:
        raise ValueError("UNITY_R52_VERSION_REQUIRED")
    if backend not in ("mono", "il2cpp"):
        raise ValueError("UNITY_R52_BACKEND_REQUIRED")
    if architecture not in ("x86", "x64", "arm64"):
        raise ValueError("UNITY_R52_ARCHITECTURE_REQUIRED")
    r40_dir = str(HERE.parent / "r40")
    r51_dir = str(HERE.parent / "r51")
    for directory in (r40_dir, r51_dir):
        if directory not in sys.path:
            sys.path.insert(0, directory)
    import readers
    from resource_planner import install

    original_walk = readers._walk
    original_scan = readers.scan
    argv = [
        "--unity-version", unity_version,
        "--backend", backend,
        "--arch", architecture,
    ]
    try:
        state = install(readers, argv)
        inventory = readers.scan(
            root,
            parse_unity_objects=parse_unity_objects,
            worker_timeout=worker_timeout,
            unity_version=unity_version,
            backend=backend,
            architecture=architecture,
        )
        plan = state.get("plan")
        if not isinstance(plan, dict) or not isinstance(plan.get("by_path"), dict):
            raise RuntimeError("UNITY_R52_RESOURCE_PLAN_MISSING")
        return inventory, plan
    finally:
        readers._walk = original_walk
        readers.scan = original_scan


class PreparedSession:
    """Scan once, enqueue the plan, and publish text-free progress for R5."""

    def __init__(
        self,
        game_root,
        unity_version,
        backend,
        architecture,
        model_identity,
        *,
        executable_sha256=None,
        initial_limit=INITIAL_LIMIT,
        max_wait=GATE_SECONDS,
        parse_unity_objects=True,
        worker_timeout=45,
    ):
        self.root = Path(game_root).expanduser().resolve(strict=True)
        self.sidecar = sidecar_directory(self.root)
        self.progress_path = self.sidecar / "auto-progress-v1.json"
        self.marker_path = self.sidecar / "initial-settled-v1.json"
        inventory, resource_plan = scan_inventory(
            self.root,
            unity_version,
            backend,
            architecture,
            parse_unity_objects=parse_unity_objects,
            worker_timeout=worker_timeout,
        )
        queue = Queue(self.root)
        try:
            self.plan = build_plan(
                queue,
                inventory,
                resource_plan,
                model_identity,
                executable_sha256=executable_sha256,
                initial_limit=initial_limit,
            )
            self.last_progress = progress_snapshot(queue, self.plan)
            self.allowed_queue_ids = {job["queue_id"] for job in self.plan["jobs"]}
            self.initial_lines_path = self.sidecar / "initial-lines-v1.json"
            _atomic_json(self.initial_lines_path, {
                "schema": "ia-unity-r52-initial-lines-v1",
                "game_sha256": self.plan["game_sha256"],
                "plan_sha256": self.plan["plan_sha256"],
                "model": self.plan["model"],
                "initial_total": self.plan["initial_total"],
                "lines": self.plan["initial_lines"],
            })
        finally:
            queue.close()
        self.gate = InitialGate(
            self.marker_path,
            self.plan,
            initial_done=self.last_progress["initial_done"],
            max_wait=max_wait,
        )
        self.last_record = publish_progress(
            self.progress_path,
            self.plan,
            self.last_progress,
            self.gate,
            phase="queued",
        )

    def refresh(self, queue, phase=None):
        self.last_progress = progress_snapshot(queue, self.plan)
        self.gate.tick(self.last_progress)
        if phase is None:
            if self.last_progress["pending"] == 0:
                phase = "complete"
            elif self.gate.active:
                phase = "preparing"
            else:
                phase = "background"
        self.last_record = publish_progress(
            self.progress_path,
            self.plan,
            self.last_progress,
            self.gate,
            phase=phase,
        )
        return self.snapshot()

    def skip(self):
        self.gate.skip()
        self.last_record = publish_progress(
            self.progress_path,
            self.plan,
            self.last_progress,
            self.gate,
            phase="user-skip",
        )
        return self.snapshot()

    def fail(self):
        self.gate.fail()
        self.last_record = publish_progress(
            self.progress_path,
            self.plan,
            self.last_progress,
            self.gate,
            phase="error",
        )
        return self.snapshot()

    def allow_request(self, context, line_id, language, source):
        key = prepared_queue_id(self.plan["model"], context, line_id, language, source)
        return key in self.allowed_queue_ids if key is not None else False

    def snapshot(self):
        return dict(self.last_record)
