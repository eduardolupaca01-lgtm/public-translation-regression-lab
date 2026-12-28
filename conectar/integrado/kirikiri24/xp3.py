"""Read-only inventory of an ordinary XP3 file. Does not decode protected entries."""
from pathlib import Path
import struct,zlib,collections
MAGIC=b'XP3\r\n \n\x1a\x8bg\x01'
MAX_INDEX=64<<20
MAX_SCRIPT=16<<20

def checked(ok):
 if not ok:raise ValueError('XP3_INVALID')
def u64(b,at):
 checked(at>=0 and at+8<=len(b));return struct.unpack_from('<Q',b,at)[0]
def exact(f,n):
 checked(0<=n<=MAX_INDEX)
 b=f.read(n);checked(len(b)==n);return b
def inflated(b,n):
 checked(n<=MAX_INDEX)
 d=zlib.decompressobj()
 try:out=d.decompress(b,n+1)
 except zlib.error:raise ValueError('XP3_INVALID_ZLIB') from None
 checked(len(out)==n and d.eof and not d.unused_data and not d.unconsumed_tail);return out
def chunks(data):
 p=0
 while p<len(data):
  checked(len(data)-p>=12)
  kind=data[p:p+4];n=u64(data,p+4);p+=12;checked(n<=len(data)-p)
  yield kind,data[p:p+n];p+=n

def index(path):
 size=path.stat().st_size
 with path.open('rb') as f:
  checked(exact(f,11)==MAGIC)
  offset=u64(exact(f,8),0)
  seen=set();out=bytearray()
  while True:
   checked(19<=offset<size and offset not in seen and len(seen)<64);seen.add(offset);f.seek(offset)
   flags=exact(f,1)[0];checked(flags&0x7f in (0,1))
   n=u64(exact(f,8),0)
   if flags&1:
    raw=u64(exact(f,8),0);data=inflated(exact(f,n),raw)
   else:data=exact(f,n)
   checked(len(out)+len(data)<=MAX_INDEX);out.extend(data)
   if not flags&128:break
   offset=u64(exact(f,8),0)
  result=[];unknown=collections.Counter()
  for kind,b in chunks(bytes(out)):
   if kind!=b'File':unknown[kind.hex()]+=1;continue
   fields={}
   for k,v in chunks(b):
    checked(k not in fields);fields[k]=v
   if b'info' not in fields or b'segm' not in fields:
    unknown['missing fields']+=1;continue
   info=fields[b'info'];checked(len(info)>=22)
   flags,raw,packed,n=struct.unpack_from('<IQQH',info)
   checked(n<=4096 and len(info)>=22+n*2)
   name=info[22:22+2*n].decode('utf-16le','replace')
   seg=fields[b'segm'];checked(len(seg)%28==0)
   segs=list(struct.iter_unpack('<IQQQ',seg))
   checked(all(p<=size and z<=size-p for fl,p,r,z in segs) and sum(s[2] for s in segs)==raw and sum(s[3] for s in segs)==packed)
   adlr=fields.get(b'adlr',b'')
   result.append((name,flags,raw,packed,segs,adlr,tuple(k.hex() for k in fields if k not in (b'info',b'segm',b'adlr',b'time'))))
 return result,unknown

def script(path,rec,allow_plain_flag=False):
 name,flags,raw,packed,segs,adlr,other=rec
 marked=flags==0x80000000
 if (flags!=0 and not (allow_plain_flag and marked and name.lower().endswith(('.ks','.tjs')))) or other or raw>MAX_SCRIPT or len(adlr)!=4:raise ValueError('PROTECTED_OR_UNKNOWN')
 out=bytearray()
 with path.open('rb') as f:
  for fl,p,r,z in segs:
   checked(fl in (0,1) and r<=MAX_SCRIPT and z<=MAX_SCRIPT and len(out)+r<=MAX_SCRIPT)
   checked(fl==1 or r==z)
   f.seek(p);b=exact(f,z);out.extend(inflated(b,r) if fl else b)
 checked(len(out)==raw and zlib.adler32(out)&0xffffffff==int.from_bytes(adlr,'little'))
 if marked:
  # Some archives mark every entry yet store ordinary, checksum-valid
  # UTF-16 scripts. This is read-only anticipation/feature detection, not
  # decryption or permission to write a patch. Reject binary/garbled data.
  if not out.startswith((b'\xff\xfe',b'\xfe\xff')):raise ValueError('PROTECTED_OR_UNKNOWN')
  try:t=bytes(out).decode('utf-16','strict')
  except UnicodeError:raise ValueError('PROTECTED_OR_UNKNOWN') from None
  if not t.strip() or any(ord(c)<32 and c not in '\r\n\t' for c in t):raise ValueError('PROTECTED_OR_UNKNOWN')
 return bytes(out)

def safe_name(name):
 p=Path(name)
 return bool(name) and len(name)<=240 and name==p.name and not any(c in name for c in '/\\:<>|?*\x00') and name not in ('.','..')

def write_patch(path,entries):
 """Write a new, unsigned standard XP3 patch. Flat unique names only."""
 if not entries or len(entries)>100000:raise ValueError("PATCH_ENTRIES")
 names=set();records=[]
 def chunk(k,b):return k+struct.pack('<Q',len(b))+b
 with Path(path).open('xb') as f:
  f.write(MAGIC+struct.pack('<Q',0))
  for name,data in entries:
   if not safe_name(name) or name.casefold() in names or not isinstance(data,bytes) or len(data)>MAX_SCRIPT:raise ValueError("PATCH_NAME_OR_SIZE")
   names.add(name.casefold());offset=f.tell();f.write(data)
   nb=name.encode('utf-16le')
   info=struct.pack('<IQQH',0,len(data),len(data),len(nb)//2)+nb
   seg=struct.pack('<IQQQ',0,offset,len(data),len(data))
   adler=struct.pack('<I',zlib.adler32(data)&0xffffffff)
   records.append(chunk(b'File',chunk(b'info',info)+chunk(b'segm',seg)+chunk(b'adlr',adler)))
  offset=f.tell();raw=b''.join(records)
  if len(raw)>MAX_INDEX:raise ValueError("PATCH_INDEX_LIMIT")
  f.write(b'\0'+struct.pack('<Q',len(raw))+raw)
  f.seek(11);f.write(struct.pack('<Q',offset))
 rows,unknown=index(Path(path))
 if unknown or len(rows)!=len(entries):raise ValueError("PATCH_VERIFY")
 for row,expected in zip(rows,entries):
  if row[0]!=expected[0] or script(Path(path),row)!=expected[1]:raise ValueError("PATCH_VERIFY")

