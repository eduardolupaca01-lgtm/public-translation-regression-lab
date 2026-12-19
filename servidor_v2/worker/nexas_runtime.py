"""NeXAS 1.05 PAC/type-3 and BIN adapter. Offline, read-only input; explicit output.
No game assets, executable patches, injection, or network requests are included.
"""
from __future__ import annotations
import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import heapq
import json
import os
from pathlib import Path
import re
import sqlite3
import struct
import sys
import tempfile
import unicodedata
import zlib

PROFILE = "nexas-1.05-pac3-bin-v1"
EXE_SHA = "5cbc0f205cb66ae09df2d2249e1e22b8d497c44026f91fa662d262cdbed4f35d"
SCRIPT_SHA = "8b78dc894b271991a16f32e64d22c9f3d613a351dd922f4c3a4b0d81aa80a5f8"
CONFIG_SHA = "254fc008e0ac88196a0d342077039b84a27172ff318e12fc6b0d4bea9c94778e"
MAX_ENTRY = 32 << 20
MAX_TOTAL = 128 << 20
MAX_PAC = 64 << 20
ENTRY = struct.Struct("<64sIII")
VOICE = re.compile(r"@v[A-Z]{0,3}[0-9]{8}(?=\s|@|$)")
MARKER = re.compile(r"@v[A-Z]{0,3}[0-9]{8}(?=\s|@|$)|@s[0-9]{4}(?![0-9])|@i[0-9]{2}(?![0-9])|@w[0-9]{4}(?![0-9])|@[nake](?![A-Za-z0-9_])")
# Only known plaintext formats are accepted, no blind string matching.
# Other tags, path-like strings and unknown fields stay unchanged.
LATIN = re.compile(r"[A-Za-z]")
RESOURCE = re.compile(r"(?i)(?:\.(?:bin|dat|bmp|png|spm|wav|ogg|mpg|pac|txt|jpg)(?:\s|$)|[\\/]|^[#*])")
def fail(code): raise ValueError("IA_NEXAS_" + code)
def sha(data): return hashlib.sha256(data).hexdigest()
def get_file(path, limit=MAX_PAC):
    path=Path(path)
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=limit: fail("ARCHIVO")
    return path.read_bytes()

class Bits:
    def __init__(self,data): self.data=data; self.pos=0
    def take(self,n=1):
        if self.pos+n>8*len(self.data): fail("HUFFMAN_TRUNCADO")
        value=0
        for _ in range(n):
            value=(value<<1)|((self.data[self.pos//8]>>(7-self.pos%8))&1)
            self.pos+=1
        return value

def huff_decode(encoded,size):
    if not encoded or not 0<size<=ENTRY.size*10000: fail("INDICE_TAMANO")
    bits=Bits(bytes(x^255 for x in encoded))
    leaves=set();nodes=0
    def tree(depth=0):
        nonlocal nodes
        nodes+=1
        if depth>255 or nodes>511: fail("HUFFMAN_ARBOL")
        if bits.take(): return (tree(depth+1),tree(depth+1))
        sym=bits.take(8)
        if sym in leaves: fail("HUFFMAN_DUPLICADO")
        leaves.add(sym);return sym
    root=tree()
    data=bytearray()
    for _ in range(size):
        node=root
        while isinstance(node,tuple): node=node[bits.take()]
        data.append(node)
    if 8*len(bits.data)-bits.pos>7: fail("HUFFMAN_RESTOS")
    return bytes(data)

def huff_encode(data):
    if not data: fail("INDICE_VACIO")
    q=[];seq=0
    for symbol,f in sorted(Counter(data).items()):
        heapq.heappush(q,(f,seq,symbol));seq+=1
    while len(q)>1:
        f,_,a=heapq.heappop(q);g,_,b=heapq.heappop(q)
        heapq.heappush(q,(f+g,seq,(a,b)));seq+=1
    tree=q[0][2];codes={};parts=[]
    def walk(node,prefix=""):
        if isinstance(node,tuple):
            parts.append("1");walk(node[0],prefix+"0");walk(node[1],prefix+"1")
        else:
            parts.append("0"+format(node,"08b"));codes[node]=prefix
    walk(tree)
    parts.extend(codes[x] for x in data)
    s="".join(parts);s+="0"*((-len(s))%8)
    return bytes(int(s[i:i+8],2)^255 for i in range(0,len(s),8))

@dataclass(frozen=True)
class Entry:
    name: str
    name_field: bytes
    raw: bytes
    stored: bytes

def unpack_pac(data):
    if not 16<=len(data)<=MAX_PAC or data[:4]!=b"PAC\0": fail("PAC_CABECERA")
    count,method=struct.unpack_from("<II",data,4)
    if method!=3 or not 1<=count<=10000: fail("PAC_PERFIL")
    index_size=struct.unpack_from("<I",data,len(data)-4)[0]
    index_start=len(data)-4-index_size
    if not 12<=index_start<len(data)-4: fail("PAC_INDICE")
    index=huff_decode(data[index_start:-4],count*ENTRY.size)
    out=[];seen=set();ranges=[];total=0
    for namefield,offset,raw_size,packed_size in ENTRY.iter_unpack(index):
        if b"\0" not in namefield: fail("PAC_NOMBRE")
        name=namefield.split(b"\0",1)[0].decode("cp932","strict")
        if not name or name.casefold() in seen or any(x in name for x in ("/","\\",":")) or name in (".",".."): fail("PAC_NOMBRE")
        seen.add(name.casefold())
        if not (12<=offset<=index_start and 0<=packed_size<=index_start-offset and 0<=raw_size<=MAX_ENTRY): fail("PAC_RANGO")
        total+=raw_size
        if total>MAX_TOTAL: fail("PAC_LIMITE")
        ranges.append((offset,offset+packed_size))
        stored=data[offset:offset+packed_size]
        if raw_size==packed_size: raw=stored
        else:
            d=zlib.decompressobj()
            raw=d.decompress(stored,raw_size+1)
            if len(raw)!=raw_size or not d.eof or d.unused_data or d.unconsumed_tail: fail("PAC_ZLIB")
        out.append(Entry(name,namefield,raw,stored))
    ranges.sort()
    if any(a[1]>b[0] for a,b in zip(ranges,ranges[1:])): fail("PAC_SOLAPADO")
    return out

def pack_pac(entries, changes=None):
    """Preserve original packed bytes for all unchanged entries."""
    changes=changes or {}
    if not entries or not set(changes)<=set(e.name for e in entries): fail("PAC_CAMBIOS")
    payload=bytearray(b"PAC\0"+struct.pack("<II",len(entries),3));index=bytearray()
    for e in entries:
        raw=changes.get(e.name,e.raw)
        if len(raw)>MAX_ENTRY: fail("PAC_LIMITE")
        if raw==e.raw: stored=e.stored
        else:
            stored=zlib.compress(raw,9)
            if len(stored)==len(raw): stored=raw
        index.extend(ENTRY.pack(e.name_field,len(payload),len(raw),len(stored)))
        payload.extend(stored)
    enc=huff_encode(index)
    payload.extend(enc);payload.extend(struct.pack("<I",len(enc)))
    if len(payload)>MAX_PAC: fail("PAC_LIMITE")
    return bytes(payload)

@dataclass(frozen=True)
class Bin:
    prefix: bytes
    strings: tuple[bytes,...]
    suffix: bytes
    commands: int

def parse_bin(data):
    if len(data)<8: fail("BIN_CORTO")
    commands=struct.unpack_from("<I",data)[0]
    offset=4+8*commands
    if offset>len(data)-4: fail("BIN_INSTRUCCIONES")
    count=struct.unpack_from("<I",data,offset)[0];start=offset+4
    if count>min(200000,len(data)-start): fail("BIN_CANTIDAD")
    pos=start;strings=[]
    for _ in range(count):
        end=data.find(b"\0",pos)
        if end<pos: fail("BIN_CADENA")
        s=data[pos:end];s.decode("cp932","strict")
        strings.append(s);pos=end+1
    if len(data)-pos<4: fail("BIN_COLA")
    return Bin(data[:start],tuple(strings),data[pos:],commands)

def build_bin(script, replacements=None):
    replacements=replacements or {}
    if any(not isinstance(i,int) or not 0<=i<len(script.strings) or b"\0" in v for i,v in replacements.items()): fail("BIN_REEMPLAZO")
    for v in replacements.values():v.decode("cp932","strict")
    return script.prefix+b"".join(replacements.get(i,s)+b"\0" for i,s in enumerate(script.strings))+script.suffix

def split_text(raw, choice=False):
    """Return alternating protected tags/whitespace and translatable text, or None."""
    try:s=raw.decode("cp932","strict")
    except UnicodeError:return None
    if not s or len(s)>2048 or any(ord(x)<32 for x in s):return None
    if not (VOICE.match(s) or s.startswith(" ") or choice):return None
    parts=[];pos=0
    for m in MARKER.finditer(s):
        if m.start()>pos:parts.append((False,s[pos:m.start()]))
        parts.append((True,m.group()));pos=m.end()
    if pos<len(s):parts.append((False,s[pos:]))
    out=[]
    for protected,part in parts:
        if protected:out.append((True,part));continue
        if "@" in part or "%" in part or RESOURCE.search(part.strip()):return None
        a=len(part)-len(part.lstrip());z=len(part.rstrip())
        if z<=a:out.append((True,part));continue
        if a:out.append((True,part[:a]))
        body=part[a:z]
        if not LATIN.search(body):out.append((True,body))
        else:out.append((False,body))
        if z<len(part):out.append((True,part[z:]))
    return tuple(out) if any(not x[0] for x in out) else None

def display(text):
    if not isinstance(text,str) or not text.strip():return None
    text=text.translate(str.maketrans({"¿":"","¡":"","‘":"'","’":"'","“":'"',"”":'"',"«":'"',"»":'"',"…":"...","–":"-","—":"-","\u00a0":" "}))
    text="".join(c for c in unicodedata.normalize("NFKD",text) if not unicodedata.combining(c))
    if not LATIN.search(text) or any(ord(c)<32 or ord(c)>126 for c in text) or any(c in text for c in ("@","%","\\","\x00")):return None
    return text

def render(parts,translations):
    values=[]
    for protected,s in parts:
        if protected:values.append(s);continue
        t=display(translations.get(s))
        if t is None:return None
        values.append(t)
    result="".join(values).encode("cp932","strict")
    if len(result)>4096:return None
    return result

def eligible(entry,script):
    # Prologue labels identified from the verified edition, not generalized to other games.
    for i,raw in enumerate(script.strings):
        choice=entry.name.casefold()=="act_a_op.bin" and i in (2,3) and raw in (b"Yes",b"No")
        parts=split_text(raw,choice)
        if parts is not None:yield i,parts

def scan(entries):
    stats=Counter();catalog={}
    for e in entries:
        if not e.name.lower().endswith(".bin"):continue
        script=parse_bin(e.raw)
        if build_bin(script)!=e.raw:fail("BIN_ROUNDTRIP")
        stats["bin_files"]+=1;stats["instructions"]+=script.commands;stats["string_slots"]+=len(script.strings)
        rows=dict(eligible(e,script));stats["eligible_slots"]+=len(rows)
        stats["voiced_slots"]+=sum(1 for i in rows if script.strings[i].startswith(b"@v"))
        stats["explicit_choice_slots"]+=sum(1 for i in rows if e.name.casefold()=="act_a_op.bin" and i in (2,3))
        catalog[e.name]=(script,rows)
    unique={s for _,rows in catalog.values() for ps in rows.values() for prot,s in ps if not prot}
    stats["unique_segments"]=len(unique)
    return dict(stats),catalog

class Memory:
    def __init__(self,path,fingerprint):
        self.path=Path(path)
        if self.path.is_symlink() or (self.path.exists() and not self.path.is_file()):fail("CACHE_RUTA")
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.path,timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS translations (fingerprint TEXT, source TEXT, translated TEXT, PRIMARY KEY(fingerprint,source))")
        self.fp=fingerprint
    def get(self,s):
        r=self.db.execute("SELECT translated FROM translations WHERE fingerprint=? AND source=?",(self.fp,s)).fetchone()
        return r[0] if r and display(r[0]) is not None else None
    def put_many(self,rows):
        self.db.executemany("INSERT OR REPLACE INTO translations VALUES(?,?,?)",((self.fp,s,t) for s,t in rows))
        self.db.commit()
    def close(self):self.db.close()

def order_catalog(catalog):
    return sorted(catalog,key=lambda x:(0 if x.casefold()=="act_a_op.bin" else 1 if x.casefold().startswith("act_") else 2,x.casefold()))

def translate_catalog(entries,catalog,model,memory,quality,limit=0,progress=None):
    all_sources=dict.fromkeys(s for name in order_catalog(catalog) for parts in catalog[name][1].values() for protected,s in parts if not protected)
    selected=list(all_sources)[:limit or None];mapped={};cached=0;rejected=0
    misses=[]
    for source in selected:
        t=memory.get(source)
        if t is not None and not quality("en",source,t):mapped[source]=t;cached+=1
        else:misses.append(source)
    for start in range(0,len(misses),6):
        batch=misses[start:start+6]
        out=model.translate_many("en",batch)
        if len(out)!=len(batch):fail("OPUS_RESPUESTA")
        kept=[]
        for source,t in zip(batch,out):
            if t is None or display(t) is None or quality("en",source,t):rejected+=1;continue
            kept.append((source,t));mapped[source]=t
        memory.put_many(kept)
        if progress:progress(min(start+len(batch),len(misses)),len(misses))
    replacements={};slots=0
    for name,(script,rows) in catalog.items():
        edits={}
        for i,parts in rows.items():
            value=render(parts,mapped)
            if value is not None and value!=script.strings[i]:edits[i]=value
        if edits:
            new=build_bin(script,edits)
            check=parse_bin(new)
            if check.prefix!=script.prefix or check.suffix!=script.suffix or len(check.strings)!=len(script.strings):fail("BIN_INTEGRIDAD")
            if any(new_s!=edits.get(i,old_s) for i,(old_s,new_s) in enumerate(zip(script.strings,check.strings))):fail("BIN_INTEGRIDAD")
            replacements[name]=new;slots+=len(edits)
    result=pack_pac(entries,replacements)
    checked=unpack_pac(result)
    if [(x.name,x.raw) for x in checked]!=[(e.name,replacements.get(e.name,e.raw)) for e in entries]:fail("PAC_INTEGRIDAD")
    return result,{"requested_segments":len(selected),"cache_hits":cached,"accepted_segments":len(mapped),"rejected_segments":rejected,"translated_slots":slots,"changed_entries":len(replacements)}

def atomic_new(path,data):
    path=Path(path)
    if path.exists() or path.is_symlink():fail("SALIDA_EXISTE")
    if not path.parent.is_dir() or path.parent.is_symlink():fail("SALIDA_RUTA")
    fd,temp=tempfile.mkstemp(prefix=".nexas-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as out:out.write(data);out.flush();os.fsync(out.fileno())
        # Exclusive destination: never use os.replace against game resources.
        os.link(temp,path)
    finally:
        os.unlink(temp)

def verified_inputs(args):
    exe=get_file(args.exe,16<<20);raw=get_file(args.script);cfg=get_file(args.config)
    if (sha(exe),sha(raw),sha(cfg))!=(EXE_SHA,SCRIPT_SHA,CONFIG_SHA):fail("PERFIL_NO_VERIFICADO")
    if b"NeXAS Ver.1.05" not in exe or exe[:2]!=b"MZ":fail("EJECUTABLE")
    entries=unpack_pac(raw);config=unpack_pac(cfg)
    if len(entries)!=27 or len(config)!=19:fail("PERFIL_INDICE")
    return entries,{"profile":PROFILE,"exe_sha256":sha(exe),"script_sha256":sha(raw),"config_sha256":sha(cfg),"pac_entries":len(entries),"config_entries":len(config)}

def main(argv=None, provider=None):
    p=argparse.ArgumentParser(description="NeXAS IA PC: perfil 1.05, salida PAC independiente.")
    p.add_argument("mode",choices=["inspect","build"])
    p.add_argument("--exe",type=Path,required=True);p.add_argument("--script",type=Path,required=True);p.add_argument("--config",type=Path,required=True)
    p.add_argument("--worker-dir",type=Path);p.add_argument("--engine",type=Path);p.add_argument("--cache",type=Path);p.add_argument("--output",type=Path)
    p.add_argument("--limit",type=int,default=0,help="Limita segmentos para una prueba; cero = todos.")
    args=p.parse_args(argv)
    if args.limit<0:fail("LIMITE")
    entries,report=verified_inputs(args);stats,catalog=scan(entries);report.update(stats)
    if args.mode=="build":
        if any(x is None for x in (args.engine,args.cache,args.output)) or (provider is None and args.worker_dir is None):p.error("build requiere --worker-dir, --engine, --cache y --output")
        if args.output.exists() or args.output.is_symlink():fail("SALIDA_EXISTE")
        if args.output.resolve() in (args.exe.resolve(),args.script.resolve(),args.config.resolve(),args.cache.resolve()):fail("SALIDA_RUTA")
        if args.cache.resolve() in (args.exe.resolve(),args.script.resolve(),args.config.resolve()):fail("CACHE_RUTA")
        if provider is None:
            sys.path.insert(0,str(args.worker_dir.resolve()))
            from IATraductora import NeuralOPUS,native_quality_reason
        else:
            NeuralOPUS,native_quality_reason=provider
        files=[args.engine/"models"/"opus_en_es"/name for name in ("model.bin","config.json","source.spm","target.spm")]
        fp=sha((PROFILE+"|"+"|".join(sha(get_file(f,512<<20)) for f in files)).encode())
        model=NeuralOPUS(args.engine,pilot_threads=2);memory=Memory(args.cache,fp)
        try:result,run=translate_catalog(entries,catalog,model,memory,native_quality_reason,args.limit)
        finally:memory.close()
        if not run["translated_slots"]:fail("SIN_TRADUCCION")
        atomic_new(args.output,result)
        report.update(run);report["output_sha256"]=sha(result);report["output_bytes"]=len(result)
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__":
    try:main()
    except (ValueError,OSError,RuntimeError,zlib.error,sqlite3.Error) as e:
        print(str(e),file=sys.stderr);sys.exit(1)
