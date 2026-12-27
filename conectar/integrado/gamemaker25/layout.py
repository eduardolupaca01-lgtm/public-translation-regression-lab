"""Pixel-aware native line breaks. No game overlays, no cutting words."""
import math,re,unicodedata
import translate as opus
SIZE=re.compile(r'^\\S\[([+-]?\d*)\]$')
CONTROLS=lambda s:[x for x in opus.CONTROL.findall(s) if x not in ('\n','\r','\r\n')]
def spec_for(row,c,fonts):
    f=c.get('font_specs',{}).get(str(row.get('font_id')),{});name=f.get('name','')
    size=max(8,min(120,int(f.get('size',32) or 32)));screen=max(320,min(4096,c.get('screen_width',1280) or 1280));sh=max(240,min(2160,c.get('screen_height',720) or 720))
    width=row.get('width',0);height=row.get('height',0);native=bool(width and height)
    group=row.get('group','').lower()
    adv=any(x in group for x in ('adv','dialog','scenario','conversation','story','会話','シナリオ','台詞'))
    # For plugin-rendered passages without a fixed messageShow box use the
    # game's logical screen, never desktop/window pixel dimensions.
    if not width and adv:width=round(screen*.70);height=round(sh*.235)
    elif not width and len(row.get('text',''))>36:width=round(screen*.70)
    return {'font':name,'size':size,'width':width,'height':height,'spacing':max(0,min(25,row.get('letter_spacing',0))),'line_spacing':max(0,min(25,row.get('line_spacing',0))),'metrics':fonts.get(name,{}),'native':native,'dialogue':adv,'bitmap':bool(f.get('image',False))}
def get_width(text,state,sp):
    size=state;w=0;met=sp['metrics'].get('widths',{})
    for j,p in enumerate(opus.CONTROL.split(text)):
        if not p:continue
        if j%2:
            m=SIZE.fullmatch(p)
            if m:
                s=m.group(1)
                size=sp['size'] if not s else max(1,min(120,size+int(s) if s.startswith(('+','-')) else int(s)))
            elif p.startswith(('\\V[','\\N[','\\T[')):w+=size*4
            elif p=='\\\\':w+=math.ceil(size*.65)+sp['spacing']
            continue
        for a in p:
            if a in '\r\n':continue
            w+=math.ceil(size*met.get(a, .95 if ord(a)>127 else .66))+sp['spacing']
    return w,size
def words(line):
    # Control commands (including those containing spaces) remain indivisible.
    out=[];cur=''
    for i,p in enumerate(opus.CONTROL.split(line)):
        if i%2:cur+=p;continue
        for q in re.split(r'(\s+)',p):
            if not q:continue
            if q.isspace():
                if cur:out.append(cur);cur=''
            else:cur+=q
    if cur:out.append(cur)
    return out
def wrap(s,sp,size=None,join=False):
    width=sp['width']*.95;state=size or sp['size'];lines=[];overflow=False
    if join:s=re.sub(r'(?<!\n)\n(?!\n)',' ',s.replace('\r\n','\n'))
    for raw in s.replace('\r\n','\n').replace('\r','\n').split('\n'):
        ws=words(raw)
        if not ws:lines.append('');continue
        line='';current=0
        for tok in ws:
            sep=' ' if line else '';tw,after=get_width(sep+tok,state,sp)
            if line and current+tw>width:
                lines.append(line);line='';current=0;tw,after=get_width(tok,state,sp);sep=''
            if tw>width:overflow=True
            line+=sep+tok;current+=tw;state=after
        lines.append(line)
    return '\n'.join(lines),overflow
def format_text(src,dst,contexts,c,fonts):
    if not dst:return dst,False,False
    specs=[spec_for(r,c,fonts) for r in contexts];eligible=[s for s in specs if s['width']>=60]
    if not eligible:return dst,False,False
    # When identical text occurs in multiple contexts, use the tightest
    # pixel budget relative to font size. Keep known resource references.
    sp=min(eligible,key=lambda s:s['width']/s['size'])
    if sp['bitmap']:return dst,False,False
    original=dst
    # Fallback only for characters actually proven missing after repair.
    missing=set(sp['metrics'].get('missing',[]))
    if missing:
        def fold(t):
            return ''.join(('?' if x=='¿' else '!' if x=='¡' else ''.join(c for c in unicodedata.normalize('NFD',x) if not unicodedata.combining(c))) if x in missing else x for x in t)
        # Do not touch control code arguments.
        parts=opus.CONTROL.split(dst);dst=''.join(v if i%2 else fold(v) for i,v in enumerate(parts))
    if all(get_width(l,sp['size'],sp)[0]<=sp['width']*.95 for l in dst.splitlines()):return dst,dst!=original,False
    wrapped,over=wrap(dst,sp)
    maxlines=max(1,int(sp['height']/(sp['size']*1.10+sp['line_spacing']))) if sp['height'] else 99
    if (wrapped.count('\n')+1>maxlines or over) and not CONTROLS(dst):
        # Merge only soft line breaks (preserve paragraph separators).
        merged,mover=wrap(dst,sp,join=True)
        if merged.count('\n')<wrapped.count('\n') or (over and not mover):wrapped,over=merged,mover
        # Stock MessageShow understands size tags. Use them only when
        # necessary, with a conservative lower bound. No font changes for
        # unknown plug-ins or text containing original style commands.
        if sp['native'] and (over or wrapped.count('\n')+1>maxlines):
            for n in range(sp['size']-1,max(11,int(sp['size']*.74))-1,-1):
                candidate,bad=wrap(dst,sp,size=n,join=True)
                if not bad and candidate.count('\n')+1<=max(1,int(sp['height']/(n*1.10+sp['line_spacing']))):
                    return f'\\S[{n}]'+candidate+'\\S[]',True,False
    if CONTROLS(wrapped)!=CONTROLS(dst):return dst,dst!=original,True
    return wrapped,wrapped!=original,over or wrapped.count('\n')+1>maxlines
