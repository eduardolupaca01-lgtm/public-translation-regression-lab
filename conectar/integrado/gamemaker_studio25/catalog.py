"""Read-only GameMaker 2 VM string and font inventory. Never rewrites data.win."""
import struct,re,unicodedata,hashlib,stat
from pathlib import Path
REV='gamemaker-studio-family-v4'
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
    font_pointers=pointers(a,z,4096)
    if font_pointers!=sorted(set(font_pointers)):raise ValueError('STUDIO_FONT_ORDER')
    for i,end in zip(font_pointers,font_pointers[1:]+[z]):
        variants=[]
        # VM17 runners have multiple verified FONT header sizes.
        # Resolve the glyph table by the actual record bounds, not the game.
        for offset in (40,44,48,52,56,60,64,68):
            at=i+offset
            if at+4>end:continue
            count=u(at)
            if not 1<=count<=65536 or at+4+4*count>end:continue
            try:ps=pointers(at,end,65536)
            except ValueError:continue
            if ps!=sorted(set(ps)) or ps[0]-(at+4+4*count)>16:continue
            if any(nextp-prev<14 for prev,nextp in zip(ps,ps[1:]+[end])):continue
            codes={struct.unpack_from('<H',b,j)[0] for j in ps}
            if len(codes)!=count:continue
            variants.append(codes)
        if len(variants)!=1:raise ValueError('STUDIO_FONT_LAYOUT')
        glyphs.append(variants[0])
    # Ignore icon-only fonts when computing text glyphs; never publish a
    # translation for a runner whose ordinary Latin letters are unverified.
    latin=set(map(ord,'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'))
    text_fonts=[g for g in glyphs if latin<=g]
    common=set.intersection(*text_fonts) if text_fonts else (set.intersection(*glyphs) if glyphs else set())
    return rows,common,len(glyphs),u(chunks[b'CODE'][0])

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



def edge_family(rows):
    # Identify the parser family by both scripts, never by a game name or hash.
    names={s.lower() for s in rows if s.startswith("gml_Script_")}
    return {"gml_script_edgevn_create_text","gml_script_edgevn_draw_text"}<=names

def edge_dialogue(s):
    # Only complete, static natural-language strings, not resource identifiers,
    # speaker IDs, script names, voice files, color tags or control-only values.
    return 12<=len(s.encode("utf8"))<=3500 and candidate(s) and bool(re.search(r"[a-zA-Z]{2}\s+[a-zA-Z]{2}",s)) and not re.search(r"^[A-Za-z]+\s*=",s)

def edge_plan(b,rows):
    """Read VM17 push.s (0xc0060000) references; never edit bytecode."""
    if not edge_family(rows):return [],[]
    u=lambda offset:struct.unpack_from('<I',b,offset)[0]
    p=8;chunks={}
    while p+8<=len(b):
        z=p+8+u(p+4)
        if z>len(b) or b[p:p+4] in chunks:return [],[]
        chunks[b[p:p+4]]=(p+8,z);p=z
    sa,sz=chunks[b'STRG'];ca,cz=chunks[b'CODE']
    sp={u(sa+4+4*i)+4:i for i in range(u(sa))}
    literals=set();ranked=[]
    for i in range(u(ca)):
        rec=u(ca+4+i*4)
        if rec<ca or rec+20>cz:continue
        idx=sp.get(u(rec))
        if idx is None or idx>=len(rows):continue
        name=rows[idx].lower();length=u(rec+4)
        start=rec+12+struct.unpack_from('<i',b,rec+12)[0]
        if start<ca or length>2<<20 or start+length>cz or length%4:continue
        raw=b[start:start+length];pos=0
        priority=0 if re.search(r'intro|prologue|opening|firstscene|first_scene',name) else (1 if re.search(r'tutorial|title|start|newgame|new_game',name) else 2)
        while True:
            j=raw.find(b'\x00\x00\x06\xc0',pos)
            if j<0:break
            pos=j+4
            if j%4 or j+8>len(raw):continue
            n=struct.unpack_from('<I',raw,j+4)[0]
            if n>=len(rows) or not edge_dialogue(rows[n]):continue
            literals.add(n)
            if priority<2:ranked.append((priority,i,j,n))
    eligible=list(dict.fromkeys(rows[i] for i in sorted(literals)))
    first=list(dict.fromkeys(rows[n] for _,_,_,n in sorted(ranked)))
    return eligible,first
