"""R25 QA-only Windows input for the PID-owned publisher game.

Reuse the R24 native visual verifier, character creation and dialog detection.
Only send physical input to the foreground game, never to other windows.
No hooks, remote memory, injected DLL, or substitute game UI.
"""
import ctypes,os,time
from ctypes import wintypes as w
from pathlib import Path
import gameplay as g
from PIL import ImageGrab

def client_point(bounds,x,y):
    if not 0<=x<320 or not 0<=y<200:raise ValueError("native-click")
    left,top,scale=g.screen_geometry(bounds)
    pt=(round(left+x*scale),round(top+y*scale))
    if not bounds[0]<=pt[0]<bounds[2] or not bounds[1]<=pt[1]<bounds[3]:
        raise ValueError("native-click-outside-client")
    return pt

def typing_events(value):
    # This fixture name is deliberate, never an account or user name.
    if value!="Unity QA":raise ValueError("unexpected-fixture-name")
    return [(ord(c.upper()) if c!=" " else 0x20,c.isupper()) for c in value]

class WinDesktop:
    def __init__(self,pid):
        if os.name!="nt":raise RuntimeError("windows-required")
        self.pid=pid;self.u=ctypes.WinDLL("user32",use_last_error=True)
        def api(name,args,result):
            f=getattr(self.u,name);f.argtypes=args;f.restype=result;return f
        dpi=api("SetProcessDPIAware",[],w.BOOL);aware=api("IsProcessDPIAware",[],w.BOOL)
        dpi()
        if not aware():raise RuntimeError("windows-dpi-awareness")
        self.pid_for=api("GetWindowThreadProcessId",[w.HWND,ctypes.POINTER(w.DWORD)],w.DWORD)
        self.foreground=api("GetForegroundWindow",[],w.HWND)
        self.set_foreground=api("SetForegroundWindow",[w.HWND],w.BOOL)
        self.at_point=api("WindowFromPoint",[w.POINT],w.HWND)
        self.set_cursor=api("SetCursorPos",[ctypes.c_int,ctypes.c_int],w.BOOL)
        self.get_cursor=api("GetCursorPos",[ctypes.POINTER(w.POINT)],w.BOOL)
        self.mouse=api("mouse_event",[w.DWORD,w.DWORD,w.DWORD,w.DWORD,ctypes.c_size_t],None)
        self.keyboard=api("keybd_event",[w.BYTE,w.BYTE,w.DWORD,ctypes.c_size_t],None)
    def owns(self,hwnd):
        if not hwnd:return False
        owner=w.DWORD();self.pid_for(hwnd,ctypes.byref(owner))
        return owner.value==self.pid
    def require(self,hwnd):
        if not self.owns(hwnd) or self.foreground()!=hwnd:
            raise RuntimeError("wrong-input-window")
    def focus(self,hwnd):
        if not self.owns(hwnd):raise RuntimeError("foreign-window")
        self.set_foreground(hwnd)
        for _ in range(12):
            if self.foreground()==hwnd:return
            time.sleep(.1)
        raise RuntimeError("wrong-input-window")
    def click(self,hwnd,point,count):
        if not isinstance(count,int) or not 1<=count<=32:raise ValueError("click-count")
        self.require(hwnd)
        if not self.set_cursor(*point):raise RuntimeError("cursor-position")
        for _ in range(count):
            self.require(hwnd)
            pt=w.POINT()
            if not self.get_cursor(ctypes.byref(pt)) or (pt.x,pt.y)!=point or not self.owns(self.at_point(pt)):
                raise RuntimeError("wrong-input-point")
            self.mouse(0x0002,0,0,0,0)
            try:time.sleep(.055)
            finally:self.mouse(0x0004,0,0,0,0)
            time.sleep(.095)
    def press(self,hwnd,code,shift=False):
        self.require(hwnd)
        if shift:self.keyboard(0x10,0,0,0)
        try:
            self.require(hwnd)
            self.keyboard(code,0,0,0)
            try:time.sleep(.065)
            finally:self.keyboard(code,0,2,0)
        finally:
            if shift:self.keyboard(0x10,0,2,0)
        time.sleep(.09)

class WindowsDriver(g.Driver):
    def __init__(self,proc,arena,paths,root,report):
        super().__init__(proc,arena,paths,root,report)
        self.desktop=WinDesktop(proc.pid)
    def capture(self):
        from visual_probe import win_window
        self.check()
        win=win_window(self.proc.pid)
        if not win:raise RuntimeError("owned-window-unavailable")
        self.window,self.bounds=win
        self.desktop.require(self.window)
        x,y,s=g.screen_geometry(self.bounds)
        self.last_frame=ImageGrab.grab(bbox=(round(x),round(y),round(x+320*s),round(y+200*s))).convert("RGB")
        self.desktop.require(self.window)
        return self.last_frame
    def focus(self):
        self.capture();self.desktop.focus(self.window)
    def key(self,key):
        if key not in ("space","Escape","Return"):raise ValueError("unapproved-key")
        self.focus();self.desktop.press(self.window,{"space":0x20,"Escape":0x1b,"Return":0x0d}[key]);time.sleep(.55)
    def click(self,x,y,count=1):
        self.focus()
        self.desktop.click(self.window,client_point(self.bounds,x,y),count)
        time.sleep(.6)
    def command(self,*args):
        # R24's only direct command in the inherited wizard is fixture typing.
        if tuple(args[:4])!=("type","--clearmodifiers","--delay","90") or len(args)!=5:
            raise ValueError("unexpected-r24-input")
        self.focus()
        for key,shift in typing_events(args[4]):self.desktop.press(self.window,key,shift)
