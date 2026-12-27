"""Lossless Gust v3 localized MESSAGE-attribute editing.

Fairy Tail XML contains XML-1.0-invalid escape references. XML parsers are
used only for validation on a sanitized copy; original bytes are spliced.
No game scripts, IDs, tables of numeric data or graphics are rewritten.
"""
from dataclasses import dataclass
from collections import Counter
import re,html,xml.etree.ElementTree as ET
import translate as opus
ESC=re.compile(rb'&#(?:x0*1[bB]|0*27);[A-Z][0-9A-Z]')
NL=re.compile(rb'&#(?:x0*[aA]|0*10|x0*[dD]|0*13);')
CONTROL=re.compile(rb'(&#(?:x0*1[bB]|0*27);[A-Z][0-9A-Z]|&#(?:x0*[aA]|0*10|x0*[dD]|0*13);|&#(?:x0*[0-9a-fA-F]+|[0-9]+);)')
RAW_ESC=re.compile(rb'&#(?:x0*1[bB]|0*27);')
TAG=re.compile(rb'<elem(?=\s)(?:[^<>"\']|"[^"]*"|\'[^\']*\')*?/>')
ATTR=re.compile(rb'\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:"([^"]*)"|\'([^\']*)\')')
ID=re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.:-]{0,200}\Z')
MAX_XML=32<<20
@dataclass(frozen=True)
class Row:
    label:str
    start:int
    end:int
    raw:bytes
    quote:bytes
    @property
    def group(self):return self.label.split('_',1)[0]

def digest_structure(raw):
    if len(raw)>MAX_XML or not raw.strip() or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():raise ValueError('GUST_XML_LIMIT_OR_DTD')
    raw.decode('utf-8-sig','strict')
    # Reject unknown or truncated ESC commands instead of changing them.
    if len(ESC.findall(raw))!=len(RAW_ESC.findall(raw)):raise ValueError('GUST_ESC_SCHEMA')
    parsed=ET.fromstring(RAW_ESC.sub(b'__IA_ESC__',raw))
    if parsed.tag!='Root' or parsed.attrib or not len(parsed) or len(parsed)>100000:raise ValueError('GUST_XML_ROOT')
    labels=[];rows=[];matches=list(TAG.finditer(raw))
    if len(matches)!=len(parsed):raise ValueError('GUST_XML_LEXICAL')
    for child,m in zip(parsed,matches):
        if child.tag!='elem' or len(child) or (child.text or '').strip() or (child.tail or '').strip():raise ValueError('GUST_XML_NODE')
        if set(child.attrib)-{'NAME_LABEL','MESSAGE'}:raise ValueError('GUST_XML_ATTR')
        attrs=list(ATTR.finditer(m.group()))
        keys=[x.group(1).decode('ascii') for x in attrs]
        if len(keys)!=len(set(keys)) or set(keys)!=set(child.attrib):raise ValueError('GUST_XML_ATTR_LEXICAL')
        label=child.attrib.get('NAME_LABEL','')
        if not ID.fullmatch(label):raise ValueError('GUST_XML_LABEL')
        labels.append(label)
        for a in attrs:
            if a.group(1)!=b'MESSAGE':continue
            part=2 if a.group(2) is not None else 3
            start=m.start()+a.start(part);end=m.start()+a.end(part)
            rows.append(Row(label,start,end,raw[start:end],b'"' if part==2 else b"'"))
    if len(labels)!=len(set(labels)):raise ValueError('GUST_XML_DUPLICATE')
    return labels,rows

def pieces(row):
    return CONTROL.split(row.raw)
def decode_piece(p):
    return html.unescape(p.decode('utf-8','strict'))
def encode_piece(t,quote):
    # Apostrophe and quote entities are escaped according to the attribute
    # delimiter. Preserve the game's numeric escape tokens independently.
    t=t.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
    if quote==b'"':t=t.replace('"','&quot;')
    else:t=t.replace("'",'&apos;')
    return t.encode('utf8')
def source_fragments(row):
    for i,p in enumerate(pieces(row)):
        if i%2==0:
            yield from opus.fragments(decode_piece(p))

# Keep proper character names and credits; translate roles/epithets in the
# character-name table when there is unambiguous common-noun evidence.
ROLE=re.compile(r'\b(?:man|woman|boy|girl|child|merchant|guard|soldier|citizen|civilian|resident|villager|customer|shopkeeper|worker|member|mage|wizard|thief|bandit|knight|traveler|traveller|student|teacher|doctor|nurse|owner|clerk|father|mother|brother|sister|captain|master|manservant|old|young|unknown|mysterious|stranger|enemy|monster|driver|reporter|spectator|referee|prisoner|sailor|cat|dog)\b',re.I)
def protected(row):
    if row.label.startswith(('STAFFROLL_','BGM_')):return True
    if row.label.startswith(('CHARACTER_NAME_','CHARACTER_FULLNAME_')):
        s=decode_piece(row.raw)
        # The labels can also name generic NPC occupations. Leave short
        # canonical personal names unchanged, not English descriptions.
        if ROLE.search(s):return False
        if len(s.split())<=4:return True
    return False

# Stable priority: startup UI, system menus, opening chapters/tutorials,
# battle controls, then remaining story and gameplay. No hardcoded game text.
FIRST=re.compile(r'^SCENARIO_(?:00|01)_|^CS0[01]_|^TALK_MESS_ST00[01]_')
CINEMATIC=re.compile(r'^CS[0-9]+_')
OPENING=re.compile(r'^(?:SCENARIO_0[01]_|TWEET_SCENARIO_0[01]_|TWEET_C[01]_|TALK_MESS_CH0[01]_|TALK_MESS_ST00[01]_)')
# Optional chapter metadata provides initial encounter identifiers. Never
# store game text or hardcode the lines from a particular screenshot.
def opening_encounters(raw):
    if len(raw)>2<<20 or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():return set()
    tree=ET.fromstring(raw);out=set()
    for node in tree:
        if node.attrib.get('chapter') not in ('0','1'):continue
        for v in node.attrib.values():
            m=re.fullmatch(r'UNIT_BOSS_[0-9]+_([A-Z0-9_]+)',v)
            if m:out.add(m[1])
    return out

def priority(row,encounters=()):
    label=row.label
    if row.group in {'TITLE','TUTORIAL','OPTIONS','SETTING','SAVELOAD'}:return 0
    if CINEMATIC.match(label):return 1
    if re.search(r'^SCENARIO_00_|^TWEET_SCENARIO_00_|^TWEET_C0_|^TALK_MESS_CH00_',label):return 1
    if row.group=='TWEET' and any(re.search(r'(?:^|_)'+re.escape(e)+r'(?:_|$)',label) for e in encounters):return 1
    if OPENING.search(label):return 2
    if row.group in {'MAINMENU','SYSTEM','KEY','BATTLE','BTTLE','MAGIC','MAIN','RESULT','SCREEN','SMES','MESS','MES','FIELD','SHOP','DIFFICULTY','EQUIP'}:return 3
    if FIRST.search(label):return 4
    if row.group in {'HELP','STATUS','CHAPTER','QUEST','REQUEST','TASK','SKILL','ITEM','NPC','STAGE','GUILD','TELOP','BOSS'}:return 5
    if row.group in {'SCENARIO','TALK','CHARA','FRIEND','DUEL','COSTUME','GALLERY','TWEET','INVESTMENT','UPGRADE','CHARACTER','STUDY'}:return 6
    return 7

def neighbors(rows,idx):
    # Related sequential rows, not unrelated nearby entries. Active row is
    # always scheduled first by the caller and the next 4 get a head start.
    p=re.sub(r'_[0-9]+$','',rows[idx].label)
    if p==rows[idx].label:return []
    return [j for j in range(idx+1,min(len(rows),idx+5)) if re.sub(r'_[0-9]+$','',rows[j].label)==p]

def translate_row(row,lookup,ascii_mode=False):
    import unicodedata
    if protected(row):return row.raw,'preserved'
    pp=pieces(row);fr=list(source_fragments(row))
    if not fr:return row.raw,'nontext'
    if any(lookup(f) is None for f in fr):return row.raw,'pending'
    out=[]
    for i,p in enumerate(pp):
        if i%2:out.append(p);continue
        s=decode_piece(p);t=opus.replace(s,lookup)
        if t==s:out.append(p);continue
        if ascii_mode:
            # Only enabled on explicit request for a font that cannot
            # display Spanish. Do not alter original memory or controls.
            seg=opus.CONTROL.split(t)
            t=''.join(v if j%2 else ''.join(x for x in unicodedata.normalize('NFD',v) if not unicodedata.combining(x) and x not in '¿¡') for j,v in enumerate(seg))
        if opus.CONTROL.findall(s)!=opus.CONTROL.findall(t):return row.raw,'rejected'
        if any(ord(c)<32 for c in t) or '\ufffd' in t:return row.raw,'rejected'
        out.append(encode_piece(t,row.quote))
    v=b''.join(out)
    if CONTROL.findall(v)!=CONTROL.findall(row.raw):return row.raw,'rejected'
    return v,'translated' if v!=row.raw else 'resolved'

def rebuild(raw,labels,rows,lookup,ascii_mode=False):
    out=[];at=0;stats=Counter();groups={}
    for r in rows:
        value,state=translate_row(r,lookup,ascii_mode)
        out.extend([raw[at:r.start],value]);at=r.end
        stats[state]+=1;groups.setdefault(r.group,Counter())[state]+=1
    out.append(raw[at:]);data=b''.join(out)
    # Enforce same labels, same element order, same controls and all bytes
    # outside the editable attribute value spans.
    after_labels,after=digest_structure(data)
    if after_labels!=labels or len(after)!=len(rows):raise ValueError('GUST_LAYOUT_MISMATCH')
    oldat=newat=0
    for a,b in zip(rows,after):
        if a.label!=b.label or raw[oldat:a.start]!=data[newat:b.start] or CONTROL.findall(a.raw)!=CONTROL.findall(b.raw):raise ValueError('GUST_STRUCTURAL_MISMATCH')
        oldat=a.end;newat=b.end
    if raw[oldat:]!=data[newat:]:raise ValueError('GUST_TRAILER_MISMATCH')
    return data,dict(stats),{k:dict(v) for k,v in groups.items()}
