"""Verified loose multilingual WOLF catalogs; only visible text spans change."""
import collections,csv,io,re,codecs,unicodedata
from wolf_text import ESCAPE,compatible,require,display_encoding,visible_payload

TAG=re.compile(r'<<#([A-Za-z0-9][A-Za-z0-9_-]{0,80})>>|<</#>>')
LINES=re.compile(r'[^\r\n]*(?:\r\n|\r|\n|$)')
RESTAURANT=['商品名 言語'+str(i) for i in range(1,6)]+['']*5+['説明文 言語'+str(i) for i in range(1,6)]+['']*6

def lines(text,start=0,end=None):
    for m in LINES.finditer(text,start,len(text) if end is None else end):
        if m.start()==m.end():continue
        value=m[0].rstrip('\r\n')
        yield m.start(),m.start()+len(value),value

def tagged(text):
    """Translate only complete, nonnested blocks; never repair original tags."""
    opened=None
    for m in TAG.finditer(text):
        if m[1] is not None:
            opened=m
            continue
        if opened is None:continue
        ident=opened[1]
        a,b=opened.end(),m.start();opened=None
        if re.search(r'(?i)(?:name|client)$',ident):continue
        role='choice' if re.search(r'(?i)(?:title|command\d*|reward|goal)$',ident) else 'dialogue'
        # The whole block can contain multiple lines and WOLF controls; keep
        # physical line boundaries, IDs, names and non-dialogue markers.
        for p,q,v in lines(text,a,b):
            if v.strip() and not v.lstrip().startswith(('<<','//','@','---')):
                yield p,q,role,v

def event_lines(text):
    """Slash commands/comments and the initial actor line of each page are immutable."""
    actor=True
    for p,q,v in lines(text):
        s=v.strip()
        if not s:
            actor=True;continue
        if s.startswith('/'):continue
        if actor:
            actor=False
            # The first line is only an actor when explicitly labelled.
            # Narration-only pages have no actor and must not lose line 1.
            if re.fullmatch(r"[A-Za-zÀ-ÿぁ-ヿ一-鿿0-9 ・.'’!?()（）-]{1,35}[:：]",s):continue
        yield p,q,'dialogue',v

SCENE_ACTOR=re.compile(r'[＠@](?:[0-9０-９]{1,3}[+＋]?|[?？]{1,3})(?:[ \t　].*)?\Z')
SCENE_CONTROL=re.compile(r'^(?:[＠@◆【]|[/／]{2,})')
def scene_script(text):
    # WOLF custom interpreter: numbered actor codes, numbered scene headers,
    # command lines. No translation outside an explicitly marked page.
    require(sum(bool(SCENE_ACTOR.fullmatch(v.strip())) for _,_,v in lines(text))>=2 and re.search(r'(?m)^【[^\r\n]+】',text),'CATALOGO_ESCENA')
    active=False
    for p,q,v in lines(text):
        s=v.strip()
        if not s:
            active=False;continue
        if SCENE_CONTROL.match(s):
            active=bool(SCENE_ACTOR.fullmatch(s));continue
        if active:yield p,q,'dialogue',v


def csv_fields(text):
    # Parse the exact physical fields including original quoting. Newlines
    # inside quotes are supported, delimiters/nonselected fields stay intact.
    pos=0;row=[];rows=[]
    while pos<len(text):
        a=pos
        if text[pos]=='"':
            pos+=1
            while pos<len(text):
                if text[pos]=='"':
                    pos+=1
                    if pos<len(text) and text[pos]=='"':pos+=1;continue
                    break
                pos+=1
            else:raise ValueError('CATALOGO_CSV_COMILLAS')
        else:
            while pos<len(text) and text[pos] not in ',\r\n':
                require(text[pos]!='"','CATALOGO_CSV_COMILLAS');pos+=1
        raw=text[a:pos]
        value=next(csv.reader([raw],strict=True))[0] if raw else ''
        row.append((a,pos,value))
        if pos==len(text):
            rows.append(row);break
        c=text[pos];require(c in ',\r\n','CATALOGO_CSV_DELIMITADOR');pos+=1
        if c==',':
            if pos==len(text):row.append((pos,pos,''));rows.append(row)
            continue
        if c=='\r' and pos<len(text) and text[pos]=='\n':pos+=1
        rows.append(row);row=[]
    require(rows and [x[2] for x in rows[0]]==RESTAURANT and all(len(r)==21 for r in rows),'CATALOGO_CSV_ESQUEMA')
    require([[x[2] for x in r] for r in rows]==list(csv.reader(io.StringIO(text,newline=''),strict=True)),'CATALOGO_CSV_LECTURA')
    for row in rows[1:]:
        # Header and explanatory row are immutable; only actual English columns.
        if row is rows[1]:continue
        for j,role in ((1,'choice'),(11,'dialogue')):
            a,b,v=row[j]
            if v:yield a,b,role,v

class ExternalCatalog:
    variable_dialogue=False;compressed=False;layout_applied=0;fit_skipped=0
    def __init__(self,raw,kind):
        self.source=raw;self.kind=kind;self.misses=collections.Counter();self.layout={}
        # Respect explicit encoding signatures before checking the known
        # catalog grammar. Never guess an ambiguous encoding or a new
        # catalog schema. The byte-order marker stays exactly as supplied.
        require(not raw.startswith((codecs.BOM_UTF32_LE,codecs.BOM_UTF32_BE)),'CATALOGO_CODEC')
        self.bom=b''
        self.codec='cp932' if kind=='evtext' else 'utf8'
        for marker,codec in ((codecs.BOM_UTF8,'utf8'),(codecs.BOM_UTF16_LE,'utf-16-le'),(codecs.BOM_UTF16_BE,'utf-16-be')):
            if raw.startswith(marker):self.bom=marker;self.codec=codec;break
        self.body=raw[len(self.bom):].decode(self.codec)
        require('\0' not in self.body and self.bom+self.body.encode(self.codec)==raw,'CATALOGO_CODEC')
        if kind=='evtext':
            require(re.search(r'(?m)^/(?:evcg|bgvv|fin|fout|sese|f|wait|/)',self.body),'CATALOGO_EVENTO')
            self.slots=list(event_lines(self.body))
        elif kind=='tags':
            require(TAG.search(self.body),'CATALOGO_TAGS')
            self.slots=list(tagged(self.body))
        elif kind=='restaurant':self.slots=list(csv_fields(self.body))
        elif kind=='scene_script':self.slots=list(scene_script(self.body))
        else:raise ValueError('CATALOGO_TIPO')
        self.counts=collections.Counter(r for _,_,r,_ in self.slots)
    def reopen(self,raw):return ExternalCatalog(raw,self.kind)
    def same_structure(self,other):
        if self.bom!=other.bom or self.codec!=other.codec or self.kind!=other.kind or len(self.slots)!=len(other.slots):return False
        a=b=0
        for (p,q,r,_),(i,j,k,_) in zip(self.slots,other.slots):
            if r!=k or self.body[a:p]!=other.body[b:i]:return False
            a,b=q,j
        return self.body[a:]==other.body[b:]
    def groups(self):
        groups=[]
        for slot in self.slots:
            a,b,role,src=slot
            if (self.kind in ('evtext','tags','scene_script') and role=='dialogue' and groups and
                    groups[-1][-1][2]=='dialogue' and self.body[groups[-1][-1][1]:a] in ('\r\n','\n','\r')):
                groups[-1].append(slot)
            else:groups.append([slot])
        return groups
    def build(self,lookup):
        chunks=[];pos=0;changed=choices=0;self.misses.clear();self.encoding_normalized=0
        needs=getattr(lookup,'needs_translation',None)
        for group in self.groups():
            replacements=[];blocked=False
            for a,b,role,src in group:
                dst=lookup(role,src)
                if not dst or dst==src:
                    if src.strip():self.misses[role]+=1
                    if needs and needs(role,src):blocked=True
                    continue
                try:dst,normal=display_encoding(dst,self.codec)
                except UnicodeEncodeError:self.misses['encoding']+=1;blocked=True;continue
                self.encoding_normalized+=normal
                if visible_payload(src) and not visible_payload(dst):
                    self.misses['invisible_result']+=1;blocked=True;continue
                if any(unicodedata.category(c)=='Cc' for c in ESCAPE.sub('',dst)):
                    self.misses['invalid_display_control']+=1;blocked=True;continue
                if (self.kind=='scene_script' and SCENE_CONTROL.match(dst.strip())) or ESCAPE.findall(src)!=ESCAPE.findall(dst) or '\0' in dst or re.search(r'<<#|<</#>>',dst) or dst.lstrip().startswith(('/', '@','---')) or not dst.strip() or '\r' in dst or '\n' in dst:
                    self.misses['control']+=1;blocked=True;continue
                if self.kind=='restaurant' and (self.body[a:b].startswith('"') or any(c in dst for c in ',"')):dst='"'+dst.replace('"','""')+'"'
                try:dst.encode(self.codec)
                except UnicodeError:self.misses['encoding']+=1;blocked=True;continue
                replacements.append((a,b,role,dst))
            if needs and blocked and len(group)>1:
                if replacements:self.misses['incomplete_page']+=1
                continue
            for a,b,role,dst in replacements:
                chunks.extend((self.body[pos:a],dst));pos=b;changed+=1;choices+=int(role=='choice')
        chunks.append(self.body[pos:]);raw=self.bom+''.join(chunks).encode(self.codec)
        if changed:require(self.same_structure(self.reopen(raw)),'CATALOGO_RELECTURA')
        return raw,changed,choices

def catalog_kind(relative):
    p=relative.parts
    if len(p)==2 and p[0]=='Evtext' and re.fullmatch(r'\d{3}_(?:\d{2}|end\d+)(?:_\d+|_h)?\.txt',p[1],re.I):return 'evtext'
    if len(p)==3 and p[:2]==('AddLanguage','ENG') and p[2] in ('EventErotic.txt','EventMasturbation.txt','EventScene.txt','EventSexualContact.txt','GameGuide.txt','MiniEvent.txt','TaskList.txt'):return 'tags'
    if p==('AddLanguage','Restaurant.csv'):return 'restaurant'
    if len(p)==2 and p[0].casefold()=='text' and relative.suffix.lower()=='.txt':return 'scene_script'
    return None

def opening_slots(relative,doc):
    p=relative.parts
    if doc.kind=='scene_script' and __import__('unicodedata').normalize('NFKC',relative.stem).casefold() in ('op','opening','intro','prologue'):return {a for a,_,_,_ in doc.slots[:100]}
    if p[:2]==('AddLanguage','ENG') and p[-1] in ('EventScene.txt','GameGuide.txt','TaskList.txt'):
        return {a for a,_,_,_ in doc.slots[:100 if p[-1]=='EventScene.txt' else 24]}
    if p[:1]==('Evtext',) and p[-1].startswith('000_'):
        return {a for a,_,_,_ in doc.slots[:24]}
    return set()
