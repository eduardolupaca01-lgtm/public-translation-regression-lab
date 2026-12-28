"""Non-activating Win32 F10 status badge. No keyboard capture or game input edits."""
import ctypes as C,os,time,threading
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
    class WINDOWINFO(C.Structure):
        _fields_=[("cbSize",D),("frame",w.RECT),("client",w.RECT),("style",D),("exstyle",D),("status",D),("borderx",w.UINT),("bordery",w.UINT),("type",w.WORD),("version",w.WORD)]
    class MONITORINFO(C.Structure):
        _fields_=[("cbSize",D),("monitor",w.RECT),("work",w.RECT),("flags",D)]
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
    window_class=api(U,"GetClassNameW",I,[w.HWND,w.LPWSTR,I])
    show=api(U,"ShowWindow",w.BOOL,[w.HWND,I])
    pos=api(U,"SetWindowPos",w.BOOL,[w.HWND,w.HWND,I,I,I,I,w.UINT])
    invalidate=api(U,"InvalidateRect",w.BOOL,[w.HWND,P,w.BOOL])
    update=api(U,"UpdateWindow",w.BOOL,[w.HWND])
    async_key=api(U,"GetAsyncKeyState",C.c_short,[I])
    ancestor=api(U,"GetAncestor",w.HWND,[w.HWND,w.UINT])
    wininfo=api(U,"GetWindowInfo",w.BOOL,[w.HWND,C.POINTER(WINDOWINFO)])
    monitor=api(U,"MonitorFromWindow",H,[w.HWND,D])
    moninfo=api(U,"GetMonitorInfoW",w.BOOL,[H,C.POINTER(MONITORINFO)])
    alpha=api(U,"SetLayeredWindowAttributes",w.BOOL,[w.HWND,D,C.c_ubyte,D])
    peek=api(U,"PeekMessageW",w.BOOL,[C.POINTER(w.MSG),w.HWND,w.UINT,w.UINT,w.UINT])
    translate_msg=api(U,"TranslateMessage",w.BOOL,[C.POINTER(w.MSG)])
    dispatch=api(U,"DispatchMessageW",L,[C.POINTER(w.MSG)])
    try:dpi_context=api(U,"SetThreadDpiAwarenessContext",H,[H])
    except AttributeError:dpi_context=None
    try:window_dpi=api(U,"GetDpiForWindow",w.UINT,[w.HWND])
    except AttributeError:window_dpi=None
    def color(r,g,b):return r|(g<<8)|(b<<16)
    class HUD:
        def __init__(self,root=None):
            self.shown=False;self.ever_shown=False;self.expanded=False;self.held=False;self.f10_count=0;self.info="";self.error="";self.foreground_pid=0;self.window=0
            self.handle=None;self.paint_count=0;self.layered=False;self.dpi_mode="system";self.display_mode="unknown";self.geometry=None
            self.request=(0,"");self.stop=threading.Event();self.started=threading.Event();self.last_position=None;self.last_text=None;self.last_target=None;self.stable_since=0
            self.thread=threading.Thread(target=self.run,daemon=True,name="GameMaker-F10")
            self.thread.start()
            if not self.started.wait(3) or not self.handle:raise OSError(self.error or "HUD_THREAD_START")
        def run(self):
            self.instance=None;self.cls="IA_GameMaker_Status_"+str(os.getpid());self.bg=None;self.accent=None;self.font=None;registered=False
            try:
                if dpi_context:
                    for mode in (-4,-3):
                        if dpi_context(H(mode)):self.dpi_mode="per-monitor-v2" if mode==-4 else "per-monitor";break
                self.instance=module(None)
                self.bg=brush(color(33,23,45));self.accent=brush(color(171,100,224));self.make_font(96)
                self.proc=WNDPROC(self.wndproc);wc=WC(0,self.proc,0,0,self.instance,None,None,self.bg,None,self.cls)
                if not register(C.byref(wc)):raise OSError(C.get_last_error(),"HUD_REGISTER")
                registered=True
                # Same presentation strategy as the verified Chime badge:
                # layered, click-through, never activate, owned by its UI thread.
                self.handle=create(0x08000000|0x80|0x80000|0x20,self.cls,"IA Traductora | GAME MAKER | F10",0x80000000,0,0,260,28,None,None,self.instance,None)
                if not self.handle:raise OSError(C.get_last_error(),"HUD_CREATE")
                if not alpha(self.handle,0,244,2):raise OSError(C.get_last_error(),"HUD_LAYERED")
                self.layered=True;self.started.set()
                msg=w.MSG()
                while not self.stop.is_set():
                    while peek(C.byref(msg),None,0,0,1):
                        translate_msg(C.byref(msg));dispatch(C.byref(msg))
                    self.update_state(*self.request)
                    self.stop.wait(.04)
            except Exception as e:self.error=str(e)[:140]
            finally:
                if self.handle:destroy(self.handle);self.handle=None
                if registered:unregister(self.cls,self.instance)
                for obj in (self.font,self.accent,self.bg):
                    if obj:delete(obj)
                self.shown=False;self.started.set()
        def make_font(self,dpi):
            old=self.font;self.font=font(-max(12,round(15*dpi/96)),0,0,0,400,0,0,0,1,0,0,5,0,"Segoe UI")
            if old:delete(old)
            self.font_dpi=dpi
        def wndproc(self,h,msg,wp,lp):
            if msg==0x84:return -1 # HTTRANSPARENT
            if msg==0x21:return 3 # MA_NOACTIVATE
            if msg==0x14:return 1
            if msg==0x0f:
                p=PAINT();dc=begin(h,C.byref(p))
                try:
                    r=w.RECT();rect(h,C.byref(r));fill(dc,C.byref(r),self.bg);stripe=w.RECT(0,0,3,r.bottom);fill(dc,C.byref(stripe),self.accent)
                    old=select(dc,self.font);bk(dc,1);fgcolor(dc,color(236,219,247))
                    text="IA Traductora | GAME MAKER | F10"+("\n"+self.info if self.expanded else "")
                    inner=w.RECT(10,5,r.right-5,r.bottom-3);draw(dc,text,-1,C.byref(inner),0x800|0x10)
                    if old:select(dc,old)
                finally:end(h,C.byref(p))
                self.paint_count+=1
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
            self.request=(pid,info)
            return bool(self.window)
        def update_state(self,pid,info):
            if not pid:
                if self.shown:show(self.handle,0)
                self.shown=False;self.window=0;self.foreground_pid=0;self.last_position=None;return
            active=foreground();root=ancestor(active,2) if active else None
            p=D()
            if root:pidof(root,C.byref(p))
            self.foreground_pid=p.value
            cls=C.create_unicode_buffer(128)
            if root and window_class(root,cls,len(cls)) and cls.value=="#32770":
                if self.shown:show(self.handle,0)
                self.shown=False;self.window=0;self.last_position=None;self.last_target=None
                self.geometry=None;self.display_mode="dialog";return
            # Prefer the actual foreground root (not an invisible launcher or
            # an unrelated larger helper window). Observe the game separately.
            h=root if root and p.value==pid and visible(root) and not iconic(root) else self.game_window(pid)
            self.window=int(h or 0)
            pressed=bool(async_key(0x79)&0x8000)
            if pressed and not self.held and h and p.value==pid:
                self.expanded=not self.expanded;self.f10_count+=1;self.last_position=None;self.raise_at=0
            self.held=pressed
            if not h or p.value!=pid:
                if self.shown:show(self.handle,0)
                self.shown=False;self.last_position=None;self.last_target=None;self.display_mode="not-foreground";return
            wi=WINDOWINFO();wi.cbSize=C.sizeof(wi)
            mi=MONITORINFO();mi.cbSize=C.sizeof(mi)
            if not wininfo(h,C.byref(wi)) or not moninfo(monitor(h,2),C.byref(mi)):
                self.error="HUD_GEOMETRY_"+str(C.get_last_error());return
            c=wi.client;f=wi.frame;m=mi.monitor
            l=max(c.left,f.left,m.left);t=max(c.top,f.top,m.top);r=min(c.right,f.right,m.right);b=min(c.bottom,f.bottom,m.bottom)
            if r-l<200 or b-t<120:
                if self.shown:show(self.handle,0);self.shown=False
                self.last_position=None;self.last_target=None;return
            # A monitor-sized borderless surface might be exclusive fullscreen.
            # Do not mutate unknown settings or claim that GDI proves visibility.
            self.display_mode="windowed" if wi.style&0xc00000 else ("monitor-sized" if abs(r-l-(m.right-m.left))<8 and abs(b-t-(m.bottom-m.top))<8 else "borderless")
            dpi=(window_dpi(h) if window_dpi else 96) or 96
            scale=max(.75,min(3,dpi/96));width=min(round((398 if self.expanded else 258)*scale),r-l)
            height=min(round((28+21*(len(info.splitlines())+1) if self.expanded else 28)*scale),b-t)
            margin=round(6*scale)
            placement=(max(l,r-width-margin),min(b-height,t+margin),width,height)
            self.geometry={"client":[l,t,r,b],"badge":list(placement),"monitor":[m.left,m.top,m.right,m.bottom],"dpi":dpi}
            target=(int(h),l,t,r,b)
            if target!=self.last_target:
                self.last_target=target;self.stable_since=time.monotonic();self.last_position=None
            if time.monotonic()<getattr(self,"native_until",0):
                if self.shown:show(self.handle,0)
                self.shown=False;self.last_position=None;return
            if not self.shown and time.monotonic()-self.stable_since<.12:
                if self.shown:show(self.handle,0);self.shown=False
                return
            self.info=info
            if dpi!=self.font_dpi:self.make_font(dpi);self.last_text=None
            if placement!=self.last_position or not self.shown or time.monotonic()>=getattr(self,'raise_at',0):
                self.raise_at=time.monotonic()+(.12 if self.display_mode=="monitor-sized" else .55)
                moved=placement!=self.last_position or not self.shown
                ok=pos(self.handle,w.HWND(-1),*placement,0x0010|0x0040|0x0200)
                if not ok:self.error="HUD_POSITION_"+str(C.get_last_error());return
                self.last_position=placement;self.shown=bool(visible(self.handle));self.ever_shown|=self.shown
                if moved or self.display_mode=="monitor-sized":self.last_text=None
            text=(self.expanded,info if self.expanded else "")
            if text!=self.last_text:
                invalidate(self.handle,None,False);update(self.handle);self.last_text=text
        def diagnostics(self):
            return {"f10_count":self.f10_count,"expanded":self.expanded,"native":time.monotonic()<getattr(self,"native_until",0),"visible_win32":self.shown,"layered":self.layered,"paint_count":self.paint_count,"dpi_mode":self.dpi_mode,"display_mode":self.display_mode,"geometry":self.geometry,"window":self.window}
        def close(self):
            self.stop.set();self.thread.join(3)


