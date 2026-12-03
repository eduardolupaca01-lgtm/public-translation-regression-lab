"""Unity RA04: isolated local preparation service using Servidor's NeuralOPUS.

No independent model, network translation, game writes or rendering hooks.
The later native adapter starts the worker, polls the bounded initial gate,
and supplies the exact resource/context identities or visible requests.
"""
from __future__ import annotations

import contextlib
import hashlib
import heapq
import json
import os
import re
import secrets
import sqlite3
import stat
import threading
import time
import unicodedata
from dataclasses import dataclass, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PLAN_SCHEMA = "unity-ra-preparation-v1"
OWNER_SCHEMA = "unity-ra-translation-owner-v1"
STATUS_SCHEMA = "unity-ra-status-v1"
SESSION_SCHEMA = "unity-ra-session-v1"
POLICY = "unity-ra04-context-1"
STARTUP_SECONDS = 25
MAX_PLAN = 16 << 20
MAX_UNITS = 100000
MAX_JOBS = 120000
MAX_TEXT = 1800
MAX_PART = 900
MAX_SEGMENTS = 24
MAX_REQUEST = 32768
SHA = re.compile(r"[0-9a-f]{64}\Z")
PROFILE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
JA = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9d]")
LATIN = re.compile(r"[A-Za-z\u00c0-\u024f]")
FORMAT = re.compile(r"\{(?:[0-9]+|[A-Za-z_]\w*(?:\.\w+)*)(?:,\s*[-+]?\d+)?(?::[^{}\r\n<>]{1,80})?\}")
PERCENT = re.compile(r"%(?:\d+\$|\([A-Za-z_]\w*\))?[-+ #0]*\d*(?:\.\d+)?[diouxXeEfFgGcrsa%]")
TAG = re.compile(r"<(?:/?[A-Za-z][A-Za-z0-9_-]*(?:[ =][^<>\r\n]{0,240})?/?|#[0-9A-Fa-f]{3,8})>")
BRACKET = re.compile(r"\[[A-Za-z_][A-Za-z0-9_.:-]*(?:=[^\[\]\r\n]{1,120})?\]")
ESCAPE = re.compile(r"\\(?:[\\nrt]|u[0-9a-fA-F]{4})")
ENTITY = re.compile(r"&(?:[A-Za-z]{2,20}|#[0-9]{1,8}|#x[0-9a-fA-F]{1,8});")
DELIMITERS = set('[]()（）［］【】「」『』《》〈〉“”"')
TECHNICAL = re.compile(r"^(?:https?://|file:|res:|[A-Za-z]:[\\/]|[\w.-]+(?:[/\\][\w.-]+)+|[A-Za-z_]\w*(?:\.\w+)+|[A-Z0-9]+_[A-Z0-9_]+)$")
MODEL_NAMES = {"model.bin", "config.json", "source.spm", "target.spm",
               "shared_vocabulary.json", "source_vocabulary.json", "target_vocabulary.json",
               "vocabulary.json", "OPUS_LICENSE.txt"}


def fail(code):
    raise ValueError("IA_UNITY_RA_" + code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def exact_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def ordinary(path, directory=False):
    try:
        st = path.lstat()
        return not stat.S_ISLNK(st.st_mode) and not getattr(st, "st_file_attributes", 0) & 0x400 and (
            stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode))
    except OSError:
        return False


def physical(path, directory=False):
    return ordinary(path, directory) and all(ordinary(p, True) for p in path.parents)


def safe_resource(value):
    return isinstance(value, str) and 0 < len(value.encode("utf-8")) <= 2048 and not any(
        c in value for c in "\\:\x00\r\n") and all(x not in ("", ".", "..") for x in value.split("/"))


def safe_text(value):
    return isinstance(value, str) and 0 < len(value) <= MAX_TEXT and bool(value.strip()) and all(
        ord(c) >= 32 or c in "\r\n\t" for c in value) and "\x7f" not in value and "\ufffd" not in value and not any(
        0xd800 <= ord(c) <= 0xdfff for c in value)


def unique_object(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            fail("JSON_DUPLICATE_KEY")
        out[k] = v
    return out


def parse_json(raw):
    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=lambda _: fail("JSON_INVALID"))


def checked_read(path, cap):
    if not physical(path) or path.stat().st_size > cap:
        fail("RECORD_UNAVAILABLE")
    before = path.stat()
    with path.open("rb") as stream:
        if not os.path.samestat(before, os.fstat(stream.fileno())):
            fail("RECORD_CHANGED")
        raw = stream.read(cap + 1)
    if len(raw) != before.st_size or len(raw) > cap:
        fail("RECORD_CHANGED")
    return raw


def checked_sha(path, cap):
    if not physical(path) or not 0 < path.stat().st_size <= cap:
        fail("FILE_UNSAFE")
    before = path.stat()
    with path.open("rb") as stream:
        start = os.fstat(stream.fileno())
        if not os.path.samestat(before, start):
            fail("FILE_CHANGED")
        h = hashlib.sha256()
        count = 0
        while True:
            b = stream.read(1 << 20)
            if not b:
                break
            count += len(b)
            if count > before.st_size:
                fail("FILE_CHANGED")
            h.update(b)
        end = os.fstat(stream.fileno())
    if count != before.st_size or end.st_mtime_ns != start.st_mtime_ns or end.st_size != start.st_size:
        fail("FILE_CHANGED")
    return h.hexdigest()


def protected_parts(text):
    """Keep TMP/rich text, simple format arguments, escapes and delimiters.
    Unknown nested Smart Strings or malformed controls fail closed.
    """
    if not safe_text(text):
        fail("TEXT_INVALID")
    result, plain = [], []
    i = 0
    def flush():
        if plain:
            result.append((False, "".join(plain)))
            plain.clear()
    while i < len(text):
        ch, end = text[i], None
        if text.startswith(("\r\n", "{{", "}}"), i):
            end = i + 2
        elif ch in "\r\n\t" or ch in DELIMITERS and ch != "[":
            end = i + 1
        elif ch in "{<\\[":
            pattern = {"{": FORMAT, "<": TAG, "\\": ESCAPE, "[": BRACKET}[ch]
            m = pattern.match(text, i)
            if m:
                end = m.end()
            elif ch == "[":
                # Visible bracketed prose may be translated; the bracket
                # stays native. Ambiguous commands with '=' are rejected.
                close = text.find("]", i + 1)
                if close < 0 or "[" in text[i+1:close] or "=" in text[i+1:close]:
                    fail("CONTROL_UNSUPPORTED")
                end = i + 1
            else:
                fail("CONTROL_UNSUPPORTED")
        elif ch in "}>":
            fail("CONTROL_UNSUPPORTED")
        elif ch in "%&":
            m = (PERCENT if ch == "%" else ENTITY).match(text, i)
            if m:
                end = m.end()
        if end is None:
            plain.append(ch)
            i += 1
        else:
            flush()
            result.append((True, text[i:end]))
            i = end
    flush()
    return result


def numbers(text):
    return re.findall(r"\d+", unicodedata.normalize("NFKC", text))


def surface_valid(unit, target, quality):
    try:
        if not safe_text(target) or target.strip() == unit.text.strip():
            return False
        old, new = protected_parts(unit.text), protected_parts(target)
        if [s for c, s in old if c] != [s for c, s in new if c]:
            return False
        source = "".join(s for c, s in old if not c).strip()
        output = "".join(s for c, s in new if not c).strip()
        if not LATIN.search(output) or JA.search(output) or numbers(source) != numbers(output):
            return False
        return quality(unit.locale, source, output) is None
    except (ValueError, TypeError):
        return False


@dataclass(frozen=True)
class Unit:
    resource: str
    context: str
    locale: str
    text: str
    resource_sha256: str
    spanish: str = ""
    priority: int = 30

    def key(self, identity, game):
        return digest(canonical([POLICY, identity, game, "es", self.locale, self.resource,
                                 self.context, self.resource_sha256, self.text]))


def read_unit(raw, planned=True):
    fields = {"resource", "context", "locale", "text", "resource_sha256"}
    expected = fields | ({"spanish", "priority"} if planned else set())
    if not isinstance(raw, dict) or set(raw) != expected:
        fail("UNIT_SCHEMA")
    ctx = raw["context"]
    if not safe_resource(raw["resource"]) or not isinstance(ctx, str) or not ctx or len(ctx.encode("utf-8")) > 4096 or "\x00" in ctx:
        fail("UNIT_IDENTITY")
    if raw["locale"] not in ("en", "ja") or not safe_text(raw["text"]) or not exact_sha(raw["resource_sha256"]):
        fail("UNIT_SOURCE")
    es = raw.get("spanish", "")
    pr = raw.get("priority", 0)
    if not isinstance(es, str) or es and not safe_text(es) or type(pr) is not int or pr not in ((10, 20, 30) if planned else (0,)):
        fail("UNIT_SCHEMA")
    return Unit(raw["resource"], ctx, raw["locale"], raw["text"], raw["resource_sha256"], es, pr)


def checked_plan(raw, game):
    expected = {"schema", "game_sha256", "inventory_state", "startup_seconds", "candidates", "skipped", "limited", "units"}
    if not isinstance(raw, dict) or set(raw) != expected or raw["schema"] != PLAN_SCHEMA or raw["game_sha256"] != game or not exact_sha(game):
        fail("PLAN_IDENTITY")
    if raw["inventory_state"] not in ("surveyed", "partial") or raw["startup_seconds"] != STARTUP_SECONDS or type(raw["limited"]) is not bool:
        fail("PLAN_SCHEMA")
    rows = raw["units"]
    if not isinstance(rows, list) or len(rows) > MAX_UNITS or any(type(raw[k]) is not int or not 0 <= raw[k] <= MAX_UNITS for k in ("candidates", "skipped")):
        fail("PLAN_LIMIT")
    if raw["candidates"] != len(rows) + raw["skipped"]:
        fail("PLAN_COUNTS")
    units = [read_unit(row) for row in rows]
    keys = [u.key("plan", game) for u in units]
    if len(set(keys)) != len(keys):
        fail("PLAN_DUPLICATES")
    return units


def engine_asset(name):
    return name == "IATraductora.exe" or any(
        name == "models/opus_" + lang + "_es/" + f for lang in ("en", "ja") for f in MODEL_NAMES)


def installation_paths(exe, engine):
    """Validate the original spelling first, then compare physical identity.

    Windows short/long and extended path spellings can designate the same
    ordinary directory. Textual equality is not a file-identity check.
    Never resolve away a symlink or reparse point before checking it.
    """
    exe = Path(exe).absolute()
    engine = Path(engine).absolute()
    if ".." in exe.parts or not physical(exe):
        fail("INSTALLATION_GAME_PATH")
    side = exe.parent / "UnityRA"
    if not physical(side, True):
        fail("INSTALLATION_SIDECAR_PATH")
    expected = side / "engine"
    if not physical(expected, True):
        fail("INSTALLATION_EXPECTED_ENGINE_PATH")
    if ".." in engine.parts or not physical(engine, True):
        fail("INSTALLATION_WORKER_PATH")
    try:
        matches = os.path.samefile(engine, expected)
    except OSError:
        fail("INSTALLATION_ENGINE_IDENTITY")
    if not matches:
        fail("INSTALLATION_ENGINE_MISMATCH")
    try:
        canonical_exe = exe.resolve(strict=True)
        canonical_side = canonical_exe.parent / "UnityRA"
        canonical_engine = canonical_side / "engine"
        if (not physical(canonical_exe) or not physical(canonical_side, True)
                or not physical(canonical_engine, True)
                or not os.path.samefile(exe, canonical_exe)
                or not os.path.samefile(side, canonical_side)
                or not os.path.samefile(engine, canonical_engine)):
            fail("INSTALLATION_CANONICAL_IDENTITY")
    except OSError:
        fail("INSTALLATION_CANONICAL_IDENTITY")
    return canonical_exe, canonical_side, canonical_engine


def verified_installation(exe, engine):
    exe, side, engine = installation_paths(exe, engine)
    root = exe.parent
    deployment_raw = checked_read(side / "deployment.json", 1 << 20)
    dep = parse_json(deployment_raw)
    game = checked_sha(exe, 2 << 30)
    if not isinstance(dep, dict) or set(dep) != {"Schema", "Profile", "ArchiveSHA256", "EXE", "GameSHA256", "Files"} or dep["Schema"] != "unity-ra-deployment-v1" or dep["GameSHA256"] != game or dep["EXE"] != exe.name or not isinstance(dep["Profile"], str) or not PROFILE.fullmatch(dep["Profile"]) or not exact_sha(dep["ArchiveSHA256"]):
        fail("DEPLOYMENT_IDENTITY")
    files = dep["Files"]
    if not isinstance(files, list) or not 1 <= len(files) <= 2048:
        fail("DEPLOYMENT_FILES")
    names, total = set(), 0
    for i, item in enumerate(files):
        if not isinstance(item, dict) or set(item) != {"Name", "SHA256", "Size"}:
            fail("DEPLOYMENT_FILES")
        n, sha, size = item["Name"], item["SHA256"], item["Size"]
        if not safe_resource(n) or not exact_sha(sha) or type(size) is not int or not 0 < size <= 64 << 20 or n.casefold() in names:
            fail("DEPLOYMENT_FILES")
        allowed = n in ("winhttp.dll", "doorstop_config.ini", ".doorstop_version") or n.startswith(("BepInEx/core/", "BepInEx/plugins/UnityRA/", "dotnet/"))
        if not allowed:
            fail("DEPLOYMENT_FILES")
        total += size
        if total > 256 << 20:
            fail("DEPLOYMENT_LIMIT")
        names.add(n.casefold())
        stage = side / "payload" / ("%04d.bin" % i)
        active = root.joinpath(*n.split("/"))
        if not physical(stage) or not physical(active) or not os.path.samefile(stage, active) or stage.stat().st_size != size or checked_sha(stage, 64 << 20) != sha:
            fail("DEPLOYMENT_NOT_ACTIVE")
    if "winhttp.dll" not in names or not ({"bepinex/plugins/unityra/unityra.mono.dll", "bepinex/plugins/unityra/unityra.il2cpp.dll"} & names):
        fail("DEPLOYMENT_NOT_ACTIVE")
    owner = parse_json(checked_read(side / "translation-owner-v1.json", 65536))
    expected = {"schema", "game_sha256", "profile", "deployment_sha256", "plan_sha256", "engine_sha256"}
    if not isinstance(owner, dict) or set(owner) != expected or owner["schema"] != OWNER_SCHEMA or owner["game_sha256"] != game or owner["profile"] != dep["Profile"] or owner["deployment_sha256"] != digest(deployment_raw) or not exact_sha(owner["plan_sha256"]):
        fail("OWNER_IDENTITY")
    manifest = owner["engine_sha256"]
    if not isinstance(manifest, dict) or not 1 <= len(manifest) <= 19 or "IATraductora.exe" not in manifest:
        fail("ENGINE_MANIFEST")
    for lang in ("en", "ja"):
        prefix = "models/opus_" + lang + "_es/"
        if any(prefix + n not in manifest for n in ("model.bin", "config.json", "source.spm", "target.spm", "OPUS_LICENSE.txt")) or not (prefix+"shared_vocabulary.json" in manifest or prefix+"vocabulary.json" in manifest or (prefix+"source_vocabulary.json" in manifest and prefix+"target_vocabulary.json" in manifest)):
            fail("ENGINE_MODELS_MISSING")
    total = 0
    for n, sha in manifest.items():
        if not engine_asset(n) or not exact_sha(sha):
            fail("ENGINE_MANIFEST")
        p = engine.joinpath(*n.split("/"))
        if not physical(p):
            fail("ENGINE_FILE_UNSAFE")
        total += p.stat().st_size
        if total > 900 << 20 or checked_sha(p, 900 << 20) != sha:
            fail("ENGINE_SHA_MISMATCH")
    # No alternate vocabulary can silently change NeuralOPUS's input files.
    for lang in ("en", "ja"):
        prefix = "models/opus_" + lang + "_es/"
        for filename in MODEL_NAMES:
            p = engine.joinpath(*(prefix + filename).split("/"))
            if (p.exists() or p.is_symlink()) and prefix + filename not in manifest:
                fail("ENGINE_UNDECLARED_FILE")
    raw = checked_read(side / "preparation-v1.json", MAX_PLAN)
    if digest(raw) != owner["plan_sha256"]:
        fail("PLAN_SHA_MISMATCH")
    units = checked_plan(parse_json(raw), game)
    identity = digest(canonical([POLICY, manifest]))
    return side, game, owner["plan_sha256"], identity, units


CACHE_DDL = "CREATE TABLE ra_memory (key TEXT PRIMARY KEY, identity TEXT NOT NULL, game TEXT NOT NULL, locale TEXT NOT NULL, resource TEXT NOT NULL, context TEXT NOT NULL, resource_sha TEXT NOT NULL, original TEXT NOT NULL, target TEXT NOT NULL, origin TEXT NOT NULL)"
RECOVERY_DDL = "CREATE TABLE ra_recovery (game TEXT NOT NULL, kind TEXT NOT NULL)"
MAX_SNAPSHOT_BYTES = 256 << 20


class CacheDamage(Exception):
    pass


def cache_exists(path):
    return path.exists() or path.is_symlink()


def cache_paths(path):
    return (path, path.with_name(path.name+"-wal"), path.with_name(path.name+"-shm"),
            path.with_name(path.name+"-journal"))


def check_cache_paths(path, snapshot=False):
    for index, p in enumerate(cache_paths(path)):
        if cache_exists(p):
            if not physical(p):
                fail("CACHE_UNSAFE")
            if snapshot and index:
                fail("CACHE_SNAPSHOT_SIDECAR")


def check_cache_schema(db, game, kind=None):
    db.execute("PRAGMA trusted_schema=OFF")
    # A foreign schema is never adopted or silently overwritten.
    objects = db.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
    wanted = [("table","ra_memory",CACHE_DDL)]
    if kind:
        wanted.append(("table","ra_recovery",RECOVERY_DDL))
    if sorted(objects) != sorted(wanted):
        fail("CACHE_SCHEMA")
    if kind and db.execute("SELECT game,kind FROM ra_recovery").fetchall() != [(game,kind)]:
        fail("CACHE_OWNER")
    deadline = time.monotonic()+5
    db.set_progress_handler(lambda: int(time.monotonic()>deadline),10000)
    try:
        if db.execute("PRAGMA quick_check(1)").fetchall() != [("ok",)]:
            raise CacheDamage("CACHE_INTEGRITY")
    finally:
        db.set_progress_handler(None,0)


def corrupt_cache(error):
    if isinstance(error, CacheDamage):
        return True
    return isinstance(error, sqlite3.DatabaseError) and (getattr(error,"sqlite_errorcode",0)&255) in (sqlite3.SQLITE_CORRUPT,sqlite3.SQLITE_NOTADB)


def open_cache(path, mode, immutable=False):
    uri = path.resolve().as_uri()+"?mode="+mode+("&immutable=1" if immutable else "")
    return sqlite3.connect(uri,uri=True,timeout=2,check_same_thread=False)


def temporary_cache(side):
    path=side/(".ra-cache-"+secrets.token_hex(16)+".tmp")
    with path.open("xb"):
        pass
    return path


def cleanup_cache_temp(path):
    # The caller owns only this random temporary family, never a user's DB.
    for p in cache_paths(path):
        if ordinary(p):
            try:p.unlink()
            except OSError:pass


def flush_cache(path):
    with path.open("r+b") as f:
        f.flush();os.fsync(f.fileno())


def verified_snapshot(path, game):
    check_cache_paths(path,snapshot=True)
    if not physical(path) or not 0<path.stat().st_size<=MAX_SNAPSHOT_BYTES:
        fail("CACHE_SNAPSHOT_LIMIT")
    db=open_cache(path,"ro",immutable=True)
    try:
        check_cache_schema(db,game,"backup")
        return db
    except BaseException:
        db.close()
        raise


def copy_cache(source,dest,game,kind):
    deadline=time.monotonic()+5
    def progress(status,remaining,total):
        if time.monotonic()>deadline or total*4096>MAX_SNAPSHOT_BYTES*2:
            fail("CACHE_COPY_LIMIT")
    page_size=source.execute("PRAGMA page_size").fetchone()[0]
    pages=source.execute("PRAGMA page_count").fetchone()[0]
    if page_size*pages>MAX_SNAPSHOT_BYTES:
        fail("CACHE_COPY_LIMIT")
    source.backup(dest,pages=128,progress=progress,sleep=.025)
    dest.execute("PRAGMA journal_mode=DELETE")
    dest.execute("PRAGMA synchronous=FULL")
    dest.execute("PRAGMA trusted_schema=OFF")
    dest.execute("CREATE TABLE IF NOT EXISTS ra_recovery (game TEXT NOT NULL, kind TEXT NOT NULL)")
    dest.execute("DELETE FROM ra_recovery")
    dest.execute("INSERT INTO ra_recovery VALUES (?,?)",(game,kind))
    dest.commit()
    check_cache_schema(dest,game,kind)


class Memory:
    def __init__(self, side, identity, game, quality):
        self.identity,self.game,self.quality=identity,game,quality
        self.side=side
        self.primary=side/"translation-memory-v1.sqlite3"
        self.recovered=side/"translation-memory-v1.recovered.sqlite3"
        self.backup=side/"translation-memory-v1.backup.sqlite3"
        self.path=self.primary
        self.cache_state="primary"
        self.backup_state="not-written"
        self.db=None
        if not physical(side,True):
            fail("CACHE_UNSAFE")
        # A recovered database is a separate, durable branch. Never replace
        # the damaged primary or its WAL/SHM, even on later launches.
        if cache_exists(self.recovered):
            self.path=self.recovered
            self.cache_state="recovered"
            self.db=self._open_existing(self.path,"recovered")
            return
        check_cache_paths(self.primary)
        if cache_exists(self.primary):
            try:
                self.db=self._open_existing(self.primary)
                return
            except (sqlite3.DatabaseError,CacheDamage) as error:
                if not corrupt_cache(error):
                    raise
                self._recover()
                return
        if any(cache_exists(p) for p in cache_paths(self.primary)[1:]) or cache_exists(self.backup):
            self._recover()
            return
        temp=temporary_cache(side)
        try:
            db=open_cache(temp,"rw")
            try:
                db.execute("PRAGMA synchronous=FULL")
                db.execute(CACHE_DDL)
                db.commit()
                check_cache_schema(db,game)
            finally:db.close()
            flush_cache(temp)
            os.link(temp,self.primary)
        finally:cleanup_cache_temp(temp)
        self.db=self._open_existing(self.primary)

    def _open_existing(self,path,kind=None):
        check_cache_paths(path)
        db=open_cache(path,"rw")
        try:
            check_cache_schema(db,self.game,kind)
            if db.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower()!="wal":
                fail("CACHE_WAL")
            db.execute("PRAGMA synchronous=FULL")
            return db
        except BaseException:
            db.close()
            raise

    def _recover(self):
        try:
            source=verified_snapshot(self.backup,self.game)
            try:
                temp=temporary_cache(self.side)
                try:
                    dest=open_cache(temp,"rw")
                    try:copy_cache(source,dest,self.game,"recovered")
                    finally:dest.close()
                    if temp.stat().st_size>MAX_SNAPSHOT_BYTES:fail("CACHE_COPY_LIMIT")
                    flush_cache(temp)
                    # Exclusive creation; existing recovered data is sacred.
                    os.link(temp,self.recovered)
                finally:cleanup_cache_temp(temp)
            finally:source.close()
        except (OSError,ValueError,sqlite3.DatabaseError,CacheDamage):
            fail("CACHE_RECOVERY_UNAVAILABLE")
        self.path=self.recovered
        self.cache_state="recovered"
        self.backup_state="verified"
        self.db=self._open_existing(self.path,"recovered")

    def snapshot(self):
        # Called outside the queue lock. A second read-only connection uses
        # SQLite's online backup, including committed WAL pages, not raw copies.
        temp=None
        try:
            check_cache_paths(self.backup,snapshot=True)
            if cache_exists(self.backup):
                existing=verified_snapshot(self.backup,self.game)
                existing.close()
            source=open_cache(self.path,"ro")
            try:
                temp=temporary_cache(self.side)
                dest=open_cache(temp,"rw")
                try:copy_cache(source,dest,self.game,"backup")
                finally:dest.close()
            finally:source.close()
            if temp.stat().st_size>MAX_SNAPSHOT_BYTES:fail("CACHE_COPY_LIMIT")
            flush_cache(temp)
            if cache_exists(self.backup):
                # Revalidate ownership before replacing only the known backup.
                existing=verified_snapshot(self.backup,self.game)
                existing.close()
                os.replace(temp,self.backup)
            else:
                os.link(temp,self.backup)
            self.backup_state="verified"
            return True
        except (OSError,ValueError,sqlite3.DatabaseError,CacheDamage):
            self.backup_state="blocked"
            return False
        finally:
            if temp is not None:cleanup_cache_temp(temp)

    def get(self, u):
        row = self.db.execute("SELECT target,origin FROM ra_memory WHERE key=? AND identity=? AND game=? AND locale=? AND resource=? AND context=? AND resource_sha=? AND original=?",
                              (u.key(self.identity,self.game),self.identity,self.game,u.locale,u.resource,u.context,u.resource_sha256,u.text)).fetchone()
        if row and row[1] in ("opus", "authored") and surface_valid(u,row[0],self.quality):
            return row
        return None

    def put(self, u, target, origin):
        if origin not in ("opus","authored") or not surface_valid(u,target,self.quality):
            return False
        self.db.execute("INSERT OR REPLACE INTO ra_memory VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (u.key(self.identity,self.game),self.identity,self.game,u.locale,u.resource,u.context,u.resource_sha256,u.text,target,origin))
        return True

    def close(self):
        self.db.close()


def split_visible(u):
    parts = protected_parts(u.text)
    segments = []
    for i,(control,text) in enumerate(parts):
        if control:
            continue
        source=text.strip()
        if not (JA.search(source) or LATIN.search(source)):
            continue
        if len(source)>MAX_PART or TECHNICAL.fullmatch(source) or (u.locale=="ja" and not JA.search(source)) or (u.locale=="en" and JA.search(source)):
            fail("VISIBLE_SEGMENT_UNSUPPORTED")
        left=len(text)-len(text.lstrip())
        right=len(text.rstrip())
        segments.append((i,left,right,source))
    if not 1<=len(segments)<=MAX_SEGMENTS:
        fail("VISIBLE_SEGMENT_LIMIT")
    return parts,segments


def translate_batch(units, neural, quality):
    """Each original is an independent unit. Never store a partially translated unit."""
    prepared, work, answers = {}, {"en": {}, "ja": {}}, {}
    for j,u in enumerate(units):
        try:
            parts,segments=split_visible(u)
        except ValueError:
            continue
        prepared[j]=parts,segments
        for _,_,_,source in segments:
            work[u.locale][source]=None
    for lang,items in work.items():
        sources=list(items)
        for i in range(0,len(sources),6):
            group=sources[i:i+6]
            try:
                result=neural.translate_many(lang,group)
                if not isinstance(result,(tuple,list)) or len(result)!=len(group):
                    continue
            except (ValueError,RuntimeError,TypeError):
                continue
            for source,target in zip(group,result):
                try:
                    if safe_text(target) and not any(c for c,_ in protected_parts(target)) and quality(lang,source,target) is None:
                        items[source]=target
                except (ValueError,TypeError):
                    pass
    for j,(parts,segments) in prepared.items():
        u=units[j]
        chunks=[s for _,s in parts]
        complete=True
        for index,left,right,source in segments:
            target=work[u.locale][source]
            if target is None:
                complete=False
                break
            original=chunks[index]
            chunks[index]=original[:left]+target.strip()+original[right:]
        if complete:
            out="".join(chunks)
            if surface_valid(u,out,quality):
                answers[j]=out
    return answers


class Service:
    """Non-blocking cache lookup and a single prioritized inference worker."""
    def __init__(self, side, game, plan_sha, identity, units, neural_factory, quality, started=None, clock=time.monotonic):
        self.game,self.plan_sha,self.identity=game,plan_sha,identity
        self.neural_factory,self.quality,self.neural=neural_factory,quality,None
        self.clock=clock
        self.started=clock() if started is None else started
        self.memory=Memory(side,identity,game,quality)
        self.cv=threading.Condition(threading.RLock())
        self.queue,self.heap,self.active,self.finished={},[],set(),set()
        self.initial={u.key(identity,game) for u in units}
        self.serial=0
        self.hits=self.prepared=self.authored=self.rejected=0
        self.stopping=self.failed=False
        self.thread=None
        self.token=secrets.token_hex(32)
        self.presentation=None
        self.status_write_errors=0
        self._checkpointed=0
        with self.cv:
            for u in units:
                self._enqueue(u)

    def _enqueue(self,u):
        k=u.key(self.identity,self.game)
        if k in self.finished or k in self.active:
            return False
        prior=self.queue.get(k)
        if prior and prior[1].priority<=u.priority:
            return True
        if not prior and len(self.queue)+len(self.active)+len(self.finished)>=MAX_JOBS:
            return False
        self.serial+=1
        self.queue[k]=(self.serial,u)
        heapq.heappush(self.heap,(u.priority,self.serial,k))
        self.cv.notify()
        return True

    def lookup(self,u,request=False):
        k=u.key(self.identity,self.game)
        with self.cv:
            try:
                result=self.memory.get(u)
            except sqlite3.DatabaseError:
                self.failed=True
                return {"state":"failed","text":u.text}
            if result:
                return {"state":"ready","text":result[0],"origin":result[1]}
            if self.failed:
                return {"state":"failed","text":u.text}
            if k in self.finished:
                return {"state":"rejected","text":u.text}
            if request and not self.stopping:
                self._enqueue(replace(u,priority=0,spanish=""))
            return {"state":"pending" if k in self.queue or k in self.active else "not-prepared","text":u.text}

    def record_presentation(self, data):
        fields=("observed","applied","excluded","font_rejected","errors")
        if not isinstance(data,dict) or set(data)!={"backend","startup_released",*fields}:
            fail("PRESENTATION_SCHEMA")
        if data["backend"] not in ("Mono","IL2CPP") or type(data["startup_released"]) is not bool:
            fail("PRESENTATION_SCHEMA")
        if any(type(data[f]) is not int or not 0<=data[f]<=2147483647 for f in fields):
            fail("PRESENTATION_COUNTS")
        with self.cv:
            if self.presentation is not None:
                if self.presentation["backend"]!=data["backend"] or any(data[f]<self.presentation[f] for f in fields) or self.presentation["startup_released"] and not data["startup_released"]:
                    fail("PRESENTATION_REGRESSION")
            self.presentation=dict(data)
        return {"state":"accepted"}

    def status(self):
        with self.cv:
            remaining=max(0,min(STARTUP_SECONDS*1000,int((STARTUP_SECONDS-(self.clock()-self.started))*1000)))
            initial_pending=len(self.initial-self.finished)
            released=remaining==0 or initial_pending==0
            state="failed" if self.failed else "stopped" if self.stopping else "preparing" if not released else "background" if self.queue or self.active else "idle"
            out={"schema":STATUS_SCHEMA,"game_sha256":self.game,"plan_sha256":self.plan_sha,
                    "state":state,"startup_released":released,"startup_remaining_ms":remaining,
                    "initial_total":len(self.initial),"initial_pending":initial_pending,
                    "prepared":self.prepared,"cache_hits":self.hits,"authored":self.authored,
                    "rejected":self.rejected,"pending":len(self.queue)+len(self.active)}
            if self.presentation is not None:out["presentation"]=dict(self.presentation)
            out["cache_state"]=self.memory.cache_state
            out["backup_state"]=self.memory.backup_state
            out["status_write_errors"]=self.status_write_errors
            return out

    def process_once(self):
        batch=[]
        with self.cv:
            if self.stopping or self.failed:
                return False
            while self.heap and len(batch)<6:
                _,serial,k=heapq.heappop(self.heap)
                entry=self.queue.get(k)
                if not entry or entry[0]!=serial:
                    continue
                del self.queue[k]
                self.active.add(k)
                batch.append((k,entry[1]))
            if not batch:
                return False
            outcomes={}
            missing=[]
            for k,u in batch:
                if self.memory.get(u):
                    outcomes[k]=("hit",None)
                elif u.spanish and surface_valid(u,u.spanish,self.quality):
                    outcomes[k]=("authored",u.spanish)
                else:
                    missing.append((k,u))
        # Inference does not hold the cache/queue lock; rendering requests
        # can read prepared results and promote visible items immediately.
        if missing:
            try:
                if self.neural is None:
                    self.neural=self.neural_factory()
                answers=translate_batch([u for _,u in missing],self.neural,self.quality)
                for index,(k,u) in enumerate(missing):
                    outcomes[k]=("opus",answers[index]) if index in answers else ("rejected",None)
            except (ValueError,RuntimeError,TypeError,MemoryError):
                for k,u in missing:
                    outcomes[k]=("rejected",None)
                # Model initialization failure is not an empty success.
                if self.neural is None:
                    with self.cv:
                        self.failed=True
        with self.cv:
            counts={"hit":0,"authored":0,"opus":0,"rejected":0}
            try:
                for k,u in batch:
                    origin,target=outcomes[k]
                    if target is not None and not self.memory.put(u,target,origin):
                        origin="rejected"
                    counts[origin]+=1
                self.memory.db.commit()
            except Exception:
                self.memory.db.rollback()
                self.failed=True
                self.cv.notify_all()
                return False
            self.hits+=counts["hit"]
            self.prepared+=counts["opus"]+counts["authored"]
            self.authored+=counts["authored"]
            self.rejected+=counts["rejected"]
            for k,_ in batch:
                self.active.discard(k)
                self.finished.add(k)
            self.cv.notify_all()
        return True

    def run(self):
        try:
            while True:
                with self.cv:
                    while not self.queue and not self.stopping and not self.failed:
                        self.cv.wait()
                    if self.stopping or self.failed:
                        return
                self.process_once()
        except Exception:
            with self.cv:
                self.failed=True
                self.cv.notify_all()

    def start(self):
        self.thread=threading.Thread(target=self.run,name="UnityRA-OPUS",daemon=False)
        self.thread.start()

    def checkpoint_memory(self):
        with self.cv:
            committed=self.prepared
        if committed<=self._checkpointed:
            return
        if self.memory.snapshot():
            self._checkpointed=committed

    def close(self):
        with self.cv:
            self.stopping=True
            self.cv.notify_all()
        if self.thread is not None:
            self.thread.join()
        self.checkpoint_memory()
        with self.cv:
            self.memory.close()


def handler(service):
    class Local(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def setup(self):
            super().setup()
            self.connection.settimeout(3)
        def send_json(self,code,obj):
            raw=canonical(obj)
            self.send_response(code)
            self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(raw)
        def authorized(self):
            return self.client_address[0]=="127.0.0.1" and secrets.compare_digest(self.headers.get("X-IA-Token",""),service.token)
        def do_GET(self):
            if not self.authorized():
                return self.send_json(403,{"error":"IA_UNITY_RA_AUTH"})
            if self.path!="/status":
                return self.send_json(404,{"error":"IA_UNITY_RA_ROUTE"})
            return self.send_json(200,service.status())
        def do_POST(self):
            if not self.authorized():
                return self.send_json(403,{"error":"IA_UNITY_RA_AUTH"})
            if self.path not in ("/lookup","/request","/presentation"):
                return self.send_json(404,{"error":"IA_UNITY_RA_ROUTE"})
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=MAX_REQUEST or self.headers.get("Transfer-Encoding"):
                    fail("REQUEST_SIZE")
                body=self.rfile.read(n)
                if len(body)!=n:
                    fail("REQUEST_SIZE")
                data=parse_json(body)
                if self.path=="/presentation":
                    answer=service.record_presentation(data)
                else:
                    u=read_unit(data,planned=False)
                    answer=service.lookup(u,request=self.path=="/request")
            except (ValueError,TypeError,UnicodeError,RecursionError):
                return self.send_json(400,{"error":"IA_UNITY_RA_REQUEST_INVALID"})
            return self.send_json(200,answer)
    return Local


@contextlib.contextmanager
def session_lock(side):
    # Same one-byte lock as RA03 LockFileEx (Windows). Released by the OS
    # on crash. Never delete or replace the operation lock file.
    path=side/"operation.lock"
    if not physical(path):
        fail("LOCK_UNSAFE")
    f=path.open("r+b")
    locked=False
    try:
        if not os.path.samestat(path.stat(),os.fstat(f.fileno())):
            fail("LOCK_UNSAFE")
        if os.name=="nt":
            import msvcrt
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:fail("SESSION_BUSY")
        else:
            import fcntl
            try:fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError:fail("SESSION_BUSY")
        locked=True
        yield
    finally:
        if locked:
            try:
                if os.name=="nt":
                    f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
                else:
                    fcntl.flock(f.fileno(),fcntl.LOCK_UN)
            except OSError:pass
        f.close()


@contextlib.contextmanager
def game_handle(exe,pid):
    # Bind the actual image to the HANDLE; no reliance on a recycled PID.
    if os.name!="nt" or pid<=0:
        fail("PARENT_INVALID")
    import ctypes
    from ctypes import wintypes
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD)]
    kernel.QueryFullProcessImageNameW.restype=wintypes.BOOL
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
    kernel.WaitForSingleObject.restype=wintypes.DWORD
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=kernel.OpenProcess(0x00100000|0x1000,False,pid)
    if not handle:
        fail("PARENT_INVALID")
    try:
        path=ctypes.create_unicode_buffer(32768)
        length=wintypes.DWORD(len(path))
        if not kernel.QueryFullProcessImageNameW(handle,0,path,ctypes.byref(length)) or not os.path.samefile(exe,path.value):
            fail("PARENT_IMAGE_MISMATCH")
        alive=lambda:kernel.WaitForSingleObject(handle,0)==258
        if not alive():
            fail("PARENT_EXITED")
        yield alive
    finally:
        kernel.CloseHandle(handle)


def write_json(path,obj,replace_owned=False):
    raw=canonical(obj)
    if len(raw)>8192:
        fail("STATUS_LIMIT")
    if replace_owned and (path.exists() or path.is_symlink()):
        previous=parse_json(checked_read(path,8192))
        if not isinstance(previous,dict) or previous.get("schema")!=STATUS_SCHEMA or previous.get("game_sha256")!=obj.get("game_sha256"):
            fail("STATUS_FOREIGN")
    tmp=path.with_name(".ra-"+secrets.token_hex(16)+".tmp")
    made=False
    try:
        with tmp.open("xb") as stream:
            made=True
            stream.write(raw)
            stream.flush();os.fsync(stream.fileno())
        if replace_owned:
            os.replace(tmp,path)
        else:
            os.link(tmp,path)
    finally:
        if made and ordinary(tmp):
            tmp.unlink()


def publish_status_safely(path,service):
    try:
        write_json(path,service.status(),True)
        return True
    except (OSError,ValueError,TypeError):
        # Preserve foreign or temporarily locked reports. Telemetry is not
        # an activation gate and must not take the local worker offline.
        with service.cv:
            service.status_write_errors=min(2147483647,service.status_write_errors+1)
        return False


def run_unity_ra(exe,engine,nonce,parent,neural_factory,quality,started):
    if not isinstance(nonce,str) or not re.fullmatch(r"[0-9a-f]{32}",nonce) or exe.suffix.lower()!=".exe":
        fail("SESSION_INVALID")
    exe,side,engine=installation_paths(exe,engine)
    with game_handle(exe,parent) as alive,session_lock(side):
        side,game,plan_sha,identity,units=verified_installation(exe,engine)
        if not alive():
            fail("PARENT_EXITED")
        session=side/("session-"+nonce+".json")
        if session.exists() or session.is_symlink():
            fail("SESSION_EXISTS")
        status_path=side/"translation-status-v1.json"
        service=Service(side,game,plan_sha,identity,units,lambda:neural_factory(engine),quality,started)
        server=None
        published=False
        try:
            server=ThreadingHTTPServer(("127.0.0.1",0),handler(service))
            server.timeout=.25
            server.daemon_threads=False
            server.block_on_close=True
            publish_status_safely(status_path,service)
            write_json(session,{"schema":SESSION_SCHEMA,"nonce":nonce,"port":server.server_port,"token":service.token,"parent":parent})
            published=True
            service.start()
            last=0.0
            last_backup=time.monotonic()
            while alive():
                server.handle_request()
                now=time.monotonic()
                if now-last>=1:
                    # Status is an owned local report, not evidence of
                    # visual application or a complete translation.
                    publish_status_safely(status_path,service)
                    last=now
                if now-last_backup>=30:
                    service.checkpoint_memory()
                    last_backup=now
        finally:
            if server is not None:
                server.server_close()
            service.close()
            try:
                publish_status_safely(status_path,service)
            finally:
                if published:
                    try:
                        record=parse_json(checked_read(session,8192))
                        if record.get("nonce")==nonce and record.get("token")==service.token:
                            session.unlink()
                    except (OSError,ValueError,AttributeError):
                        pass
