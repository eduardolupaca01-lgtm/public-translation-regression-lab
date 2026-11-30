"""Actual Win32 preview GUI navigation. Only this spawned process is touched."""
import argparse,ctypes,subprocess,sys,time
from ctypes import wintypes as w
from pathlib import Path
def smoke(exe):
    if sys.platform!="win32":raise RuntimeError("Windows required")
    u=ctypes.WinDLL("user32",use_last_error=True)
    def api(name,args,result):
        f=getattr(u,name);f.argtypes=args;f.restype=result;return f
    CB=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    enum=api("EnumWindows",[CB,w.LPARAM],w.BOOL)
    pid=api("GetWindowThreadProcessId",[w.HWND,ctypes.POINTER(w.DWORD)],w.DWORD)
    title=api("GetWindowTextW",[w.HWND,w.LPWSTR,ctypes.c_int],ctypes.c_int)
    item=api("GetDlgItem",[w.HWND,ctypes.c_int],w.HWND)
    visible=api("IsWindowVisible",[w.HWND],w.BOOL)
    enabled=api("IsWindowEnabled",[w.HWND],w.BOOL)
    post=api("PostMessageW",[w.HWND,w.UINT,w.WPARAM,w.LPARAM],w.BOOL)
    proc=subprocess.Popen([str(exe)],cwd=exe.parent)
    def wait(name,pred):
        end=time.monotonic()+40
        while time.monotonic()<end:
            if proc.poll() is not None:raise RuntimeError("preview exited")
            v=pred()
            if v:return v
            time.sleep(.1)
        raise RuntimeError("timeout:"+name)
    try:
        def find():
            found=[]
            @CB
            def scan(h,_):
                n=w.DWORD();pid(h,ctypes.byref(n))
                if n.value==proc.pid and visible(h):
                    s=ctypes.create_unicode_buffer(256);title(h,s,len(s))
                    if s.value.startswith("Servidor R47"):found.append(h)
                return True
            enum(scan,0)
            return found[0] if len(found)==1 else None
        h=wait("main",find)
        ids=[300,301,302,303,304,305,100,107,109,113,119,120,121]
        controls={i:item(h,i) for i in ids}
        if not all(controls.values()):raise RuntimeError("missing controls")
        def select(i):
            if not enabled(controls[i]) or not post(h,0x111,i,controls[i]):raise RuntimeError("nav")
        for nav,action in [(304,119),(300,109),(301,100),(302,107),(303,113),(304,119)]:
            select(nav);wait(str(nav),lambda:bool(visible(controls[action])) and all(not visible(controls[x]) for x in (100,107,109,113,119) if x!=action))
            if nav==304:
                if enabled(controls[121]) or enabled(controls[120]) or not enabled(controls[119]):raise RuntimeError("release hold or action guard")
        if enabled(controls[305]):raise RuntimeError("unimplemented slot enabled")
        if not post(h,0x10,0,0) or proc.wait(timeout=30)!=0:raise RuntimeError("close")
        print("UNITY_R10_NATIVE_WIN32_FIVE_NAVIGATION_PASS")
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=10)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--exe",type=Path,required=True);smoke(p.parse_args().exe.resolve(strict=True))
