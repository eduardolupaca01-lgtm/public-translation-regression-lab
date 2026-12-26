"""Local OCR on the game's verified foreground client; no game-file writes."""
import os,ctypes,json,subprocess,time,tempfile,threading,queue,sys,re
from pathlib import Path
from kag import candidate,valid_target
from winlaunch import clean_environment

def region_lines(rows,w,h):
    out=[]
    for a in rows:
        try:s=str(a['text']).strip();x,y,bw,bh=(int(a[k]) for k in ('x','y','w','h'))
        except (ValueError,TypeError,KeyError):continue
        if not candidate(s,True) or s.endswith((':','：')) or not (0<=x<x+bw<=w and 0<=y<y+bh<=h and bw>=8 and 9<=bh<=160):continue
        if len(s)<2 and s!='I':continue
        out.append((s,x,y,bw,bh))
    # Multiline dialogue is translated together with a bounded, coherent fit.
    return sorted(out,key=lambda a:(a[2],a[1]))[:90]

def ocr_command(language):
    src=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'ocr.ps1'
    return [str(Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'),'-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned','-File',str(src),'-Language',language]

def ocr_file(path,language='en-US'):
    result=subprocess.run(ocr_command(language)+['-Image',str(path)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,creationflags=0x08000000,env=clean_environment())
    if result.returncode:raise RuntimeError('OCR_NO_DISPONIBLE')
    obj=json.loads(result.stdout.decode('utf-8-sig'))
    if not isinstance(obj.get('lines'),list):raise ValueError('OCR_RESPONSE')
    return obj

class OCR:
    def __init__(self,language):self.language=language;self.proc=None;self.outputs=None
    def read(self,path):
        if not self.proc or self.proc.poll() is not None:
            self.close();self.outputs=queue.Queue()
            proc=subprocess.Popen(ocr_command(self.language)+['-Server'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=0x08000000,env=clean_environment())
            self.proc=proc;out=self.outputs
            def reader():
                for line in iter(proc.stdout.readline,b''):out.put(line)
                out.put(None)
            threading.Thread(target=reader,daemon=True).start()
        try:
            self.proc.stdin.write(json.dumps({'image':str(path)},ensure_ascii=True).encode()+b'\n');self.proc.stdin.flush()
            line=self.outputs.get(timeout=12)
            if not line:raise RuntimeError('OCR_EXIT')
            obj=json.loads(line.decode('utf-8-sig'))
            if not isinstance(obj.get('lines'),list):raise RuntimeError('OCR_FRAME')
            return obj
        except Exception:
            self.close();raise
    def close(self):
        if self.proc:
            try:self.proc.terminate()
            except OSError:pass
            self.proc=None

def thumb(img):
    from PIL import Image
    return img.convert('L').resize((40,24),Image.Resampling.BILINEAR).tobytes()

def signature(img,line):
    from PIL import Image,ImageFilter
    _,x,y,w,h=line
    c=img.crop((x,y,x+w,y+h)).convert('L').filter(ImageFilter.FIND_EDGES)
    return c.resize((48,14),Image.Resampling.BILINEAR).tobytes()

def same(a,b,tol=5):
    return len(a)==len(b) and sum(abs(x-y) for x,y in zip(a,b))<=len(a)*tol

def group_lines(lines):
    groups=[]
    for l in lines:
        if groups:
            prev=groups[-1][-1];_,x,y,w,h=l;_,px,py,pw,ph=prev
            # Same column, close baseline; no joining independent buttons.
            if y>=py+ph*.65 and y-(py+ph)<=max(h,ph)*.65 and abs(h-ph)<=max(h,ph)*.5 and abs(x-px)<=max(25,ph*2) and max(0,min(x+w,px+pw)-max(x,px))>=min(w,pw)*.4:
                groups[-1].append(l);continue
        groups.append([l])
    return groups

def bounds(group):
    x=min(a[1] for a in group);y=min(a[2] for a in group);r=max(a[1]+a[3] for a in group);b=max(a[2]+a[4] for a in group)
    return (' '.join(a[0] for a in group),x,y,r-x,b-y)

def wrap(draw,font,text,width):
    lines=[];line=''
    for word in text.split():
        cand=(line+' '+word).strip()
        if draw.textlength(cand,font=font)<=width:line=cand
        else:
            if line:lines.append(line)
            if draw.textlength(word,font=font)>width:return []
            line=word
    if line:lines.append(line)
    return lines

def render(img,groups,lookup,badge=None):
    from PIL import Image,ImageDraw,ImageFont,ImageStat
    out=Image.new('RGBA',img.size,(0,0,0,0));draw=ImageDraw.Draw(out);n=0;nofit=0;positions=[]
    for group in groups:
        s,x,y,w,h=bounds(group);translated=lookup(s)
        if not valid_target(s,translated):continue
        l=max(0,x-4);t=max(0,y-3);r=min(img.width,x+w+5);b=min(img.height,y+h+5)
        if badge and l<badge[2] and r>badge[0] and t<badge[3] and b>badge[1]:continue
        # Sample border, not glyphs; preserve the actual text rectangle.
        band=img.crop((max(0,l-5),max(0,t-5),min(img.width,r+5),max(1,t))).convert('RGB') if t>0 else img.crop((l,t,r,b)).convert('RGB')
        rgb=tuple(int(v) for v in ImageStat.Stat(band).median);color=(248,248,248) if sum(rgb)<400 else (15,15,20)
        f=None;lines=[];step=0
        line_h=max(a[4] for a in group);fontpath=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'/'segoeui.ttf'
        for size in range(min(70,max(9,line_h+2)),8,-1):
            try:font=ImageFont.truetype(str(fontpath),size)
            except OSError:font=ImageFont.load_default(size=size)
            ls=wrap(draw,font,translated,max(1,r-l-4));a,des=font.getmetrics();st=max(1,a+des-1)
            if ls and len(ls)*st<=b-t-1:f=font;lines=ls;step=st;break
        if not f:nofit+=1;continue
        draw.rectangle((l,t,r-1,b-1),fill=rgb+(255,))
        yy=t+(b-t-step*len(lines))//2
        for line in lines:
            draw.text((l+2,yy),line,font=f,fill=color+(255,),anchor='lt');yy+=step
        n+=1;positions.append((l,t,r,b))
    return out,n,nofit,positions

class Visual:
    def __init__(self,tracker,work,hud,enabled=True,language='en-US'):
        from layered import Layer
        self.tracker=tracker;self.work=work;self.hud=hud;self.enabled=enabled;self.lang=language;self.layer=Layer();self.ocr=OCR(language)
        self.U=ctypes.WinDLL('user32',use_last_error=True);self.U.GetAsyncKeyState.restype=ctypes.c_short
        self.holding=False;self.lang_held=False;self.last=0;self.nextscan=0;self.epoch=0;self.active=None;self.pending=False;self.response=queue.Queue()
        self.current=[];self.status='OCR preparando';self.scans=0;self.recognized=0;self.applied=0;self.fails=0;self.total=0;self.max_visible=0;self.no_fit=0;self.focus_lost=0;self.foreground_before=0;self.last_failure=0;self.render_key=None
    def fg(self):
        from winlaunch import fg_pid,fg_is_dialog
        return fg_pid() in self.tracker.live and not fg_is_dialog()
    def hide(self):
        self.layer.hide();self.applied=0;self.render_key=None
    def change(self):
        self.epoch+=1;self.current=[];self.hide();self.nextscan=time.monotonic()+.12
    def capture(self,b):
        from PIL import ImageGrab
        if not self.fg():return
        img=ImageGrab.grab(bbox=tuple(b),all_screens=True,include_layered_windows=False)
        return img if self.fg() else None
    def scan(self,img,box,epoch):
        language=self.lang;ocr=self.ocr
        def task():
            try:
                with tempfile.TemporaryDirectory(prefix='ia-kiri-ocr-') as d:
                    path=Path(d)/'region.png';img.save(path);result=ocr.read(path)
                groups=group_lines(region_lines(result['lines'],img.width,img.height))
                self.response.put((epoch,box,[(g,[signature(img,line) for line in g]) for g in groups],None))
            except Exception as e:self.response.put((epoch,box,[],type(e).__name__))
        self.pending=True;threading.Thread(target=task,daemon=True).start()
    def tick(self):
        self.layer.pump()
        pressed=bool(self.U.GetAsyncKeyState(0x78)&0x8000);language=bool(self.U.GetAsyncKeyState(0x77)&0x8000);fg=self.fg()
        if pressed and not self.holding and fg:self.enabled=not self.enabled;self.change()
        if language and not self.lang_held and fg:
            self.lang='ja-JP' if self.lang=='en-US' else 'en-US';self.ocr.close();self.ocr=OCR(self.lang);self.change()
        self.holding=pressed;self.lang_held=language
        now=time.monotonic()
        if not self.enabled or not fg:
            if self.foreground_before and not fg:self.focus_lost+=1
            if self.current or self.applied:self.change()
            self.foreground_before=fg;self.status='OCR pausado' if not self.enabled else 'OCR espera ventana';return
        self.foreground_before=fg
        if any(self.U.GetAsyncKeyState(v)&0x8000 for v in (1,2,13,32,27,37,38,39,40)):
            self.change();return
        g=self.hud.geometry
        box=tuple(g['client']) if g and self.hud.window and self.hud.foreground_pid==self.tracker.pid else None
        if not box or not 200<=box[2]-box[0]<=4000 or not 120<=box[3]-box[1]<=2400:self.hide();return
        if box!=self.active:self.active=box;self.change()
        while True:
            try:epoch,xy,groups,err=self.response.get_nowait()
            except queue.Empty:break
            self.pending=False
            if epoch!=self.epoch or box!=xy:continue
            if err:self.fails+=1;self.status='OCR sin respuesta/idioma';self.last_failure=now;continue
            self.scans+=1;self.recognized=sum(len(x[0]) for x in groups);self.current=groups
            for group,_ in reversed(groups):self.work.add(bounds(group)[0],'ocr-activo',high=True,urgent=True)
        if now-self.last<.18:return
        self.last=now
        try:
            img=self.capture(box)
            if img is None:self.hide();return
            stable=[(group,sigs) for group,sigs in self.current if all(same(signature(img,l),s,8) for l,s in zip(group,sigs))]
            changed=len(stable)!=len(self.current);self.current=stable
            groups=[x[0] for x in stable];ready=tuple((bounds(x)[0],self.work.lookup(bounds(x)[0]),bounds(x)[1:]) for x in groups)
            badge=None
            if self.hud.shown and g.get('badge'):
                bx,by,bw,bh=g['badge'];badge=(bx-box[0],by-box[1],bx-box[0]+bw,by-box[1]+bh)
            key=(box,ready,badge)
            if key!=self.render_key:
                out,n,nofit,_=render(img,groups,self.work.lookup,badge);self.no_fit=nofit
                if n and self.fg() and self.layer.paint(out,box):
                    self.applied=n;self.total+=n;self.max_visible=max(self.max_visible,n);self.render_key=key;self.status='OCR activo'
                else:self.hide();self.render_key=key;self.status='OCR espera traduccion'
            if not self.pending and now>=self.nextscan and now-self.last_failure>3:
                self.nextscan=now+(1.8 if self.current and not changed else .45);self.scan(img,box,self.epoch)
        except Exception as e:self.hide();self.fails+=1;self.last_failure=now;self.status='OCR captura: '+type(e).__name__
    def diagnostics(self):
        return {'escaneos':self.scans,'lineas':self.recognized,'visibles':self.applied,'total_mostrados':self.total,'max_visibles':self.max_visible,'no_caben':self.no_fit,'perdidas_foco':self.focus_lost,'fallos':self.fails,'estado':self.status,'idioma':self.lang}
    def close(self):
        self.ocr.close();self.layer.close()
