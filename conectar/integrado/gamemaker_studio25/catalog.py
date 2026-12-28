"""Read-only GameMaker 2 VM string and font inventory. Never rewrites data.win."""
import struct,re,unicodedata,hashlib,stat
from pathlib import Path
REV='gamemaker-studio-family-v3'
RECEIPT='.ia-gamemaker-studio-install-v2'
EXE_PIN='37151bae1a6be56d304a6faf4a3434141603705ecfe000806230b3af74593711'
DATA_PIN='638143e35ea58ed45843b5fdc03886297dbe105780d2ac2dfa35d2c582be220b'
UI=set('new game start continue load save settings options exit quit back close confirm cancel yes no menu inventory items item shop equipment skills skill level health energy stamina strength speed attack defense defend status character characters tutorial help information quests quest map gallery log skip next previous volume music sound language english japanese fullscreen windowed controls notifications notification day night morning evening gold money strength endurance agility experience settings reset return buy sell equip remove select use inspect interact talk rest sleep eat drink unlocked locked open leave error warning difficulty normal easy hard replay pause resume credits'.split())
def regular(p):
    try:s=p.lstat();return stat.S_ISREG(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
    except OSError:return False

def safe_dir(p):
    try:s=p.lstat();return stat.S_ISDIR(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
    except OSError:return False

def filehash(p):
    if not regular(p):return ''
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def inventory(b):
    def u(i):
        if i<0 or i+4>len(b):raise ValueError('STUDIO_RANGE')
        return struct.unpack_from('<I',b,i)[0]
    if len(b)<16 or b[:4]!=b'FORM' or u(4)!=len(b)-8:raise ValueError('STUDIO_FORM')
    chunks={};p=8
    while p<len(b):
        if p+8>len(b):raise ValueError('STUDIO_CHUNK')
        t=b[p:p+4];end=p+8+u(p+4)
        if end>len(b) or t in chunks:raise ValueError('STUDIO_CHUNK')
        chunks[t]=(p+8,end);p=end
    if not {b'STRG',b'GEN8',b'CODE',b'FONT'}<=chunks.keys():raise ValueError('STUDIO_CHUNKS')
    g,_=chunks[b'GEN8'];a,z=chunks[b'CODE']
    if b[g+1]!=17 or not 1<=u(a)<=100000:raise ValueError('STUDIO_VM17')
    def pointers(a,z,limit):
        n=u(a)
        if a+4>z or n>limit or a+4+4*n>z:raise ValueError('STUDIO_TABLE')
        out=[u(a+4+4*j) for j in range(n)]
        if any(not a+4+4*n<=i<z for i in out):raise ValueError('STUDIO_POINTER')
        return out
    a,z=chunks[b'STRG'];rows=[]
    for i in pointers(a,z,200000):
        n=u(i)
        if n>1<<20 or i+4+n>=z or b[i+4+n]!=0:raise ValueError('STUDIO_STRING')
        rows.append(b[i+4:i+4+n].decode('utf8','strict'))
    a,z=chunks[b'FONT'];glyphs=[]
    for i in pointers(a,z,4096):
        if i+60>z:raise ValueError('STUDIO_FONT')
        codes=set()
        for j in pointers(i+56,z,65536):
            if j+2>z:raise ValueError('STUDIO_GLYPH')
            codes.add(struct.unpack_from('<H',b,j)[0])
        glyphs.append(codes)
    return rows,set.intersection(*glyphs) if glyphs else set(),len(glyphs),u(chunks[b'CODE'][0])

def candidate(s,live=False):
    s=s.strip()
    if not 1<len(s)<=3500 or not re.search('[A-Za-z]{2}',s):return False
    if any(ord(c)<32 and c not in '\n\r\t' for c in s):return False
    if re.search(r'\b(?:gml_|http[s]?://|[A-Za-z]:\\)|\.(?:png|ogg|wav|json|ini|gml|dll|exe|dat)\b',s,re.I):return False
    if re.fullmatch(r'[\w./\\:-]+',s) and s.lower() not in UI:
        # Only known UI single words in the static pass. Live single words
        # are intentionally restricted to avoid altering names/IDs.
        return False
    if re.search(r'\b[a-zA-Z]+_[a-zA-Z_]+\b',s) and not re.search('[.!?]',s):return False
    return bool(re.search(r'[A-Za-z]{2}\s*[-:!?.,]?$|[A-Za-z]{2}\s+[A-Za-z]{2}',s))

def glyph_text(s,chars):
    # Known profile: all four bitmap fonts contain ASCII only. Fold letters,
    # never delete them; keep unchanged supported punctuation and line breaks.
    out=[]
    swap={'¿':'','¡':'','’':"'",'‘':"'",'“':'"','”':'"','–':'-','—':'-','…':'...','\u00a0':' '}
    for c in s:
        if ord(c) in chars or c in '\r\n\t':out.append(c);continue
        if c in swap:out.append(swap[c]);continue
        d=''.join(x for x in unicodedata.normalize('NFKD',c) if not unicodedata.combining(x) and ord(x) in chars)
        out.append(d or '?')
    return ''.join(out)

