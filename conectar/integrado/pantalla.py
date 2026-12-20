"""Diagnóstico F10 opcional. No hay ventanas para traducir."""
import ctypes as c
import time,math
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont,ImageWin
import win32api as api,win32gui as gui,win32con as wc

@lru_cache(32)
def font(size):
    try:return ImageFont.truetype('segoeui.ttf',size)
    except OSError:
        try:return ImageFont.truetype('arial.ttf',size)
        except OSError:return ImageFont.load_default(size)
def render(text,w,cap,size,info,purple=False):
    bg='#21162e' if purple else ('#06182e' if info else '#101c38')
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
    draw.rectangle((0,0,3,height),fill='#b96bf0' if purple else ('#47decb' if info else '#669fff'))
    visible=max(1,(height-10)//step)
    for i,line in enumerate(lines[:visible]):
        if i==visible-1 and len(lines)>visible:line=line[:-2]+'…'
        draw.text((12,5+step*i),line,fill=('#e9bbfa' if purple else '#8ff4df') if info and i==0 else '#ffffff',font=f)
    return im,len(lines)>visible

class Panel:
    def __init__(self,keys,purple=False):
        tag="F10"
        self.purple=purple;self.keys=keys;self.image=None;self.cache=None;self.drawn=False
        self.hits=0;self.err='';self.cut=False
        cls=gui.WNDCLASS();cls.hInstance=api.GetModuleHandle(None)
        cls.lpszClassName='IA_Lectura_'+tag;cls.lpfnWndProc=self.proc
        gui.RegisterClass(cls)
        self.info=True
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
    def show(self,text,rect,detail=True):
        if not text:self.hide();return False
        x,y,w,h=rect
        signature=(text,rect,detail)
        if signature!=self.cache or not gui.IsWindowVisible(self.hwnd) or not self.drawn:
            if detail:
                width=min(w-12,310,max(180,math.ceil(max(font(14).getlength(t) for t in text.splitlines()))+24))
                self.image,self.cut=render(text,width,int(h*.70),14,True,self.purple)
            else:
                f=font(12)
                width=min(w-12,math.ceil(f.getlength(text))+22)
                self.image=Image.new('RGB',(width,24),'#21162e' if self.purple else '#06182e')
                draw=ImageDraw.Draw(self.image)
                draw.rectangle((0,0,2,23),fill='#b96bf0' if self.purple else '#47decb')
                label=text
                while label and f.getlength(label)>width-18:label=label[:-1]
                if label!=text:label=label[:-1]+'…'
                draw.text((10,4),label,fill='#e9bbfa' if self.purple else '#8ff4df',font=f)
                self.cut=label!=text
            height=self.image.height
            left=x+w-width-6
            top=y+6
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
                for k in (121,):
                    if u.RegisterHotKey(hwnd,k,0x4000,k):self.registered.add(k)
        if not hwnd:return set()
        result=self.pending.copy();self.pending.clear()
        for k in (121,):
            if k in self.registered:continue
            if api.GetAsyncKeyState(k)&0x8000:
                if k not in self.down:result.add(k)
                self.down.add(k)
            else:self.down.discard(k)
        return result

