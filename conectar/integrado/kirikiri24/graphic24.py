"""Private, bounded replacement of standard KAG three-state PNG button strips.
Literal or runtime KAG buttons and likely UI assets from a bounded inventory.
"""
import io,hashlib,time,threading,re,collections,tempfile
from pathlib import Path,PurePosixPath
from PIL import Image,ImageDraw,ImageFont,ImageStat,ImageOps
from kag import candidate,valid_target,encode,decode
from resources import enumerate_files,inside_regular,write
from xp3 import index,script
from verified24 import PROFILES,EXTRA,identify,paint_verified,extra_image

def key(name):
    n=name.replace('\\','/')
    if len(n)>200 or PurePosixPath(n).is_absolute() or '..' in PurePosixPath(n).parts or not re.fullmatch(r'[\w /.-]+',n,re.UNICODE):return None
    return n.casefold() if n.lower().endswith('.png') else None

UI_NAME=re.compile(r'(?:^|[-_ ])(?:menu|title|button|btn|bt|b|t|option|select|choice|game|save|load|config|return|exit|start|credits|system|gallery|cg|skip|auto|dialog|yes|no)(?:[-_ 0-9]|$)|選択|ボタン|タイトル|メニュー|セーブ|ロード|設定',re.I)

def label_row(lines,w,h,factor,pad):
    from visual import combine_words
    items=[]
    for row in lines:
        if not candidate(row.get('text',''),True):continue
        x,y,rw,rh=(int(row[z]) for z in ('x','y','w','h'))
        x=max(0,round((x-pad)/factor));y=max(0,round((y-pad)/factor))
        rw=min(w-x,round(rw/factor));rh=min(h-y,round(rh/factor))
        if rw<4 or rh<6 or abs(x+rw/2-w/2)>w*.27:continue
        items.append(dict(text=row['text'].strip(),x=x,y=y,w=rw,h=rh))
    if not 1<=len(items)<=2:return
    items.sort(key=lambda r:r['y'])
    if len(items)==2:
        a,b=items
        if not a['h']*.58<=b['y']-a['y']<=a['h']*2.1:return
        if abs(a['x']+a['w']/2-b['x']-b['w']/2)>w*.18:return
    v=combine_words(items)
    if v['h']<=h and candidate(v['text'],True):return v['text'],tuple(v[k] for k in ('x','y','w','h'))

def strip_size(im):
    w,h=im.size
    return w//3 if w%3==0 and 24<=h<=320 and max(24,h*.72)<=w//3<=1800 and w*h<=3000000 else 0

def paint_strip(im,rows,target):
    """Replace only the centrally located text band; preserve alpha exactly."""
    w=strip_size(im);h=im.height
    if not w or not rows or not target:return None
    # At least one genuine OCR region; reject edge and icon-only regions.
    if any(y<0 or x<0 or x+rw>w or y+rh>h or rh<6 or rh>h*.8 for x,y,rw,rh in rows):return None
    if any(abs(x+rw/2-w/2)>w*.24 for x,y,rw,rh in rows):return None
    l=max(0,min(min(x for x,y,rw,rh in rows)-8,round(w*.18)))
    r=min(w,max(max(x+rw for x,y,rw,rh in rows)+8,round(w*.82)))
    t=max(0,min(y for x,y,rw,rh in rows)-max(3,h//12))
    b=min(h,max(y+rh for x,y,rw,rh in rows)+max(3,h//12))
    if b-t>h*.86 or r-l<30:return None
    rgb=im.convert('RGB');draw=ImageDraw.Draw(rgb)
    import os
    fontpath=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'/'segoeui.ttf'
    for state in range(3):
        x0=state*w;alpha=im.getchannel("A").crop((x0+l,t,x0+r,b))
        if sum(alpha.histogram()[1:])<alpha.width*alpha.height*.65:return None
        region=rgb.crop((x0+l,t,x0+r,b))
        bands=[region.crop((0,0,region.width,min(3,region.height))),region.crop((0,max(0,region.height-3),region.width,region.height))]
        colors=[ImageStat.Stat(v).median for v in bands]
        color=tuple(int((colors[0][i]+colors[1][i])/2) for i in range(3))
        fg=(250,250,250) if sum(color)/3<135 else (15,15,20)
        for size in range(min(72,b-t-4),8,-1):
            try:f=ImageFont.truetype(str(fontpath),size)
            except OSError:f=ImageFont.load_default(size=size)
            box=draw.textbbox((0,0),target,font=f)
            if box[2]-box[0]<=r-l-6 and box[3]-box[1]<=b-t-4:break
        else:return None
        draw.rectangle((x0+l,t,x0+r-1,b-1),fill=color)
        draw.text((x0+(l+r-(box[2]-box[0]))/2-box[0],(t+b-(box[3]-box[1]))/2-box[1]),target,font=f,fill=fg)
    rgb.putalpha(im.convert('RGBA').getchannel('A'))
    return rgb

class GraphicWorker:
    def __init__(self,root,session,live):
        self.root=Path(root);self.session=session;self.live=live;self.path=session.path/'graphics';self.path.mkdir()
        # Establish the storage before KiriKiri can cache a negative lookup.
        write(session.path/'graphics.map',encode('@@none@@\r\n~'))
        self.queue=collections.OrderedDict();self.lock=threading.Lock();self.stop=threading.Event();self.done=set();self.confirmed=set();self.maps={};self.stats=collections.Counter();self.files=None;self.patch_verified=False
        self.thread=threading.Thread(target=self.loop,daemon=True);self.thread.start()
    def add(self,names,urgent=False,inventory_only=False):
        with self.lock:
            for name in sorted(names):
                k=key(name)
                if not k:continue
                if not inventory_only:self.confirmed.add(k)
                if k in self.done or k in self.maps:continue
                if len(self.queue)>=500:
                    if not urgent:continue
                    self.queue.popitem(last=True)
                self.queue[k]=name
                if urgent:self.queue.move_to_end(k,last=False)
    def inventory(self):
        files=enumerate_files(self.root,save=False);out=collections.defaultdict(list)
        if any(p.suffix.casefold()=='.sig' for p in files):return out
        for p in files:
            if p.suffix.casefold()=='.png':
                out[p.name.casefold()].append((p,None))
            elif p.parent==self.root and p.suffix.casefold()=='.xp3':
                try:rows,unknown=index(p)
                except (ValueError,OSError,OverflowError):continue
                if unknown:continue
                for rec in rows:
                    if p.name.casefold()=='data.xp3' and Path(rec[0].replace('\\','/')).name.casefold()=='initialize.tjs':
                        try:
                            t=decode(script(p,rec)) or ''
                            self.patch_verified=all(v in t for v in ('useArchiveIfExists("patch.xp3")','Storages.addAutoPath','System.exePath + "patch"'))
                        except (OSError,ValueError,OverflowError):pass
                    if not rec[1] and not rec[6] and rec[2]<=16<<20 and rec[0].lower().endswith('.png'):
                        out[Path(rec[0].replace('\\','/')).name.casefold()].append((p,rec))
        return out
    def original(self,name):
        rows=self.files.get(PurePosixPath(name).name.casefold(),[])
        # When the actual game's standard patch loader is proven, the
        # root patch overrides data.xp3. Otherwise do not guess precedence.
        if self.patch_verified and len(rows)>1 and all(rec and p.name.casefold() in ('data.xp3','patch.xp3') for p,rec in rows):
            patched=[(p,rec) for p,rec in rows if p.name.casefold()=='patch.xp3']
            if len(patched)==1:rows=patched;self.stats['graficos_patch_verificado']+=1
        # Refuse other ambiguous variants, except byte-identical duplicates.
        raw=[]
        for p,rec in rows:
            if not inside_regular(p,self.root):continue
            if rec:raw.append(script(p,rec))
            elif p.stat().st_size<=16<<20:raw.append(p.read_bytes())
        if not raw or any(v!=raw[0] for v in raw[1:]):return None
        with Image.open(io.BytesIO(raw[0])) as source:
            if source.format!='PNG' or not strip_size(source) and not any(source.size==rule[0] for rule in EXTRA.get(name.casefold(),())):return None
            return source.convert('RGBA')
    def detect(self,im,ocr):
        from visual import ui_label,label_key
        w=strip_size(im);h=im.height;found=[]
        if not w:return None
        # Windows OCR may still hold the previous file open after a response.
        for state in range(3):
            crop=im.crop((state*w,0,(state+1)*w,h))
            background=Image.new('RGBA',crop.size,(26,26,26,255));background.alpha_composite(crop)
            raw=background.convert('RGB')
            # Pad cropped labels at the cell edge. A fresh file per pass
            # avoids Windows OCR sharing violations on the previous bitmap.
            gray=ImageOps.autocontrast(ImageOps.grayscale(raw))
            best=None
            variants=[raw,ImageOps.invert(gray).convert('RGB')]
            if gray.getextrema()[0]!=gray.getextrema()[1] and w<=1024:
                # Isolate lettering on textured backgrounds and outlined sprites.
                variants.append(raw.convert('L').point(lambda x:255 if x<130 else 0).convert('RGB'))
            for i,variant in enumerate(variants):
                factor=2 if (h<110 or i==2) and w<=1024 else 1
                pad=16
                if factor>1:variant=variant.resize((w*factor,h*factor),Image.Resampling.LANCZOS)
                variant=ImageOps.expand(variant,pad,fill='white' if i==2 else variant.getpixel((0,0)))
                with tempfile.TemporaryDirectory(prefix="ia-kiri-state-",ignore_cleanup_errors=True) as scratch:
                    f=Path(scratch)/'button.png';variant.save(f)
                    obj=ocr.read(f)
                row=label_row(obj['lines'],w,h,factor,pad)
                if row:
                    if not best or ui_label(row[0]):best=row
                    if ui_label(row[0]):break
            if best:found.append(best)
        if not found:return None
        canonical=collections.Counter(label_key(s) for s,_ in found)
        targets={ui_label(s) for s,_ in found if ui_label(s)}
        if len(targets)>1:return None
        src=max(found,key=lambda v:(bool(ui_label(v[0])),canonical[label_key(v[0])],len(v[0])))[0]
        target=ui_label(src);key_src=label_key(src)
        if not key_src or len(key_src)<2:return None
        if target:
            if any(n>=2 and k!=key_src for k,n in canonical.items()):return None
        elif len(canonical)!=1 or canonical[key_src]<2:return None
        return src,[q for s,q in found if label_key(s)==key_src],target
    def publish(self,k,name,im,target,rows):
        kind=EXTRA[k][0][3] if rows is None and k in EXTRA else None
        # Glyph-only strips need new alpha. The engine must confirm a
        # rectangular hit area before substituting a rect- image.
        if rows and im.height<=96:
            w=im.width//3
            coverage=[im.getchannel('A').crop((i*w,0,(i+1)*w,im.height)).histogram()[0]/(w*im.height) for i in range(3)]
            if min(coverage)>.15 and max(coverage)<.96:kind='title'
        if kind:out=extra_image(im,target,kind)
        elif rows is None:out=paint_verified(im,target)
        else:out=paint_strip(im,rows,target)
        if out is None:self.stats['graficos_sin_espacio']+=1;return False
        rectangular=kind=='title' or kind=='dialog' and im.height<50
        n=('rect-' if rectangular else '')+hashlib.sha256(k.encode('utf8')).hexdigest()+'.png';buf=io.BytesIO();out.save(buf,format='PNG')
        write(self.path/n,buf.getvalue());updated={**self.maps,k:n}
        payload=encode('\r\n'.join(v for a,b in updated.items() for v in (a,b)))
        for attempt in range(5):
            try:write(self.session.path/'graphics.map',payload);break
            except PermissionError:
                if self.stop.wait(.035) or attempt==4:raise
        self.maps=updated
        self.stats['graficos_preparados']+=1;return True
    def failure(self,stage,e):
        self.stats['graficos_fallos']+=1
        self.stats['fallo_'+stage+'_'+type(e).__name__]+=1
    def prepare_verified(self,k,im):
        label=identify(k,im)
        if not label:return False
        if self.publish(k,k,im,label,None):
            self.stats['graficos_perfil' if k in PROFILES else 'graficos_menu']+=1
            return True
        return False
    def warmup(self):
        # Only exact pixel matches. This pass runs before any potentially
        # slow OCR request and does not block the original game process.
        for k in list(PROFILES)+list(EXTRA):
            if self.stop.is_set():return
            if k not in self.files:continue
            try:
                im=self.original(k)
                if im and self.prepare_verified(k,im):
                    with self.lock:
                        self.done.add(k);self.queue.pop(k,None)
                    self.stats['graficos_revisados']+=1
            except Exception as e:self.failure('perfil',e)
    def loop(self):
        from visual import OCR
        ocr=OCR('en-US');ja=OCR('ja-JP');try_ja=True;waiting={}
        try:
            self.files=self.inventory()
            self.warmup()
            # Preload only likely UI filenames. Resolved button requests
            # from live scenes always move ahead of this background queue.
            candidates=[k for k in self.files if UI_NAME.search(k[:-4]) and k not in self.done and key(k)][:96]
            self.stats['graficos_candidatos']=len(candidates)
            self.add(candidates,inventory_only=True)
            while not self.stop.is_set():
                with self.lock:
                    item=self.queue.popitem(last=False) if self.queue else None
                if item:
                    k,name=item;self.done.add(k);self.stats['graficos_revisados']+=1
                    stage="lectura"
                    try:
                        im=self.original(name)
                        if im:
                            stage="perfil"
                            if self.prepare_verified(k,im):continue
                            stage="ocr"
                            result=self.detect(im,ocr)
                            if not result and try_ja:
                                try:
                                    jp=self.detect(im,ja)
                                    if jp and re.search('[ぁ-ヿ一-鿿]',jp[0]):result=jp
                                except (RuntimeError,OSError):try_ja=False
                            stage="publicar"
                            if result:
                                self.stats['graficos_ocr']+=1
                                src,rows,target=result
                                if target:self.publish(k,name,im,target,rows)
                                else:
                                    # Filename guesses only allow dictionary UI. Free
                                    # text needs a real KAG button plus two matching states.
                                    with self.lock:
                                        if k not in self.confirmed:
                                            self.done.discard(k)
                                            continue
                                    self.live.add(src,'choice-graphic',high=True,urgent=True)
                                    if len(waiting)<32:waiting[k]=(name,src,rows,time.monotonic())
                    except Exception as e:self.failure(stage,e)
                for k,(name,src,rows,started) in list(waiting.items()):
                    target=self.live.lookup_native(src)
                    if valid_target(src,target):
                        try:
                            im=self.original(name)
                            if im:self.publish(k,name,im,target,rows)
                        except Exception as e:self.failure('publicar',e)
                        waiting.pop(k,None)
                    elif time.monotonic()-started>60:waiting.pop(k,None)
                if not item:self.stop.wait(.15)
        except Exception as e:self.failure('inventario',e)
        finally:ocr.close();ja.close()
    def close(self):
        self.stop.set();self.thread.join(1)
