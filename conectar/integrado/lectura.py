"""Lectura local del área cliente del juego. Los informes no incluyen diálogos."""
import ctypes,hashlib,json,os,re,sys,subprocess,threading,time,functools
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps
import psutil,win32gui,win32process,win32ui
from wolf_text import valid as valido,Catalog,normal
from pantalla import Keys,Panel,Layers
from regiones import UI,ui_key,group,script_catalog
root=Path(sys.executable).resolve().parent
side=root.parent
game_dir=side.parents[2]
user=ctypes.windll.user32
user.PrintWindow.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint]
for name in ['RegisterHotKey','UnregisterHotKey']:
    getattr(user,name).argtypes=[ctypes.c_void_p,ctypes.c_int]+([ctypes.c_uint,ctypes.c_uint] if name=='RegisterHotKey' else [])
def estado(msg):
    try:(root/'estado.txt').write_text('IA_LECTURA '+msg,encoding='utf8')
    except OSError:pass
@functools.lru_cache(2)
def modelo(lang):
    import ctranslate2 as ct,sentencepiece as sp
    path=root/'models'/('opus_'+lang+'_es')
    src=sp.SentencePieceProcessor(model_file=str(path/'source.spm'))
    tgt=sp.SentencePieceProcessor(model_file=str(path/'target.spm'))
    cfg=json.loads((path/'config.json').read_bytes())
    eos=[] if cfg['add_source_eos'] else [cfg['eos_token']]
    return ct.Translator(str(path),device='cpu',compute_type='int8',intra_threads=2,inter_threads=1),src,tgt,eos
@functools.lru_cache(2048)
def traducir(t):
    if not valido(t):return ''
    m,src,tgt,eos=modelo('ja' if re.search('[ぁ-ヿ一-鿿]',t) else 'en')
    r=m.translate_batch([src.encode(t,out_type=str)+eos],beam_size=3,max_decoding_length=160,no_repeat_ngram_size=3,repetition_penalty=1.12)
    ans=tgt.decode(r[0].hypotheses[0]).strip()
    return ans if valido(ans) and re.findall(r'\d+',t)==re.findall(r'\d+',ans) else ''
PROFILES={'WOLF RPG':(18,'WOLF'),'RPG Bakin':(19,'Bakin'),'JavaScript':(20,'JavaScript')}
activos=set()
def ventana():
    try:
        h=win32gui.GetForegroundWindow()
        if not h or win32gui.IsIconic(h):return 0
        return h if win32process.GetWindowThreadProcessId(h)[1] in activos else 0
    except Exception:return 0
def rect(h):
    _,_,w,l=win32gui.GetClientRect(h)
    if 140<=w<=7680 and 96<=l<=4320:return (*win32gui.ClientToScreen(h,(0,0)),w,l)
def cliente(h):
    r=rect(h)
    if not r:return None,'size'
    w,l=r[2:];dc=win32gui.GetDC(h);src=win32ui.CreateDCFromHandle(dc);mem=src.CreateCompatibleDC()
    bmp=win32ui.CreateBitmap();bmp.CreateCompatibleBitmap(src,w,l);old=mem.SelectObject(bmp)
    try:
        for mode in ('PrintWindow','ClientDC'):
            if ventana()!=h:return None,'focus'
            if mode=='PrintWindow':
                if not user.PrintWindow(h,mem.GetSafeHdc(),3):continue
            else:mem.BitBlt((0,0),(w,l),src,(0,0),0x00cc0020)
            if ventana()!=h:return None,'focus'
            im=Image.frombytes('RGB',(w,l),bmp.GetBitmapBits(True),'raw','BGRX',0,1)
            im.thumbnail((1600,960))
            if max(high-low for low,high in im.getextrema())>12:return im,mode
        return None,'blank'
    finally:
        mem.SelectObject(old);win32gui.DeleteObject(bmp.GetHandle());mem.DeleteDC()
        del src;win32gui.ReleaseDC(h,dc)
def lector():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
def leer(im,ocr,live,idx):
    # La caja inferior necesita más resolución en juegos WOLF de 800 x 600.
    rows,_=ocr(im,use_cls=False)
    def filter_rows(rows,offset,scale):
        values=[]
        for pts,t,c in (rows or []):
            t=t.strip()
            if float(c)<.68 or not valido(t):
                live['rejected']+=1;continue
            y=sum(y for x,y in pts)/len(pts)/scale/im.height+offset
            xs=[float(a)/scale/im.width for a,b in pts]
            ys=[float(b)/scale/im.height+offset for a,b in pts]
            values.append((float(y),t,min(xs),min(ys),max(xs),max(ys)))
        return sorted(values,key=lambda a:a[0])
    values=filter_rows(rows,0,1)
    if idx in (18,19) and (not any(y>=.69 for y,*_ in values) or idx==18 and im.width<1000):
        band=ImageOps.autocontrast(im.crop((0,int(im.height*.69),im.width,im.height)).convert('L'))
        if band.resize((1,1)).getpixel((0,0))<140:band=ImageOps.invert(band)
        scale=min(2,1800/im.width)
        band=band.resize((int(im.width*scale),int(band.height*scale)),Image.Resampling.LANCZOS)
        extra,_=ocr(band.convert('RGB'),use_cls=False)
        detail=filter_rows(extra,.69,scale)
        if sum(len(t) for _,t,*_ in detail)>sum(len(t) for y,t,*_ in values if y>=.69):
            values=[q for q in values if q[0]<.69]+detail
    return values[:32]

def traducir_bloque(text):
    # El nombre que precede a la frase nunca se envía junto a ella.
    m=re.match(r"^([A-Z][a-zA-Z'-]{1,20}(?: [A-Z][a-zA-Z'-]{1,20})?)(\s*:\s+|\s+\(\s*)(.+)$",text)
    prefix=''
    if m:prefix=m[1]+m[2];text=m[3]
    if ui_key(text) in UI:return prefix+UI[ui_key(text)]
    value=traducir(text)
    if not value or normal(value)==normal(text):return ''
    return prefix+value
def prueba():
    im=Image.new('RGB',(720,170),'white')
    ImageDraw.Draw(im).text((35,42),'Please open the door.',font=ImageFont.truetype('arial.ttf',45),fill='black')
    found=leer(im,lector(),dict(rejected=0),20)
    if not found or 'door' not in ' '.join(t for _,t,*_ in found).lower():raise ValueError('OCR')
    if not traducir(found[0][1]) or not traducir('ゲームを始めましょう。'):raise ValueError('OPUS')
    if any(traducir(x) for x in ['Heal {name}',r'Go \V[1]','a=2','f(x)','Click %d','var x = 2;','a.js']):raise ValueError('CODE')
    estado('PRUEBA_OCR_OPUS_OK')
def write(part,values):
    tmp=side/(part+'.'+str(os.getpid())+'.tmp')
    try:
        with tmp.open('x',encoding='utf8') as f:json.dump(values,f,ensure_ascii=False,separators=(',',':'))
        tmp.replace(side/(part+'.json'))
    except OSError:
        try:tmp.unlink(missing_ok=True)
        except OSError:pass
        return False
    return True
class Session:
    def __init__(self,perfil,sha):
        self.idx,self.slug=PROFILES[perfil];self.perfil=perfil
        self.t0=time.monotonic();self.next=0;self.done=threading.Event()
        self.frame=(0,0,'',.88,'');self.lastshown=0
        self.common=dict(revision='lectura-v2',build='2.1',motor=self.idx,profile=self.slug,game_sha=sha[:12],started_unix=int(time.time()))
        self.session=dict(state='starting',pid=0,duration_ms=0,exit_code='pending',window_ready=False)
        self.live=dict(status='START',frames=0,ocr=0,shown=0,shown_lines=0,rejected=0,no_image=0,matched=0,
           choice_matches=0,names_kept=0,choice_shown=0,positioned=0,lists=0,f9=0,f10=0,overlay_visible=False,panel_visible=False,paint_count=0,
           native_replacements=0,last_error='',focus_changes=0,clipped=False)
        self.opus=dict(state='loading',ready=False,translated=0,rejected=0,errors=0,last_error='',cached=0)
        self.worker=dict(state='starting',reason='',errors=0,last_error='',messages=0,choices=0)
        self.visible=True;self.detail=False
    def persist(self,force=False):
        now=time.monotonic()
        if not force and now<self.next:return
        self.next=now+.65;self.session['duration_ms']=int((now-self.t0)*1000)
        for key in ('live','opus','worker','session'):
            data={**self.common,**getattr(self,key),'schema':'ia-'+self.slug.lower()+'-'+key+'-v2'}
            if not write(key,data):self.live['last_error']='DIAGNOSTICO_ESCRITURA'
    def error(self,phase,e):
        self.worker['errors']+=1
        self.worker['last_error']=phase+'_'+type(e).__name__
        self.worker['reason']=self.worker['last_error']
    def process(self):
        live=self.live;opus=self.opus;cat=Catalog()
        try:
            self.worker['state']='ocr_loading';ocr=lector()
            self.worker['state']='model_loading'
            modelo('en');modelo('ja');opus.update(ready=True,state='ready')
        except Exception as e:
            self.error(self.worker['state'],e);self.worker['state']='error'
            opus.update(state='error',errors=1,last_error=self.worker['last_error']);return
        if self.idx==18:
            self.worker['state']='read_only_index'
            try:cat.load(game_dir);self.worker.update(cat.stats)
            except Exception as e:self.error('INDEX',e)
        elif self.idx==20:
            self.worker['state']='html_json'
            try:script_catalog(game_dir,cat);self.worker.update(cat.stats)
            except Exception as e:self.error('INDEX',e)
        self.worker['state']='reading';prev=None;last=0
        while not self.done.wait(.32):
            h=ventana()
            if not h:prev=None;continue
            phase='CAPTURE'
            try:
                im,mode=cliente(h);live['capture']=mode
                if im is None:
                    if mode!='focus':
                        live['no_image']+=1;live['status']='NO_IMAGE'
                        self.frame=(0,0,'',.88,'')
                    prev=None;continue
                live['frames']+=1
                token=(h,hash(im.resize((180,106)).tobytes()))
                if token==prev and time.monotonic()-last<4:continue
                phase='OCR';rows=leer(im,ocr,live,self.idx)
                live['ocr']+=len(rows);live['last_ocr']=len(rows)
                items=group(rows,cat,live)
                # Prioridad al diálogo y las opciones, incluso con un HUD muy poblado.
                items.sort(key=lambda item:({'dialogue':0,'choice':1,'ui':2}[item[2]],item[0]))
                result=[];sample='';anchor=.87
                phase='OPUS'
                for y,t,kind,area in items[:12]:
                    if self.done.is_set() or ventana()!=h:break
                    try:target=traducir_bloque(t)
                    except Exception as e:
                        opus['errors']+=1;opus['last_error']=type(e).__name__;continue
                    if not target:opus['rejected']+=1;continue
                    if not result:
                        anchor=y if kind=='dialogue' else .84
                        sample=t[:70]+'\n→ '+target[:76]
                    result.append((y,target,kind,area))
                if ventana()!=h:prev=None;continue
                prev=token;last=time.monotonic()
                opus['cached']=traducir.cache_info().hits
                opus['translated']+=len(result);opus['last_translated']=len(result)
                live['status']='READY' if result else ('NO_TEXT' if not rows else 'FILTERED')
                self.frame=(h,live['frames'],sorted(result,key=lambda e:(e[0],e[3][0])),anchor,sample)
            except Exception as e:
                self.error(phase,e);live['status']='READ_ERROR';prev=None;self.frame=(0,0,'',.88,'')
                self.done.wait(.8)
    def panel(self):
        l,o,w=self.live,self.opus,self.worker
        state={'READY':'Activa','NO_IMAGE':'Sin imagen','NO_TEXT':'Sin texto','FILTERED':'Texto omitido',
               'START':'Preparando','READ_ERROR':'Error de lectura'}.get(l['status'],'Iniciando')
        if w['state']=='error':state='Error al iniciar'
        if not self.visible:state='Texto oculto · F9'
        title='IA Traductora   ·   '+state+'    F10'
        if not self.detail:return title
        return '\n'.join(x for x in (self.perfil+'  ·  F10 cerrar  ·  F9 texto',
            'OPUS '+o['state']+'  ·  '+w['state'],
            f"Capturas {l['frames']}  ·  OCR {l['ocr']}  ·  ES {o['translated']}",
            f"Cuadros con texto {l['shown']}  ·  F10 {l['f10']}",
            f"Índice {w['messages']} mensajes / {w['choices']} opciones" if self.idx in (18,20) else '',
            f"Posiciones {l['positioned']}  ·  Opciones {l['choice_shown']}",
            'Usa modo ventana' if l['status']=='NO_IMAGE' else '',
            l['last_error'] or w['last_error'] or o['last_error'],self.frame[4]) if x)
    def run(self,nombre,sha):
        global activos
        juego=game_dir/nombre
        self.persist(True)
        with juego.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=sha:raise ValueError('CAMBIO')
        user.SetProcessDPIAware()
        keys=Keys();panel=Panel('F10',keys);overlay=Layers(keys)
        p=subprocess.Popen([str(juego)],cwd=game_dir,shell=False)
        self.session.update(pid=p.pid,state='running')
        vivos={psutil.Process(p.pid)};activos={p.pid}
        threading.Thread(target=self.process,daemon=True).start()
        refresh=0;focus=0;l=self.live
        try:
            while True:
                win32gui.PumpWaitingMessages()
                if time.monotonic()>=refresh:
                    refresh=time.monotonic()+.18
                    for q in list(vivos):
                        try:
                            if not q.is_running():vivos.discard(q);continue
                            for ch in q.children(recursive=True):
                                try:
                                    if Path(ch.exe()).resolve().is_relative_to(game_dir):vivos.add(ch)
                                except (OSError,psutil.Error):pass
                        except psutil.Error:vivos.discard(q)
                    activos={q.pid for q in vivos}
                    if not vivos:break
                try:
                    h=ventana();r=rect(h) if h else None
                    if focus!=h:focus=h;l['focus_changes']+=1
                    hot=keys.read(panel.hwnd if r else None)
                    if not r:
                        overlay.hide();panel.hide()
                        l.update(panel_visible=False,overlay_visible=False)
                    else:
                        self.session['window_ready']=True
                        l.update(width=r[2],height=r[3],hotkey='registered' if 121 in keys.registered else 'poll')
                        if 121 in hot:self.detail=not self.detail;l['f10']+=1
                        if 120 in hot:self.visible=not self.visible;l['f9']+=1
                        target,seq,phrase,anchor,_=self.frame
                        show=phrase if self.visible and target==h else ''
                        l['overlay_visible']=overlay.show(show,r,anchor)
                        l['panel_visible']=panel.show(self.panel(),r)
                        l.update(f10_open=self.detail,text_enabled=self.visible,paint_count=overlay.hits,clipped=overlay.cut)
                        if overlay.err or panel.err:l['last_error']=overlay.err or panel.err
                        if l['overlay_visible'] and seq!=self.lastshown:
                            l['shown']+=1;l['shown_lines']+=len(show);self.lastshown=seq
                            l['choice_shown']+=sum(1 for q in show if q[2]=='choice')
                            if overlay.mapped:l['positioned']+=len(show)
                            else:l['lists']+=1
                        if hot:self.persist(True)
                except Exception as e:
                    l['last_error']='PANEL_'+type(e).__name__;overlay.hide();panel.hide()
                self.persist();time.sleep(.02)
        finally:
            keys.read(None);self.done.set();overlay.hide();panel.hide()
            self.session.update(state='exited',exit_code=str(p.poll()))
            if not self.session['window_ready']:self.worker['reason']='NO_GAME_WINDOW'
            elif not l['shown'] and not self.worker['reason']:self.worker['reason']=l['last_error'] or ('NO_PAINT' if self.opus['translated'] else l['status'])
            self.persist(True)
if __name__=='__main__':
    s=None
    try:
        if sys.argv[1:]==['--prueba']:prueba()
        elif len(sys.argv)==4:
            nombre,sha,perfil=sys.argv[1:]
            if Path(nombre).name!=nombre or ':' in nombre or not nombre.lower().endswith('.exe') or nombre.lower().endswith('ia.exe'):raise ValueError('EXE')
            if perfil not in PROFILES or side.name!=PROFILES[perfil][1]:raise ValueError('MOTOR')
            s=Session(perfil,sha);s.run(nombre,sha)
        else:raise ValueError('INICIO')
    except Exception as e:
        if s:
            s.error('STARTUP',e);s.session.update(state='error');s.persist(True)
        estado('FALLO '+type(e).__name__+' '+str(e)[:80] if sys.argv[1:]==['--prueba'] else 'FALLO '+type(e).__name__)
        sys.exit(1)
