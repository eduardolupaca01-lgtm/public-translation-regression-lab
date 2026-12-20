"""Dos ventanas Win32 independientes sin foco, sin entrada de ratón y sin Tk."""
import ctypes as c
import time
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont,ImageWin
import win32api as api,win32gui as gui,win32con as wc

@lru_cache(32)
def font(size):
    try:return ImageFont.truetype('segoeui.ttf',size)
    except OSError:
        try:return ImageFont.truetype('arial.ttf',size)
        except OSError:return ImageFont.load_default(size)
def render(text,w,cap,size,info):
    bg='#06182e' if info else '#101c38'
    for px in range(size,11,-1):
        f=font(px);lines=[]
        for paragraph in text.splitlines():
            row=''
            for word in paragraph.split():
                new=(row+' '+word).strip()
                if row and f.getlength(new)>w-24:lines.append(row);row=word
                else:row=new
            if row:lines.append(row)
        step=px+7
        if 14+step*len(lines)<=cap:break
    height=min(cap,max(32,14+step*len(lines)))
    im=Image.new('RGB',(w,height),bg);draw=ImageDraw.Draw(im)
    draw.rectangle((0,0,3,height),fill='#47decb' if info else '#669fff')
    visible=max(1,(height-10)//step)
    for i,line in enumerate(lines[:visible]):
        if i==visible-1 and len(lines)>visible:line=line[:-2]+'…'
        draw.text((12,5+step*i),line,fill='#8ff4df' if info and i==0 else '#ffffff',font=f)
    return im,len(lines)>visible

class Panel:
    def __init__(self,tag,keys):
        self.keys=keys;self.image=None;self.cache=None;self.drawn=False
        self.hits=0;self.err='';self.cut=False
        cls=gui.WNDCLASS();cls.hInstance=api.GetModuleHandle(None)
        cls.lpszClassName='IA_Lectura_'+tag;cls.lpfnWndProc=self.proc
        gui.RegisterClass(cls)
        self.info=tag=='F10'
        self.hwnd=gui.CreateWindowEx(0x08000000|0x80000|wc.WS_EX_TRANSPARENT|wc.WS_EX_TOOLWINDOW|wc.WS_EX_TOPMOST,
            cls.lpszClassName,'IA Traductora '+tag,wc.WS_POPUP,0,0,10,10,0,0,cls.hInstance,None)
        gui.SetLayeredWindowAttributes(self.hwnd,0,246,2)
    def proc(self,h,m,w,l):
        if m==wc.WM_PAINT:
            dc,ps=gui.BeginPaint(h)
            try:
                if self.image is not None:
                    ImageWin.Dib(self.image).draw(dc,(0,0,*self.image.size))
                    self.drawn=True;self.hits+=1;self.err=''
            except Exception as e:self.err='PAINT_'+type(e).__name__
            finally:gui.EndPaint(h,ps)
            return 0
        if m==wc.WM_ERASEBKGND:return 1
        if m==wc.WM_NCHITTEST:return -1
        if m==0x0312:
            self.keys.pending.add(int(w));return 0
        return gui.DefWindowProc(h,m,w,l)
    def hide(self):
        if gui.IsWindowVisible(self.hwnd):gui.ShowWindow(self.hwnd,0)
        self.cache=None;self.drawn=False
    def show(self,text,rect,anchor=1.0,box=None):
        if not text:self.hide();return False
        x,y,w,h=rect
        signature=(text,rect,anchor,box)
        if signature!=self.cache or not gui.IsWindowVisible(self.hwnd) or not self.drawn:
            width=min(w-12,(min(410,max(265,w//3)) if '\n' in text else 268) if self.info else int(.93*w))
            size=(15 if w>850 else 14) if self.info else max(16,min(27,int(h*.032)))
            cap=int(h*(.61 if self.info else .43))
            if box:dx,dy,width,cap,size=box
            self.image,self.cut=render(text,width,cap,size,self.info)
            height=self.image.height
            left=x+(w-width-6 if self.info else (w-width)//2)
            top=y+(6 if self.info else max(5,min(h-height-6,int(anchor*h)-height//2)))
            if box:left,top=x+dx,y+dy+(cap-height)//2
            self.drawn=False
            gui.SetWindowPos(self.hwnd,wc.HWND_TOPMOST,left,top,width,height,wc.SWP_NOACTIVATE|wc.SWP_SHOWWINDOW)
            gui.InvalidateRect(self.hwnd,None,False);gui.UpdateWindow(self.hwnd)
            self.cache=signature
        return bool(self.drawn and gui.IsWindowVisible(self.hwnd))
class Keys:
    def __init__(self):
        self.h=None;self.registered=set();self.pending=set();self.down=set()
    def read(self,hwnd):
        u=c.windll.user32
        if self.h!=hwnd:
            for k in self.registered:u.UnregisterHotKey(self.h,k)
            self.registered.clear();self.pending.clear();self.down.clear();self.h=hwnd
            if hwnd:
                for k in (120,121):
                    if u.RegisterHotKey(hwnd,k,0x4000,k):self.registered.add(k)
        if not hwnd:return set()
        result=self.pending.copy();self.pending.clear()
        for k in (120,121):
            if k in self.registered:continue
            if api.GetAsyncKeyState(k)&0x8000:
                if k not in self.down:result.add(k)
                self.down.add(k)
            else:self.down.discard(k)
        return result

class Layers:
    def __init__(self,keys):
        self.keys=keys;self.panels=[Panel('Texto',keys)]
        self.err='';self.cut=False;self.mapped=False
    @property
    def hits(self):return sum(p.hits for p in self.panels)
    def hide(self):
        for p in self.panels:p.hide()
    def show(self,items,r,anchor):
        from regiones import arrange
        if not items:self.hide();return False
        boxes=arrange(items,r[2],r[3])
        self.mapped=bool(boxes)
        if boxes:
            while len(self.panels)<len(boxes):self.panels.append(Panel('Texto'+str(len(self.panels)),self.keys))
            visible=[p.show(q[1],r,anchor,box) for p,q,box in zip(self.panels,items,boxes)]
            self.mapped=all(visible) and not any(p.cut for p in self.panels[:len(boxes)])
        if not self.mapped:
            visible=[self.panels[0].show('\n'.join(q[1] for q in items),r,anchor)]
        for p in self.panels[len(visible):]:p.hide()
        self.err=next((p.err for p in self.panels if p.err),'')
        self.cut=any(p.cut for p in self.panels[:len(visible)])
        return all(visible)
