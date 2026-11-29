"""R14 read-only smoke of the actual native Windows Servidor GUI.
Use only the process spawned here; no unrelated windows, files, or input.
The native window-message dispatch checks navigation, not physical mouse use.
"""
import argparse
import ctypes
from ctypes import wintypes
from pathlib import Path
import subprocess
import sys
import time


def smoke(exe):
    if sys.platform!="win32":
        raise RuntimeError("Native Windows GUI required")
    u=ctypes.WinDLL("user32",use_last_error=True)
    hwnd_t=wintypes.HWND
    def api(name,types,result):
        fn=getattr(u,name)
        fn.argtypes=types
        fn.restype=result
        return fn
    callback_t=ctypes.WINFUNCTYPE(wintypes.BOOL,hwnd_t,wintypes.LPARAM)
    enum=api("EnumWindows",[callback_t,wintypes.LPARAM],wintypes.BOOL)
    threadpid=api("GetWindowThreadProcessId",[hwnd_t,ctypes.POINTER(wintypes.DWORD)],wintypes.DWORD)
    cls=api("GetClassNameW",[hwnd_t,wintypes.LPWSTR,ctypes.c_int],ctypes.c_int)
    title=api("GetWindowTextW",[hwnd_t,wintypes.LPWSTR,ctypes.c_int],ctypes.c_int)
    item=api("GetDlgItem",[hwnd_t,ctypes.c_int],hwnd_t)
    visible=api("IsWindowVisible",[hwnd_t],wintypes.BOOL)
    enabled=api("IsWindowEnabled",[hwnd_t],wintypes.BOOL)
    post=api("PostMessageW",[hwnd_t,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM],wintypes.BOOL)
    proc=subprocess.Popen([str(exe)],cwd=exe.parent)
    try:
        def wait(label,predicate,seconds=30):
            end=time.monotonic()+seconds
            while time.monotonic()<end:
                if proc.poll() is not None:
                    raise RuntimeError("Servidor GUI exited: "+str(proc.returncode))
                result=predicate()
                if result:
                    return result
                time.sleep(.1)
            raise RuntimeError("Native GUI deadline: "+label)
        def find():
            found=[]
            @callback_t
            def scan(window,_):
                pid=wintypes.DWORD()
                threadpid(window,ctypes.byref(pid))
                if pid.value==proc.pid and visible(window):
                    buf=ctypes.create_unicode_buffer(256)
                    cls(window,buf,len(buf))
                    if buf.value=="SERVIDOR_INDEPENDIENTE_RPG_V2":
                        found.append(window)
                return True
            enum(scan,0)
            if len(found)>1:
                raise RuntimeError("Multiple Servidor main windows")
            return found[0] if found else None
        window=wait("main window",find)
        buf=ctypes.create_unicode_buffer(512)
        title(window,buf,len(buf))
        if "Servidor R46" not in buf.value:
            raise RuntimeError("Unexpected Servidor UI title")
        controls={id_:item(window,id_) for id_ in (301,303,113,114,115,116,117,118)}
        if any(not h for h in controls.values()):
            raise RuntimeError("Native Godot navigation or actions missing")
        def select(id_):
            if not visible(controls[id_]) or not enabled(controls[id_]):
                raise RuntimeError("Navigation disabled")
            if not post(window,0x0111,id_,controls[id_]):
                raise RuntimeError("Native navigation dispatch failed")
        def godot_page():
            return bool(visible(controls[113]) and enabled(controls[113])
                        and all(visible(controls[i]) for i in (114,115,116))
                        and all(not enabled(controls[i]) for i in (114,115,116,117,118))
                        and not visible(controls[117]) and not visible(controls[118]))
        select(303)
        wait("Godot unselected page",godot_page)
        select(301)
        wait("leave Godot page",lambda:all(not visible(controls[i]) for i in (113,114,115,116,117,118)))
        select(303)
        wait("return to Godot page",godot_page)
        if not post(window,0x0010,0,0):
            raise RuntimeError("Native GUI close dispatch failed")
        if proc.wait(timeout=30)!=0:
            raise RuntimeError("Native GUI did not close cleanly")
        print("GODOT_R14_NATIVE_SERVIDOR_GUI_NAVIGATION_PASS",flush=True)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--servidor",type=Path,required=True)
    a=p.parse_args()
    smoke(a.servidor.resolve(strict=True))
