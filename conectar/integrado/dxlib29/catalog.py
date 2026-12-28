"""DXArchive v4 read-only inventory and bounded text index for exact profile."""
import hashlib, pathlib, re, struct, stat, unicodedata
REV='dxlib-native-v02'; RECEIPT='.ia-dxlib-install-v2'
EXE_PIN='be283dd3f349b63f7e944bafa92898f9fc02b4fc58de229b41e282532fef8d4f'
DATA_PIN='79a71cb9039c4577b02572771b761948bdd21dd69843a625cdab5e944adda3fe'
UI=set('new start game continue load save settings option options exit quit back close confirm cancel yes no menu inventory items item shop equipment equip magic skills skill level health energy stamina strength speed attack defense defend status character characters tutorial help information quest quests map gallery log skip next previous volume music sound language english japanese fullscreen windowed controls notifications notification day night gold money experience reset return buy sell remove select use inspect interact talk rest sleep eat drink unlocked locked open leave error warning difficulty normal easy hard replay pause resume credits weapon weapons armor armour accessory accessories key keys floor stairs door dungeon spell spells clear boss battle attack damage'.split())
def regular(p):
 try:s=p.lstat();return stat.S_ISREG(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
 except OSError:return False

def safe_dir(p):
 try:s=p.lstat();return stat.S_ISDIR(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
 except OSError:return False

DATA_REL="data/data.dxa"
def archive_path(root):
 p=root/"data"/"data.dxa"
 if not safe_dir(root/"data"):raise ValueError("DXLIB_CARPETA_DATA_FALTA_O_INVALIDA")
 if not regular(p):raise ValueError("DXLIB_DATA_DXA_FALTA_O_INVALIDO")
 return p

def filehash(p):
 if not regular(p):return ''
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def u32(data,p):
 if not 0<=p<=len(data)-4:raise ValueError('DXA_RANGE')
 return struct.unpack_from('<I',data,p)[0]
def xor_at(b,key,offset):
 # 12-byte repeating byte mask: preserve original archive unchanged.
 return bytes(x^key[(offset+i)%12] for i,x in enumerate(b))
class Archive:
 def __init__(self,b):
  if len(b)<28 or len(b)>512<<20:raise ValueError('DXA_SIZE')
  self.b=b;key=bytearray(b[:12]);key[0]^=ord('D');key[1]^=ord('X');key[2]^=4;key[8]^=28
  idx_at=u32(b,12)^u32(key,0);idx_len=len(b)-idx_at
  if idx_at<=28 or not 1<=idx_len<16<<20:raise ValueError('DXA_INDEX_SIZE')
  for i in range(3):key[4+i]^=(idx_len>>(i*8))&255
  head=xor_at(b[:28],key,0);magic,sz,base,idx,files,dirs,cp=struct.unpack('<7I',head)
  if magic!=0x00045844 or sz!=idx_len or base!=28 or idx!=idx_at or not 0<files<dirs<sz:raise ValueError('DXA_V4_HEADER')
  self.key=bytes(key);self.index=xor_at(b[idx:],key,idx);self.base=base;self.end=idx;self.files=files;self.dirs=dirs;self.entries={};self.visited=set();self.walk('',0,0)
 def name(self,p):
  if not 0<=p<self.files-4:raise ValueError('DXA_NAME')
  n=struct.unpack_from('<H',self.index,p)[0];p+=4+n*4
  if not p<self.files:raise ValueError('DXA_NAME_OFFSET')
  z=self.index.find(b'\0',p,min(self.files,p+1024))
  if z<0:raise ValueError('DXA_NAME_END')
  s=self.index[p:z].decode('cp932','strict')
  if not s or s in ('.','..') or any(x in s for x in '/\\:'):raise ValueError('DXA_NAME_UNSAFE')
  return s
 def walk(self,root,off,depth):
  if depth>32 or off in self.visited or len(self.visited)>10000 or off%16:raise ValueError('DXA_DIR_CYCLE')
  self.visited.add(off);p=self.dirs+off
  if p+16>len(self.index):raise ValueError('DXA_DIR_RANGE')
  own,parent,count,first=struct.unpack_from('<4I',self.index,p)
  if count>100000 or self.files+first+44*count>self.dirs:raise ValueError('DXA_TABLE_RANGE')
  for j in range(count):
   p=self.files+first+j*44;name,attr=struct.unpack_from('<2I',self.index,p);pos,n,packed=struct.unpack_from('<3I',self.index,p+32);full=root+self.name(name)
   if attr&16:self.walk(full+'/',pos,depth+1);continue
   offset=pos+self.base;size=n if packed==0xffffffff else packed
   if size>self.end-offset or offset<self.base or n>512<<20 or full in self.entries:raise ValueError('DXA_DATA_RANGE')
   self.entries[full]=(offset,size,n,packed!=0xffffffff)
 def read(self,name,limit=2<<20):
  p,s,n,packed=self.entries[name]
  if n>limit or s>limit*2:raise ValueError('DXA_RESOURCE_LIMIT')
  data=xor_at(self.b[p:p+s],self.key,p)
  if not packed:
   if len(data)!=n:raise ValueError('DXA_SIZE_MISMATCH')
   return data
  if len(data)<9 or u32(data,0)!=n or u32(data,4)!=len(data):raise ValueError('DXA_PACKED_HEADER')
  esc=data[8];i=9;out=bytearray()
  def take(k):
   nonlocal i
   if i+k>len(data):raise ValueError('DXA_PACKED_EOF')
   z=int.from_bytes(data[i:i+k],'little');i+=k;return z
  while i<len(data):
   x=take(1)
   if x!=esc:out.append(x)
   else:
    x=take(1)
    if x==esc:out.append(x)
    else:
     if x>esc:x-=1
     count=x>>3
     if x&4:count|=take(1)<<5
     count+=4;wn=(x&3)+1
     if wn>3:raise ValueError('DXA_PACKED_CODE')
     back=take(wn)+1
     if back>len(out) or len(out)+count>n:raise ValueError('DXA_PACKED_BACKREF')
     for _ in range(count):out.append(out[-back])
   if len(out)>n:raise ValueError('DXA_PACKED_OVERFLOW')
  if len(out)!=n:raise ValueError('DXA_PACKED_SIZE')
  return bytes(out)

def candidate(s,live=False):
 s=s.strip()
 if not 1<len(s)<=1900 or not re.search(r'[A-Za-z]{2}|[\u3040-\u30ff]{2}|[\u4e00-\u9fff]{2}',s):return False
 if any(ord(c)<32 and c not in '\r\n\t' for c in s):return False
 if s.startswith(('//','#',';')) or re.search(r'\.(?:png|bmp|ogg|wav|mp3|txt|dxa|exe|dll)\b|https?://|[A-Za-z]:\\',s,re.I):return False
 if re.fullmatch(r'[A-Za-z0-9_./\\:-]+',s):
  return s.lower() in UI or (live and re.fullmatch('[A-Za-z][A-Za-z-]{2,30}',s) is not None)
 if re.search(r'\b[A-Za-z]+_[A-Za-z0-9_]+\b',s) and not re.search('[.!?]',s):return False
 return True

def inventory(b):
 import csv
 a=Archive(b); rows={};count=0;bad=0
 # Prioritize the exact English menus, system tables, instructions and events.
 paths=sorted((n for n in a.entries if n.lower().endswith('.txt') and ('/textb/' in n.lower() or '/eventb/' in n.lower() or n.lower().endswith('_e.txt'))),key=lambda n:('/textb/' not in n.lower(),n.lower()))
 for n in paths:
  try:s=a.read(n).decode('cp932','strict')
  except (UnicodeError,ValueError):bad+=1;continue
  count+=1
  for line in s.splitlines():
   t=line.strip()
   if not t or t.startswith(('//','#',';')):continue
   try:fields=next(csv.reader([t],skipinitialspace=True,strict=True))
   except (csv.Error,StopIteration):fields=[t]
   # CSV control rows: retain text field values, never commands or numeric data.
   if len(fields)>1 and any(re.fullmatch(r'[+-]?\d+(?:\.\d+)?',x.strip()) for x in fields):
    src=fields
   else:src=[t,*fields] if len(fields)>1 and any('"' in t for _ in [0]) else [t]
   for x in src:
    x=x.strip().strip('"').strip()
    if candidate(x):rows[x]=None
 return list(rows),len(a.entries),count,bad

def glyph_text(s):
 # Exact title draws through a narrow CP932 path. No dropped accented letters.
 swap={'¿':'','¡':'','’':"'",'‘':"'",'“':'"','”':'"','–':'-','—':'-','…':'...','\u00a0':' '}
 out=[]
 for x in s:
  if x in swap:out.append(swap[x]);continue
  try:x.encode('cp932');out.append(x)
  except UnicodeEncodeError:
   d=''.join(z for z in unicodedata.normalize('NFKD',x) if not unicodedata.combining(z))
   try:d.encode('cp932');out.append(d)
   except UnicodeEncodeError:out.append('?')
 return ''.join(out)
