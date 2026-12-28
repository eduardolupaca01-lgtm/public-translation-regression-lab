"""Adapt the project's Win32 badge at build time, without editing other engines."""
from pathlib import Path

def build(src,dest):
    s=src.read_text(encoding='utf8').replace('LANCARSE','KIRIKIRI').replace('Lancarse','Kirikiri')
    # Do not cover modal error or confirmation dialogs.
    mark='    foreground=api(U,"GetForegroundWindow",w.HWND,[])'
    assert s.count(mark)==1
    s=s.replace(mark,mark+'\n    window_class=api(U,"GetClassNameW",I,[w.HWND,w.LPWSTR,I])')
    mark='            self.foreground_pid=p.value'
    assert s.count(mark)==1
    s=s.replace(mark,mark+'''
            cls=C.create_unicode_buffer(128)
            if root and window_class(root,cls,len(cls)) and cls.value=="#32770":
                if self.shown:show(self.handle,0)
                self.shown=False;self.window=0;self.last_position=None;self.last_target=None
                self.geometry=None;self.display_mode="dialog";return''')
    # Remain the foreground/geometry/F10 observer even while KAG draws.
    mark='            if time.monotonic()-self.stable_since<.65:'
    assert s.count(mark)==1
    s=s.replace(mark,'''            if time.monotonic()<getattr(self,"native_until",0):
                if self.shown:show(self.handle,0)
                self.shown=False;self.last_position=None;return
'''+mark)
    s=s.replace('return {"visible_win32":','return {"f10_count":self.f10_count,"expanded":self.expanded,"native":time.monotonic()<getattr(self,"native_until",0),"visible_win32":')
    s=s.replace("            if not pid:return", """            if not pid:
                if self.shown:show(self.handle,0)
                self.shown=False;self.window=0;self.foreground_pid=0;self.last_position=None;return""")
    s=s.replace(mark, "            if not self.shown and time.monotonic()-self.stable_since<.12:")
    s=s.replace("if placement!=self.last_position or not self.shown:", """if placement!=self.last_position or not self.shown or time.monotonic()>=getattr(self,'raise_at',0):
                self.raise_at=time.monotonic()+.55
                moved=placement!=self.last_position or not self.shown""")
    s=s.replace("                self.last_text=None\n            text=", "                if moved:self.last_text=None\n            text=")
    # KiriKiri 2 can assign F10 to a native script command. Polling
    # GetAsyncKeyState does not prevent that command from executing.
    # Consume only F10 events when the tracked game owns foreground.
    mark='    WNDPROC=C.WINFUNCTYPE(L,w.HWND,w.UINT,w.WPARAM,w.LPARAM)'
    assert s.count(mark)==1
    s=s.replace(mark,mark+"""
    KEYPROC=C.WINFUNCTYPE(L,I,w.WPARAM,w.LPARAM)
    class IA24KEY(C.Structure):
        _fields_=[("vkCode",D),("scanCode",D),("flags",D),("time",D),("extra",C.c_size_t)]
""")
    mark='    module=api(K,"GetModuleHandleW",H,[w.LPCWSTR])'
    assert s.count(mark)==1
    s=s.replace(mark,mark+"""
    sethook=api(U,"SetWindowsHookExW",H,[I,KEYPROC,H,D])
    next_hook=api(U,"CallNextHookEx",L,[H,I,w.WPARAM,w.LPARAM])
    unhook=api(U,"UnhookWindowsHookEx",w.BOOL,[H])
""")
    mark='            self.handle=None;self.paint_count=0;'
    assert s.count(mark)==1
    s=s.replace(mark,'            self.f10_hook=None;self.f10_error=0;self.f10_captured=False\n' +mark)
    mark='                self.layered=True;self.started.set()'
    assert s.count(mark)==1
    s=s.replace(mark,"""                self.f10_proc=KEYPROC(self.f10_event)
                self.f10_hook=sethook(13,self.f10_proc,self.instance,0)
                if not self.f10_hook:
                    self.f10_error=C.get_last_error()
                    self.expanded=True
                self.layered=True;self.started.set()""")
    mark='                if self.handle:destroy(self.handle);self.handle=None'
    assert s.count(mark)==1
    s=s.replace(mark,'                if self.f10_hook:unhook(self.f10_hook);self.f10_hook=None\n'+mark)
    mark='        def make_font(self,dpi):'
    assert s.count(mark)==1
    s=s.replace(mark,"""        def f10_event(self,code,msg,data):
            # Ignore all keys other than F10; never record the keyboard.
            if code>=0 and data and msg in (0x100,0x101,0x104,0x105):
                key=C.cast(data,C.POINTER(IA24KEY)).contents
                if key.vkCode==0x79:
                    try:
                        if msg in (0x101,0x105) and self.f10_captured:
                            self.f10_captured=False
                            return 1
                        active=foreground();owner=D()
                        if active:pidof(active,C.byref(owner))
                        if self.request[0] and owner.value==self.request[0]:
                            if msg in (0x100,0x104) and not self.f10_captured:
                                self.f10_captured=True
                                self.expanded=not self.expanded;self.f10_count+=1
                            return 1
                    except Exception:
                        self.f10_error=1
            return next_hook(self.f10_hook,code,msg,data)
"""+mark)
    poll="""            pressed=bool(async_key(0x79)&0x8000)
            if pressed and not self.held and h and p.value==pid:
                self.expanded=not self.expanded;self.f10_count+=1
            self.held=pressed"""
    assert s.count(poll)==1
    s=s.replace(poll,"            # F10 handled once by the scoped hook, not by polling.")
    s=s.replace('text="IA Traductora | KIRIKIRI | F10"+','text=("IA Traductora | KIRIKIRI | F10" if self.f10_hook else "IA Traductora | KIRIKIRI | F10 no disponible")+')
    s=s.replace('return {"f10_count":self.f10_count,','return {"f10_guard":bool(self.f10_hook),"f10_guard_error":self.f10_error,"f10_count":self.f10_count,')
    dest.write_text(s,encoding='utf8')

if __name__=='__main__':build(Path('../lancarse23/hud.py'),Path('hud.py'))

