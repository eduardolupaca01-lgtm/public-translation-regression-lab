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

def startup_mode(config,pending,variable_dialogues):
    """Keep existing complete preparation for small catalogs and explicit full."""
    if config in ('30s','fast'):return '30s'
    if config=='full':return 'full'
    if pending>8000 or (variable_dialogues and pending>3000):return 'auto-30s'
    return 'full'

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
