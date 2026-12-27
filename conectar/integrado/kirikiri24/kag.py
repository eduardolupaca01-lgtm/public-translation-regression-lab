"""Conservative KAG presentation spans. Never translate tag arguments or TJS."""
import re,unicodedata,struct,zlib
from pathlib import PurePosixPath
from dataclasses import dataclass
JP=re.compile(r'[\u3040-\u30ff\u3400-\u9fff]')
CODE=re.compile(r'(?i)(?:https?://|[a-z]:\\|[\x00-\x08\x0b-\x1f]|\b(?:var|function|return|if|else|switch)\s*\(|(?:\w+)\s*=\s*[^=]|[{}\\]|\.(?:ks|tjs|xp3|png|tlg|ogg|wav)\b|^\s*[#*$@;])')
TAGNAME=re.compile(r'\s*([a-zA-Z_][\w-]*)')
GRAPHIC=re.compile(r"""(?i)(?:^|\s)graphic\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s\]]+))""")
SPEAKER=re.compile(r'^\s*[^:：]{1,36}[:：]\s*$')
BLOCKS={'iscript':'endscript','macro':'endmacro','ignore':'endignore'}
LINK=re.compile(r'link(?:_?[0-9]{1,3})?')
@dataclass(frozen=True)
class Span:
    start:int
    end:int
    text:str
    choice:bool
    linked_ch:bool=False

def decode(data):
    if data.startswith(b'\xfe\xfe\x01\xff\xfe') and len(data)%2==1:
        # Standard TVP text stream mode 1 (krkrz/base/TextStream.cpp).
        data=b'\xff\xfe'+bytes(((x&0xaa)>>1)|((x&0x55)<<1) for x in data[5:])
    if data.startswith(b'\xfe\xfe') or data.startswith(b'TJS2'):return None
    encs=['utf-16'] if data.startswith((b'\xff\xfe',b'\xfe\xff')) else ['utf-8-sig','cp932']
    for e in encs:
        try:t=data.decode(e)
        except UnicodeError:continue
        if '\0' not in t and not any(ord(c)<32 and c not in '\r\n\t' for c in t):
            return t
    return None

def candidate(text,choice=False):
    s=text.strip()
    if not 1<=len(s)<=1600 or CODE.search(s) or SPEAKER.fullmatch(s):return False
    if not any(c.isalpha() for c in s) or re.fullmatch(r'\d+|[A-Fa-f0-9]{20,}',s):return False
    if JP.search(s):return len(s)>=2
    # Isolated words are translated only in explicit text choices or the UI dictionary.
    if not re.search(r'[A-Za-z]',s):return False
    if not choice and re.fullmatch(r'[\w.-]+',s):return False
    return True

def tokens(line):
    """Return (text/tag, start, end, content). Quoted brackets are preserved."""
    pos=0;plain=0
    while pos<len(line):
        if line[pos]!='[':pos+=1;continue
        if pos+1<len(line) and line[pos+1]=='[':
            # Literal escaped bracket: do not let a translator alter it.
            if plain<pos:yield ('text',plain,pos,line[plain:pos])
            yield ('literal',pos,pos+2,'[[');pos+=2;plain=pos;continue
        if plain<pos:yield ('text',plain,pos,line[plain:pos])
        j=pos+1;quote=None
        while j<len(line):
            c=line[j]
            if quote:
                if c=='\\':j+=2;continue
                if c==quote:quote=None
            elif c in ('"',"'"):quote=c
            elif c==']':break
            j+=1
        # A malformed/unclosed tag is preserved, not translated.
        if j>=len(line):yield ('literal',pos,len(line),line[pos:]);return
        yield ('tag',pos,j+1,line[pos+1:j]);pos=j+1;plain=pos
    if plain<len(line):yield ('text',plain,len(line),line[plain:])

LINK_TEXT=re.compile(r'\s*ch\s+text\s*=\s*"([^"\[\]\\\r\n\t]{1,180})"\s*',re.I)

def parse(text,linked_ch=False):
    spans=[];graphics=set();block=None;choice=False;at=0
    def tag(raw):
        nonlocal block,choice
        m=TAGNAME.match(raw)
        if not m:return
        name=m.group(1).lower()
        if block:
            if name==block:block=None
            return
        if name in BLOCKS:block=BLOCKS[name];return
        if LINK.fullmatch(name):choice=True
        if name=='endselect' or name.startswith('end') and LINK.fullmatch(name[3:]):choice=False
        if name=='button':
            g=GRAPHIC.search(raw)
            if g:
                v=next((x for x in g.groups() if x is not None),'').replace('\\','/')
                p=PurePosixPath(v)
                if len(v)<=200 and not p.is_absolute() and '..' not in p.parts and not re.search(r'[:&%{}*?<>|]',v):
                    graphics.add(v)
    for raw in text.splitlines(keepends=True):
        line=raw.rstrip('\r\n');s=line.lstrip()
        if not s or s.startswith((';','*','//','#')):at+=len(raw);continue
        if s.startswith('@'):
            tag(s[1:]);at+=len(raw);continue
        # Preserve arbitrary inline scripts across lines; recognize tags only.
        for k,a,b,v in tokens(line):
            if k=='tag':
                # Only literal display values in an active link. No dynamic
                # expressions, quoted escapes, callback arguments or macro data.
                if linked_ch and choice and not block:
                    m=LINK_TEXT.fullmatch(v)
                    if m and candidate(m[1],True) and not any(c in m[1] for c in '&%'):
                        spans.append(Span(at+a+1+m.start(1),at+a+1+m.end(1),m[1],True,True))
                tag(v)
            elif k=='text' and not block:
                value=v.strip()
                if candidate(value,choice):
                    start=a+len(v)-len(v.lstrip());end=b-(len(v)-len(v.rstrip()))
                    spans.append(Span(at+start,at+end,value,choice))
        at+=len(raw)
    return spans,graphics

def valid_target(src,dst):
    if not isinstance(dst,str) or not dst.strip() or dst.strip()==src.strip():return False
    if len(dst)>max(65,len(src)*5) or any(ord(c)<32 for c in dst):return False
    if any(c in dst for c in '[]\\{}\ufffd\x00') or dst.lstrip().startswith(('@',';','*','#','//')):return False
    return any(c.isalpha() for c in dst)

def apply(text,spans,lookup):
    out=[];end=0;done=0;choices=0
    for s in spans:
        out.append(text[end:s.start]);v=lookup(s.text)
        if valid_target(s.text,v):
            out.append(v.strip());done+=1;choices+=int(s.choice)
        else:out.append(text[s.start:s.end])
        end=s.end
    out.append(text[end:])
    return ''.join(out),done,choices

def encode(text):
    # KAG versions in scope support Unicode BMP text with LE BOM. Avoid
    # changing an original file's encoding unless at least one span changed.
    return b'\xff\xfe'+text.encode('utf-16le')

def is_scene(name):
    p=PurePosixPath(name.replace('\\','/'))
    if p.suffix.lower()!='.ks':return False
    parts={x.lower() for x in p.parts[:-1]}
    if parts & {'system','plugin','plugin_ks','config','k2compat','kkde','movieplayer','imageviewer'}:return False
    if p.stem.lower() in {'initialize','startup','config','system','macro','macros','mainmenu','kag','debug'}:
        return False
    return True
