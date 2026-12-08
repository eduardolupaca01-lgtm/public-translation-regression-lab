#!/usr/bin/env python3
"""Extract only hash-pinned model data from an approved Servidor package.
No prior executable is launched, no game files are read, no model is published.
"""
import argparse, hashlib, json, os, re, shutil, stat, struct, tempfile, zipfile
from pathlib import Path
MAGIC=b"SERVIDOR2ZIPSHA1"
REQUIRED={"models/"+lang+"/"+name for lang in ("opus_ja_es","opus_en_es") for name in (
    "model.bin","config.json","source.spm","target.spm","shared_vocabulary.json",
    "source_vocabulary.json","target_vocabulary.json","OPUS_LICENSE.txt")}
def require(value,code):
    if not value:raise RuntimeError(code)
def sha(file):
    with file.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
APPROVED_ARCHIVE="Servidor-RPG-R51-FIX5-HYBRID-experimental.7z"
def ordinary(st,kind):
    return kind(st.st_mode) and not getattr(st,"st_file_attributes",0)&0x400
def locate_archive(download):
    # upload-artifact preserves paths relative to the least common
    # ancestor when the package and docs are in different directories.
    # Accept exactly one named archive at any ordinary nested path.
    require(ordinary(download.lstat(),stat.S_ISDIR),"RPG_APPROVED_DOWNLOAD_ROOT")
    matches=[]
    for root,dirs,files in os.walk(download,followlinks=False):
        parent=Path(root)
        dirs[:]=[name for name in dirs if ordinary((parent/name).lstat(),stat.S_ISDIR)]
        for name in files:
            if name!=APPROVED_ARCHIVE:continue
            path=parent/name;st=path.lstat()
            require(ordinary(st,stat.S_ISREG) and st.st_size>0,"RPG_APPROVED_ARCHIVE_INVALID")
            matches.append(path)
    require(len(matches)==1,"RPG_APPROVED_ARCHIVE_MISSING" if not matches else "RPG_APPROVED_ARCHIVE_AMBIGUOUS")
    return matches[0].resolve(strict=True)
def extract(package,dest,pin):
    require(pin.get("schema")=="rpg-model-pins-v1" and set(pin["files"])==REQUIRED,"RPG_MODEL_PIN_SET")
    require(package.is_file() and not package.is_symlink() and package.stat().st_size>56,"RPG_SOURCE_PACKAGE_INVALID")
    require(sha(package)==pin["package_sha256"],"RPG_SOURCE_PACKAGE_SHA")
    require(not dest.exists() and not dest.is_symlink(),"RPG_MODEL_DESTINATION_EXISTS")
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".rpg-pinned-models-",dir=dest.parent))
    try:
        with package.open("rb") as f,tempfile.TemporaryFile() as payload:
            f.seek(-56,2);footer=f.read(56)
            length=struct.unpack("<Q",footer[:8])[0]
            require(footer[40:]==MAGIC and 0<length<=min(900*1024*1024,package.stat().st_size-56),"RPG_SOURCE_FOOTER")
            f.seek(-56-length,2);remaining=length;digest=hashlib.sha256()
            while remaining:
                block=f.read(min(remaining,1024*1024))
                require(block,"RPG_SOURCE_TRUNCATED")
                remaining-=len(block);digest.update(block);payload.write(block)
            require(digest.digest()==footer[8:40],"RPG_SOURCE_PAYLOAD_SHA")
            payload.seek(0)
            with zipfile.ZipFile(payload) as z:
                names=z.namelist()
                require(len(names)==len(set(names)) and names.count("manifest.json")==1,"RPG_SOURCE_DUPLICATE")
                require(z.getinfo("manifest.json").file_size<=256*1024,"RPG_SOURCE_MANIFEST_SIZE")
                manifest=json.loads(z.read("manifest.json"))
                require(manifest.get("schema")=="ia-traductora-package-v1" and isinstance(manifest.get("files"),dict),"RPG_SOURCE_MANIFEST")
                for name in sorted(REQUIRED):
                    info=z.getinfo(name);expected=pin["files"][name]
                    require(re.fullmatch(r"[a-f0-9]{64}",expected["sha256"]) and 0<expected["size"]<=256*1024*1024,"RPG_MODEL_PIN")
                    require(info.file_size==expected["size"] and manifest["files"].get(name)==expected["sha256"],"RPG_MODEL_MANIFEST_MISMATCH")
                    output=stage/name;output.parent.mkdir(parents=True,exist_ok=True)
                    digest=hashlib.sha256();total=0
                    with z.open(info) as src,output.open("xb") as dst:
                        while True:
                            block=src.read(1024*1024)
                            if not block:break
                            total+=len(block)
                            require(total<=expected["size"],"RPG_MODEL_SIZE")
                            digest.update(block);dst.write(block)
                    require(total==expected["size"] and digest.hexdigest()==expected["sha256"],"RPG_MODEL_SHA")
        os.replace(stage,dest)
    finally:
        if stage.exists():shutil.rmtree(stage)
    print("RPG_APPROVED_SOURCE_16_MODEL_ASSETS_VERIFIED",flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--locate-archive",type=Path)
    p.add_argument("--package",type=Path);p.add_argument("--engine",type=Path)
    a=p.parse_args()
    if a.locate_archive is not None:
        if a.package is not None or a.engine is not None:p.error("choose one mode")
        print(locate_archive(a.locate_archive))
    else:
        if a.package is None or a.engine is None:p.error("--package and --engine are required")
        pin=json.loads(Path(__file__).with_name("rpg_model_pins.json").read_text("utf8"))
        extract(a.package,a.engine,pin)
