"""Repair missing Spanish glyph outlines in a derived local TTF. Never write the input font."""
import hashlib, json, os, re, struct, tempfile
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen, RecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen

ES='áéíóúÁÉÍÓÚñÑüÜ¿¡'
BASE={**dict(zip('áéíóúÁÉÍÓÚ','aeiouAEIOU')), 'ñ':'n','Ñ':'N','ü':'u','Ü':'U','¿':'?','¡':'!'}
NAME=re.compile(r'^[A-Za-z0-9_. -]{1,100}$')
REV='pgmm-es-glyph-v2'
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def bounds(gs,g):
    if g is None:return None
    try:
        p=BoundsPen(gs);gs[g].draw(p);return p.bounds
    except (KeyError,AssertionError,ValueError):return None
def recording(gs,g):
    p=DecomposingRecordingPen(gs);gs[g].draw(p);return p
def replay(rec,pen,transform=(1,0,0,1,0,0)):
    rec.replay(TransformPen(pen,transform))
def undot(rec,upm):
    # Isolate the detached top contour only. The lowercase stem stays intact.
    blocks=[];cur=[]
    for op in rec.value:
        cur.append(op)
        if op[0] in ('closePath','endPath'):blocks.append(cur);cur=[]
    if cur:return rec
    parts=[]
    for b in blocks:
        q=RecordingPen();q.value=b;p=BoundsPen(None);q.replay(p)
        if p.bounds and p.bounds[1]<upm*.55:parts+=b
    if not parts or len(parts)==len(rec.value):return rec
    out=RecordingPen();out.value=parts;return out
def poly(p,xy):
    p.moveTo(xy[0])
    for q in xy[1:]:p.lineTo(q)
    p.closePath()
def repair(src,out):
    f=TTFont(src,recalcTimestamp=False,lazy=False)
    try:
        if 'glyf' not in f or 'hmtx' not in f:return []
        c=f.getBestCmap() or {};gs=f.getGlyphSet();upm=f['head'].unitsPerEm
        missing=[a for a in ES if bounds(gs,c.get(ord(a))) is None]
        if not missing:return []
        order=list(f.getGlyphOrder());made=[]
        for a in missing:
            base=BASE[a];g=c.get(ord(base));b=bounds(gs,g)
            if not b:continue
            rec=recording(gs,g)
            if a=='í':
                dotless=c.get(0x131)
                if bounds(gs,dotless):rec=recording(gs,dotless);b=bounds(gs,dotless)
                else:
                    rec=undot(rec,upm);p=BoundsPen(None);rec.replay(p);b=p.bounds
            if not b:continue
            advance,lsb=f['hmtx'][g];p=TTGlyphPen(None)
            if a in '¡¿':
                replay(rec,p,(-1,0,0,-1,advance,upm*.54))
            else:
                replay(rec,p)
                m='~' if a in 'ñÑ' else '¨' if a in 'üÜ' else '´'
                mg=c.get(ord(m));mb=bounds(gs,mg)
                mid=(b[0]+b[2])/2;top=b[3]+upm*.035
                if mb and mb[2]>mb[0] and mb[3]>mb[1]:
                    mx,my,Mx,My=mb
                    if m=='~':sx=min(1,max(.3,(b[2]-b[0])*.82/(Mx-mx)));sy=min(0.63,upm*.14/(My-my))
                    else:sx=min(1,upm*.29/(Mx-mx));sy=min(1,upm*.155/(My-my))
                    # Keep marks within the existing font's vertical metrics.
                    maxy=max(f['hhea'].ascent,getattr(f['OS/2'],'usWinAscent',f['hhea'].ascent) if 'OS/2' in f else f['hhea'].ascent)
                    sy=min(sy,max(.25,(maxy-top-upm*.015)/(My-my)))
                    replay(recording(gs,mg),p,(sx,0,0,sy,mid-(mx+Mx)*sx/2,top-my*sy))
                else:
                    # Small neutral accents if the font lacks punctuation marks.
                    u=upm;h=top
                    if m=='´':poly(p,[(mid-u*.10,h),(mid+u*.02,h),(mid+u*.16,h+u*.14),(mid+u*.03,h+u*.14)])
                    elif m=='¨':
                        for x in (mid-u*.12,mid+u*.04):poly(p,[(x,h),(x+u*.08,h),(x+u*.08,h+u*.07),(x,h+u*.07)])
                    else:poly(p,[(mid-u*.18,h),(mid-u*.06,h+u*.1),(mid+u*.05,h+u*.04),(mid+u*.17,h+u*.1),(mid+u*.17,h),(mid+u*.05,h-u*.055),(mid-u*.06,h+u*.005),(mid-u*.18,h-u*.055)])
            name=c.get(ord(a))
            if not name or name=='.notdef' or list(c.values()).count(name)>1:
                name=f'IA_ES_{ord(a):04X}'
                if name not in order:order.append(name)
                for table in f['cmap'].tables:
                    if table.isUnicode() and table.format in (4,12,13):table.cmap[ord(a)]=name
            glyph=p.glyph();f['glyf'][name]=glyph
            glyph.recalcBounds(f['glyf']);f['hmtx'][name]=(advance,glyph.xMin if hasattr(glyph,'xMin') else lsb)
            made.append(a)
        if made:
            f.setGlyphOrder(order);f['maxp'].numGlyphs=len(order);f.save(out,reorderTables=False)
        return made
    finally:f.close()
def metrics(path):
    f=TTFont(path,recalcTimestamp=False,lazy=True)
    try:
        c=f.getBestCmap() or {};gs=f.getGlyphSet();m=f['hmtx'].metrics;u=f['head'].unitsPerEm
        chars=''.join(chr(x) for x in range(32,127))+ES+'…“”‘’–—«»°'
        return {'upm':u,'widths':{a:round(m[c[ord(a)]][0]/u,5) for a in chars if ord(a) in c and c[ord(a)] in m},'missing':[a for a in ES if bounds(gs,c.get(ord(a))) is None]}
    finally:f.close()
def safe_regular(p):
    try:s=p.lstat();return p.is_file() and not p.is_symlink() and not getattr(s,'st_file_attributes',0)&0x400
    except OSError:return False
def publish(p,data):
    fd,name=tempfile.mkstemp(prefix='.ia-gm-',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,p)
    finally:
        if os.path.exists(name):os.remove(name)
def ensure(root,side):
    folder=root/'Resources'/'fonts';out={};aliases={};total=0;fails=0
    if not folder.is_dir() or folder.is_symlink() or getattr(folder.lstat(),'st_file_attributes',0)&0x400:return out,0,0
    cache=side/'font-cache-v2.json'
    try:old=json.loads(cache.read_bytes()) if safe_regular(cache) and cache.stat().st_size<4<<20 else {}
    except (OSError,ValueError):old={}
    fresh={}
    for p in sorted(folder.glob('*.ttf')):
        if not safe_regular(p) or p.stem.startswith('IA_GM_') or not NAME.fullmatch(p.stem) or p.stat().st_size>40<<20:continue
        try:
            sha=digest(p);r=old.get(p.stem,{})
            if r.get('alias') and not re.fullmatch(r'IA_GM_V02_[0-9a-f]{24}',str(r['alias'])):r={}
            if r.get('revision')==REV and r.get('source_sha256')==sha and (not r.get('alias') or (safe_regular(folder/(r['alias']+'.ttf')) and digest(folder/(r['alias']+'.ttf'))==r['alias_sha256'])):
                if r.get('alias') and not re.fullmatch(r'IA_GM_V02_[0-9a-f]{24}',r['alias']):raise ValueError('FONT_ALIAS')
            else:
                r={'revision':REV,'source_sha256':sha,'alias':'','alias_sha256':'','repaired':0,'metrics':metrics(p)}
                if r['metrics']['missing']:
                    alias='IA_GM_V02_'+sha[:24]
                    fd,tmp=tempfile.mkstemp(prefix='.ia-gm-font-',suffix='.ttf',dir=folder);os.close(fd)
                    try:
                        made=repair(p,tmp)
                        if made:
                            met=metrics(Path(tmp))
                            if any(a in met['missing'] for a in made):raise ValueError('FONT_EMPTY_GLYPH')
                            d=folder/(alias+'.ttf');h=digest(Path(tmp))
                            try:os.link(tmp,d)
                            except FileExistsError:
                                if not safe_regular(d) or digest(d)!=h:raise ValueError('FONT_EXISTING')
                            r.update(alias=alias,alias_sha256=h,repaired=len(made),metrics=met)
                    finally:
                        if os.path.exists(tmp):os.remove(tmp)
            fresh[p.stem]=r;out[p.stem]=r['metrics'];total+=r['repaired']
            if r['alias']:aliases[p.stem]=r['alias']
            if r['metrics']['missing']:fails+=1
        except Exception:fails+=1
    publish(cache,json.dumps(fresh,ensure_ascii=False).encode())
    b=bytearray(b'IAPGF2\0\0'+struct.pack('<I',len(aliases)))
    for a,z in sorted(aliases.items()):
        x=a.encode('ascii');y=z.encode('ascii');b.extend(struct.pack('<II',len(x),len(y))+x+y)
    publish(side/'fontmap-v2.bin',b)
    return out,total,fails

def original_metrics(root,side):
    """Read actual original font coverage, never assume a derived font is used.
    Cached Spanish text remains untouched; fallback is a display-only step."""
    folder=root/'Resources'/'fonts';cache=side/'font-original-v3.json'
    if not folder.is_dir() or folder.is_symlink() or getattr(folder.lstat(),'st_file_attributes',0)&0x400:return {},0,0
    try:old=json.loads(cache.read_bytes()) if safe_regular(cache) and cache.stat().st_size<4<<20 else {}
    except (OSError,ValueError):old={}
    fresh={};out={};unsupported=0;fails=0
    for p in sorted(folder.iterdir()):
        if p.suffix.lower() not in ('.ttf','.otf') or not safe_regular(p) or p.stem.startswith('IA_GM_') or p.stat().st_size>40<<20:continue
        try:
            sha=digest(p);r=old.get(p.stem,{})
            if r.get('source_sha256')!=sha or r.get('revision')!='original-coverage-v3':
                r={'source_sha256':sha,'revision':'original-coverage-v3','metrics':metrics(p)}
            fresh[p.stem]=r;out[p.stem]=r['metrics'];unsupported+=len(r['metrics']['missing'])
        except Exception:fails+=1
    publish(cache,json.dumps(fresh,ensure_ascii=False).encode())
    return out,unsupported,fails
