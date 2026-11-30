"""Exercise the actual compiled Win32 UI and its own embedded worker.
Only messages to windows belonging to the process we launch. The game is not
executed. No external tool required by the product; this is CI instrumentation.
"""
import argparse,csv,ctypes,subprocess,sys,time
from ctypes import wintypes as w
from pathlib import Path
def smoke(exe,game):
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
    target=game.parent/"DaggerfallUnity_Data/StreamingAssets/Text/Internal_Strings.csv"
    menu=target.with_name("MainMenu.txt")
    original=menu.read_bytes()
    quest=target.with_name("Quests")/"_TUTOR__-LOC.txt"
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
        wait("installed",lambda:enabled(item(h,123)) and target.is_file() and quest.is_file(),600)
        with target.open(encoding="utf-8-sig",newline="") as f:
            rows=list(csv.reader(f))
        if rows[0]!=["Key","Value"] or len(rows)!=35 or len({x[0] for x in rows[1:]})!=34:raise RuntimeError("gui-catalog")
        if menu.read_bytes()==original or b"Mostrar carpetas ocultas" not in menu.read_bytes():raise RuntimeError("gui-menu")
        data=quest.read_bytes()
        if b"QRC:" not in data or b"QBN:" in data:raise RuntimeError("gui-native-quest")
        click(h,123)
        wait("restored",lambda:enabled(item(h,122)) and not target.exists() and not quest.exists(),120)
        if menu.read_bytes()!=original:raise RuntimeError("gui-restore-drift")
        if not post(h,0x10,0,0) or proc.wait(timeout=30)!=0:raise RuntimeError("gui-close")
        print("UNITY_R22_ACTUAL_GUI_SELECT_ANALYZE_INSTALL_36_AND_6_QUEST_RESTORE_PASS",flush=True)
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=10)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--exe",type=Path,required=True);a.add_argument("--game",type=Path,required=True);v=a.parse_args()
    smoke(v.exe.resolve(strict=True),v.game.resolve(strict=True))
