"""Exercise the actual compiled Win32 UI and its own embedded worker.
Only messages to windows belonging to the process we launch. The game is not
executed. No external tool required by the product; this is CI instrumentation.
"""
import argparse,csv,ctypes,subprocess,sys,time
from ctypes import wintypes as w
from pathlib import Path
import r32_approval as approval
import r32_transaction as txn
def smoke(exe,game,doc):
    if sys.platform!="win32":raise RuntimeError("Windows required")
    u=ctypes.WinDLL("user32",use_last_error=True)
    def api(n,a,r):
        f=getattr(u,n);f.argtypes=a;f.restype=r;return f
    CB=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    enum=api("EnumWindows",[CB,w.LPARAM],w.BOOL)
    children=api("EnumChildWindows",[w.HWND,CB,w.LPARAM],w.BOOL)
    pid=api("GetWindowThreadProcessId",[w.HWND,ctypes.POINTER(w.DWORD)],w.DWORD)
    title=api("GetWindowTextW",[w.HWND,w.LPWSTR,ctypes.c_int],ctypes.c_int)
    cls=api("GetClassNameW",[w.HWND,w.LPWSTR,ctypes.c_int],ctypes.c_int)
    item=api("GetDlgItem",[w.HWND,ctypes.c_int],w.HWND)
    cid=api("GetDlgCtrlID",[w.HWND],ctypes.c_int)
    visible=api("IsWindowVisible",[w.HWND],w.BOOL)
    enabled=api("IsWindowEnabled",[w.HWND],w.BOOL)
    post=api("PostMessageW",[w.HWND,w.UINT,w.WPARAM,w.LPARAM],w.BOOL)
    send=api("SendMessageTimeoutW",[w.HWND,w.UINT,w.WPARAM,w.LPARAM,w.UINT,w.UINT,ctypes.POINTER(ctypes.c_size_t)],ctypes.c_size_t)
    proc=subprocess.Popen([str(exe)],cwd=exe.parent)
    targets={game.parent/name:pins for name,pins in approval.TARGETS.items()}
    if txn.inventory(game.parent)!=doc["base"]["inventory"]:
        raise RuntimeError("r29-fixture-originals")
    def matches(index):
        return all(approval.digest(p)==pins[index] for p,pins in targets.items())
    def get(fn,h):
        buf=ctypes.create_unicode_buffer(512);fn(h,buf,len(buf));return buf.value
    def wait(name,pred,seconds=45):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if proc.poll() is not None:raise RuntimeError("GUI exited:"+name)
            v=pred()
            if v:return v
            time.sleep(.12)
        raise RuntimeError("UNITY_R22_GUI_TIMEOUT:"+name)
    def find(pred):
        found=[]
        @CB
        def visit(h,_):
            n=w.DWORD();pid(h,ctypes.byref(n))
            if n.value==proc.pid and visible(h) and pred(h):found.append(h)
            return True
        enum(visit,0);return found[0] if len(found)==1 else None
    def click(parent,i):
        h=item(parent,i)
        if not h or not visible(h) or not enabled(h) or not post(parent,0x111,i,h):raise RuntimeError("button:"+str(i))
    try:
        h=wait("main",lambda:find(lambda x:get(title,x).startswith("Servidor R47")))
        click(h,304)
        wait("unity",lambda:visible(item(h,119)))
        click(h,119)
        dialog=wait("file-selector",lambda:find(lambda x:get(cls,x)=="#32770" and "COPIA cerrada" in get(title,x)))
        def editor():
            found=[]
            @CB
            def visit(x,_):
                if visible(x) and enabled(x) and get(cls,x)=="Edit":
                    found.append((cid(x),x))
                return True
            children(dialog,visit,0)
            direct=[x for i,x in found if i==1152]
            return direct[0] if len(direct)==1 else found[0][1] if len(found)==1 else None
        edit=wait("filename-edit",editor)
        pathbuf=ctypes.create_unicode_buffer(str(game));out=ctypes.c_size_t()
        if not send(edit,0x000C,0,ctypes.addressof(pathbuf),2,5000,ctypes.byref(out)):raise RuntimeError("selector-set-text")
        click(dialog,1)
        wait("selected",lambda:enabled(item(h,120)))
        click(h,120)
        wait("recognized",lambda:enabled(item(h,122)),120)
        if enabled(item(h,121)):raise RuntimeError("universal-install-unlocked")
        click(h,122)
        wait("installed",lambda:enabled(item(h,123)) and matches(1),900)
        cache=game.parent/"IA Traductora"/".local"/"Unity"/txn.CACHE
        receipt=txn.check_cache(cache,approval.TARGETS,approval.m.labels.sha(approval.m.labels.encode(doc)))
        if receipt["neural_calls"]!=18:
            raise RuntimeError("r29-fresh-neural-count")
        click(h,123)
        wait("restored",lambda:enabled(item(h,122)) and matches(0),180)
        if txn.inventory(game.parent)!=doc["base"]["inventory"]:
            raise RuntimeError("r29-gui-originals-drift")
        if not post(h,0x10,0,0) or proc.wait(timeout=30)!=0:raise RuntimeError("gui-close")
        print("UNITY_R32_ACTUAL_GUI_IL2CPP_OPUS_17_ROWS_3_TMP_EXACT_RESTORE_PASS",flush=True)
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=10)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--exe",type=Path,required=True);a.add_argument("--game",type=Path,required=True);a.add_argument("--approval",type=Path,required=True);v=a.parse_args()
    smoke(v.exe.resolve(strict=True),v.game.resolve(strict=True),approval.validate(approval.m.labels.read(v.approval)))
