"""Read-only historical inventory of two original publisher releases.
Older GitHub releases lack publisher SHA-256. Their URL, asset ID and published
size are recorded; acquired SHA-256 is explicitly a measured fingerprint.
Never execute or redistribute downloaded binaries or game data.
"""
import argparse,hashlib,json,re,shutil,stat,sys,tempfile,urllib.request,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r8"))
from player import inspect,digest,relative_parts
SAMPLES={
 "2017-release":{"url":"https://github.com/hankmorgan/UnderworldExporter/releases/download/v1.0/UWE.Version.1_02.zip","size":37266974,"asset_id":4736391},
 "2018-release":{"url":"https://github.com/hankmorgan/UnderworldExporter/releases/download/V1.09/Windows.x64.V1_09.zip","size":26353416,"asset_id":9955699}}
MAX_SELECTION=350*1024*1024

def acquire(spec,dst):
    total=0;h=hashlib.sha256()
    req=urllib.request.Request(spec["url"],headers={"User-Agent":"Servidor-R15-Historical-QA/1"})
    with urllib.request.urlopen(req,timeout=120) as src,dst.open("xb") as out:
        for block in iter(lambda:src.read(1024*1024),b""):
            total+=len(block)
            if total>spec["size"]:raise ValueError("historical-archive-size")
            h.update(block);out.write(block)
    if total!=spec["size"]:raise ValueError("historical-archive-size")
    return h.hexdigest()

def examine(archive,workspace):
    reports=[]
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist()
        if len(infos)>20000:raise ValueError("historical-inventory")
        files={};seen=set()
        for item in infos:
            name=item.filename.rstrip("/")
            relative_parts(name)
            lower=name.casefold()
            if lower in seen or stat.S_ISLNK(item.external_attr>>16) or item.flag_bits&1:raise ValueError("unsafe-archive")
            seen.add(lower)
            if not item.is_dir():files[lower]=(name,item)
        candidates=[]
        for lower,(name,item) in files.items():
            if not lower.endswith(".exe"):continue
            if any(lower[:-4]+"_data/"+m in files for m in ("mainData".lower(),"globalgamemanagers","resources.assets","data.unity3d")):
                candidates.append(name)
        if not 1<=len(candidates)<=8:raise ValueError("no-unambiguous-historical-player")
        for index,main in enumerate(sorted(candidates)):
            prefix=main[:-len(main.rsplit("/",1)[-1])];exe=main[len(prefix):];data=exe[:-4]+"_Data"
            wanted={exe,"UnityPlayer.dll","GameAssembly.dll","Mono/mono.dll","MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll"}
            wanted.update(data+"/"+name for name in ("globalgamemanagers","mainData","resources.assets","data.unity3d",
                "Managed/Assembly-CSharp.dll","Managed/UnityEngine.dll","Managed/UnityEngine.UI.dll","Mono/mono.dll",
                "MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll","il2cpp_data/Metadata/global-metadata.dat"))
            # Normalize the known evidence filenames only, not arbitrary paths.
            selected={rel:files[(prefix+rel).casefold()][1] for rel in wanted if (prefix+rel).casefold() in files}
            if sum(x.file_size for x in selected.values())>MAX_SELECTION:raise ValueError("historical-selection-size")
            root=workspace/("player-"+str(index));root.mkdir()
            for rel,item in selected.items():
                dst=root.joinpath(*relative_parts(rel));dst.parent.mkdir(parents=True,exist_ok=True)
                with z.open(item) as src,dst.open("xb") as out:shutil.copyfileobj(src,out,1024*1024)
                if dst.stat().st_size!=item.file_size:raise ValueError("historical-entry-size")
            info=inspect(root/exe)
            reports.append({"arch":info["arch"],"backend":info["backend"],"version":info.get("version"),
                "route":info["route"],"guitext_era_candidate":bool(info.get("profile") and "GUIText" in info["profile"]["candidate_surfaces"]),
                "unityengine_monolithic":(root/data/"Managed/UnityEngine.dll").is_file(),
                "ugui_reference":(root/data/"Managed/UnityEngine.UI.dll").is_file(),
                "exe_sha256":digest(root/exe),"executed":False,"native_certified":False})
    return reports

def main():
    p=argparse.ArgumentParser();p.add_argument("--sample",choices=SAMPLES,required=True);a=p.parse_args()
    spec=SAMPLES[a.sample]
    with tempfile.TemporaryDirectory(prefix="unity-r15-historical-") as d:
        root=Path(d);archive=root/"release.zip";measured=acquire(spec,archive)
        reports=examine(archive,root)
        if not any(x["version"] is not None for x in reports):raise RuntimeError("UNITY_R15_HISTORICAL_VERSION_UNVERIFIED")
        print("UNITY_R15_HISTORICAL_PLAYER",json.dumps({"sample":a.sample,"asset_id":spec["asset_id"],"size":spec["size"],
            "measured_archive_sha256":measured,"publisher_sha256_available":False,"players":reports},sort_keys=True),flush=True)
if __name__=="__main__":main()
