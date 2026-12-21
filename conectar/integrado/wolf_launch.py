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
