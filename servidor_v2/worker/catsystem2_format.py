"""CatSystem2 KIF/CST reader and native message-only overlay builder.
Implements documented binary formats; never extracts keys or assets to disk.
References: TriggersTools.CatSystem2 wiki / KIF-Archive, CST-Scene, V_CODEs,
Mersenne-Twister. No game-specific source strings or keys embedded.
"""
from __future__ import annotations
import array
import hashlib
import re
import struct
import zlib
from pathlib import Path

MAX_SCENE = 32 << 20
MAX_ENTRIES = 100000
MASK = 0xffffffff
ALPHA = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
PATCH = "update99.int"

def bad(code):
    raise ValueError("IA_CATSYSTEM2_" + code)

def u32(data, off=0):
    return struct.unpack_from("<I", data, off)[0]

def digest(data):
    return hashlib.sha256(data).hexdigest()

def regular(path):
    if path.is_symlink() or not path.is_file():
        bad("ARCHIVO_INVALIDO")
    return path

def pe_resource(data, kind, name):
    if len(data)<256 or data[:2]!=b"MZ":
        bad("PE_INVALIDO")
    pe=u32(data,60)
    if data[pe:pe+4]!=b"PE\0\0" or struct.unpack_from("<H",data,pe+4)[0]!=0x14c:
        bad("PE_X86_INVALIDO")
    opt=pe+24
    if struct.unpack_from("<H",data,opt)[0]!=0x10b:
        bad("PE_X86_INVALIDO")
    n=struct.unpack_from("<H",data,pe+6)[0]
    sect=opt+struct.unpack_from("<H",data,pe+20)[0]
    base=u32(data,opt+112)
    def offset(rva, length):
        for i in range(n):
            _,va,sz,raw=struct.unpack_from("<IIII",data,sect+i*40+8)
            if va<=rva and rva+length<=va+sz and raw+rva-va+length<=len(data):
                return raw+rva-va
        bad("PE_RECURSO_INVALIDO")
    root=offset(base,16)
    def lookup(relative,label,want_dir):
        start=root+relative
        a,b=struct.unpack_from("<HH",data,start+12)
        if a+b>4096:bad("PE_RECURSO_INVALIDO")
        for j in range(a+b):
            key,val=struct.unpack_from("<II",data,start+16+j*8)
            if key&0x80000000:
                pos=root+(key&0x7fffffff)
                count=struct.unpack_from("<H",data,pos)[0]
                key=data[pos+2:pos+2+count*2].decode("utf-16le")
            if label is None or key==label:
                if bool(val&0x80000000)!=want_dir:bad("PE_RECURSO_INVALIDO")
                return val&0x7fffffff
        bad("PE_RECURSO_AUSENTE")
    entry=root+lookup(lookup(lookup(0,kind,True),name,True),None,False)
    rva,length=struct.unpack_from("<II",data,entry)
    if not 1<=length<=1024:bad("PE_RECURSO_INVALIDO")
    p=offset(rva,length)
    return data[p:p+length]

def mt_first(seed):
    # 1999 initializer, only state positions 0, 1 and 397 contribute to first output.
    a=[]
    for _ in range(398):
        hi=seed&0xffff0000
        seed=(69069*seed+1)&MASK
        a.append(hi|(seed>>16))
        seed=(69069*seed+1)&MASK
    y=(a[0]&0x80000000)|(a[1]&0x7fffffff)
    v=a[397]^(y>>1)^(0x9908b0df if y&1 else 0)
    v^=v>>11;v^=(v<<7)&0x9d2c5680;v^=(v<<15)&0xefc60000;v^=v>>18
    return v&MASK

def swap_words(data):
    a=array.array("I")
    if a.itemsize!=4:bad("PLATAFORMA_INVALIDA")
    a.frombytes(data);a.byteswap();return a.tobytes()

def bf_decrypt(key,data):
    from cryptography.hazmat.decrepit.ciphers.algorithms import Blowfish
    from cryptography.hazmat.primitives.ciphers import Cipher,modes
    size=len(data)&~7
    ctx=Cipher(Blowfish(key),modes.ECB()).decryptor()
    return swap_words(ctx.update(swap_words(data[:size]))+ctx.finalize())+data[size:]

def toc_seed(exe):
    raw=regular(exe).read_bytes()
    if len(raw)>64<<20:bad("PE_INVALIDO")
    key=bytes(x^0xcd for x in pe_resource(raw,"KEY_CODE","KEY"))
    code=pe_resource(raw,"V_CODE2","DATA")
    code=bf_decrypt(key,code+b"\0"*(-len(code)%8)).split(b"\0")[0]
    if not code or any(x<32 or x>126 for x in code):bad("RECURSO_KIF_INVALIDO")
    seed=MASK
    for x in code:
        seed^=x<<24
        for _ in range(8):
            seed=((seed<<1)^(0x04c11db7 if seed&0x80000000 else 0))&MASK
        seed^=MASK
    return seed

class Kif:
    def __init__(self,path,seed=None):
        self.path=regular(path);size=path.stat().st_size
        with path.open("rb") as f:
            head=f.read(8)
            if len(head)!=8 or head[:4]!=b"KIF\0":bad("KIF_INVALIDO")
            n=u32(head,4)
            if not 1<=n<=MAX_ENTRIES or 8+n*72>size:bad("KIF_INDICE_INVALIDO")
            t=f.read(n*72)
        self.index_hash=digest(head+t)
        if len(t)!=n*72:bad("KIF_INDICE_INVALIDO")
        self.key=None
        keypos=[i for i in range(n) if t[i*72:i*72+64].split(b"\0")[0]==b"__key__.dat"]
        if keypos:
            if len(keypos)!=1 or seed is None:bad("KIF_CLAVE_NO_DISPONIBLE")
            self.key=mt_first(u32(t,keypos[0]*72+68)).to_bytes(4,"little")
        self.entries={}
        for i in range(n):
            if i in keypos:continue
            row=t[i*72:(i+1)*72];name=row[:64].split(b"\0")[0]
            if self.key:
                shift=sum(mt_first((seed+i)&MASK).to_bytes(4,"little"))&255
                name=bytes(ALPHA[(51-ALPHA.index(c)-shift-j)%52] if c in ALPHA else c for j,c in enumerate(name))
                pos,length=struct.unpack("<II",bf_decrypt(self.key,struct.pack("<II",(u32(row,64)+i)&MASK,u32(row,68))))
            else:pos,length=struct.unpack_from("<II",row,64)
            low=name.lower()
            if not name or low in self.entries or pos<8+n*72 or pos+length>size:bad("KIF_ENTRADA_INVALIDA")
            self.entries[low]=(name,pos,length)
        self.scenes={k:v for k,v in self.entries.items() if k.endswith(b".cst")}
        if any(not re.fullmatch(rb"[a-z0-9_.-]{1,63}\.cst", k) for k in self.scenes):bad("KIF_NOMBRE_ESCENA_INVALIDO")
    def read(self,name):
        _,pos,length=self.entries[name]
        if not 16<=length<=MAX_SCENE:bad("ESCENA_LIMITE")
        with self.path.open("rb") as f:f.seek(pos);data=f.read(length)
        if len(data)!=length:bad("ESCENA_TRUNCADA")
        return bf_decrypt(self.key,data) if self.key else data

class Scene:
    def __init__(self,raw):
        if len(raw)<32 or raw[:8]!=b"CatScene":bad("CST_CABECERA")
        c,u=struct.unpack_from("<II",raw,8)
        if not 16<=u<=MAX_SCENE or len(raw)!=16+(c or u):bad("CST_TAMANO")
        if c:
            stream=zlib.decompressobj()
            data=stream.decompress(raw[16:],u+1)
            if not stream.eof or stream.unused_data or stream.unconsumed_tail:bad("CST_ZLIB")
        else:data=raw[16:]
        if len(data)!=u:bad("CST_TAMANO")
        length,count,o,t=struct.unpack_from("<IIII",data)
        if length!=u-16 or o!=count*8 or not o<=t<=length or (t-o)%4:bad("CST_TABLAS")
        n=(t-o)//4
        if not 1<=n<=MAX_ENTRIES:bad("CST_TABLAS")
        self.inputs=data[16:16+o]
        for j in range(count):
            span,idx=struct.unpack_from("<II",self.inputs,j*8)
            if idx>=n or idx+span>n:bad("CST_BLOQUES")
        offsets=struct.unpack_from("<"+"I"*n,data,16+o)
        end=length-t
        if offsets[0]!=0 or any(a>=b for a,b in zip(offsets,offsets[1:]+(end,))):bad("CST_OFFSETS")
        self.lines=tuple(data[16+t+a:16+t+b] for a,b in zip(offsets,offsets[1:]+(end,)))
        if any(len(line)<3 or line[0]!=1 or line[-1]!=0 or b"\0" in line[2:-1] for line in self.lines):
            bad("CST_REGISTROS")
        self.compressed=bool(c)
    def rebuild(self,replacements):
        if any(not 0<=i<len(self.lines) or self.lines[i][:2]!=b"\x01\x20" or not raw or b"\0" in raw or len(raw)>1024 for i,raw in replacements.items()):
            bad("CST_CAMBIO_INVALIDO")
        lines=tuple(line[:2]+replacements[i]+b"\0" if i in replacements else line for i,line in enumerate(self.lines))
        offsets=[];pos=0
        for line in lines:offsets.append(pos);pos+=len(line)
        o=len(self.inputs);t=o+4*len(lines)
        body=struct.pack("<IIII",t+pos,o//8,o,t)+self.inputs+struct.pack("<"+"I"*len(lines),*offsets)+b"".join(lines)
        if len(body)>MAX_SCENE:bad("CST_TAMANO")
        payload=zlib.compress(body,6) if self.compressed else body
        built=b"CatScene"+struct.pack("<II",len(payload) if self.compressed else 0,len(body))+payload
        check=Scene(built)
        if check.inputs!=self.inputs or check.lines!=lines:bad("CST_RELECTURA")
        return built

def build_kif(scenes):
    if not scenes or len(scenes)>MAX_ENTRIES:bad("PARCHE_VACIO")
    pos=8+72*len(scenes);rows=[];payload=[]
    for name,data in sorted(scenes.items()):
        if not re.fullmatch(rb"[A-Za-z0-9_.-]{1,63}\.cst",name,re.I) or pos+len(data)>0xffffffff:bad("KIF_PARCHE_INVALIDO")
        Scene(data)
        rows.append(name.ljust(64,b"\0")+struct.pack("<II",pos,len(data)))
        payload.append(data);pos+=len(data)
    return b"KIF\0"+struct.pack("<I",len(rows))+b"".join(rows+payload)

def catalog(root,exe):
    seed=toc_seed(exe)
    paths=[]
    for p in root.iterdir():
        low=p.name.lower()
        if low=="scene.int" or re.fullmatch(r"update[0-9]{2}\.int",low) and low!=PATCH:
            paths.append(p)
    if len({p.name.lower() for p in paths})!=len(paths) or not any(p.name.lower()=="scene.int" for p in paths):bad("KIF_ORIGINALES_AUSENTES")
    paths.sort(key=lambda p:(p.name.lower()!="scene.int",p.name.lower()))
    effective={};archives=[]
    for p in paths:
        a=Kif(p,seed)
        archives.append((p.name.lower(),p.stat().st_size,a.index_hash,len(a.scenes)))
        effective.update({name:a for name in a.scenes})
    if not effective:bad("ESCENAS_AUSENTES")
    # Common / opening scripts first; the remaining catalog is deterministic.
    order=sorted(effective,key=lambda name:(0 if re.match(rb"(op|intro|prologue|start)[0-9_.]",name) else 1 if re.match(rb"(com|common)[0-9_.]",name) else 2,name))
    return effective,order,archives
