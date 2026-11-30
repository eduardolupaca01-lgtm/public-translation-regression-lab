"""Read only the already verified model entries from Servidor R46.
Never launch an executable; never publish or modify the encrypted source.
"""
import argparse, hashlib, json, os, re, stat, struct, tempfile, zipfile
from pathlib import Path

MAGIC=b"SERVIDOR2ZIPSHA1"
REQUIRED={f"models/opus_{lang}_es/{name}" for lang in ("ja","en") for name in (
    "model.bin","source.spm","target.spm","config.json","shared_vocabulary.json",
    "source_vocabulary.json","target_vocabulary.json","OPUS_LICENSE.txt")}
def digest(path):
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()
def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError("duplicate-manifest-key")
        result[key]=value
    return result
def extract_models(exe,dest,expected,payload_pin=None):
    exe=Path(exe);dest=Path(dest)
    if exe.is_symlink() or not exe.is_file():raise ValueError("source-sha")
    if expected is not None:
        if not re.fullmatch("[0-9a-f]{64}",expected) or digest(exe)!=expected:raise ValueError("source-sha")
    elif not isinstance(payload_pin,str) or not re.fullmatch("[0-9a-f]{64}",payload_pin):
        raise ValueError("source-pin-required")
    if dest.exists() or dest.is_symlink() or not dest.parent.is_dir():raise ValueError("destination")
    size=exe.stat().st_size
    if not 64<size<=1024*1024*1024:raise ValueError("source-size")
    with exe.open("rb") as stream,tempfile.TemporaryFile() as payload:
        stream.seek(-56,os.SEEK_END)
        length,=struct.unpack("<Q",stream.read(8))
        expected_payload=stream.read(32)
        if stream.read(16)!=MAGIC or not 0<length<size-56:raise ValueError("footer")
        if payload_pin is not None and expected_payload.hex()!=payload_pin:raise ValueError("source-payload-pin")
        stream.seek(size-56-length);remaining=length;h=hashlib.sha256()
        while remaining:
            block=stream.read(min(1024*1024,remaining))
            if not block:raise ValueError("truncated")
            payload.write(block);h.update(block);remaining-=len(block)
        if h.digest()!=expected_payload:raise ValueError("payload-sha")
        payload.seek(0)
        with zipfile.ZipFile(payload) as archive:
            infos=archive.infolist()
            names=[i.filename for i in infos]
            if len(names)>4096 or len(names)!=len(set(n.casefold() for n in names)):
                raise ValueError("archive-duplicates")
            if not REQUIRED.issubset(names) or "manifest.json" not in names:raise ValueError("missing-models")
            manifest_info=archive.getinfo("manifest.json")
            if not 0<manifest_info.file_size<=256*1024:raise ValueError("manifest-size")
            manifest=json.loads(archive.read(manifest_info),object_pairs_hook=unique)
            if manifest.get("schema")!="ia-traductora-package-v1" or not isinstance(manifest.get("files"),dict):
                raise ValueError("manifest")
            hashes=manifest["files"]
            total=0
            for name in REQUIRED:
                info=archive.getinfo(name)
                mode=info.external_attr>>16
                if info.is_dir() or stat.S_ISLNK(mode) or not 0<info.file_size<=600*1024*1024:
                    raise ValueError("model-file")
                if not isinstance(hashes.get(name),str) or not re.fullmatch("[0-9a-f]{64}",hashes[name]):
                    raise ValueError("model-manifest")
                total+=info.file_size
            if total>900*1024*1024:raise ValueError("models-size")
            with tempfile.TemporaryDirectory(dir=dest.parent,prefix=".unity-opus-") as temp:
                stage=Path(temp)/"engine";stage.mkdir()
                for name in sorted(REQUIRED):
                    target=stage.joinpath(*name.split("/"));target.parent.mkdir(parents=True,exist_ok=True)
                    h=hashlib.sha256()
                    with archive.open(name) as src,target.open("xb") as out:
                        for block in iter(lambda:src.read(1024*1024),b""):h.update(block);out.write(block)
                    if h.hexdigest()!=hashes[name]:raise ValueError("model-sha")
                if dest.exists() or dest.is_symlink():raise ValueError("destination-race")
                stage.rename(dest)
    return hashlib.sha256(json.dumps({k:hashes[k] for k in sorted(REQUIRED)},separators=(",",":")).encode()).hexdigest()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--exe",type=Path,required=True)
    parser.add_argument("--dest",type=Path,required=True)
    parser.add_argument("--sha",required=True)
    args=parser.parse_args()
    identity=extract_models(args.exe,args.dest,args.sha)
    print("UNITY_VERIFIED_OPUS_MODELS",len(REQUIRED),"identity",identity)
