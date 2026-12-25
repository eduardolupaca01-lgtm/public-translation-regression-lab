"""Independent Chime CFSI / GNU MO laboratory reader, no game execution.

Only a diagnostic or a catalogue-only candidate is written, in a caller's
private staging directory. No automatic installation or archive modification.
"""
from __future__ import annotations
import argparse
import collections
import dataclasses
import gettext
import gzip
import hashlib
import io
import json
import os
import re
import struct
from pathlib import Path, PurePosixPath

MAX_ENTRIES = 200_000
MAX_INDEX = 64 << 20
MAX_MO = 64 << 20
MAX_MESSAGES = 500_000
ALIGN = 16

class FormatError(ValueError):
    pass

def require(ok, code):
    if not ok:
        raise FormatError(code)

def align(n):
    return (n+15)&~15

def checked_path(s):
    require(isinstance(s,str) and s and len(s)<=255*2 and s.isascii(), "CFSI_PATH")
    require(not re.search(r'[\x00-\x1f\x7f\\:]', s) and not s.startswith("/") and
            all(p not in ("", ".", "..") for p in s.split("/")), "CFSI_PATH")
    return s

@dataclasses.dataclass(frozen=True)
class Entry:
    path: str
    offset: int
    size: int

class CFSI:
    def __init__(self, filename):
        self.filename=Path(filename)
        self.entries={}
        require(self.filename.is_file() and not self.filename.is_symlink(), "CFSI_NOT_FILE")
        self.size=self.filename.stat().st_size
        with self.filename.open("rb") as f:
            def take(n):
                require(f.tell()+n <= min(self.size,MAX_INDEX), "CFSI_INDEX_LIMIT")
                b=f.read(n)
                require(len(b)==n, "CFSI_INDEX_TRUNCATED")
                return b
            def count():
                n=take(1)[0]
                return struct.unpack("<H",take(2))[0] if n==252 else n
            def name():
                try:return take(take(1)[0]).decode("ascii")
                except UnicodeDecodeError as e: raise FormatError("CFSI_ASCII") from e
            self.folders=count()
            require(0<self.folders<=MAX_ENTRIES, "CFSI_FOLDER_COUNT")
            raw=[]
            unique=set()
            for _ in range(self.folders):
                folder=name()
                require(not folder or folder.endswith("/"), "CFSI_FOLDER_SEPARATOR")
                for _ in range(count()):
                    leaf=name()
                    require("/" not in leaf, "CFSI_LEAF")
                    path=checked_path(folder+leaf)
                    require(path.casefold() not in unique, "CFSI_DUPLICATE")
                    unique.add(path.casefold())
                    units,size=struct.unpack("<II",take(8))
                    raw.append((path,units*ALIGN,size))
                    require(len(raw)<=MAX_ENTRIES, "CFSI_ENTRY_LIMIT")
            self.index_end=f.tell()
        self.data_base=align(self.index_end)
        require(self.data_base<=self.size and raw, "CFSI_DATA_BASE")
        spans=[]
        for path,offset,size in raw:
            start=self.data_base+offset
            require(start<=self.size and size<=self.size-start, "CFSI_ENTRY_BOUNDS")
            self.entries[path]=Entry(path,start,size)
            if size:spans.append((start,start+size))
        spans.sort()
        require(all(a[1]<=b[0] for a,b in zip(spans,spans[1:])), "CFSI_OVERLAP")

    def read(self,path,limit=MAX_MO):
        entry=self.entries.get(path)
        require(entry is not None, "CFSI_ENTRY_MISSING")
        require(entry.size<=limit, "CFSI_ENTRY_LIMIT")
        with self.filename.open("rb") as f:
            f.seek(entry.offset)
            data=f.read(entry.size)
        require(len(data)==entry.size, "CFSI_ENTRY_TRUNCATED")
        return data

@dataclasses.dataclass
class MO:
    endian: str
    rows: list[tuple[bytes,bytes]]
    hash_bytes: bytes

    @classmethod
    def parse(cls,blob):
        require(28<=len(blob)<=MAX_MO, "MO_SIZE")
        blob=bytes(blob)
        endian={b"\xde\x12\x04\x95":"<",b"\x95\x04\x12\xde":">"}.get(blob[:4])
        require(endian is not None, "MO_MAGIC")
        _,rev,n,ko,vo,hn,ho=struct.unpack_from(endian+"7I",blob)
        require(rev==0 and 0<n<=MAX_MESSAGES, "MO_PROFILE")
        require(ko>=28 and vo>=28 and ko+8*n<=len(blob) and vo+8*n<=len(blob), "MO_TABLE_BOUNDS")
        require(ko+8*n<=vo or vo+8*n<=ko, "MO_TABLE_OVERLAP")
        if hn:
            require(ho>=28 and ho+4*hn<=len(blob), "MO_HASH_BOUNDS")
            require(all(x<=n for x, in struct.iter_unpack(endian+"I",blob[ho:ho+4*hn])), "MO_HASH_ENTRY")
        def val(table,i):
            size,off=struct.unpack_from(endian+"II",blob,table+8*i)
            require(off<len(blob) and size<len(blob)-off and blob[off+size]==0, "MO_STRING_BOUNDS")
            return blob[off:off+size]
        rows=[(val(ko,i),val(vo,i)) for i in range(n)]
        require(rows[0][0]==b"" and all(a[0]<b[0] for a,b in zip(rows,rows[1:])), "MO_KEYS")
        require(re.search(rb'charset\s*=\s*utf-8\b',rows[0][1],re.I) is not None, "MO_CHARSET")
        try:
            for k,v in rows:k.decode("utf8");v.decode("utf8")
        except UnicodeDecodeError as e:raise FormatError("MO_UTF8") from e
        return cls(endian,rows,blob[ho:ho+4*hn] if hn else b"")

    def rebuild(self,replacements=None):
        """Original byte keys, order, header and hash slots are immutable.
        Changes accept catalog key bytes and explicit UTF-8 target bytes only.
        No automatic speaker classification. Plural and controls must be preserved.
        """
        replacements={} if replacements is None else dict(replacements)
        keys={k for k,_ in self.rows if k}
        require(set(replacements)<=keys, "MO_UNKNOWN_OR_HEADER_KEY")
        n=len(self.rows)
        rows=[]
        for k,v in self.rows:
            changed=replacements.get(k,v)
            require(isinstance(changed,bytes), "MO_VALUE_TYPE")
            try:changed.decode("utf8")
            except UnicodeDecodeError as e:raise FormatError("MO_UTF8") from e
            if k in replacements:
                require(changed and changed.count(b"\0")==v.count(b"\0"), "MO_PLURAL_OR_EMPTY")
                require(tokens(changed)==tokens(v), "MO_CONTROL_TOKENS")
            rows.append((k,changed))
        ko=28;vo=ko+8*n;ho=vo+8*n if self.hash_bytes else 0
        start=vo+8*n+len(self.hash_bytes)
        keytab=bytearray();valtab=bytearray();pool=bytearray()
        for table,column in ((keytab,0),(valtab,1)):
            for row in rows:
                text=row[column]
                require(start+len(pool)+len(text)+1<=MAX_MO,"MO_OUTPUT_LIMIT")
                table.extend(struct.pack(self.endian+"II",len(text),start+len(pool)))
                pool.extend(text+b"\0")
        result=struct.pack(self.endian+"7I",0x950412de,0,n,ko,vo,len(self.hash_bytes)//4,ho)+keytab+valtab+self.hash_bytes+pool
        result=bytes(result)
        check=MO.parse(result)
        require(check.rows==rows and check.hash_bytes==self.hash_bytes, "MO_ROUNDTRIP")
        # Independent stdlib parser confirms the catalog is usable by GNU gettext.
        gettext.GNUTranslations(io.BytesIO(result))
        return result

TOKEN=re.compile(rb'%(?:\d+\$)?[-+#0.\d]*[sdfixXuc%]|\{\d+\}|\\[nrt]|</?[A-Za-z][^>\r\n]*>')
def tokens(b):
    return collections.Counter(TOKEN.findall(b))

def encode_count(n):
    require(0<=n<=65535,"CFSI_COUNT")
    return bytes([n]) if n<252 else b"\xfc"+struct.pack("<H",n)

def encode_name(s):
    b=s.encode("ascii")
    require(len(b)<=255,"CFSI_NAME_LENGTH")
    return bytes([len(b)])+b

def catalogue_candidate(path,blob):
    """Return a tiny CFSI candidate for mount-order experiments only."""
    require(path in ("locale/en.mo","locale/zh-cn.mo","locale/zh-tw.mo"),"CFSI_CATALOG_ONLY")
    MO.parse(blob)
    folder,leaf=path.rsplit("/",1)
    header=encode_count(1)+encode_name(folder+"/")+encode_count(1)+encode_name(leaf)+struct.pack("<II",0,len(blob))
    return header+b"\0"*(align(len(header))-len(header))+blob+b"\0"*(align(len(blob))-len(blob))

SPANISH_GLYPHS="áéíóúüñÁÉÍÓÚÜÑ¿¡"
def bft_profile(blob):
    require(len(blob)>=6 and blob[4:6]==b"\x1f\x8b","BFT_COMPRESSED_PROFILE")
    size=struct.unpack_from("<I",blob)[0]
    require(16<=size<=32<<20,"BFT_SIZE")
    with gzip.GzipFile(fileobj=io.BytesIO(blob[4:])) as stream:
        data=stream.read(size+1)
    require(len(data)==size and data[:2]==b"BF","BFT_HEADER")
    count=struct.unpack_from("<I",data,12)[0]
    require(0<count<=100000 and 16+16*count<=size,"BFT_TABLE")
    # This observed profile stores sorted Unicode scalar values in 3 LE bytes,
    # plus 13 metric/offset bytes. It is not a renderer or font editor.
    codes=[int.from_bytes(data[16+i*16:19+i*16],"little") for i in range(count)]
    require(all(0<=c<=0x10ffff and not 0xd800<=c<=0xdfff for c in codes)
            and all(a<b for a,b in zip(codes,codes[1:])),"BFT_CODEPOINTS")
    present=set(codes)
    return {"glyph_entries":count,"spanish_codepoints":sum(ord(c) in present for c in SPANISH_GLYPHS),
            "spanish_expected":len(SPANISH_GLYPHS),"render_verified":False}

def report(path):
    a=CFSI(path)
    cats={}
    keys=None
    agree=True
    for n in sorted(a.entries):
        if not n.endswith(".mo"):continue
        b=a.read(n)
        mo=MO.parse(b)
        kk=[k for k,_ in mo.rows]
        if keys is None:keys=kk
        else:agree &= keys==kk
        vals=[v for k,v in mo.rows if k]
        cats[n]={"bytes":len(b),"keys":len(vals),"empty":sum(not v for v in vals),
                 "multiline":sum(b"\n" in v for v in vals),
                 "plural":sum(b"\0" in k for k,_ in mo.rows),
                 "context":sum(b"\x04" in k for k,_ in mo.rows),
                 "sha256":hashlib.sha256(b).hexdigest(),
                 "words_approx":sum(len(re.findall(r"\b[\w’'-]+\b",v.decode("utf8"))) for v in vals)}
    fonts={n:bft_profile(a.read(n)) for n in ("font/en32.bft","font/en40.bft") if n in a.entries}
    counts=collections.Counter(PurePosixPath(n).suffix.lower() for n in a.entries)
    scripts=collections.Counter(n.split("/")[0] for n in a.entries if n.endswith(".asb"))
    verified=0
    for n in a.entries:
        if n.endswith(".asb") and a.read(n)[:4]==b"ASB\0":verified+=1
    require("locale/en.mo" in cats and verified>0,"CHIME_PROFILE_NOT_VERIFIED")
    return {"schema":"ia-chime-cfsi-diagnostic-v1","motor":21,"profile":"cfsi-mo-asb",
            "state":"read-only-verified","file_bytes":a.size,"folders":a.folders,"entries":len(a.entries),
            "index_end":a.index_end,"aligned_data_offset":a.data_base,
            "extensions":dict(sorted(counts.items())),"asb_verified":verified,
            "scripts_by_category":dict(sorted(scripts.items())),"catalogs":cats,
            "catalog_keys_agree":agree,"font_profiles":fonts,"runtime_verified":False,
            "pending":["CFSI mount priority","gettext live presentation","font glyphs","OPUS integration","F10 in-game"]}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    args=p.parse_args()
    print(json.dumps(report(args.archive),ensure_ascii=False,indent=2))

if __name__=="__main__":main()
