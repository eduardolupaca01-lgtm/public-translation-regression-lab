"""Append the exact verified R46 data payload to the new R10 bootstrap.
No old bootstrap copied, no model/worker altered, no unencrypted publication.
"""
import argparse,hashlib,shutil,struct
from pathlib import Path
MAGIC=b"SERVIDOR2ZIPSHA1"
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def payload(source):
    size=source.stat().st_size
    if size<56:raise ValueError("footer")
    with source.open("rb") as f:
        f.seek(-56,2);footer=f.read(56);length=struct.unpack("<Q",footer[:8])[0]
        if footer[40:]!=MAGIC or not 1024<=length<=900*1024*1024 or length>=size-56:raise ValueError("payload")
        offset=size-56-length;f.seek(offset);remaining=length;h=hashlib.sha256()
        while remaining:
            block=f.read(min(1024*1024,remaining))
            if not block:raise ValueError("truncated")
            h.update(block);remaining-=len(block)
        if h.digest()!=footer[8:40]:raise ValueError("payload-hash")
    return offset,length,footer
def combine(bootstrap,source,out,source_sha):
    if sha(source)!=source_sha or out.exists() or out.resolve() in (bootstrap.resolve(),source.resolve()):raise ValueError("source-or-output")
    offset,length,footer=payload(source)
    with bootstrap.open("rb") as f:
        if f.read(2)!=b"MZ":raise ValueError("bootstrap")
    with out.open("xb") as target,bootstrap.open("rb") as new,source.open("rb") as old:
        shutil.copyfileobj(new,target,1024*1024);old.seek(offset);shutil.copyfileobj(old,target,1024*1024)
    new_offset,new_length,new_footer=payload(out)
    if new_offset!=bootstrap.stat().st_size or new_length!=length or new_footer!=footer or sha(source)!=source_sha:
        raise ValueError("payload-drift")
    print("UNITY_R10_FOUR_ENGINE_PAYLOAD_BYTE_IDENTICAL",footer[8:40].hex())
    print("UNITY_R10_PREVIEW_EXE_SHA256",sha(out))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("bootstrap","source","output"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--source-sha",required=True);a=p.parse_args();combine(a.bootstrap,a.source,a.output,a.source_sha)
