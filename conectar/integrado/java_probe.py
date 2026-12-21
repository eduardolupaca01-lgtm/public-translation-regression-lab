"""Conservative recognition and read-only prefetch for Java/libGDX games."""
import base64,hashlib,json,re,stat,zipfile
from pathlib import Path
GLYPH='com/badlogic/gdx/graphics/g2d/GlyphLayout'
LABEL='com/badlogic/gdx/scenes/scene2d/ui/Label'
TYPING='com/github/tommyettinger/textra/TypingLabel'
TEXTRA='com/github/tommyettinger/textra/TextraLabel'
MAX_CLASSES=4<<20
def ordinary(p):
    try:
        s=p.lstat()
        return stat.S_ISREG(s.st_mode) and not (getattr(s,'st_file_attributes',0)&1024)
    except OSError:return False
def inside(p,home):
    try:return ordinary(p) and p.resolve().is_relative_to(home.resolve())
    except OSError:return False
def entries(game):
    home=game.parent
    yield game
    for sub in ('','app','lib','libs','jars','resources','bin','app/lib','resources/app'):
        d=home/sub
        try:
            if not d.resolve().is_relative_to(home.resolve()) or d.is_symlink() or not d.is_dir():continue
            for f in sorted(d.iterdir(),key=lambda f:f.name.casefold())[:1500]:
                if f.suffix.lower()=='.jar' and inside(f,home):yield f
        except OSError:continue
def read_member(z,name,cap):
    try:
        i=z.getinfo(name)
        if i.file_size>cap or i.flag_bits&1 or i.is_dir():return None
        return z.read(i)
    except (KeyError,RuntimeError,OSError,zipfile.BadZipFile,NotImplementedError):return None
def identity(stem):return re.sub(r'[^a-z0-9]','',stem.lower())
def inspect_game(game):
    jars=[];mains=[];witnesses={n:[] for n in (GLYPH,LABEL,TYPING,TEXTRA)}
    for p in entries(game):
        try:
            with zipfile.ZipFile(p) as z:
                if len(z.infolist())>200000:continue
                mf=read_member(z,'META-INF/MANIFEST.MF',65536)
                main=''
                if mf:
                    flat=re.sub(rb'\r?\n ',b'',mf)
                    match=re.search(rb'(?mi)^Main-Class:\s*([\w.$]+)\r?$',flat)
                    if match:
                        main=match[1].decode('ascii')
                        if main.replace('.','/')+'.class' in z.namelist():mains.append((p,main))
                for name in witnesses:
                    b=read_member(z,name+'.class',MAX_CLASSES)
                    if b and b[:4]==b'\xca\xfe\xba\xbe':witnesses[name].append((p,hashlib.sha256(b).hexdigest()))
                jars.append(p)
        except (ValueError,OSError,zipfile.BadZipFile,RuntimeError):continue
    if not mains or not witnesses[GLYPH]:return None,'JAVA_LIBGDX_NO_VERIFICADO'
    own=[(p,m) for p,m in mains if p==game or identity(p.stem)==identity(game.stem)]
    if len(own)==1:main=own[0]
    elif len(mains)==1:main=mains[0]
    else:return None,'JAVA_JAR_PRINCIPAL_AMBIGUO'
    # Prefer the renderer inside the executable JAR. For split distributions require a unique witness.
    verified={}
    for name,values in witnesses.items():
        inner=[v for v in values if v[0]==main[0]]
        if len(inner)==1:verified[name]=inner[0]
        elif len(values)==1:verified[name]=values[0]
        elif name==GLYPH:return None,'JAVA_RENDERIZADOR_AMBIGUO'
    if GLYPH not in verified:return None,'JAVA_GLYPH_AUSENTE'
    return dict(main=main[0],main_class=main[1],verified=verified,archives=list(dict.fromkeys([main[0]]+[v[0] for v in verified.values()]))),''
def manifest(profile):
    return ''.join(name+'\t'+base64.b64encode(str(p.resolve()).encode()).decode('ascii')+'\t'+h+'\n' for name,(p,h) in sorted(profile['verified'].items())).encode('ascii')
def role(text):
    return 'choice' if len(text)<=64 and not re.search(r'[.!?;。！？；\r\n]',text) else 'dialogue'
TEXT_KEYS={'text','message','dialogue','description','caption','label','title','tooltip','choice','option','narration','prompt','button','summary','help','content'}
GROUP_KEYS={'choices','options','messages','dialogues','descriptions','lines'}
def json_strings(obj,active=False,names=None):
    if isinstance(obj,str):
        if active and 2<=len(obj)<=2400:yield obj
    elif isinstance(obj,list):
        for item in obj:yield from json_strings(item,active,names)
    elif isinstance(obj,dict):
        for k,v in obj.items():
            lk=str(k).lower()
            if names is not None and lk in ('speaker','charactername','actorname') and isinstance(v,str) and 1<=len(v.strip())<=60:
                names.add(v.strip().casefold())
            if lk in ('name','id','key','path','speaker','actor','character','charactername','actorname','script','condition','event','action'):continue
            yield from json_strings(v,lk in TEXT_KEYS or lk in GROUP_KEYS,names)
def properties_strings(data):
    try:s=data.decode('utf-8-sig')
    except UnicodeDecodeError:s=data.decode('latin1')
    s=re.sub(r'\\\r?\n[ \t]*','',s)
    def unescape(m):
        val=m.group(1)
        return chr(int(val[1:],16)) if val.startswith('u') else {'n':'\n','r':'\r','t':'\t','f':'\f'}.get(val,val)
    for line in s.splitlines():
        line=line.lstrip()
        if not line or line.startswith(('#','!')):continue
        m=re.match(r'(?:\\.|[^\\\s:=])+\s*[:=]?\s*(.*)',line)
        if m:
            v=re.sub(r'\\(u[0-9a-fA-F]{4}|.)',unescape,m[1])
            if 2<=len(v)<=2400 and not re.search(r'[\ud800-\udfff]',v):yield v
def catalog(profile,names=None):
    total=0;count=0;seen=set()
    for p in profile['archives']:
        try:
            with zipfile.ZipFile(p) as z:
                for entry in sorted(z.infolist(),key=lambda e: not e.filename.lower().endswith('.properties')):
                    name=entry.filename.rsplit('/',1)[-1].lower()
                    properties=bool(re.fullmatch(r'(?:strings|messages|ui|localization)(?:_(?:en|ja)(?:_[a-z]{2})?)?\.properties',name))
                    structured=bool(re.fullmatch(r'(?:encounters|messages|dialogues?|strings|ui|choices|story|scenes?|chapter\d+)\.json',name))
                    if not properties and not structured:continue
                    if total+entry.file_size>64<<20 or entry.file_size>24<<20:continue
                    raw=read_member(z,entry.filename,24<<20)
                    if raw is None:continue
                    total+=len(raw)
                    try:
                        values=properties_strings(raw) if properties else json_strings(json.loads(raw.decode('utf-8-sig')),names=names)
                        for s in values:
                            if s in seen:continue
                            seen.add(s);count+=1
                            yield role(s),s
                            if count>=50000:return
                    except (ValueError,UnicodeError,RecursionError):continue
        except (ValueError,OSError,zipfile.BadZipFile,RuntimeError):continue

