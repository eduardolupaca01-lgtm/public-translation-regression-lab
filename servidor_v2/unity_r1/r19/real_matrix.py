"""Read-only publisher-pinned real Unity fixture matrix. No process execution,
assembly loading, code injection or mutation of publisher data. No game is
authorized for install by a successful identification.
"""
import argparse,hashlib,json,os,re,shutil,stat,sys,tempfile,urllib.request,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r8"))
from player import inspect,pe,relative_parts,digest,ordinary
MANIFEST=HERE/"publisher_matrix.json"
MAX_ARCHIVE=100*1024*1024
MAX_SELECTED=400*1024*1024
MARKERS=("globalgamemanagers","mainData","data.unity3d","resources.assets")
LIBRARY=re.compile(r"(?:lib)?mono(?:-2\.0)?(?:-bdwgc|-sgen)?\.dll\Z",re.I)
ALLOWED_PREFIX="https://github.com/LiveSplit/auto-splitting-test-fixtures/releases/download/"

def load_manifest():
    data=json.loads(MANIFEST.read_text(encoding="utf8"))
    rows=data["samples"];seen=set()
    for row in rows:
        key=(row["version"],row["variant"])
        if key in seen or row["engine"]!="unity" or row["arch"] not in ("x86","x64") or row["backend"] not in ("mono","il2cpp"):
            raise ValueError("matrix-identity")
        seen.add(key)
        expected=ALLOWED_PREFIX+"unity-"+row["version"]+"/unity-"+row["version"]+"-"+row["variant"]+".zip"
        if row["asset"]!=expected or not 0<row["size"]<=MAX_ARCHIVE or not re.fullmatch(r"[a-f0-9]{64}",row["sha256"]):
            raise ValueError("matrix-pins")
    return rows

def download(row,path):
    size=0;h=hashlib.sha256()
    req=urllib.request.Request(row["asset"],headers={"User-Agent":"Servidor-R19-ReadOnly-QA/1"})
    with urllib.request.urlopen(req,timeout=120) as source,path.open("xb") as out:
        while block:=source.read(1024*1024):
            size+=len(block)
            if size>row["size"]:raise ValueError("archive-size")
            h.update(block);out.write(block)
    if size!=row["size"] or h.hexdigest()!=row["sha256"]:raise ValueError("archive-pin")

def examine(archive,out,row):
    if not ordinary(archive) or archive.stat().st_size!=row["size"] or digest(archive)!=row["sha256"]:raise ValueError("archive-pin")
    with zipfile.ZipFile(archive) as z:
        files={};seen=set()
        if len(z.infolist())>20000:raise ValueError("archive-entries")
        for i in z.infolist():
            name=i.filename.rstrip("/")
            relative_parts(name)
            if name.casefold() in seen or stat.S_ISLNK(i.external_attr>>16) or i.flag_bits&1:raise ValueError("archive-path")
            seen.add(name.casefold())
            if not i.is_dir():files[name.casefold()]=(name,i)
        players=[]
        for lower,(name,i) in files.items():
            if lower.endswith(".exe") and any(lower[:-4]+"_data/"+m.casefold() in files for m in MARKERS):
                players.append(name)
        if len(players)!=1:raise ValueError("unique-player")
        main=players[0];prefix=main[:-len(main.rsplit("/",1)[-1])];exe=main[len(prefix):];data=exe[:-4]+"_Data"
        allowed={exe,"UnityPlayer.dll","GameAssembly.dll","steam_api.dll","steam_api64.dll",
            "EasyAntiCheat_EOS.exe","BEService.exe","start_protected_game.exe"}
        allowed.update(data+"/"+name for name in (*MARKERS,"Managed/Assembly-CSharp.dll",
             "il2cpp_data/Metadata/global-metadata.dat","Plugins/steam_api.dll","Plugins/steam_api64.dll",
             "Plugins/x86/steam_api.dll","Plugins/x86_64/steam_api64.dll"))
        runtime_paths=[]
        selected={}
        canonical={x.casefold():x for x in allowed}
        for name,i in files.values():
            if not name.casefold().startswith(prefix.casefold()):continue
            rel=name[len(prefix):]
            if rel.casefold() in canonical:selected[canonical[rel.casefold()]]=i
            elif LIBRARY.fullmatch(rel.rsplit("/",1)[-1]) and (rel.casefold().startswith(("mono/","monobleedingedge/",(data+"/Mono/").casefold(),(data+"/MonoBleedingEdge/").casefold()))):
                selected[rel]=i
                runtime_paths.append(rel.replace(data+"/","<data>/",1))
        if sum(i.file_size for i in selected.values())>MAX_SELECTED:raise ValueError("selection-size")
        out.mkdir()
        for name,i in selected.items():
            dest=out.joinpath(*relative_parts(name));dest.parent.mkdir(parents=True,exist_ok=True)
            with z.open(i) as src,dest.open("xb") as target:shutil.copyfileobj(src,target,1024*1024)
            if dest.stat().st_size!=i.file_size:raise ValueError("entry-size")
        for name in ("EasyAntiCheat","EasyAntiCheat_EOS","BattlEye"):
            if any(n.startswith((prefix+name+"/").casefold()) for n in files):(out/name).mkdir(exist_ok=True)
    info=inspect(out/exe)
    meta=out/data/"il2cpp_data/Metadata/global-metadata.dat"
    metadata_version=None
    if meta.is_file():
        with meta.open("rb") as f:head=f.read(8)
        if len(head)==8 and head[:4]==b"\xaf\x1b\xb1\xfa":metadata_version=int.from_bytes(head[4:],"little")
    actual=(info["version"],info["arch"],info["backend"])
    expected=(row["version"],row["arch"],row["backend"])
    passed=actual==expected and not info["native_certified"] and info["route"]=="owner-adapter-required"
    report={"expected_version":row["version"],"variant":row["variant"],"actual_version":info["version"],"arch":info["arch"],
        "backend":info["backend"],"route":info["route"],"reasons":info["reasons"],"mono_runtime_paths":sorted(runtime_paths),
        "metadata_version":metadata_version,"sha256":row["sha256"],"pass":passed,"executed":False,"native_certified":False}
    print("UNITY_R19_REAL_FIXTURE "+json.dumps(report,sort_keys=True),flush=True)
    return report

def main():
    a=argparse.ArgumentParser();a.add_argument("--shard",type=int,choices=range(5),required=True);args=a.parse_args()
    rows=load_manifest();reports=[]
    for row in rows[args.shard*4:(args.shard+1)*4]:
        with tempfile.TemporaryDirectory(prefix="unity-r19-metadata-") as d:
            root=Path(d);archive=root/"release.zip"
            try:
                download(row,archive)
                reports.append(examine(archive,root/"metadata",row))
            except Exception as e:
                reports.append({"expected_version":row["version"],"variant":row["variant"],"pass":False,"error":type(e).__name__+":"+str(e)[:160]})
                print("UNITY_R19_FIXTURE_HOLD "+json.dumps(reports[-1]),flush=True)
    passed=sum(r["pass"] for r in reports)
    print("UNITY_R19_SHARD_SUMMARY "+json.dumps({"shard":args.shard,"passed":passed,"total":len(reports),"failed":[r["variant"]+"@"+r["expected_version"] for r in reports if not r["pass"]]}),flush=True)
    if len(reports)!=4 or passed!=len(reports):raise RuntimeError("UNITY_R19_REAL_MATRIX_HOLD")
if __name__=="__main__":main()
