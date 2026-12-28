"""Read-only Construct Classic candidate inventory (no game or save mutations)."""
from pathlib import Path
import re,os,stat,collections,hashlib,struct,unicodedata
PIN='cf1027f7f300d2a46218e96606ecfc11970a2ff8c996d7cda5da0a853c595d1f'
REV='construct-classic-x86-v02'
RECEIPT='.ia-construct-install-v2'
SYSTEMS={'gametext.ini':{'TOOLTIPS','HUD_TEXT'},'news.ini':{'MAIN','SUBTITLE','GENERIC_MAIN','GENERIC_SUBTITLE','ADVERTS','RANDOM','LOCAL_HERO'},'loadingscreens.ini':{'LOADING_SCREENS','HINTS'}}
DISPLAY={'NAME','LIST_NAME','STREET_NAME','DISPLAY_NAME','DESCRIPTION','SHORT_DESCRIPTION','DESCRIPTION_ACTIVITIES','EVENT_DESCRIPTION','ITEM_SCREEN_DESCRIPTION','BIG_CENTER_TEXT'}
DIALOG=re.compile(r'(?:ALT_)?TEXT_?\d?|QUESTION_CHOICE[1-5]$',re.I)
SAFE_EXCLUDE={'citylayouts','crews','textboxes'}
SENTINELS={'N/A','NA','NONE','NULL','DEFAULT','-',''}
def regular(p):
 try:s=p.lstat();return stat.S_ISREG(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
 except OSError:return False
def safe_dir(p):
 try:s=p.lstat();return stat.S_ISDIR(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
 except OSError:return False
def filehash(p):
 if not regular(p):raise ValueError('IA_CONSTRUCT_CLASSIC_ARCHIVO')
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def decode(b):
 if b.startswith((b'\xff\xfe',b'\xfe\xff')):return b.decode('utf-16'),'utf16'
 try:return b.decode('utf-8-sig'),'utf8'
 except UnicodeError:return b.decode('cp1252'),'cp1252'
def visible(v):
 if not isinstance(v,str) or len(v)>3500:return False
 t=v.strip('"\' \t\r\n')
 return t.upper() not in SENTINELS and bool(re.search(r'[A-Za-zÀ-ÿ]{2,}',t)) and not re.fullmatch(r'[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+',t) and not re.search(r'(?i)\.(?:png|ogg|wav|exe|dll|ini|csx|pyc)(?:$|\s)',t) and not t.startswith(('http://','https://','Data/','Data\\'))
def logical(v):
 # Windows profile API may remove one pair of outer quotes.
 v=v.strip()
 if v.startswith('"') and v.endswith('"') and len(v)>=2:v=v[1:-1]
 return v.strip()
def aliases(v):
 vals=[v,logical(v)]
 # Reader-specific variants: INI escaped double quotes and line endings.
 vals += [x.replace('""','"') for x in vals]
 vals += [x.replace('\r\n','\n') for x in vals]
 return list(dict.fromkeys(x for x in vals if visible(x)))
def scan(root):
 base=root/'Data'
 if not safe_dir(base):raise ValueError('IA_CONSTRUCT_CLASSIC_DATA')
 system=[];first=[];rest=[];composites={};protected=set();stats=collections.Counter(); enc=collections.Counter();total=0
 for d,dirs,files in os.walk(base,followlinks=False):
  dirs[:]=sorted(x for x in dirs if safe_dir(Path(d)/x) and x.lower() not in ('saves','save','userfiles','cache','mods'))
  for name in sorted(files):
   if not name.lower().endswith('.ini'):continue
   p=Path(d)/name;rel=p.relative_to(base).parts
   if not regular(p):continue
   stats['ini']+=1
   if len(rel)<2:continue
   top=rel[0].lower();cat=rel[1].lower()
   if top not in ('characters','factions','technical') or top=='technical' and cat in SAFE_EXCLUDE:continue
   sys=top=='technical' and cat=='system'
   if sys and name.lower() not in SYSTEMS:continue
   sz=p.stat().st_size
   if sz>24<<20 or total+sz>180<<20:stats['omitted_limit']+=1;continue
   total+=sz
   try:s,e=decode(p.read_bytes())
   except (OSError,UnicodeError):stats['omitted_encoding']+=1;continue
   enc[e]+=1;sec='';group={};count=0
   # Pre-queue first language-visible system resources and initial scene files.
   primary=sys or (name.lower()=='event.ini' and any(x.lower() in ('e1','intro','introduction','prologue') for x in rel))
   rows=system if sys else first if primary else rest
   def finish():
    # Record full dialogue aliases using already translated lines; no duplicate
    # OPUS work for the formatting variants. Skip nonconsecutive fields.
    raw=[group.get(k) for k in ('TEXT1','TEXT2','TEXT3')] if 'TEXT1' in group else [group.get(k) for k in ('TEXT_1','TEXT_2','TEXT_3')]
    parts=[x for x in raw if x]
    if len(parts)>1:
     for sep in (' ','\n','\r\n'):
      key=sep.join(parts)
      if len(key)<=3500 and len(composites)<35000:composites.setdefault(key,(tuple(parts),sep))
    group.clear()
   for line in s.splitlines():
    z=line.strip()
    if z.startswith('[') and z.endswith(']'):
     finish();sec=z[1:-1].strip().upper();continue
    if not z or z.startswith(('#',';')) or '=' not in line:continue
    k,v=line.split('=',1);k=k.strip().upper();v=v.strip()
    # Proper character names are identity fields, not a translation target.
    if top=='characters' and k in ('NAME','SYSTEM_NAME') and visible(v):
     protected.update(aliases(v));continue
    allowed=(sec in SYSTEMS[name.lower()] and (re.fullmatch(r'(?:TOOLTIP|HUD_TEXT)\d+',k) if name.lower()=='gametext.ini' else k.isdigit())) if sys else (k in DISPLAY or DIALOG.fullmatch(k))
    if not allowed or not visible(v):continue
    count+=1;stats['fields']+=1;stats['system_fields']+=int(sys)
    # Prefer exact decoded visible spelling; other representations are aliases.
    v0=logical(v)
    if visible(v0):
     rows.append(v0)
     for a in aliases(v):
      if a!=v0 and len(composites)<50000:composites.setdefault(a,((v0,), ''))
     if re.fullmatch(r'TEXT_?[123]',k):group[k]=v0
   finish()
   if count:stats['files_with_text']+=1
 # Keep system ahead of intro even if archive paths sort differently.
 ordered=list(dict.fromkeys(v for v in system+first+rest if v not in protected))
 stats['unique']=len(ordered);stats['aliases']=len(composites);stats['protected_names']=len(protected);stats['encodings']=dict(enc)
 return ordered,composites,protected,dict(stats)
def wire_text(s,ascii_only=False):
 # Construct Classic Text uses 8-bit Windows strings; preserve accents if
 # representable. Unrepresentable glyphs are transliterated, not dropped.
 if ascii_only:s=''.join(c for c in unicodedata.normalize('NFKD',s) if not unicodedata.combining(c)).replace('¿','').replace('¡','')
 s=s.translate(str.maketrans({'“':'"','”':'"','‘':"'",'’':"'",'–':'-','—':'-','…':'...','\u00a0':' '}))
 enc='ascii' if ascii_only else 'cp1252'
 try:return s.encode(enc)
 except UnicodeEncodeError:
  s=''.join(c for c in unicodedata.normalize('NFKD',s) if not unicodedata.combining(c))
  try:return s.encode(enc)
  except UnicodeEncodeError:return None
def wire_keys(s):
 out=[]
 for e in ('cp1252','utf-8'):
  try:b=s.encode(e)
  except UnicodeError:continue
  if b and len(b)<=16384 and b'\0' not in b and b not in out:out.append(b)
 return out
def map_bytes(rows):
 if len(rows)>100000:raise ValueError('IA_CONSTRUCT_CLASSIC_MAP_LIMIT')
 result=bytearray(b'IACC2\0\0\0'+struct.pack('<I',len(rows)))
 for a,b in rows.items():
  if not a or not b or len(a)>16384 or len(b)>16384 or b'\0' in a+b:raise ValueError('IA_CONSTRUCT_CLASSIC_MAP_ROW')
  result+=struct.pack('<II',len(a),len(b))+a+b
 if len(result)>64<<20:raise ValueError('IA_CONSTRUCT_CLASSIC_MAP_LIMIT')
 return bytes(result)
def read_requests(path,offset):
 try:
  with path.open('rb') as f:
   f.seek(offset);data=f.read(2<<20)
 except FileNotFoundError:return offset,[]
 pos=0;out=[]
 while pos+4<=len(data):
  n,=struct.unpack_from('<I',data,pos)
  if not 0<n<=16384:raise ValueError('IA_CONSTRUCT_CLASSIC_REQUEST')
  if pos+4+n>len(data):break
  b=data[pos+4:pos+4+n];pos+=4+n
  if b'\0' in b:continue
  try:s=b.decode('utf-8')
  except UnicodeError:
   try:s=b.decode('cp1252')
   except UnicodeError:continue
  if visible(s):out.append(s)
 return offset+pos,out
