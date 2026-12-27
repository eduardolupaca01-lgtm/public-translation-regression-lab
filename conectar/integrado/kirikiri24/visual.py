"""Local OCR on the game's verified foreground client; no game-file writes."""
import os,ctypes,json,subprocess,time,tempfile,threading,queue,sys,re
from pathlib import Path
from kag import candidate,valid_target
from winlaunch import clean_environment

UI_LABELS={
 'end':'Salir','voice-r':'Repetir voz','voicer':'Repetir voz','back log':'Historial','backlog':'Historial','load game':'Cargar partida','save game':'Guardar partida','game end':'Salir','newgame':'Nueva partida','return to title':'Volver al inicio','back to title':'Volver al inicio','character image':'Personajes',
 'cg':'Galería','cg gallery':'Galería','memory':'Recuerdos','memories':'Recuerdos','credits':'Créditos',
 'site':'Sitio web','website':'Sitio web','start game':'Iniciar','end game':'Terminar',
 'セーブ':'Guardar','ロード':'Cargar','戻る':'Volver','タイトルに戻る':'Volver al inicio','設定':'Ajustes',
 'はじめから':'Nueva partida','つづきから':'Continuar','続きから':'Continuar','終了':'Salir','はい':'Sí','いいえ':'No',
 'キャンセル':'Cancelar','決定':'Confirmar','選択':'Elegir','回想':'Recuerdos','環境設定':'Ajustes','タイトル':'Inicio',
 'save':'Guardar','load':'Cargar','config':'Ajustes','settings':'Ajustes','options':'Opciones',
 'skip':'Saltar','auto':'Auto','title':'Inicio','exit':'Salir','quit':'Salir','back':'Volver',
 'return':'Volver','start':'Iniciar','new game':'Nueva partida','continue':'Continuar',
 'gallery':'Galería','voice':'Voz','log':'Historial','history':'Historial','menu':'Menú',
 'q. save':'G. ráp.','q. load':'C. ráp.','qsave':'G. ráp.','qload':'C. ráp.','quicksave':'G. ráp.','quickload':'C. ráp.',
 'quick save':'G. ráp.','quick load':'C. ráp.','q.save':'G. ráp.','q.load':'C. ráp.',
 'yes':'Sí','no':'No','next':'Siguiente','previous':'Anterior','close':'Cerrar',
 'cancel':'Cancelar','confirm':'Confirmar','ok':'Aceptar','help':'Ayuda','sound':'Sonido',
 'volume':'Volumen','music':'Música','language':'Idioma','play':'Jugar','resume':'Continuar',
 'lets keep going':'Sigamos','lets end this here':'Dejémoslo aquí','keep going':'Continuar',
 'lets continue':'Continuemos','go back':'Volver','leave':'Salir','stay':'Quedarse',
 'accept':'Aceptar','accept his offer':'Aceptar su propuesta','reject his offer':'Rechazar su propuesta','decline':'Rechazar','wait':'Esperar','try again':'Intentar de nuevo',
 'lets go':'Vamos','give up':'Rendirse','end here':'Terminar aquí','stop here':'Parar aquí',
}
def label_key(s):
    # Apostrophe styles and final ellipses must not prevent a choice match.
    s=re.sub(r"[’‘`´']", '', s.strip().lower())
    import unicodedata
    s=unicodedata.normalize('NFKC',s).lower()
    s=re.sub(r'(?<=[ぁ-ヿ一-鿿]) +(?=[ぁ-ヿ一-鿿])','',s)
    return ' '.join(re.sub(r'[^a-z0-9. ぁ-ヿ一-鿿]','',s).strip(' .').split())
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
        if gap>max(12,1.65*max(q['h'],prev['h'])):groups.append([q])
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

def offset_rows(rows,x,y,sx,sy):
    def offset(a):
        b=dict(a);b['x']+=x;b['y']+=y
        if 'words' in b:b['words']=[offset(v) for v in b['words']]
        return b
    return [offset(a) for a in scale_rows(rows,sx,sy)]

def focus_crops(img,cycle=0):
    """A full-width pass alone misses small labels and outlined italic glyphs.
    Focus on the center, then alternate overlapping screen halves for menus.
    The returned coordinates are in original client pixels, not desktop pixels.
    """
    from PIL import Image,ImageOps,ImageEnhance
    w,h=img.size
    regions=[(int(w*.16),int(h*.12),int(w*.84),int(h*.83))]
    # Alternating side crops catch small draggable/corner menus at full scale.
    if cycle%2==0:regions.append((0,0,int(w*.58),h))
    else:regions.append((int(w*.42),0,w,h))
    for l,t,r,b in regions:
        if r-l<40 or b-t<40:continue
        c=img.crop((l,t,r,b)).convert('L')
        c=ImageOps.autocontrast(c,cutoff=1)
        c=ImageEnhance.Contrast(c).enhance(1.55)
        factor=min(2.5,2360/max(c.size))
        if factor>1:c=c.resize((round(c.width*factor),round(c.height*factor)),Image.Resampling.LANCZOS)
        yield c,(l,t,r,b),c.width/(r-l),c.height/(b-t)

def merge_regions(primary,focused):
    def overlap(a,b):
        _,x,y,w,h=a;_,X,Y,W,H=b
        area=max(0,min(x+w,X+W)-max(x,X))*max(0,min(y+h,Y+H)-max(y,Y))
        return area/max(1,min(w*h,W*H))
    out=list(primary)
    for a in focused:
        hits=[b for b in out if overlap(a,b)>.58]
        # Prefer a complete recognized label over fragments of the same line.
        if hits:
            if (ui_label(a[0]) and not any(ui_label(b[0]) for b in hits)) or (
                len(a[0])>max(len(b[0]) for b in hits)*1.22 and
                all(a[2]<=b[2]+b[4]*.6 and a[2]+a[4]>=b[2]+b[4]*.4 for b in hits)):
                out=[b for b in out if b not in hits];out.append(a)
        else:out.append(a)
    return sorted(out,key=lambda a:(a[2],a[1]))[:180]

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

def sample_label(img,rect):
    # Ignore the unpainted corners of a rounded button. They belong to the
    # game, so comparing them to transparent black would miss a screen echo.
    l,t,r,b=rect
    pad=min(3,(b-t)//4,(r-l)//4)
    return thumb(img.crop((l+pad,t+pad,r-pad,b-pad)).convert('RGB'))

def signature(img,line):
    from PIL import Image,ImageFilter
    _,x,y,w,h=line
    c=img.crop((x,y,x+w,y+h)).convert('L').filter(ImageFilter.FIND_EDGES)
    return c.resize((48,14),Image.Resampling.BILINEAR).tobytes()

def same(a,b,tol=5):
    return len(a)==len(b) and sum(abs(x-y) for x,y in zip(a,b))<=len(a)*tol

def separate_choices(a,b):
    # Two short, independently capitalized labels on adjacent menu rows
    # must never become one translation covering both click targets.
    return len(a)<=60 and len(b)<=60 and a[:1].isupper() and b[:1].isupper() and not a.endswith(',')

def group_lines(lines):
    groups=[]
    for l in lines:
        if groups:
            prev=groups[-1][-1];_,x,y,w,h=l;_,px,py,pw,ph=prev
            # Same column, close baseline; no joining independent buttons.
            if not ui_label(l[0]) and not ui_label(prev[0]) and not separate_choices(prev[0],l[0]) and y>=py+ph*.65 and y-(py+ph)<=max(h,ph)*.65 and abs(h-ph)<=max(h,ph)*.5 and abs(x-px)<=max(25,ph*2) and max(0,min(x+w,px+pw)-max(x,px))>=min(w,pw)*.4:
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
                if ox>=x+w:r=min(r,(x+w+ox)//2)
                elif ox+ow<=x:l=max(l,(ox+ow+x)//2)
            if ox<r and ox+ow>l:
                if oy>=y+h:b=min(b,(y+h+oy)//2)
                elif oy+oh<=y:t=max(t,(oy+oh+y)//2)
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

def glyph_sample(img,line):
    # Compare the bright letter shapes independently of motion in the art.
    from PIL import Image
    _,x,y,w,h=line
    raw=img.crop((x,y,x+w,y+h)).convert('L').point(lambda v:255 if v>=191 else 0)
    size=(min(180,w),min(32,h))
    return raw.resize(size,Image.Resampling.BILINEAR).tobytes()

def still_text(img,line,ref):
    if not isinstance(ref,tuple):return same(signature(img,line),ref,8)
    edges,mask=ref
    if same(signature(img,line),edges,8):return True
    other=glyph_sample(img,line)
    a=sum(mask);b=sum(other)
    if len(mask)!=len(other) or not .025*255*len(mask)<a<.58*255*len(mask):return False
    if not .55*a<=b<=1.8*a or b>=.60*255*len(mask):return False
    delta=sum(abs(x-y) for x,y in zip(mask,other))
    if .75*a<=b<=1.26*a:return delta<.19*(a+b)
    # On a fade the glyphs can grow at their antialiased edges. Require
    # near-total containment and matching horizontal extent, so a new
    # shorter sentence cannot keep the previous translation on screen.
    if (a+b-delta)/2<=.965*min(a,b):return False
    stride=min(180,line[3])
    def span(values):
        cols=[j for j in range(stride) if max(values[j::stride])>90]
        return (cols[0],cols[-1]) if cols else None
    old,new=span(mask),span(other)
    return bool(old and new and max(abs(n-m) for n,m in zip(old,new))<=2)

def pixel_check(observed,expected):
    # Compare letter pixels as well as the dark fill. A black empty bar
    # cannot prove that the translated glyphs reached the desktop.
    from PIL import ImageChops,ImageStat
    if observed.size!=expected.size:return False
    actual=observed.convert('L')
    diff=ImageChops.difference(actual,expected)
    if ImageStat.Stat(diff).mean[0]>9:return False
    median=ImageStat.Stat(expected).median[0]
    mask=expected.point(lambda x:255 if abs(x-median)>65 else 0)
    if not mask.getbbox():return False
    return ImageStat.Stat(diff,mask=mask).mean[0]<26

class Visual:
    def __init__(self,tracker,work,hud,enabled=True,language='en-US',session=None):
        from layered import Layer
        self.session=session;self.native=False;self.mode='iniciando';self.started=time.monotonic()
        self.dialogue_total=0;self.dialogue_visible=0;self.ui_total=0;self.badge=None
        self.confirmed=0;self.proof_good=False;self.proof=None;self.proof_at=0
        self.misses=0;self.miss_streak=0;self.proof_errors=0;self.last_target=''
        self.force_pixel=False;self.rescues=0;self.last_method='-'
        self.dropped=0;self.read_blocks=0
        self.echoes=0;self.probes=queue.Queue();self.probing=False;self.last_clean=0;self.samples=[]
        self.tracker=tracker;self.work=work;self.hud=hud;self.enabled=enabled;self.lang=language;self.layer=Layer();self.ocr=OCR(language)
        self.U=ctypes.WinDLL('user32',use_last_error=True);self.U.GetAsyncKeyState.restype=ctypes.c_short
        self.holding=False;self.lang_held=False;self.last=0;self.nextscan=0;self.epoch=0;self.active=None;self.pending=False;self.response=queue.Queue()
        self.input_held=False;self.current=[];self.status='OCR preparando';self.scans=0;self.recognized=0;self.applied=0;self.fails=0;self.total=0;self.max_visible=0;self.no_fit=0;self.focus_lost=0;self.foreground_before=0;self.last_failure=0;self.render_key=None;self.focus_passes=0;self.focus_lines=0;self.pending_labels=0
    def fg(self):
        from winlaunch import fg_pid,fg_is_dialog
        return fg_pid() in self.tracker.live and not fg_is_dialog()
    def hide(self):
        self.proof=None;self.proof_good=False;self.miss_streak=0
        self.layer.hide();self.applied=0;self.render_key=None;self.samples=[];self.dialogue_visible=0
    def change(self):
        self.force_pixel=False;self.last_target=''
        self.epoch+=1;self.current=[];self.pending_labels=0;self.recognized=0;self.hide();self.nextscan=time.monotonic()+.12
    def verify_pixels(self,box,now):
        if not self.proof or not self.dialogue_visible:return
        self.layer.maintain()
        if now<self.proof_at or not self.fg():return
        from PIL import ImageGrab
        rect,expected=self.proof
        l,t,r,b=rect
        screen=(box[0]+l,box[1]+t,box[0]+r,box[1]+b)
        try:
            shot=ImageGrab.grab(bbox=screen,all_screens=True,include_layered_windows=True)
            if not self.fg():return
            ok=pixel_check(shot,expected)
        except (ValueError,OSError):
            self.proof_errors+=1;self.proof_at=now+.65;return
        if ok:
            if not self.proof_good:self.confirmed+=1
            self.proof_good=True;self.miss_streak=0;self.proof_at=now+.75
            self.status='texto comprobado'
        else:
            self.misses+=1;self.miss_streak+=1;self.proof_at=now+.18
            self.layer.maintain(True)
            if self.miss_streak==2 and not self.force_pixel:
                self.force_pixel=True;self.rescues+=1;self.render_key=None
            if self.miss_streak>=2:self.status='sin verificar · F10'
    def capture(self,b):
        from PIL import ImageGrab
        from screen24 import mask_badge
        if not self.fg():return
        img=ImageGrab.grab(bbox=tuple(b),all_screens=True,include_layered_windows=False)
        if not self.fg():return
        now=time.monotonic()
        if self.samples and any(same(sample_label(img,rect),key,2) for rect,key in self.samples):
            # Some compositors include layered windows even without CAPTUREBLT.
            # Never translate our own output. Request the game client alone,
            # off the UI thread, with a single outstanding request.
            self.echoes+=1
            handle=self.hud.window
            if not self.probing:
                self.probing=True
                token=(handle,b,self.epoch)
                def probe():
                    from layered import client_pixels
                    try:clean=client_pixels(handle,b)
                    except Exception:clean=None
                    self.probes.put((token,time.monotonic(),clean))
                threading.Thread(target=probe,daemon=True).start()
            try:token,stamp,img=self.probes.get(timeout=.065)
            except queue.Empty:return
            self.probing=False
            if token!=(self.hud.window,b,self.epoch) or time.monotonic()-stamp>.35 or img is None or not self.fg():return
        self.last_clean=now
        self.badge=mask_badge(img,self.hud,b,now)
        return img
    def scan(self,img,box,epoch):
        from screen24 import read_message,read_controls
        ocr=self.ocr;native=self.native;cycle=self.scans
        known=self.work.known_choice
        def task():
            try:
                with tempfile.TemporaryDirectory(prefix='ia-kiri-ocr-',ignore_cleanup_errors=True) as d:
                    def deliver(role,groups,done,passes):
                        records=[(role,g,[(signature(img,line),glyph_sample(img,line)) if role=='dialogue' else signature(img,line) for line in g]) for g in groups]
                        self.response.put((epoch,box,role,records,None,passes,done))
                    block=[]
                    if not native:
                        block,passes=read_message(ocr,img,d,known)
                        deliver('dialogue',[block] if block else [],False,passes)
                    if not native and cycle%2:
                        deliver('menu',[],True,0)
                    else:
                        groups=read_controls(ocr,img,d,known,block,cycle if native else cycle//2)
                        deliver('menu',groups,True,1 if block else 2)
            except Exception as e:self.response.put((epoch,box,'error',[],type(e).__name__,0,True))
        self.pending=True;threading.Thread(target=task,daemon=True).start()
    def process(self,img,box,now):
        from screen24 import intersects
        def valid(rec):
            role,group,sigs=rec
            if self.native and role=='dialogue':return False
            return all(still_text(img,l,sig) for l,sig in zip(group,sigs))
        stable=[r for r in self.current if valid(r)]
        if len(stable)!=len(self.current):self.nextscan=min(self.nextscan,now)
        if any(r[0]=='dialogue' for r in self.current) and not any(r[0]=='dialogue' for r in stable):
            self.proof=None;self.proof_good=False;self.miss_streak=0
        self.current=stable
        while True:
            try:epoch,xy,role,groups,err,passes,done=self.response.get_nowait()
            except queue.Empty:break
            if done:self.pending=False
            # A change of method, geometry or language invalidates every result.
            if box!=xy or epoch!=self.epoch:continue
            if err:self.fails+=1;self.status='OCR sin respuesta/idioma';self.last_failure=now;continue
            verified=[rec for rec in groups if valid(rec)]
            self.scans+=int(done);self.focus_passes+=passes;self.focus_lines+=len(groups)
            if role=='dialogue' and groups:
                self.read_blocks=getattr(self,'read_blocks',0)+1
                if not verified:self.dropped=getattr(self,'dropped',0)+1
            if groups and not verified:self.nextscan=now
            # Retain still-identical UI controls between alternate edge scans.
            if role=='dialogue' and verified:
                self.current=[r for r in self.current if r[0]!='dialogue' and not intersects(bounds(r[1]),bounds(verified[0][1]))]
            for rec in verified:
                region=bounds(rec[1])
                if any(intersects(region,bounds(r[1])) for r in self.current):continue
                self.current.append(rec)
                src=region[0]
                if not ui_label(src):self.work.add(src,'ocr-'+role,high=True,urgent=True)
        self.current.sort(key=lambda r:r[0])
        self.recognized=sum(len(r[1]) for r in self.current)
        groups=[r[1] for r in self.current]
        ready=tuple((role,bounds(g),ui_label(bounds(g)[0]) or self.work.lookup(bounds(g)[0])) for role,g,_ in self.current)
        self.pending_labels=sum(1 for _,_,t in ready if not t)
        key=(box,ready,self.badge)
        if key==self.render_key:return
        if not groups:
            self.hide();self.render_key=key;self.status='sin controles' if self.native else 'buscando diálogo'
            return
        out,n,nofit,rects=render(img,groups,self.work.lookup,self.badge)
        self.no_fit=nofit
        message=None
        if ready and ready[0][0]=='dialogue' and valid_target(ready[0][1][0],ready[0][2]):
            _,x,y,_,_=ready[0][1]
            message=next((a for a in rects if a[0]<=x<a[2] and a[1]<=y<a[3]),None)
        if n and self.fg() and self.layer.paint(out,box,message,getattr(self,'force_pixel',False)):
            self.samples=[(rect,sample_label(out,rect)) for rect in rects]
            self.applied=n;self.max_visible=max(self.max_visible,n)
            previous=self.render_key[1] if self.render_key else ()
            self.dialogue_visible=0
            if message:
                target=ready[0][2]
                if not getattr(self,'proof',None) or target!=getattr(self,'last_target',''):
                    self.proof_good=False;self.miss_streak=0
                self.proof=(message,out.crop(message).convert('L'))
                self.proof_at=now+.08
                self.last_target=target;self.last_method=self.layer.backend
            else:
                self.proof=None;self.proof_good=False;self.miss_streak=0
            for role,region,target in ready:
                if not valid_target(region[0],target):continue
                if not any(l<=region[1]<r and t<=region[2]<b for l,t,r,b in rects):continue
                if role=='dialogue':self.dialogue_visible=1
                if (role,region,target) in previous:continue
                self.total+=1
                if role=='dialogue':self.dialogue_total+=1
                else:self.ui_total+=1
            self.status='comprobando texto' if self.dialogue_visible else 'menú / opciones'
        else:
            self.hide();self.status='espera traducción' if self.pending_labels else 'sin ajuste'
        self.render_key=key
    def tick(self):
        self.layer.pump()
        pressed=bool(self.U.GetAsyncKeyState(0x78)&0x8000);language=bool(self.U.GetAsyncKeyState(0x77)&0x8000);fg=self.fg()
        if pressed and not self.holding and fg:self.enabled=not self.enabled;self.change()
        if language and not self.lang_held and fg:
            self.lang='ja-JP' if self.lang=='en-US' else 'en-US';self.ocr.close();self.ocr=OCR(self.lang);self.change()
        self.holding=pressed;self.lang_held=language
        now=time.monotonic()
        native=bool(self.session and (self.session.path/'bridge.ok').is_file())
        if native!=self.native:self.native=native;self.change()
        self.mode='nativo' if native else ('franja OCR' if self.enabled else 'pausado')
        if not self.enabled or not fg:
            if self.foreground_before and not fg:self.focus_lost+=1
            if (self.foreground_before and not fg) or self.current or self.applied:self.change()
            self.foreground_before=fg;self.status='OCR pausado' if not self.enabled else 'OCR espera ventana';return
        self.foreground_before=fg
        pressed_input=any(self.U.GetAsyncKeyState(v)&0x8000 for v in (1,2,13,32,27,37,38,39,40))
        if pressed_input and not self.input_held:
            # Do not erase static button overlays at every click. The next
            # capture retains only matching source-region signatures.
            # A click often completes the typewriter animation on this very
            # line. Validate the actual glyphs instead of rejecting by time.
            self.nextscan=now+.05
        self.input_held=pressed_input
        g=self.hud.geometry
        box=tuple(g['client']) if g and self.hud.window and self.hud.foreground_pid==self.tracker.pid else None
        if not box or not 200<=box[2]-box[0]<=4000 or not 120<=box[3]-box[1]<=2400:
            if self.active:self.active=None;self.change()
            return
        if box!=self.active:self.active=box;self.change()
        if now-self.last<(.105 if self.native else .075):return
        if not self.native and self.session and now-self.started<1.4:return
        self.last=now
        try:
            self.verify_pixels(box,now)
            img=self.capture(box)
            if img is None:
                if now-self.last_clean>.55 or not self.fg():self.hide()
                return
            self.process(img,box,now)
            if not self.pending and now>=self.nextscan and now-self.last_failure>2:
                self.nextscan=now+(1.0 if self.native else (.55 if self.dialogue_visible else .15))
                self.scan(img,box,self.epoch)
        except Exception as e:self.hide();self.fails+=1;self.last_failure=now;self.status='OCR captura: '+type(e).__name__
    def diagnostics(self):
        return {'dialogo':self.mode,'dialogos_enviados':self.dialogue_total,'verificados':self.confirmed,'verificacion_fallida':self.misses,'errores_verificacion':self.proof_errors,'metodo':self.last_method,'cambios_metodo':self.rescues,'bloques_leidos':self.read_blocks,'descartados_por_cambio':self.dropped,'dialogo_visible':self.dialogue_visible,'controles_mostrados':self.ui_total,'ecos_evitados':self.echoes,'escaneos':self.scans,'enfoques':self.focus_passes,'lineas_enfoque':self.focus_lines,'pendientes_visuales':self.pending_labels,'lineas':self.recognized,'visibles':self.applied,'total_mostrados':self.total,'max_visibles':self.max_visible,'no_caben':self.no_fit,'perdidas_foco':self.focus_lost,'fallos':self.fails,'estado':self.status,'idioma':self.lang}
    def close(self):
        self.ocr.close();self.layer.close()
