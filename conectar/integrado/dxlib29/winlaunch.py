"""Clean Windows process launch and verified game-process tracking."""
import ctypes as C, os, subprocess, sys, time, hashlib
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

def legacy_ansi(raw):
    return b'GetModuleFileNameA' in raw and b'GetModuleFileNameW' not in raw and b'GetCommandLineA' in raw

def representable(path,acp):
    try:str(path).encode('cp'+str(acp),errors='strict');return True
    except (UnicodeError,LookupError):return False

def same_file(a,b):
    try:return os.path.samefile(a,b)
    except OSError:return os.path.normcase(os.path.abspath(a))==os.path.normcase(os.path.abspath(b))

def same_installation(path,exe):
    """Recognize same-file aliases and a second running copy of a game.
    Many different titles reuse a generic EXE. Require matching game data
    before reading and comparing a second binary from another directory.
    """
    path,exe=Path(path),Path(exe)
    if same_file(path,exe):return True
    if path.name.casefold()!=exe.name.casefold():return False
    try:
        def layout(root):
            return sorted((p.name.casefold(),p.stat().st_size) for p in root.iterdir()
                          if p.suffix.casefold()=='.xp3' and p.is_file() and not p.is_symlink())
        a=layout(exe.parent)
        if not a or not any(n for _,n in a) or layout(path.parent)!=a:return False
        if not path.is_file() or path.is_symlink() or not 0<path.stat().st_size==exe.stat().st_size<=64<<20:return False
        def digest(p):
            with p.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
        return digest(path)==digest(exe)
    except OSError:return False

class LaunchPath:
    def __init__(self,exe,actual=None,mode='original',owned=False):
        self.exe=Path(exe);self.actual=Path(actual or exe);self.mode=mode;self.owned=owned
    def cleanup(self):
        # Remove only a link created by this invocation, never the original.
        if self.owned and self.actual!=self.exe and same_file(self.actual,self.exe):
            try:self.actual.unlink()
            except OSError:pass

def compatible_path(exe,legacy=None,acp=None,shortfn=None):
    exe=Path(exe)
    if os.name!='nt' and acp is None:return LaunchPath(exe)
    if legacy is None:legacy=legacy_ansi(exe.read_bytes())
    if not legacy:return LaunchPath(exe)
    acp=acp or int(C.windll.kernel32.GetACP())
    if representable(exe,acp):return LaunchPath(exe)
    if shortfn is None:
        f=C.windll.kernel32.GetShortPathNameW
        def shortfn(path):
            buf=C.create_unicode_buffer(32768)
            n=f(str(path),buf,len(buf))
            return Path(buf.value) if 0<n<len(buf) else None
    short=shortfn(exe)
    if short and representable(short,acp) and same_file(short,exe):return LaunchPath(exe,short,'ansi-short-path')
    # Fall back to a same-file hard link in the original folder. Do not
    # create it when basename-specific external resources or signatures
    # could change the game's identity.
    parent=shortfn(exe.parent) or exe.parent
    if not representable(parent,acp) or not same_file(parent,exe.parent):
        raise ValueError('KIRIKIRI_RUTA_ANSI: mueve la carpeta a una ruta sin caracteres incompatibles')
    if any(p.is_file() and (p.name.casefold().startswith(exe.name.casefold()+'.') or (p.stem.casefold()==exe.stem.casefold() and p.name.casefold()!=exe.name.casefold())) for p in exe.parent.iterdir()):
        raise ValueError('KIRIKIRI_NOMBRE_ANSI: el juego tiene archivos asociados a su nombre; usa el idioma japonés de Windows')
    name='IA_Kiri_'+hashlib.sha256(str(exe).encode('utf8')).hexdigest()[:12]+'.exe'
    alias=parent/name
    owned=False
    try:
        os.link(exe,alias);owned=True
    except FileExistsError:
        if alias.is_symlink() or getattr(alias.lstat(),"st_file_attributes",0)&0x400 or not same_file(alias,exe):raise ValueError('KIRIKIRI_ALIAS_AJENO')
    if not same_file(alias,exe):raise ValueError('KIRIKIRI_ALIAS_INCORRECTO')
    return LaunchPath(exe,alias,'ansi-hardlink',owned)

def spawn_game(exe,args=(),actual=None):
    # Preserve the original working directory and file identity.
    exe=Path(exe);actual=Path(actual or exe)
    return subprocess.Popen([str(actual),*args],executable=str(actual),cwd=str(exe.parent),env=clean_environment())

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
    iswindow=api(U,'IsWindow',w.BOOL,[w.HWND])
    def window_pid(h):
        p=w.DWORD()
        if h and iswindow(h):pidof(h,C.byref(p))
        return p.value
    def fg_pid():
        h=foreground();p=w.DWORD()
        if h:pidof(h,C.byref(p))
        return p.value
    def fg_is_dialog():
        h=foreground();b=C.create_unicode_buffer(128)
        return bool(h and windowclass(h,b,len(b)) and b.value=='#32770')
    def norm(p):return os.path.normcase(os.path.abspath(p))
    class Tracker:
        def __init__(self,exe,proc,preexisting=None,actual=None,window_hint=None,helper=False):
            self.actual=Path(actual or exe);self.exe=Path(exe);self.root=self.exe.parent;self.proc=proc
            self.known={proc.pid};self.live=set();self.last=0;self.last_alive=time.monotonic();self.ever=False;self.pid=0
            self.preexisting=set(preexisting or ())-{proc.pid}
            self.window_hint=window_hint;self.helper=helper;self.hinted=0
        def tick(self):
            now=time.monotonic();active=fg_pid()
            if now-self.last>=.25 or active not in self.live:
                self.last=now;rows=processes();new=set();hint=0
                try:hint=window_pid(self.window_hint()) if self.window_hint else 0
                except (OSError,ValueError):pass
                self.hinted=hint
                for pid,(parent,name) in rows.items():
                    if pid in self.preexisting or self.helper and pid==self.proc.pid:continue
                    exact_name=name.casefold() in (self.exe.name.casefold(),self.actual.name.casefold())
                    if not (pid==active or pid==hint or pid in self.known or parent in self.known or exact_name):continue
                    path=pathof(pid)
                    if path:
                        exact=same_file(path,self.exe)
                        descendant=parent in self.known and norm(path.parent)==norm(self.root) and not name.casefold().endswith(' ia.exe')
                        if exact or descendant:new.add(pid)
                    elif pid==hint and exact_name:
                        # Fresh nonce-specific native HWND, plus the expected
                        # executable name, when the OS refuses path queries.
                        new.add(pid)
                self.known.update(new);self.live=new
                if not self.helper and self.proc.poll() is None:self.live.add(self.proc.pid)
                if self.live:self.last_alive=now
            if active in self.live and not fg_is_dialog():self.pid=active;self.ever=True
            elif self.pid not in self.live:self.pid=self.hinted if self.hinted in self.live else min(self.live,default=0)
            return bool(self.live) or self.proc.poll() is None or now-self.last_alive<(5 if self.ever else 25)
    def game_running(exe,rows=None):
        for pid,(_,name) in (processes() if rows is None else rows).items():
            if name.casefold()!=exe.name.casefold() and not name.casefold().startswith('ia_kiri_') and '~' not in name:continue
            path=pathof(pid)
            if path and same_installation(path,exe):return pid
        return 0

