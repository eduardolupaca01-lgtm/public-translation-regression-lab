"""Opaque, client-sized-to-text Win32 display for non-KAG messages only."""
import ctypes as C
from ctypes import wintypes as w
import os, struct, time

class DialogWindow:
    def __init__(self):
        import hud
        self.ui=hud
        self.name='IA_KiriMessage_'+str(os.getpid())
        self.instance=hud.module(None)
        self.handle=None;self.shown=False;self.frame=None;self.last=0;self.placement=None
        self.paints=0;self.errors=0
        self.dib=hud.api(hud.G,'SetDIBitsToDevice',C.c_int,[
            w.HANDLE,C.c_int,C.c_int,w.DWORD,w.DWORD,C.c_int,C.c_int,
            w.UINT,w.UINT,C.c_void_p,C.c_void_p,w.UINT])
        self.proc=hud.WNDPROC(self.wndproc)
        wc=hud.WC(0,self.proc,0,0,self.instance,None,None,None,None,self.name)
        if not hud.register(C.byref(wc)):raise OSError(C.get_last_error(),'DIALOG_CLASS')
        try:
            # Same global-alpha and no-focus policy as the Windows F10 panel.
            self.handle=hud.create(0x08000000|0x80|0x80000|0x20|8,self.name,
                'IA KIRIKIRI Texto',0x80000000,0,0,1,1,None,None,self.instance,None)
            if not self.handle or not hud.alpha(self.handle,0,255,2):
                raise OSError(C.get_last_error(),'DIALOG_CREATE')
        except Exception:
            self.close()
            raise
    def wndproc(self,hwnd,msg,wp,lp):
        ui=self.ui
        if msg==0x84:return -1
        if msg==0x21:return 3
        if msg==0x14:return 1
        if msg!=0x0f:return ui.default(hwnd,msg,wp,lp)
        paint=ui.PAINT()
        dc=ui.begin(hwnd,C.byref(paint))
        try:
            if self.frame is not None:
                width,height,info,pixels=self.frame
                if self.dib(dc,0,0,width,height,0,0,0,height,pixels,info,0)>0:
                    self.paints+=1
                else:self.errors+=1
        except Exception:
            self.errors+=1
        finally:ui.end(hwnd,C.byref(paint))
        return 0
    def present(self,crop,x,y):
        w0,h0=crop.size
        pixels=C.create_string_buffer(crop.convert('RGB').tobytes('raw','BGRX'))
        info=C.create_string_buffer(struct.pack('<IiiHH6I',40,w0,-h0,1,32,0,0,0,0,0,0))
        self.frame=(w0,h0,info,pixels)
        self.placement=(x,y,w0,h0)
        before=self.paints
        self.refresh(True)
        return self.shown and self.paints>before
    def refresh(self,force=False):
        if not self.frame:return
        ui=self.ui
        now=time.monotonic()
        if force or now-self.last>=.32:
            self.last=now
            ok=ui.pos(self.handle,w.HWND(-1),*self.placement,0x0010|0x0040|0x0200)
            self.shown=bool(ok and ui.visible(self.handle))
            if force and self.shown:
                ui.invalidate(self.handle,None,False)
                ui.update(self.handle)
        msg=w.MSG()
        while ui.peek(C.byref(msg),self.handle,0,0,1):
            ui.translate_msg(C.byref(msg));ui.dispatch(C.byref(msg))
    def hide(self):
        if self.handle and self.shown:self.ui.show(self.handle,0)
        self.shown=False;self.frame=None;self.placement=None
    def close(self):
        self.hide()
        if self.handle:self.ui.destroy(self.handle);self.handle=None
        self.ui.unregister(self.name,self.instance)
