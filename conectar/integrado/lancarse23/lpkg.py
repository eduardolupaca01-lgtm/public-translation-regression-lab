"""Lancarse LCAC/LCD1 and TBB1/MTBL reader and lossless table writer.
Only user-local data is read. No game content is distributed.
"""
from pathlib import Path
from dataclasses import dataclass
from hashlib import sha256
from collections import Counter
import struct,zlib,re,os,json,tempfile,unicodedata

PARTS=(8,11,16)
MAX=32*1024*1024
PINS={
"MT.exe":"4c68f93de8e0570a45f08c4318ca4f7cbbaa9ccb333778615562378797c0d1e5",
"app/data.lpkg":"21c65f60c85ef6ad4be1aac4b839bb955881068d74df84f373d49beb217c3f1c",
"app/data.lpkg.8":"9f1f9f25c5fd6745c812a4624e2dc3949f90e5eea1284112aabed6f34adc1cfd",
"app/data.lpkg.11":"40150660e6c1522c85eb8c597f9dd93557c41db67de3d673f84f3c4054b8813c",
"app/data.lpkg.16":"97f55c3fa76e05d11f55e1211c3bab21372dba26396ac017774850f05d91eff3"}
SIZES=(448574,294632,758469908,817837296,45677248,1025544,96542,32781376,2020688,506147475,6805060,454256,114651144,176307444,3536,706707386,842880,75809584,2374993096,2392382527,67623683)
def require(ok,code):
    if not ok:raise ValueError(code)
def digest(b):return sha256(b).hexdigest()
def file_digest(p):
    with open(p,"rb") as f:return __import__("hashlib").file_digest(f,"sha256").hexdigest()
def regular(p):
    try:return p.is_file() and not p.is_symlink() and not (getattr(p.stat(follow_symlinks=False),"st_file_attributes",0)&0x400)
    except OSError:return False
def dir_safe(p):
    return p.is_dir() and not p.is_symlink() and not (getattr(p.stat(follow_symlinks=False),"st_file_attributes",0)&0x400)
def u32(b,o):return struct.unpack_from("<I",b,o)[0]
def align(n):return (n+15)&~15
def pad(b):return b+b"\0"*(align(len(b))-len(b))
def inflate(b):
    require(len(b)>=8 and b[:4]==b"LCD1","LCD1_MAGIC")
    n=u32(b,4);require(0<n<=MAX,"LCD1_LIMIT")
    d=zlib.decompressobj();raw=d.decompress(b[8:],n+1)
    require(len(raw)==n and d.eof and not d.unused_data and not d.unconsumed_tail,"LCD1_LENGTH")
    return raw
def deflate(b):return b"LCD1"+struct.pack("<I",len(b))+zlib.compress(b,6)
@dataclass(frozen=True)
class Entry:
    key:int
    part:int
    offset:int
    size:int
class Index:
    def __init__(self,b,sizes):
        self.raw=inflate(b)
        require(self.raw[:4]==b"LCAC" and u32(self.raw,4)==130,"LCAC_FORMAT")
        count,n=u32(self.raw,8),u32(self.raw,12)
        require(n==len(sizes) and n<=256 and 0<count<=100000 and len(self.raw)==16+count*32,"LCAC_LENGTH")
        self.rows=[Entry(*r) for r in struct.iter_unpack("<QQQQ",self.raw[16:])]
        require(len({r.key for r in self.rows})==count and list(r.key&0xffffffff for r in self.rows)==sorted(r.key&0xffffffff for r in self.rows),"LCAC_KEYS")
        for r in self.rows:require(r.part<n and r.size>0 and r.offset+r.size<=sizes[r.part],"LCAC_RANGE")
        for p in range(n):
            rr=self.part(p);require(all(a.offset+a.size<=b.offset for a,b in zip(rr,rr[1:])),"LCAC_OVERLAP")
    def part(self,p):return sorted((r for r in self.rows if r.part==p),key=lambda r:r.offset)
    def write(self,updated):
        return deflate(self.raw[:16]+b"".join(struct.pack("<QQQQ",r.key,r.part,*updated.get(r.key,(r.offset,r.size))) for r in self.rows))
class MessageTable:
    def __init__(self,b):
        require(b[:4]==b"MTBL" and u32(b,4)==16,"MTBL_HEADER")
        size,n=u32(b,8),u32(b,12)
        require(0<n<=100000 and size==len(b)-16 and (n+1)*4<=size,"MTBL_SIZE")
        self.base=u32(b,16);self.offsets=struct.unpack_from("<"+"I"*n,b,20)
        self.raw=b;self.head=b[16:16+align(4*(n+1))]
        ptr=sorted(set(x for x in self.offsets if x))
        require(all(x%16==0 and align(4*(n+1))<=x<size for x in ptr),"MTBL_POINTER")
        self.values={};self.blocks={}
        for x,y in zip(ptr,(*ptr[1:],size)):
            block=b[16+x:16+y];self.blocks[x]=block
            s=block.decode("utf-16le");a=s.split("\0",1)
            require(len(a)==2 and not a[1].strip("\0"),"MTBL_STRING_PADDING")
            self.values[x]=a[0]
        # Empty prefix/gaps are preserved verbatim; offset aliases are retained.
        self.prefix=b[16+len(self.head):16+(ptr[0] if ptr else size)]
    def write(self,func):
        payload=bytearray(self.head+self.prefix);mapped={};changes=0
        for off,s in self.values.items():
            mapped[off]=len(payload);t=func(s)
            if t==s:payload.extend(self.blocks[off])
            else:
                require("\0" not in t,"MTBL_NUL");payload.extend(pad(t.encode("utf-16le")+b"\0\0"));changes+=1
        if not changes:return self.raw,0
        for i,off in enumerate(self.offsets):struct.pack_into("<I",payload,4+4*i,mapped.get(off,0))
        return b"MTBL"+struct.pack("<III",16,len(payload),len(self.offsets))+payload,changes
class TableBundle:
    def __init__(self,b):
        require(b[:4]==b"TBB1" and u32(b,4)==16 and u32(b,12)==len(b),"TBB1_HEADER")
        n=u32(b,8);require(0<n<=4096 and 16+n*4<=len(b),"TBB1_COUNT")
        self.raw=b;self.offsets=struct.unpack_from("<"+"I"*n,b,16)
        require(all(x%16==0 and align(16+4*n)<=x<len(b) for x in self.offsets) and sorted(set(self.offsets))==list(self.offsets),"TBB1_POINTER")
        self.head=b[:self.offsets[0]];self.tables=[]
        for x,y in zip(self.offsets,(*self.offsets[1:],len(b))):
            table=b[x:y]
            require(table[:4] in (b"MTBL",b"TBL1") and len(table)>=16 and u32(table,4)==16 and align(16+u32(table,8))==len(table),"TBB1_SUBTABLE")
            self.tables.append(MessageTable(table) if table[:4]==b"MTBL" else table)
    def write(self,func):
        b=bytearray(self.head);num=0
        for i,t in enumerate(self.tables):
            struct.pack_into("<I",b,16+i*4,len(b))
            if isinstance(t,MessageTable):
                tb,n=t.write(func if english(t) else lambda s:s);num+=n
            else:tb=t
            b.extend(tb)
        if not num:return self.raw,0
        struct.pack_into("<I",b,12,len(b));return bytes(b),num

# PUA controls and parameters are opaque, and original syntax must not change.
CONTROL=re.compile(r"([\ue000-\uf8ff][\x01-\x1f]*|[\x01-\x1f]+|\{[^{}\r\n]{1,80}\}|%[0-9]*\$?[+#0\- ]*(?:[0-9]+)?(?:\.[0-9]+)?[hlLzjt]*[diuoxXfFeEgGaAcspn%]|<[^<>\r\n]{1,100}>)")
def lang(s):
    if any(0x3040<=ord(c)<=0x30ff or 0x3400<=ord(c)<=0x9fff for c in s):return "cjk"
    return "en" if any(c.isascii() and c.isalpha() for c in s) else "other"
def english(t):
    cnt=Counter(lang(s) for s in t.values.values());return cnt["en"]>3*cnt["cjk"] and cnt["en"]>0
def candidate(s):
    return lang(s)=="en" and len(s)<=3500 and not re.fullmatch(r"[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+|[A-Fa-f0-9]{24,}|[A-Z]{1,3}|[A-Za-z]+[0-9]+",s) and not re.search(r"\.(?:dds|png|lua|wav|fbx|exe|tpc|csv)\b",s,re.I)
def render(s,unicode_mode):
    if unicode_mode:return unicodedata.normalize("NFC",s)
    # Safe profile before the native bitmap glyph repertoire has been tested.
    s=unicodedata.normalize("NFD",s)
    s="".join(c for c in s if not unicodedata.combining(c))
    return s.translate(str.maketrans({"¿":"?","¡":"!","“":'"',"”":'"',"‘":"'","’":"'","…":"...","–":"-","—":"-","«":'"',"»":'"'}))
def transform(s,lookup,unicode_mode=False):
    if not candidate(s):return s
    p=CONTROL.split(s);changed=False
    for i in range(0,len(p),2):
        src=p[i].strip()
        if not candidate(src):continue
        d=lookup(src)
        if not d:continue
        d=render(d,unicode_mode)
        if not d or CONTROL.search(d) or "\0" in d or len(d)>max(64,len(src)*4):continue
        if not unicode_mode and any(ord(c)>127 for c in d):continue
        a=len(p[i])-len(p[i].lstrip());z=len(p[i].rstrip());p[i]=p[i][:a]+d+p[i][z:];changed|=d!=src
    result="".join(p)
    return result if changed and CONTROL.findall(s)==CONTROL.findall(result) else s
class Game:
    def __init__(self,root,verify=True):
        self.root=Path(root);self.app=self.root/"app"
        require(dir_safe(self.root) and dir_safe(self.app),"PROFILE_DIR")
        for n,h in PINS.items():
            p=self.root/n;require(regular(p) and (not verify or file_digest(p)==h),"PROFILE_HASH_"+p.name)
        sizes=[]
        for i,s in enumerate(SIZES):
            p=self.app/f"data.lpkg.{i}";require(regular(p) and (not verify or p.stat().st_size==s),"PROFILE_PART_"+str(i));sizes.append(p.stat().st_size)
        self.index=Index((self.app/"data.lpkg").read_bytes(),sizes)
        self.bundles={};self.opaque=Counter()
        for p in PARTS:
            raw=(self.app/f"data.lpkg.{p}").read_bytes()
            for r in self.index.part(p):
                resource=raw[r.offset:r.offset+r.size]
                try:self.bundles[r.key]=TableBundle(resource)
                except (ValueError,struct.error,UnicodeError) as e:self.opaque[str(e)]+=1
    def texts(self):
        for k,b in self.bundles.items():
            for i,t in enumerate(b.tables):
                if isinstance(t,MessageTable) and english(t):
                    for o,s in t.values.items():
                        if candidate(s):yield (k,i,o,s)
    def prepare(self,lookup,unicode_mode=False):
        updated={};output={};count=0
        for p in PARTS:
            name=f"app/data.lpkg.{p}";old=(self.root/name).read_bytes();new=bytearray();offset=0
            for r in self.index.part(p):
                new.extend(old[offset:r.offset]);start=len(new)
                payload,n=self.bundles[r.key].write(lambda s:transform(s,lookup,unicode_mode)) if r.key in self.bundles else (old[r.offset:r.offset+r.size],0)
                new.extend(payload);updated[r.key]=(start,len(payload));count+=n;offset=r.offset+r.size
            new.extend(old[offset:])
            if new!=old:output[name]=bytes(new)
        if output:output["app/data.lpkg"]=self.index.write(updated)
        return output,count
def atomic(p,b):
    fd,n=tempfile.mkstemp(prefix=".ia-lancarse-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.replace(n,p)
    finally:
        if os.path.exists(n):os.unlink(n)
