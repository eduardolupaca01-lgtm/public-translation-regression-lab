"""R14: published, hash-pinned Windows players; data and compiler references only.
Never execute the downloaded game or any DLL. Never publish proprietary engine bytes.
"""
import argparse,hashlib,json,re,shutil,stat,sys,urllib.request,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r8"))
from player import inspect,digest,ordinary,relative_parts,inside
RELEASE="v1.1.1-cve-2025"
REPO="Interkarma/daggerfall-unity"
PINS={
 "x86":("dfu_windows_32bit-v1.1.1.zip",47364196,"757b648b754e1a28c889c0ee473bd05da18e690a7f9fd6e8d2b4ab1ca36dd23a"),
 "x64":("dfu_windows_64bit-v1.1.1.zip",50240819,"b4eb2620cdf31f973ed1105d06be8a31f21796915d65c253a93eeb02cb1d64bd")}
VERSION="2019.4.40f1"
EXE="DaggerfallUnity.exe"
DATA="DaggerfallUnity_Data"
CATALOG=DATA+"/StreamingAssets/Text/Master Localization CSV Files/Internal_Strings.csv"
GAME_ASSEMBLY=DATA+"/Managed/Assembly-CSharp.dll"
MAX_UNPACK=650*1024*1024

def download(arch,output):
    name,size,pin=PINS[arch]
    if output.exists() or output.is_symlink():raise ValueError("archive-exists")
    url="https://github.com/"+REPO+"/releases/download/"+RELEASE+"/"+name
    req=urllib.request.Request(url,headers={"User-Agent":"Servidor-R14-QA/1"})
    h=hashlib.sha256();count=0
    try:
        with urllib.request.urlopen(req,timeout=120) as response,output.open("xb") as target:
            for block in iter(lambda:response.read(1024*1024),b""):
                count+=len(block)
                if count>size:raise ValueError("archive-size")
                h.update(block);target.write(block)
        if count!=size or h.hexdigest()!=pin:raise ValueError("archive-pin")
    except BaseException:
        output.unlink(missing_ok=True);raise
    return output

def extract(archive,arch,dest):
    name,size,pin=PINS[arch]
    if not ordinary(archive) or archive.stat().st_size!=size or digest(archive)!=pin:raise ValueError("archive-pin")
    if dest.exists() or dest.is_symlink():raise ValueError("destination-exists")
    # Selected data, not a runnable game: preserve relative layout for detection.
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist()
        if len(infos)>20000:raise ValueError("archive-inventory")
        names={}
        for i in infos:
            n=i.filename.rstrip("/")
            relative_parts(n)
            if n.casefold() in names:raise ValueError("duplicate-archive-path")
            names[n.casefold()]=i
            if stat.S_ISLNK(i.external_attr>>16) or i.flag_bits&1:raise ValueError("archive-entry")
        matches=[i.filename for i in infos if not i.is_dir() and i.filename.rsplit("/",1)[-1]==EXE]
        if len(matches)!=1:raise ValueError("player-exe")
        prefix=matches[0][:-len(EXE)]
        selected={}
        required={EXE,DATA+"/globalgamemanagers",GAME_ASSEMBLY,CATALOG}
        markers={DATA+"/mainData",DATA+"/resources.assets",DATA+"/data.unity3d"}
        for i in infos:
            if i.is_dir() or not i.filename.startswith(prefix):continue
            n=i.filename[len(prefix):]
            if n in required or n in markers or n in ("UnityPlayer.dll","MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll",
                "Mono/mono.dll",DATA+"/Mono/mono.dll",DATA+"/MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll"):
                selected[n]=i
            elif re.fullmatch(re.escape(DATA)+r"/Managed/(?:UnityEngine(?:\.[A-Za-z0-9_]+)*|Unity\.TextMeshPro|netstandard)\.dll",n):
                selected[n]=i
        if not required.issubset(selected) or sum(i.file_size for i in selected.values())>MAX_UNPACK:raise ValueError("required-release-data")
        dest.mkdir()
        try:
            for n,i in selected.items():
                target=dest.joinpath(*relative_parts(n));target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(i) as f,target.open("xb") as out:shutil.copyfileobj(f,out,1024*1024)
                if target.stat().st_size!=i.file_size:raise ValueError("unpack-size")
        except BaseException:
            shutil.rmtree(dest);raise
    exe=dest/EXE
    info=inspect(exe)
    if info["arch"]!=arch or info["backend"]!="mono" or info["version"]!=VERSION or info["route"]=="hold":
        raise RuntimeError("UNITY_R14_REAL_PLAYER_PROFILE_MISMATCH:"+str(info))
    print("UNITY_R14_REAL_PLAYER",json.dumps({"arch":arch,"version":info["version"],"backend":info["backend"],
        "archive_sha256":pin,"engine_assembly_count":len(list((dest/DATA/"Managed").glob("UnityEngine*.dll"))),
        "exe_sha256":digest(exe),"game_assembly_sha256":digest(dest/GAME_ASSEMBLY),"catalog_sha256":digest(dest/CATALOG),
        "executed":False},sort_keys=True),flush=True)
    return exe

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--arch",required=True,choices=PINS);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    archive=download(a.arch,a.out/"release.zip")
    extract(archive,a.arch,a.out/"player")
if __name__=="__main__":main()
