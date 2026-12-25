"""Unencrypted PAK v11 writer; only caller-approved existing loose resource paths."""
from collections import defaultdict
from hashlib import sha1
from struct import pack
from pathlib import PurePosixPath
from catalogs import fstring, FormatError

MOUNT = "../../../"

def path_hash(path, seed=0):
    h = (0xcbf29ce484222325 + seed) & ((1<<64)-1)
    for byte in path.lower().encode("utf-16-le"):
        h = ((h ^ byte)*0x100000001b3) & ((1<<64)-1)
    return h

def build_patch(entries):
    # PakOrder via _P.pak; uncompressed entries, full and hashed directory.
    payload = bytearray()
    encoded = bytearray()
    directory = defaultdict(dict)
    hashed = bytearray(pack("<I",len(entries)))
    seen = set()
    for full, data in sorted(entries.items()):
        path = full.removeprefix(MOUNT)
        parts=PurePosixPath(path).parts
        if not full.startswith(MOUNT) or not path.startswith("Dice/Content/") or any(p in (".","..") for p in parts) or "\\" in path or path.lower() in seen or not path.isascii():
            raise FormatError("PAK replacement path not allowed")
        if not path.lower().endswith((".locres",".tab")): raise FormatError("unsupported replacement extension")
        seen.add(path.lower())
        if len(data)>16*1024*1024 or len(payload)>64*1024*1024: raise FormatError("patch size limit")
        offset=len(payload)
        # EntryLocation::Data writes offset zero; stored entry hash is SHA-1 of bytes.
        payload += pack("<QQQI",0,len(data),len(data),0)+sha1(data).digest()+b"\0"+pack("<I",0)+data
        pos=len(encoded)
        encoded+=pack("<III",0xc0000000,offset,len(data))
        hashed+=pack("<QI",path_hash(path),pos)
        parent,name=path.rsplit("/",1)
        directory[parent+"/"][name]=pos
        while parent:
            parent=parent.rsplit("/",1)[0] if "/" in parent else ""
            directory.setdefault(parent+"/",{})
    hashed+=pack("<I",0)
    fdi=bytearray(pack("<I",len(directory)))
    for parent, children in sorted(directory.items()):
        fdi+=fstring(parent)+pack("<I",len(children))
        for name,pos in sorted(children.items()):fdi+=fstring(name)+pack("<I",pos)
    main_start=len(payload)
    prefix=fstring(MOUNT)+pack("<IQ",len(entries),0)
    main_size=len(prefix)+40+40+4+len(encoded)+4
    phi=main_start+main_size; fdo=phi+len(hashed)
    primary=prefix+pack("<IQQ",1,phi,len(hashed))+sha1(hashed).digest()+pack("<IQQ",1,fdo,len(fdi))+sha1(fdi).digest()+pack("<I",len(encoded))+encoded+pack("<I",0)
    if len(primary)!=main_size:raise FormatError("PAK index size")
    # v11 footer: encryption GUID, encrypted index flag, magic/version, index bounds, SHA1, five compression names.
    return bytes(payload+primary+hashed+fdi+bytes(17)+bytes.fromhex("e1126f5a")+pack("<IQQ",11,main_start,len(primary))+sha1(primary).digest()+bytes(160))
