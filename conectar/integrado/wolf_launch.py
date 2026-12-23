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


def verify_native_basic(home, folder):
    """Validate a complete existing loose localization before choosing it.
    No decoding of unknown native formats. Game.dat and TileSetData.dat
    merely have to be present; their runtime validity is not asserted.
    """
    from pathlib import Path
    from wolf_memory import ordinary
    from wolf_text import Resource
    root = Path(home)
    data = root / "Data"
    basic = data / folder
    if not all(ordinary(x) and x.is_dir() for x in (root, data, basic)):
        raise ValueError("WOLF_BASIC_FALTA")
    if any((data / (folder + ext)).exists() or (data / (folder + ext)).is_symlink()
           for ext in (".wolf", ".data")):
        raise ValueError("WOLF_BASIC_PAQUETE_AMBIGUO")
    for name in (*NATIVE_CORE, "Game.dat", "TileSetData.dat"):
        path = basic / name
        if not ordinary(path) or not path.is_file() or not 0 < path.stat().st_size <= 32 << 20:
            raise ValueError("WOLF_BASIC_INCOMPLETA")
        if name not in NATIVE_CORE:
            continue
        raw = path.read_bytes()
        if name == "CommonEvent.dat":
            if raw[:6] != b"\0W\0\0OL" or raw[7:10] != b"FC\0":
                raise ValueError("WOLF_BASIC_ESTRUCTURA")
            Resource(raw)
        else:
            schema = path.with_suffix(".project")
            # For alternate locales require their own native project; do not
            # accidentally reuse a dump belonging to another locale.
            if not ordinary(schema) or not schema.is_file() or not 0 < schema.stat().st_size <= 16 << 20:
                raise ValueError("WOLF_BASIC_ESQUEMA")
            if raw[:6] != b"\0W\0\0OL" or raw[7:10] != b"FM\0":
                raise ValueError("WOLF_BASIC_ESTRUCTURA")
            Resource(raw, schema.read_bytes())
    return basic
