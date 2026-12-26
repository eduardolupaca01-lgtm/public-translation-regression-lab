"""Non-activating Win32 F10 status badge. No keyboard capture or game input edits."""
import ctypes as C,os
from ctypes import wintypes as w
if os.name=="nt":
    U=C.WinDLL("user32",use_last_error=True);G=C.WinDLL("gdi32",use_last_error=True);K=C.WinDLL("kernel32",use_last_error=True)
    H=w.HANDLE;L=C.c_ssize_t;P=C.c_void_p;D=w.DWORD;I=C.c_int
    WNDPROC=C.WINFUNCTYPE(L,w.HWND,w.UINT,w.WPARAM,w.LPARAM)
    ENUMPROC=C.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    class WC(C.Structure):
        _fields_=[("style",w.UINT),("proc",WNDPROC),("extra",I),("extra_win",I),("instance",H),("icon",H),("cursor",H),("brush",H),("menu",w.LPCWSTR),("name",w.LPCWSTR)]
    class PAINT(C.Structure):
        _fields_=[("dc",H),("erase",w.BOOL),("rect",w.RECT),("restore",w.BOOL),("inc",w.BOOL),("reserved",C.c_byte*32)]
    def api(lib,n,rest,args):
        f=getattr(lib,n);f.restype=rest;f.argtypes=args;return f
    module=api(K,"GetModuleHandleW",H,[w.LPCWSTR])
    register=api(U,"RegisterClassW",w.WORD,[C.POINTER(WC)])
    unregister=api(U,"UnregisterClassW",w.BOOL,[w.LPCWSTR,H])
    create=api(U,"CreateWindowExW",w.HWND,[D,w.LPCWSTR,w.LPCWSTR,D,I,I,I,I,w.HWND,H,H,P])
    destroy=api(U,"DestroyWindow",w.BOOL,[w.HWND])
    default=api(U,"DefWindowProcW",L,[w.HWND,w.UINT,w.WPARAM,w.LPARAM])
    begin=api(U,"BeginPaint",H,[w.HWND,C.POINTER(PAINT)])
    end=api(U,"EndPaint",w.BOOL,[w.HWND,C.POINTER(PAINT)])
    fill=api(U,"FillRect",I,[H,C.POINTER(w.RECT),H])
    draw=api(U,"DrawTextW",I,[H,w.LPCWSTR,I,C.POINTER(w.RECT),w.UINT])
    brush=api(G,"CreateSolidBrush",H,[D]);delete=api(G,"DeleteObject",w.BOOL,[H])
    font=api(G,"CreateFontW",H,[I,I,I,I,I,D,D,D,D,D,D,D,D,w.LPCWSTR])
    select=api(G,"SelectObject",H,[H,H]);bk=api(G,"SetBkMode",I,[H,I]);fgcolor=api(G,"SetTextColor",D,[H,D])
    enum=api(U,"EnumWindows",w.BOOL,[ENUMPROC,w.LPARAM]);visible=api(U,"IsWindowVisible",w.BOOL,[w.HWND])
    iconic=api(U,"IsIconic",w.BOOL,[w.HWND])
    pidof=api(U,"GetWindowThreadProcessId",D,[w.HWND,C.POINTER(D)])
    rect=api(U,"GetClientRect",w.BOOL,[w.HWND,C.POINTER(w.RECT)])
    screen=api(U,"ClientToScreen",w.BOOL,[w.HWND,C.POINTER(w.POINT)])
    foreground=api(U,"GetForegroundWindow",w.HWND,[])
    show=api(U,"ShowWindow",w.BOOL,[w.HWND,I])
    pos=api(U,"SetWindowPos",w.BOOL,[w.HWND,w.HWND,I,I,I,I,w.UINT])
    invalidate=api(U,"InvalidateRect",w.BOOL,[w.HWND,P,w.BOOL])
    update=api(U,"UpdateWindow",w.BOOL,[w.HWND])
    async_key=api(U,"GetAsyncKeyState",C.c_short,[I])
    def color(r,g,b):return r|(g<<8)|(b<<16)
    class HUD:
        def __init__(self,root=None):
            self.shown=False;self.ever_shown=False;self.expanded=False;self.held=False;self.f10_count=0;self.info="";self.error="";self.foreground_pid=0;self.window=0
            self.instance=module(None);self.cls="IA_Lancarse_Status_"+str(os.getpid())
            self.bg=brush(color(33,23,45));self.accent=brush(color(171,100,224));self.font=font(-15,0,0,0,400,0,0,0,1,0,0,5,0,"Segoe UI")
            self.proc=WNDPROC(self.wndproc);wc=WC(0,self.proc,0,0,self.instance,None,None,self.bg,None,self.cls)
            if not register(C.byref(wc)):raise OSError(C.get_last_error(),"HUD_REGISTER")
            self.handle=create(0x08000000|0x80|0x8|0x20,self.cls,"IA Traductora | LANCARSE | F10",0x80000000,0,0,260,28,None,None,self.instance,None)
            if not self.handle:raise OSError(C.get_last_error(),"HUD_CREATE")
        def wndproc(self,h,msg,wp,lp):
            if msg==0x84:return -1 # HTTRANSPARENT
            if msg==0x21:return 3 # MA_NOACTIVATE
            if msg==0x14:return 1
            if msg==0x0f:
                p=PAINT();dc=begin(h,C.byref(p))
                try:
                    r=w.RECT();rect(h,C.byref(r));fill(dc,C.byref(r),self.bg);stripe=w.RECT(0,0,3,r.bottom);fill(dc,C.byref(stripe),self.accent)
                    old=select(dc,self.font);bk(dc,1);fgcolor(dc,color(236,219,247))
                    text="IA Traductora | LANCARSE | F10"+("\n"+self.info if self.expanded else "")
                    inner=w.RECT(10,5,r.right-5,r.bottom-3);draw(dc,text,-1,C.byref(inner),0x800|0x10)
                    if old:select(dc,old)
                finally:end(h,C.byref(p))
                return 0
            return default(h,msg,wp,lp)
        def game_window(self,pid):
            found=[]
            @ENUMPROC
            def visit(h,lparam):
                if h==self.handle:return True
                p=D();pidof(h,C.byref(p))
                if p.value==pid and visible(h) and not iconic(h):
                    r=w.RECT()
                    if rect(h,C.byref(r)) and r.right>=200 and r.bottom>=120:found.append((r.right*r.bottom,h))
                return True
            enum(visit,0);return max(found)[1] if found else None
        def tick(self,pid,info):
            h=self.game_window(pid);self.window=int(h or 0);active=foreground();p=D()
            if active:pidof(active,C.byref(p))
            self.foreground_pid=p.value
            pressed=bool(async_key(0x79)&0x8000)
            # Hide only if another application really owns focus; a game
            # modal/dialog with same PID can still keep the badge visible.
            if not h or p.value!=pid:
                if self.shown:show(self.handle,0);self.shown=False
                self.held=pressed;return bool(h)
            if pressed and not self.held:self.expanded=not self.expanded;self.f10_count+=1
            self.held=pressed;self.info=info;r=w.RECT()
            if not rect(h,C.byref(r)):return True
            pt=w.POINT(r.right,r.top)
            if not screen(h,C.byref(pt)):return True
            width=398 if self.expanded else 258;height=28+21*(len(info.splitlines())+1) if self.expanded else 28
            width=min(width,r.right);height=min(height,r.bottom)
            ok=pos(self.handle,w.HWND(-1),pt.x-width-6,pt.y+6,width,height,0x0010|0x0040)
            if not ok:self.error="HUD_POSITION_"+str(C.get_last_error())
            else:
                show(self.handle,4);invalidate(self.handle,None,False);update(self.handle)
                self.shown=bool(visible(self.handle));self.ever_shown|=self.shown
            return True
        def close(self):
            if self.handle:destroy(self.handle);self.handle=None
            unregister(self.cls,self.instance)
            for obj in (self.font,self.accent,self.bg):
                if obj:delete(obj)
