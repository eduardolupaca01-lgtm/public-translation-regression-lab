"""Publisher-pinned modern player inventory. No executable or DLL is run."""
import argparse,hashlib,json,re,shutil,stat,sys,tempfile,urllib.request,zipfile,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r8"))
from player import inspect,ordinary,relative_parts,digest
SAMPLES={
    "2022":{"url":"https://github.com/MathisZUCCHERO/ThirdPersonSurvivalGame/releases/download/v1.0.0/Build.zip",
            "size":76250491,"sha":"a5565007e3e51eb6db7130da474f41506203e2b70e390b0283cc183916e701d9",
            "version_prefix":"2022."},
    "6000":{"url":"https://github.com/KingMordas/mor-breaker/releases/download/v1.2.0/morBreaker-v1.2.0-windows.zip",
            "size":44426735,"sha":"b5b11e61e2264cee1a5dceb07063effa34ca2ec66562d7a7104eb97798d51b19",
            "version_prefix":"6000.4.11f1"}}
MAX_SELECTED=700*1024*1024

def download(spec,dst):
    total=0;h=hashlib.sha256()
    try:
        with urllib.request.urlopen(urllib.request.Request(spec["url"],headers={"User-Agent":"Servidor-R14-QA/1"}),timeout=120) as src,dst.open("xb") as out:
            for block in iter(lambda:src.read(1024*1024),b""):
                total+=len(block)
                if total>spec["size"]:raise ValueError("archive-size")
                h.update(block);out.write(block)
        if total!=spec["size"] or h.hexdigest()!=spec["sha"]:raise ValueError("archive-pin")
    except BaseException:
        dst.unlink(missing_ok=True);raise

def extract(archive,spec,dest):
    if not ordinary(archive) or archive.stat().st_size!=spec["size"] or digest(archive)!=spec["sha"]:raise ValueError("archive-pin")
    if dest.exists() or dest.is_symlink():raise ValueError("existing-destination")
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist()
        if len(infos)>20000:raise ValueError("archive-inventory")
        files={};seen=set()
        for i in infos:
            name=i.filename.rstrip("/")
            relative_parts(name)
            if name.casefold() in seen or stat.S_ISLNK(i.external_attr>>16) or i.flag_bits&1:raise ValueError("unsafe-archive")
            seen.add(name.casefold())
            if not i.is_dir():files[name]=i
        candidates=[]
        for name in files:
            if not name.lower().endswith(".exe"):continue
            data=name[:-4]+"_Data/"
            if any(data+x in files for x in ("globalgamemanagers","mainData","resources.assets","data.unity3d")):
                candidates.append(name)
        if len(candidates)!=1:raise ValueError("unique-player")
        main=candidates[0];prefix=main[:-len(main.rsplit("/",1)[-1])];exe=main[len(prefix):];data=exe[:-4]+"_Data"
        selected={}
        markers={exe,"UnityPlayer.dll","GameAssembly.dll","MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll","Mono/mono.dll",
          "steam_api.dll","steam_api64.dll","start_protected_game.exe","EasyAntiCheat_EOS.exe","BEService.exe"}
        markers.update(data+"/"+x for x in ("globalgamemanagers","mainData","resources.assets","data.unity3d","Managed/Assembly-CSharp.dll","il2cpp_data/Metadata/global-metadata.dat","Mono/mono.dll","MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll","Plugins/steam_api.dll","Plugins/steam_api64.dll","Plugins/x86/steam_api.dll","Plugins/x86_64/steam_api64.dll"))
        for name,i in files.items():
            if not name.startswith(prefix):continue
            n=name[len(prefix):]
            if n in markers or re.fullmatch(re.escape(data)+r"/Managed/(?:UnityEngine(?:\.[A-Za-z0-9_]+)*|Unity\.TextMeshPro|netstandard)\.dll",n):
                selected[n]=i
        if sum(i.file_size for i in selected.values())>MAX_SELECTED:raise ValueError("selection-size")
        dest.mkdir()
        try:
            for n,i in selected.items():
                target=dest.joinpath(*relative_parts(n));target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(i) as f,target.open("xb") as out:shutil.copyfileobj(f,out,1024*1024)
                if target.stat().st_size!=i.file_size:raise ValueError("entry-size")
            for name in ("EasyAntiCheat","EasyAntiCheat_EOS","BattlEye"):
                if any(n.startswith(prefix+name+"/") for n in files):(dest/name).mkdir(exist_ok=True)
            info=inspect(dest/exe)
            version=info["version"] or ""
            expected=spec["version_prefix"]
            if not (version.startswith(expected) if expected.endswith(".") else version==expected):raise ValueError("version-mismatch:"+version)
            if info["arch"] not in ("x86","x64") or info["backend"] not in ("mono","il2cpp"):raise ValueError("backend-not-confirmed:"+str(info))
            report={"version":version,"arch":info["arch"],"backend":info["backend"],"route":info["route"],
                "archive_sha256":spec["sha"],"exe_sha256":digest(dest/exe),
                "engine_assembly_count":len(list((dest/data/"Managed").glob("UnityEngine*.dll"))),
                "tmp_reference":(dest/data/"Managed/Unity.TextMeshPro.dll").is_file(),"executed":False,"native_certified":False}
            print("UNITY_R14_EXTRA_PLAYER",json.dumps(report,sort_keys=True),flush=True)
            return dest/data/"Managed",report
        except BaseException:
            shutil.rmtree(dest);raise

def main():
    p=argparse.ArgumentParser();p.add_argument("--family",required=True,choices=SAMPLES);a=p.parse_args()
    spec=SAMPLES[a.family]
    with tempfile.TemporaryDirectory(prefix="unity-r14-extra-") as d:
        root=Path(d);archive=root/"source.zip";download(spec,archive)
        managed,report=extract(archive,spec,root/"metadata")
        if report["backend"]!="mono" or report["route"]=="hold":raise RuntimeError("modern-compile-hold")
        from reference_compile import project
        path,count=project(root/"compile",managed,report["version"])
        subprocess.run(["dotnet","build",str(path),"--configuration","Release","--nologo"],check=True,timeout=300)
        print("UNITY_R14_MODERN_API_COMPILE_PASS",report["version"],count,"engine assemblies, TMP and UI Toolkit; no render",flush=True)
if __name__=="__main__":main()
