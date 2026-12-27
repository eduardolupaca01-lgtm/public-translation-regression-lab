"""Win32 per-pixel layered display. The window never receives input or focus."""
import ctypes as C,os
from ctypes import wintypes as w

class Layer:
    def __init__(self):
        from hud import U,G,K,api,WC,WNDPROC,module,register,unregister,create,destroy,default,pos,show,visible,peek,translate_msg,dispatch
        self.api=api;self.U=U;self.G=G;self.destroy=destroy;self.unregister=unregister;self.pos=pos;self.show=show;self.visible=visible;self.peek=peek;self.translate=translate_msg;self.dispatch=dispatch
        self.cls='IA_KiriVisual_'+str(os.getpid());self.instance=module(None);self.hwnd=None;self.proc=WNDPROC(lambda h,m,a,b: -1 if m==0x84 else 3 if m==0x21 else default(h,m,a,b))
        wc=WC(0,self.proc,0,0,self.instance,None,None,None,None,self.cls)
        if not register(C.byref(wc)):raise OSError(C.get_last_error(),'VISUAL_REGISTER')
        self.hwnd=create(0x08000000|0x80|0x80000|0x20,self.cls,'IA KIRIKIRI Visual',0x80000000,0,0,1,1,None,None,self.instance,None)
        if not self.hwnd:self.unregister(self.cls,self.instance);raise OSError(C.get_last_error(),'VISUAL_CREATE')
        # Normal capture visibility; GDI OCR excludes layered windows.
        H=w.HANDLE;P=C.c_void_p;I=C.c_int;D=w.DWORD
        class BI(C.Structure):
            _fields_=[('size',D),('width',I),('height',I),('planes',w.WORD),('bpp',w.WORD),('compression',D),('sizeimage',D),('x',I),('y',I),('used',D),('important',D)]
        class Blend(C.Structure):
            _fields_=[('op',C.c_ubyte),('flags',C.c_ubyte),('alpha',C.c_ubyte),('format',C.c_ubyte)]
        self.BI=BI;self.Blend=Blend
        self.getdc=api(U,'GetDC',H,[w.HWND]);self.release=api(U,'ReleaseDC',I,[w.HWND,H])
        self.memdc=api(G,'CreateCompatibleDC',H,[H]);self.deldc=api(G,'DeleteDC',w.BOOL,[H])
        self.dib=api(G,'CreateDIBSection',H,[H,C.POINTER(BI),w.UINT,C.POINTER(P),H,D])
        self.select=api(G,'SelectObject',H,[H,H]);self.delete=api(G,'DeleteObject',w.BOOL,[H])
        self.update=api(U,'UpdateLayeredWindow',w.BOOL,[w.HWND,H,C.POINTER(w.POINT),C.POINTER(w.SIZE),H,C.POINTER(w.POINT),D,C.POINTER(Blend),D])
        self.hidden=True
        self.caption=None;self.caption_errors=0;self.backend='-'
    def pump(self):
        msg=w.MSG()
        while self.peek(C.byref(msg),self.hwnd,0,0,1):self.translate(C.byref(msg));self.dispatch(C.byref(msg))
    def paint(self,img,box,message=None,force_pixel=False):
        """Keep the message separate from the menu even in fullscreen."""
        self.backend='-'
        if message and not force_pixel:
            try:
                from dialog24 import DialogWindow
                if self.caption is None:self.caption=DialogWindow()
                l,t,r,b=message
                if self.caption.present(img.crop(message),box[0]+l,box[1]+t):
                    self.backend='GDI'
                    menus=img.copy()
                    menus.paste((0,0,0,0),message)
                    if menus.getbbox():
                        self.paint_pixels(menus,box)
                        self.caption.refresh(True)
                    else:self.hide_pixels()
                    return True
            except (OSError,ValueError,AttributeError,TypeError):
                self.caption_errors+=1
        if self.caption:self.caption.hide()
        if message:self.backend='ARGB'
        return self.paint_pixels(img,box)
    def maintain(self,force=False):
        if self.caption and self.caption.shown:self.caption.refresh(force)
        elif not self.hidden and self.backend=='ARGB':
            self.pos(self.hwnd,w.HWND(-1),0,0,0,0,0x0010|0x0003|0x0040)
    def paint_pixels(self,img,box):
        # All drawn pixels use alpha=255 and untouched pixels are zero, so BGRA
        # is already premultiplied. No conversion of the game framebuffer.
        width,height=img.size;dc=self.getdc(None);mem=self.memdc(dc);bits=C.c_void_p();bmp=None;old=None
        try:
            if not dc or not mem:raise OSError('VISUAL_DC')
            bi=self.BI(C.sizeof(self.BI),width,-height,1,32,0,0,0,0,0,0)
            bmp=self.dib(dc,C.byref(bi),0,C.byref(bits),None,0)
            if not bmp or not bits:raise OSError('VISUAL_DIB')
            old=self.select(mem,bmp);raw=img.tobytes('raw','BGRA');C.memmove(bits,raw,len(raw))
            pt=w.POINT(box[0],box[1]);src=w.POINT(0,0);size=w.SIZE(width,height);blend=self.Blend(0,0,255,1)
            if not self.update(self.hwnd,dc,C.byref(pt),C.byref(size),mem,C.byref(src),0,C.byref(blend),2):raise OSError(C.get_last_error(),'VISUAL_UPDATE')
            if not self.pos(self.hwnd,w.HWND(-1),*box[:2],width,height,0x0010|0x0040):raise OSError(C.get_last_error(),'VISUAL_POSITION')
            self.hidden=not bool(self.visible(self.hwnd));self.pump()
            return not self.hidden
        finally:
            if old:self.select(mem,old)
            if bmp:self.delete(bmp)
            if mem:self.deldc(mem)
            if dc:self.release(None,dc)
    def hide(self):
        if self.caption:self.caption.hide()
        self.hide_pixels()
    def hide_pixels(self):
        if not self.hidden:self.show(self.hwnd,0);self.hidden=True
    def close(self):
        if self.caption:self.caption.close();self.caption=None
        self.hide();self.destroy(self.hwnd);self.unregister(self.cls,self.instance)

def client_pixels(hwnd,box):
    """Read only the foreground client's own surface when desktop capture
    includes a layered translation. Called off the UI thread, once at a time.
    """
    from PIL import Image
    from hud import U,api,foreground,ancestor
    G=C.WinDLL("gdi32",use_last_error=True)
    if ancestor(foreground(),2)!=hwnd:return None
    H=w.HANDLE;D=w.DWORD;P=C.c_void_p
    rect=w.RECT();origin=w.POINT()
    get=api(U,'GetClientRect',w.BOOL,[w.HWND,C.POINTER(w.RECT)])
    screen=api(U,'ClientToScreen',w.BOOL,[w.HWND,C.POINTER(w.POINT)])
    if not get(hwnd,C.byref(rect)) or not screen(hwnd,C.byref(origin)):return None
    width,height=rect.right,rect.bottom
    if not 200<=width<=4096 or not 120<=height<=2560:return None
    crop=(box[0]-origin.x,box[1]-origin.y,box[2]-origin.x,box[3]-origin.y)
    if min(crop)<0 or crop[2]>width or crop[3]>height:return None
    make=api(G,'CreateCompatibleDC',H,[H])
    release=api(G,'DeleteDC',w.BOOL,[H])
    dib=api(G,'CreateDIBSection',H,[H,P,w.UINT,C.POINTER(P),H,D])
    select=api(G,'SelectObject',H,[H,H]);delete=api(G,'DeleteObject',w.BOOL,[H])
    read=api(U,'PrintWindow',w.BOOL,[w.HWND,H,w.UINT])
    import struct
    info=C.create_string_buffer(struct.pack('<IiiHH6I',40,width,-height,1,32,0,0,0,0,0,0))
    mem=make(None);bits=P();bitmap=old=None
    try:
        if not mem:return None
        bitmap=dib(mem,info,0,C.byref(bits),None,0)
        if not bitmap or not bits:return None
        old=select(mem,bitmap)
        if not old or not read(hwnd,mem,3) or ancestor(foreground(),2)!=hwnd:return None
        source=Image.frombytes('RGB',(width,height),C.string_at(bits,width*height*4),'raw','BGRX').crop(crop)
        lo,hi=source.convert('L').getextrema()
        return source if hi-lo>10 else None
    finally:
        if old:select(mem,old)
        if bitmap:delete(bitmap)
        if mem:release(mem)
