"""Read-only, bounded DataPack5/SCW5 typed text inventory."""
import hashlib, pathlib, re, struct, stat, unicodedata
REV='gswin-native-v01'; RECEIPT='.ia-gswin-install-v1'
EXE_PIN='d8a2ea1fdbede6d60a774deb94cbf12debde522f76fbe6404d619215e3115374'
DATA_PIN='37702ea7a1e615df01bae1af4184dcde6dfd129701493bed6e89488fe4292ab6'
DATA_REL='System.dat'
GLYPHS={'nozokibeya1.dat':'a0cbffb2a1a599d56a2c7224838021acd6dbbbffacf8aeba32082121d4c7589d','nozokibeya2.dat':'46566ad7c6400fa1ce69c28692876e1226a3633eeda764efdae0384caa07dd43'}
def regular(p):
 try:s=p.lstat();return stat.S_ISREG(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
 except OSError:return False
def safe_dir(p):
 try:s=p.lstat();return stat.S_ISDIR(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
 except OSError:return False
def archive_path(root):
 p=root/DATA_REL
 if not regular(p):raise ValueError('GSWIN_SYSTEM_DAT')
 return p
def filehash(p):
 if not regular(p):return ''
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def lzss(blob,length):
 if not 0<=length<=32<<20:raise ValueError('SCW_LENGTH')
 mem=bytearray(4096);p=0xfee;j=0;out=bytearray()
 while len(out)<length:
  if j>=len(blob):raise ValueError('SCW_SHORT')
  f=blob[j];j+=1
  for bit in range(8):
   if len(out)==length:break
   if f & (1<<bit):
    if j>=len(blob):raise ValueError('SCW_LITERAL')
    x=blob[j];j+=1;out.append(x);mem[p]=x;p=(p+1)&4095
   else:
    if j+2>len(blob):raise ValueError('SCW_REFERENCE')
    a,b=blob[j:j+2];j+=2;q=a|((b&240)<<4);n=(b&15)+3
    if len(out)+n>length:raise ValueError('SCW_OVERRUN')
    for k in range(n):
     x=mem[q];q=(q+1)&4095;out.append(x);mem[p]=x;p=(p+1)&4095
 return bytes(out)
def xor(b):return bytes(x^(i&255) for i,x in enumerate(b))
def entries(b):
 if len(b)<2048 or not b.startswith(b'DataPack5\0'):raise ValueError('GSWIN_ARCHIVE_MAGIC')
 minor,major,sz,key,n,base,off=struct.unpack_from('<HH5I',b,0x30)
 if major!=5 or not 0<n<=20000 or not 2048<=base<=off or off+sz!=len(b):raise ValueError('GSWIN_ARCHIVE_RANGE')
 d=lzss(xor(b[off:]),n*104);out={};spans=[]
 for i in range(n):
  p=i*104;name=d[p:p+64].split(b'\0',1)[0].decode('cp932');rel,s=struct.unpack_from('<II',d,p+64);a=base+rel
  if not name or name.casefold() in out or not base<=a<=off or not 0<s<=off-a:raise ValueError('GSWIN_ENTRY')
  out[name.casefold()]=b[a:a+s];spans.append((a,a+s))
 if any(x[1]>y[0] for x,y in zip(sorted(spans),sorted(spans)[1:])):raise ValueError('GSWIN_OVERLAP')
 return out
def candidate(s,live=False):
 # Only typed text entries: no resource identifiers, commands, voices, paths.
 if not 1<len(s)<=1600 or any(ord(x)<32 and x not in '\r\n\t' for x in s):return False
 if re.search(r'[/\\][A-Za-z0-9_.]+|\.(?:png|bmp|ogg|wav|mp3|dat|exe|scw)\b|https?://|\b[A-Za-z]+_[A-Za-z0-9_]+\b',s,re.I):return False
 return bool(re.search(r'[A-Za-z]{2,}[^A-Za-z0-9\r\n]+[A-Za-z]{2,}|[A-Za-z]{2,}[.!?]|[\u3040-\u30ff\u4e00-\u9fff]{2}',s))
def typed(block):
 if len(block)<456 or not block.startswith(b'Scw5.x\0'):raise ValueError('SCW_MAGIC')
 minor,ver,flag,ulen,clen,one,ni,ns,nu,il,sl,ul=struct.unpack_from('<HH10I',block,16)
 if ver!=0x500 or flag!=0xffffffff or clen+456!=len(block) or max(ni,ns,nu)>50000 or (ni+ns+nu)*8+il+sl+ul!=ulen:raise ValueError('SCW_HEADER')
 z=lzss(xor(block[456:]),ulen);start=(ni+ns+nu)*8;ss=[]
 for j in range(ns):
  off,n=struct.unpack_from('<II',z,8*(ni+j))
  if n<1 or off+n>sl:raise ValueError('SCW_STRING_RANGE')
  s=z[start+il+off:start+il+off+n]
  if s[-1]!=0 or b'\0' in s[:-1]:raise ValueError('SCW_STRING_NUL')
  ss.append(s[:-1].decode('cp932'))
 display={};other=set()
 for i in range(ni):
  a,n=struct.unpack_from('<II',z,i*8)
  if a+n>il or n<24:raise ValueError('SCW_INSTRUCTION_RANGE')
  x=z[start+a:start+a+n];op,l=struct.unpack_from('<HH',x)
  if l!=n:raise ValueError('SCW_INSTRUCTION_SIZE')
  for p in range(24,n-11,4):
   if x[p:p+8]!=b'\x00\xff\x01\x00\x10\x00\x00\x00':continue
   j=struct.unpack_from('<I',x,p+8)[0]
   if j>=ns:raise ValueError('SCW_REFERENCE')
   if (op in (0x1a8,0x1a9) and p==36) or (op==0x1ce and p==24):display[j]=op
   else:other.add(j)
 return [ (ss[j],op) for j,op in display.items() if j not in other and candidate(ss[j]) ],len(ss)
def inventory(b):
 a=entries(b);rows={};choices=set();total=0;bad=0;files=0
 # Start with early scenes and prioritize choices; no arbitrary scan of unrelated assets.
 for name,block in sorted(a.items(),key=lambda n:(not(n[0].startswith('main') or n[0].startswith('s00')),n[0])):
  try:r,n=typed(block);total+=n;files+=1
  except (ValueError,UnicodeError,struct.error):bad+=1;continue
  for s,op in r:
   rows[s]=None
   if op==0x1ce:choices.add(s)
 if bad or not rows:raise ValueError('GSWIN_SCW_PROFILE')
 return list(choices)+[s for s in rows if s not in choices],len(a),files,bad
def glyph_text(s):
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
