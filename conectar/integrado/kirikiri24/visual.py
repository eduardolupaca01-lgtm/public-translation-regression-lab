"""Local OCR on the game's verified foreground client; no game-file writes."""
import os,ctypes,json,subprocess,time,tempfile,threading,queue,sys,re
from pathlib import Path
from kag import candidate,valid_target
from winlaunch import clean_environment

UI_LABELS={
 'save':'Guardar','load':'Cargar','config':'Ajustes','settings':'Ajustes','options':'Opciones',
 'skip':'Saltar','auto':'Auto','title':'Inicio','exit':'Salir','quit':'Salir','back':'Volver',
 'return':'Volver','start':'Iniciar','new game':'Nueva partida','continue':'Continuar',
 'gallery':'Galería','voice':'Voz','log':'Historial','history':'Historial','menu':'Menú',
 'qsave':'G. ráp.','qload':'C. ráp.','quicksave':'G. ráp.','quickload':'C. ráp.',
 'quick save':'G. ráp.','quick load':'C. ráp.','q.save':'G. ráp.','q.load':'C. ráp.',
 'yes':'Sí','no':'No','next':'Siguiente','previous':'Anterior','close':'Cerrar',
 'cancel':'Cancelar','confirm':'Confirmar','ok':'Aceptar','help':'Ayuda','sound':'Sonido',
 'volume':'Volumen','music':'Música','language':'Idioma','play':'Jugar','resume':'Continuar',
}
def label_key(s):return re.sub(r'[^a-z0-9. ]','',s.strip().lower()).strip()
def ui_label(s):return UI_LABELS.get(label_key(s))
def combine_words(words):
    return {'text':' '.join(x['text'] for x in words),'x':min(x['x'] for x in words),'y':min(x['y'] for x in words),
            'w':max(x['x']+x['w'] for x in words)-min(x['x'] for x in words),
            'h':max(x['y']+x['h'] for x in words)-min(x['y'] for x in words)}
def separate_words(row):
    words=[]
    for v in row.get('words',[]):
        try:
            q={'text':str(v['text']).strip(),**{k:int(v[k]) for k in ('x','y','w','h')}}
            if q['text'] and q['w']>0 and q['h']>0:words.append(q)
        except (ValueError,KeyError,TypeError):continue
    if len(words)<2:return [row]
    # Keep ordinary phrases intact, but partition a strip of adjacent menu
    # labels and large inter-button gaps into independently fitted regions.
    controls=[];i=0
    while i<len(words):
        pair=combine_words(words[i:i+2]) if i+1<len(words) else None
        if pair and ui_label(pair['text']):controls.append(pair);i+=2
        elif ui_label(words[i]['text']):controls.append(words[i]);i+=1
        else:break
    if i==len(words) and len(controls)>=2:return controls
    groups=[[words[0]]]
    for q in words[1:]:
        prev=groups[-1][-1];gap=q['x']-(prev['x']+prev['w'])
        if gap>max(9,.95*max(q['h'],prev['h'])):groups.append([q])
        else:groups[-1].append(q)
    return [combine_words(g) for g in groups] if len(groups)>1 else [row]
def region_lines(rows,w,h):
    out=[]
    for row in rows:
      for a in separate_words(row):
        try:s=str(a['text']).strip();x,y,bw,bh=(int(a[k]) for k in ('x','y','w','h'))
        except (ValueError,TypeError,KeyError):continue
        label=ui_label(s)
        if not (label or candidate(s,True)) or s.endswith((':','：')) or not (0<=x<x+bw<=w and 0<=y<y+bh<=h and bw>=5 and (5 if label else 8)<=bh<=180):continue
        if len(s)<2 and s!='I':continue
        out.append((s,x,y,bw,bh))
    return sorted(out,key=lambda a:(a[2],a[1]))[:160]
def scale_rows(rows,sx,sy):
    def scale(q):
        a=dict(q);x=round(a['x']/sx);y=round(a['y']/sy)
        a.update(x=x,y=y,w=max(1,round((q['x']+q['w'])/sx)-x),h=max(1,round((q['y']+q['h'])/sy)-y))
        if 'words' in q:a['words']=[scale(v) for v in q['words']]
        return a
    return [scale(q) for q in rows]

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
            if not ui_label(l[0]) and not ui_label(prev[0]) and y>=py+ph*.65 and y-(py+ph)<=max(h,ph)*.65 and abs(h-ph)<=max(h,ph)*.5 and abs(x-px)<=max(25,ph*2) and max(0,min(x+w,px+pw)-max(x,px))>=min(w,pw)*.4:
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
    rects=[bounds(g) for g in groups]
    for i,group in enumerate(groups):
        s,x,y,w,h=rects[i];translated=ui_label(s) or lookup(s)
        if not valid_target(s,translated):continue
        # Expand only a small amount into unoccupied surroundings; never
        # cover neighbouring labels or the entire button.
        pad=max(2,min(8,round(h*.24)))
        l=max(0,x-pad);t=max(0,y-pad);r=min(img.width,x+w+pad);b=min(img.height,y+h+pad)
        for j,(_,ox,oy,ow,oh) in enumerate(rects):
            if j==i:continue
            if oy<b and oy+oh>t:
                if ox>=x+w:r=min(r,ox)
                elif ox+ow<=x:l=max(l,ox+ow)
            if ox<r and ox+ow>l:
                if oy>=y+h:b=min(b,oy)
                elif oy+oh<=y:t=max(t,oy+oh)
        if badge and l<badge[2] and r>badge[0] and t<badge[3] and b>badge[1]:continue
        if r<=l+2 or b<=t+2:continue
        # Median perimeter colour is stable on dark/light textured buttons.
        bands=[]
        for q in ((l,max(0,t-4),r,t),(l,b,r,min(img.height,b+4)),(max(0,l-4),t,l,b),(r,t,min(img.width,r+4),b)):
            if q[0]<q[2] and q[1]<q[3]:bands.append(img.crop(q).convert('RGB'))
        pixels=[tuple(int(v) for v in ImageStat.Stat(part).median) for part in bands]
        rgb=tuple(sorted(v[j] for v in pixels)[len(pixels)//2] for j in range(3)) if pixels else tuple(int(v) for v in ImageStat.Stat(img.crop((l,t,r,b)).convert('RGB')).median)
        lum=.2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2];color=(250,250,250) if lum<130 else (15,15,20)
        fontpath=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'/'segoeui.ttf'
        f=None;lines=[];step=0;minimum=6 if ui_label(s) else 8
        for size in range(min(72,max(minimum,max(a[4] for a in group)+3)),minimum-1,-1):
            try:font=ImageFont.truetype(str(fontpath),size)
            except OSError:font=ImageFont.load_default(size=size)
            ls=wrap(draw,font,translated,max(1,r-l-3))
            if not ls:continue
            height=max(draw.textbbox((0,0),line,font=font)[3]-draw.textbbox((0,0),line,font=font)[1] for line in ls)
            st=max(1,height+2)
            if len(ls)*st<=b-t:f=font;lines=ls;step=st;break
        if not f:nofit+=1;continue
        # Small opaque label, matched to its local background. Click-through
        # is provided by the layered window; no original image is modified.
        draw.rounded_rectangle((l,t,r-1,b-1),radius=min(3,pad),fill=rgb+(255,))
        yy=t+(b-t-step*len(lines))//2
        for line in lines:
            xx=l+(r-l-draw.textlength(line,font=f))/2
            draw.text((xx,yy),line,font=f,fill=color+(255,),anchor='lt');yy+=step
        n+=1;positions.append((l,t,r,b))
    return out,n,nofit,positions

class Visual:
    def __init__(self,tracker,work,hud,enabled=True,language='en-US'):
        from layered import Layer
        self.tracker=tracker;self.work=work;self.hud=hud;self.enabled=enabled;self.lang=language;self.layer=Layer();self.ocr=OCR(language)
        self.U=ctypes.WinDLL('user32',use_last_error=True);self.U.GetAsyncKeyState.restype=ctypes.c_short
        self.holding=False;self.lang_held=False;self.last=0;self.nextscan=0;self.epoch=0;self.active=None;self.pending=False;self.response=queue.Queue()
        self.input_held=False;self.current=[];self.status='OCR preparando';self.scans=0;self.recognized=0;self.applied=0;self.fails=0;self.total=0;self.max_visible=0;self.no_fit=0;self.focus_lost=0;self.foreground_before=0;self.last_failure=0;self.render_key=None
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
                    from PIL import Image
                    path=Path(d)/'region.png'
                    scale=min(2.0,2400/max(img.size)) if max(img.size)<=1500 else 1.0
                    enlarged=img.resize((round(img.width*scale),round(img.height*scale)),Image.Resampling.LANCZOS) if scale>1 else img
                    enlarged.save(path);result=ocr.read(path)
                    if scale>1:result['lines']=scale_rows(result['lines'],enlarged.width/img.width,enlarged.height/img.height)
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
        pressed_input=any(self.U.GetAsyncKeyState(v)&0x8000 for v in (1,2,13,32,27,37,38,39,40))
        if pressed_input and not self.input_held:
            # Do not erase static button overlays at every click. The next
            # capture retains only matching source-region signatures.
            self.epoch+=1;self.nextscan=now+.08
        self.input_held=pressed_input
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
            for group,_ in reversed(groups):
                source=bounds(group)[0]
                if not ui_label(source):self.work.add(source,'ocr-activo',high=True,urgent=True)
        if now-self.last<.18:return
        self.last=now
        try:
            img=self.capture(box)
            if img is None:self.hide();return
            stable=[(group,sigs) for group,sigs in self.current if all(same(signature(img,l),s,8) for l,s in zip(group,sigs))]
            changed=len(stable)!=len(self.current);self.current=stable
            groups=[x[0] for x in stable];ready=tuple((bounds(x)[0],ui_label(bounds(x)[0]) or self.work.lookup(bounds(x)[0]),bounds(x)[1:]) for x in groups)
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
