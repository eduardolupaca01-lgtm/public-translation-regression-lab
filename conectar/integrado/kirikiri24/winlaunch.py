"""Clean Windows process launch and verified game-process tracking."""
import ctypes as C, os, subprocess, sys, time
from pathlib import Path

def clean_environment(env=None, bundle=None):
    env=dict(os.environ if env is None else env)
    bundle=str(bundle if bundle is not None else getattr(sys,'_MEIPASS',''))
    for k in list(env):
        if k.upper() in ('TCL_LIBRARY','TK_LIBRARY','PYTHONHOME','PYTHONPATH','_MEIPASS2') or k.upper().startswith('_PYI_'):
            env.pop(k,None)
        elif k.upper()=='PATH' and bundle:
            env[k]=os.pathsep.join(p for p in env[k].split(os.pathsep) if not p.strip('"').casefold().startswith(bundle.casefold()))
    env['PYINSTALLER_RESET_ENVIRONMENT']='1'
    return env

def reset_dll_directory():
    if os.name=='nt':
        from ctypes import wintypes as w
        f=C.WinDLL('kernel32',use_last_error=True).SetDllDirectoryW
        f.argtypes=[w.LPCWSTR];f.restype=w.BOOL
        if not f(None):raise OSError(C.get_last_error(),'SetDllDirectoryW')

def spawn_game(exe,args=()):
    # Launch the original executable and working directory; no copies or arguments.
    return subprocess.Popen([str(exe),*args],cwd=str(exe.parent),env=clean_environment())

if os.name=='nt':
    from ctypes import wintypes as w
    K=C.WinDLL('kernel32',use_last_error=True);U=C.WinDLL('user32',use_last_error=True)
    class PE(C.Structure):
        _fields_=[('size',w.DWORD),('usage',w.DWORD),('pid',w.DWORD),('heap',C.c_size_t),('module',w.DWORD),('threads',w.DWORD),('parent',w.DWORD),('priority',w.LONG),('flags',w.DWORD),('exe',w.WCHAR*260)]
    def api(d,n,rs,ts):
        f=getattr(d,n);f.restype=rs;f.argtypes=ts;return f
    snapshot=api(K,'CreateToolhelp32Snapshot',w.HANDLE,[w.DWORD,w.DWORD])
    first=api(K,'Process32FirstW',w.BOOL,[w.HANDLE,C.POINTER(PE)])
    nextp=api(K,'Process32NextW',w.BOOL,[w.HANDLE,C.POINTER(PE)])
    close=api(K,'CloseHandle',w.BOOL,[w.HANDLE])
    op=api(K,'OpenProcess',w.HANDLE,[w.DWORD,w.BOOL,w.DWORD])
    image=api(K,'QueryFullProcessImageNameW',w.BOOL,[w.HANDLE,w.DWORD,w.LPWSTR,C.POINTER(w.DWORD)])
    foreground=api(U,'GetForegroundWindow',w.HWND,[])
    pidof=api(U,'GetWindowThreadProcessId',w.DWORD,[w.HWND,C.POINTER(w.DWORD)])
    windowclass=api(U,'GetClassNameW',C.c_int,[w.HWND,w.LPWSTR,C.c_int])
    def processes():
        h=snapshot(2,0)
        if not h or h==C.c_void_p(-1).value:return {}
        rows={};p=PE();p.size=C.sizeof(p)
        try:
            if first(h,C.byref(p)):
                while True:
                    rows[int(p.pid)]=(int(p.parent),p.exe)
                    if not nextp(h,C.byref(p)):break
        finally:close(h)
        return rows
    def pathof(pid):
        h=op(0x1000,False,pid)
        if not h:return None
        try:
            buf=C.create_unicode_buffer(32768);n=w.DWORD(len(buf))
            return Path(buf.value) if image(h,0,buf,C.byref(n)) else None
        finally:close(h)
    def fg_pid():
        h=foreground();p=w.DWORD()
        if h:pidof(h,C.byref(p))
        return p.value
    def fg_is_dialog():
        h=foreground();b=C.create_unicode_buffer(128)
        return bool(h and windowclass(h,b,len(b)) and b.value=='#32770')
    def norm(p):return os.path.normcase(os.path.abspath(p))
    class Tracker:
        def __init__(self,exe,proc,preexisting=None):
            self.exe=exe;self.root=exe.parent;self.proc=proc;self.known={proc.pid};self.live={proc.pid};self.last=0;self.last_alive=time.monotonic();self.ever=False;self.pid=proc.pid
            self.preexisting=set(preexisting or ())-{proc.pid}
        def tick(self):
            now=time.monotonic()
            if now-self.last>=.5:
                self.last=now;rows=processes();new=set()
                for pid,(parent,name) in rows.items():
                    if pid in self.preexisting or (pid not in self.known and parent not in self.known and name.casefold()!=self.exe.name.casefold()):continue
                    path=pathof(pid)
                    if not path:continue
                    exact=norm(path)==norm(self.exe)
                    descendant=parent in self.known and norm(path.parent)==norm(self.root) and not name.casefold().endswith(' ia.exe')
                    if exact or descendant or pid==self.proc.pid and exact:new.add(pid)
                self.known.update(new);self.live=new
                if self.proc.poll() is None:self.live.add(self.proc.pid)
                if self.live:self.last_alive=now
            active=fg_pid()
            if active in self.live and not fg_is_dialog():self.pid=active;self.ever=True
            elif self.pid not in self.live:self.pid=min(self.live,default=0)
            return bool(self.live) or now-self.last_alive<(5 if self.ever else 25)
    def game_running(exe):
        return any(name.casefold()==exe.name.casefold() and (p:=pathof(pid)) and norm(p)==norm(exe) for pid,(_,name) in processes().items())
