"""Bounded retries for Windows file sharing and the worker's session lock."""
import errno,time
from contextlib import contextmanager

def transient(exc):
    return getattr(exc,'winerror',None) in (5,32,33) or (getattr(exc,'winerror',None) is None and getattr(exc,'errno',None) in (errno.EACCES,errno.EAGAIN,errno.EDEADLK))

def retry_start(action,seconds=8,clock=time.monotonic,sleep=time.sleep,onretry=lambda n:None):
    end=clock()+seconds;n=0
    while True:
        try:return action()
        except OSError as e:
            if not transient(e) or clock()>=end:raise
            n+=1;onretry(n);sleep(min(.2*n,.8,max(0,end-clock())))

@contextmanager
def session_lock(path,locking=None,seconds=12,onretry=lambda n:None):
    if locking is None:
        import msvcrt
        locking=lambda f,release:msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK if release else msvcrt.LK_NBLCK,1)
    with retry_start(lambda:path.open('a+b'),seconds=seconds,onretry=onretry) as f:
        def acquire():
            f.seek(0);locking(f,False)
        retry_start(acquire,seconds=seconds,onretry=onretry)
        try:yield
        finally:
            f.seek(0)
            try:locking(f,True)
            except OSError:pass

class SessionActive(Exception):
    """The lock belongs to a verified live launch of this same game."""

def startup_mode(config,pending,variable_dialogues,opening_pending=0,static_pending=0):
    """Default: apply cached resources, then translate asynchronously."""
    if config in ('evtext','event-page'):return config
    if config=='30s':return 'opening'
    if config=='full':return 'full'
    if config=='auto' and pending and ((pending<=250 and static_pending>0) or (pending>=200 and static_pending>=max(120,pending*.6))):return 'static'
    if config=='auto' and opening_pending:return 'opening'
    return 'cached'

def preparation_budget(mode,startup,warm=False,wolf=True):
    # Inference budget, not a guaranteed total startup time: game copy,
    # resource indexing, model load and the current batch are not interruptible.
    if not wolf:return 30.0 if startup else 3.0
    if startup and mode=='full':return float('inf')
    if startup and mode=='cached':return 0.0
    if startup and mode in ('evtext','event-page'):return 20.0
    if startup or warm:return 15.0
    return 3.0

def background_needed(worker):
    # An empty translation queue does not mean the layout retry queue is
    # empty. Never start background work for unsupported/error states.
    if worker.get('state') in ('unsupported','error'):return False
    return bool(worker.get('prelaunch_pending',0)>0 or worker.get('fit_retry_pending',0)>0 or worker.get('export_pending_scan',False))

def is_owned_launch(record,game_sha,worker_exe,game_name,lookup):
    """Exclude stale/mismatched PID, warm preparation, or unrelated worker."""
    from pathlib import Path
    try:
        if (record.get('game_sha')!=game_sha[:12] or record.get('mode')!='play'
            or record.get('state') not in ('starting','preparing','running')):return False
        proc=lookup(int(record['worker_pid']))
        if not proc.is_running() or abs(proc.create_time()-float(record['worker_started']))>1.5:return False
        if Path(proc.exe()).resolve()!=Path(worker_exe).resolve():return False
        cmd=proc.cmdline()
        return game_name in cmd and game_sha in cmd and 'WOLF RPG' in cmd
    except Exception:return False


# WOLF Pro's native language selection (SysS74 / NextBoot_BasicFolder).
# Only a game-selected, existing loose folder can be used. Never synthesize
# a BasicData directory from a text export or modify the game's language.
DEFAULT_BASIC = "BasicData"
NATIVE_CORE = ("CommonEvent.dat", "DataBase.dat", "CDataBase.dat", "SysDatabase.dat")


def native_basic_folder(home):
    import re
    from pathlib import Path
    from wolf_memory import ordinary
    home = Path(home)
    if not ordinary(home) or not home.is_dir():
        raise ValueError("WOLF_BASIC_CONFIG")
    path = home / "Game.ini"
    if not path.exists() and not path.is_symlink():
        return DEFAULT_BASIC
    if not ordinary(path) or not path.is_file() or path.stat().st_size > 256 << 10:
        raise ValueError("WOLF_BASIC_CONFIG")
    raw = path.read_bytes()
    if len(raw) > 256 << 10:
        raise ValueError("WOLF_BASIC_CONFIG")
    try:
        text = raw.decode("utf-16") if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else raw.removeprefix(b"\xef\xbb\xbf").decode("latin1")
    except UnicodeError as exc:
        raise ValueError("WOLF_BASIC_CONFIG") from exc
    if "\0" in text:
        raise ValueError("WOLF_BASIC_CONFIG")
    section = ""
    values = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].casefold()
        elif section == "default" and "=" in line:
            key, value = line.split("=", 1)
            if key.strip().casefold() == "nextboot_basicfolder":
                values.append(value.strip())
    if len(values) > 1:
        raise ValueError("WOLF_BASIC_CONFIG_AMBIGUA")
    value = values[0] if values else ""
    if not value or value.casefold() == DEFAULT_BASIC.casefold():
        return DEFAULT_BASIC
    # Narrow single-component Windows-safe names, no paths or aliases.
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,63}", value):
        raise ValueError("WOLF_BASIC_NOMBRE")
    if re.fullmatch(r"(?i)(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])", value):
        raise ValueError("WOLF_BASIC_NOMBRE")
    return value


def verify_native_basic(home, folder, private=None):
    """Validate a complete existing loose locale; never create native data
    from a dump. A missing/unreadable project is acceptable only when an
    open native DB exactly matches the export scoped to that same locale.
    Reopen existing private DBs using the original proven schema, not by
    requiring their translated display values to match the original dump.
    Game.dat and TileSetData.dat are presence/integrity checks only.
    """
    from pathlib import Path
    from wolf_memory import ordinary
    from wolf_text import Resource
    from wolf_export_runtime import open_native_database
    root = Path(home)
    def locate(base):
        data = base / "Data"
        basic = data / folder
        if not all(ordinary(x) and x.is_dir() for x in (base, data, basic)):
            raise ValueError("WOLF_BASIC_FALTA")
        if any((data / (folder + ext)).exists() or (data / (folder + ext)).is_symlink()
               for ext in (".wolf", ".data")):
            raise ValueError("WOLF_BASIC_PAQUETE_AMBIGUO")
        return basic
    def bounded(path, limit, optional=False):
        try:
            path.lstat()
        except FileNotFoundError:
            if optional:
                return None
            raise ValueError("WOLF_BASIC_INCOMPLETA")
        if not ordinary(path) or not path.is_file() or not (0 if optional else 1) <= path.stat().st_size <= limit:
            raise ValueError("WOLF_BASIC_ESQUEMA" if optional else "WOLF_BASIC_INCOMPLETA")
        raw=path.read_bytes()
        if not (0 if optional else 1)<=len(raw)<=limit:
            raise ValueError("WOLF_BASIC_INCOMPLETA")
        return raw
    basic=locate(root)
    existing=locate(Path(private)) if private is not None else None
    for name in (*NATIVE_CORE, "Game.dat", "TileSetData.dat"):
        path=basic/name
        raw=bounded(path,32<<20)
        current=bounded(existing/name,32<<20) if existing else None
        if name not in NATIVE_CORE:
            if current is not None and current!=raw:
                raise ValueError("WOLF_BASIC_COPIA_DISTINTA")
            continue
        if name=="CommonEvent.dat":
            if raw[:6]!=b"\0W\0\0OL" or raw[7:10]!=b"FC\0":
                raise ValueError("WOLF_BASIC_ESTRUCTURA")
            doc=Resource(raw)
        else:
            project=bounded(path.with_suffix(".project"),16<<20,optional=True)
            if current is not None and bounded((existing/name).with_suffix(".project"),16<<20,optional=True)!=project:
                raise ValueError("WOLF_BASIC_COPIA_DISTINTA")
            # Exact source/row/column/value proof is performed before accepting
            # the fallback. An unknown native header remains unsupported.
            doc=open_native_database(raw,project,path,root)
        if current is not None and current!=raw:
            if not doc.same_structure(doc.reopen(current)):
                raise ValueError("WOLF_BASIC_COPIA_DISTINTA")
    return basic


def locale_observation(root,active,worker):
    """Observe only the private configuration; never force a language."""
    try:next_folder=native_basic_folder(root)
    except (OSError,ValueError):
        worker['native_locale_read']='retry'
        return False
    changed=next_folder!=active
    worker.update(native_basic_folder=active,native_locale_next_boot=next_folder,
                  native_locale_changed=changed,native_locale_read='ok',
                  native_locale_restart_required=changed)
    if changed:worker['presentation_verified']=False
    return changed


def event_page_queue(primary,groups,opening,repair,labels,ordered):
    """Prioritize complete primary assemblies, then alternatives. Each
    group's first pages advance before a very large event monopolizes OPUS.
    Input and output are translation keys, not resource bytes."""
    from collections import deque
    primary=set(primary)
    result={}
    def add(keys):
        for key in keys:
            if key in primary:result.setdefault(key,None)
    add(opening)
    add(list(repair)[:128])
    add(list(labels)[:128])
    queues=deque(deque(dict.fromkeys(keys)) for keys in groups if keys)
    while queues:
        q=queues.popleft()
        for _ in range(min(12,len(q))):
            add((q.popleft(),))
        if q:queues.append(q)
    add(ordered)
    result.update((key,None) for key in ordered if key not in result)
    return list(result)
