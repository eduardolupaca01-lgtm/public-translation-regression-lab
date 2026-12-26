"""Opt-in, client-local, click-through visual OCR. Never edits game data."""
import os,ctypes,json,subprocess,time,tempfile,threading,queue,sys,math
from pathlib import Path
from kag import candidate,valid_target

def region_lines(rows,w,h):
    out=[]
    for a in rows:
        try:
            s=str(a['text']).strip();x,y,bw,bh=(int(a[k]) for k in ('x','y','w','h'))
        except (ValueError,TypeError,KeyError):continue
        if not candidate(s,True) or s.endswith((':','：')) or not (0<=x<x+bw<=w and 0<=y<y+bh<=h and bw>=8 and 9<=bh<=120):continue
        if len(s)<2 and s not in ('I',):continue
        out.append((s,x,y,bw,bh))
    return out[:70]

def ocr_file(path,language='en-US'):
    src=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'ocr.ps1'
    command=[str(Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'),'-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned','-File',str(src),'-Image',str(path),'-Language',language]
    # Use the locally authored script; no persistent policy is changed.
    result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=18,creationflags=0x08000000)
    if result.returncode:raise RuntimeError('OCR_NO_DISPONIBLE')
    obj=json.loads(result.stdout.decode('utf-8-sig'))
    if not isinstance(obj.get('lines'),list):raise ValueError('OCR_RESPONSE')
    return obj

def thumb(img):
    from PIL import Image
    return img.convert('L').resize((32,18),Image.Resampling.BILINEAR).tobytes()

def signature(img,line):
    _,x,y,w,h=line
    return thumb(img.crop((x,y,x+w,y+h)))

def same(a,b):
    return len(a)==len(b) and sum(abs(x-y) for x,y in zip(a,b))<=len(a)*3

class Visual:
    def __init__(self,root,pid,work,hud,enabled,language):
        import tkinter as tk
        from ctypes import wintypes as wt
        self.root=root;self.pid=pid;self.work=work;self.hud=hud;self.enabled=enabled;self.lang=language
        self.U=ctypes.windll.user32;self.U.GetForegroundWindow.restype=wt.HWND
        self.U.GetAncestor.argtypes=[wt.HWND,wt.UINT];self.U.GetAncestor.restype=wt.HWND
        self.U.GetWindowThreadProcessId.argtypes=[wt.HWND,ctypes.POINTER(wt.DWORD)]
        self.U.GetAsyncKeyState.restype=ctypes.c_short
        self.U.SetWindowPos.argtypes=[wt.HWND,wt.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wt.UINT]
        self.wt=wt
        self.top=tk.Toplevel(root);self.top.withdraw();self.top.overrideredirect(True)
        self.keycolor='#ff00ff';self.top.configure(bg=self.keycolor)
        self.top.attributes('-transparentcolor',self.keycolor)
        self.canvas=tk.Canvas(self.top,bg=self.keycolor,highlightthickness=0);self.canvas.pack(fill='both',expand=True)
        self.top.update_idletasks();self.hwnd=self.U.GetAncestor(self.top.winfo_id(),2)
        get=self.U.GetWindowLongW;get.argtypes=[wt.HWND,ctypes.c_int];get.restype=ctypes.c_long
        setlong=self.U.SetWindowLongW;setlong.argtypes=[wt.HWND,ctypes.c_int,ctypes.c_long];setlong.restype=ctypes.c_long
        setlong(self.hwnd,-20,get(self.hwnd,-20)|0x20|0x80|0x08000000|0x80000)
        self.holding=False;self.hidden=True;self.last=0;self.epoch=0;self.active=None;self.pending=False;self.response=queue.Queue();self.current=None
        self.image=None;self.status='F9 activa OCR' if not enabled else 'OCR preparando';self.scans=0;self.recognized=0;self.applied=0;self.fails=0;self.last_failure=0
    def fg(self):
        h=self.U.GetForegroundWindow();p=self.wt.DWORD()
        if h:self.U.GetWindowThreadProcessId(h,ctypes.byref(p))
        return p.value==self.pid
    def hide(self):
        if not self.hidden:
            self.top.withdraw();self.hidden=True;self.root.update_idletasks()
        self.applied=0
    def change(self):
        self.epoch+=1;self.current=None;self.hide();self.last=time.monotonic()+.15
    def capture(self,b):
        from PIL import ImageGrab
        # foreground check both before and after capture; do not retain screenshots.
        if not self.fg():return None
        im=ImageGrab.grab(bbox=tuple(b),all_screens=True)
        return im if self.fg() else None
    def scan(self,img,box,epoch):
        def task():
            try:
                with tempfile.TemporaryDirectory(prefix='ia-kiri-ocr-') as d:
                    path=Path(d)/'region.png';img.save(path)
                    result=ocr_file(path,self.lang)
                lines=region_lines(result['lines'],img.width,img.height)
                self.response.put((epoch,box,(thumb(img),[signature(img,line) for line in lines]),lines,None))
            except Exception as e:self.response.put((epoch,box,None,[],type(e).__name__))
        self.pending=True;threading.Thread(target=task,daemon=True).start()
    def paint(self,img,box,lines):
        from PIL import Image,ImageDraw,ImageFont,ImageTk,ImageStat
        # Draw only where OCR found text; no new caption/dialog window.
        result=Image.new('RGB',img.size,(255,0,255));draw=ImageDraw.Draw(result);n=0
        for text,x,y,w,h in lines:
            translated=self.work.lookup(text)
            if not valid_target(text,translated):continue
            if x>=img.width-420 and y<80:continue # F10 badge exclusion
            l=max(0,x-3);t=max(0,y-2);r=min(img.width,x+w+4);b=min(img.height,y+h+4)
            # Approximate original local background by sampling neighboring pixels.
            sx=max(0,l-4);sy=max(0,t-4);sr=min(img.width,r+4);sb=min(img.height,b+4)
            ring=img.crop((sx,sy,sr,sb)).convert('RGB')
            rgb=tuple(int(v) for v in ImageStat.Stat(ring).median)
            if rgb==(255,0,255):rgb=(254,0,254)
            fg=(245,245,245) if sum(rgb)<400 else (20,20,25)
            font=None
            for size in range(min(55,h),8,-1):
                try:f=ImageFont.truetype(str(Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'/'segoeui.ttf'),size)
                except OSError:f=ImageFont.load_default()
                bb=f.getbbox(translated)
                if bb[2]-bb[0]<=r-l-2 and bb[3]-bb[1]<=b-t:font=f;break
            if font is None:continue # never cover text if translation cannot fit
            draw.rectangle((l,t,r-1,b-1),fill=rgb)
            bb=font.getbbox(translated);draw.text((l+1,t+(b-t-(bb[3]-bb[1]))//2-bb[1]),translated,font=font,fill=fg)
            n+=1
        if not n:self.hide();return
        self.image=ImageTk.PhotoImage(result)
        self.canvas.delete('all');self.canvas.create_image(0,0,anchor='nw',image=self.image)
        self.canvas.config(width=img.width,height=img.height)
        self.top.geometry(f'{img.width}x{img.height}+0+0')
        self.root.update_idletasks()
        self.top.deiconify()
        self.U.SetWindowPos(self.hwnd,self.wt.HWND(-1),box[0],box[1],img.width,img.height,0x0010|0x0040)
        self.hidden=False;self.applied=n;self.status='OCR visual activo'
    def tick(self):
        pressed=bool(self.U.GetAsyncKeyState(0x78)&0x8000)
        if pressed and not self.holding and self.fg():
            self.enabled=not self.enabled;self.change()
        self.holding=pressed
        now=time.monotonic()
        if not self.enabled or not self.fg():
            self.hide();self.current=None;self.status='OCR pausado';return
        # Kill stale text immediately on any deliberate navigation input.
        if any(self.U.GetAsyncKeyState(v)&0x8000 for v in (1,2,13,32,27,37,38,39,40)):
            self.change();return
        g=self.hud.geometry
        box=tuple(g['client']) if g and self.hud.window else None
        if not box or box[2]-box[0]>3000 or box[3]-box[1]>2000 or box[2]-box[0]<200:
            self.hide();return
        if box!=self.active:self.active=box;self.change()
        while True:
            try:epoch,xy,fingerprint,lines,err=self.response.get_nowait()
            except queue.Empty:break
            self.pending=False
            if epoch!=self.epoch or xy!=box:continue
            if err:self.fails+=1;self.status='OCR no disponible; idioma Windows';self.last_failure=now;continue
            self.scans+=1;self.recognized=len(lines)
            self.current=(fingerprint,lines,epoch)
            for t,*_ in lines:self.work.add(t,'ocr-pantalla',high=True,urgent=True)
        if self.pending or now-self.last<.65 or now-self.last_failure<8 and self.fails:return
        self.last=now
        self.hide()
        try:
            img=self.capture(box)
            if img is None:return
            fp=thumb(img)
            if self.current and self.current[2]==self.epoch:
                full,signatures=self.current[0];lines=self.current[1]
                stable=[line for line,sig in zip(lines,signatures) if same(signature(img,line),sig)]
                if stable and len(stable)==len(lines):
                    self.paint(img,box,stable);return
                if not lines and same(fp,full):return
            self.current=None;self.scan(img,box,self.epoch)
        except Exception:self.hide();self.fails+=1;self.last_failure=now;self.status='OCR captura no disponible'
    def close(self):
        self.hide();self.top.destroy()
