"""Windows process-name presence guard, read-only. Never opens/kills a game.
Conservatively hold when any process has the same executable basename.
This is not a security boundary against a concurrent launch.
"""
import ctypes,os
from pathlib import Path
def ensure_closed(exe):
    if os.name!="nt":raise RuntimeError("UNITY_R15_WINDOWS_REQUIRED")
    from ctypes import wintypes as w
    class Entry(ctypes.Structure):
        _fields_=[("dwSize",w.DWORD),("cntUsage",w.DWORD),("th32ProcessID",w.DWORD),
          ("th32DefaultHeapID",ctypes.c_size_t),("th32ModuleID",w.DWORD),("cntThreads",w.DWORD),
          ("th32ParentProcessID",w.DWORD),("pcPriClassBase",w.LONG),("dwFlags",w.DWORD),("szExeFile",w.WCHAR*260)]
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD];k.CreateToolhelp32Snapshot.restype=w.HANDLE
    k.Process32FirstW.argtypes=[w.HANDLE,ctypes.POINTER(Entry)];k.Process32FirstW.restype=w.BOOL
    k.Process32NextW.argtypes=[w.HANDLE,ctypes.POINTER(Entry)];k.Process32NextW.restype=w.BOOL
    k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
    snap=k.CreateToolhelp32Snapshot(2,0)
    if snap in (None,ctypes.c_void_p(-1).value):raise RuntimeError("UNITY_R15_PROCESS_QUERY")
    try:
        entry=Entry();entry.dwSize=ctypes.sizeof(entry)
        ok=k.Process32FirstW(snap,ctypes.byref(entry))
        if not ok:raise RuntimeError("UNITY_R15_PROCESS_QUERY")
        while ok:
            if entry.szExeFile.casefold()==Path(exe).name.casefold():raise RuntimeError("UNITY_R15_CLOSE_GAME_FIRST")
            ctypes.set_last_error(0)
            ok=k.Process32NextW(snap,ctypes.byref(entry))
        if ctypes.get_last_error()!=18:raise RuntimeError("UNITY_R15_PROCESS_QUERY")
    finally:k.CloseHandle(snap)
