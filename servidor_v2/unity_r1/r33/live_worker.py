"""Windows CI: real frozen OPUS + actual R30 coordinator on controlled .NET slots.
Synthetic metadata fixture is NEVER executed; this is not native Unity rendering.
"""
import argparse,json,os,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
for part in ("r2","r5","r8","r9","r11","r13"):
    sys.path.insert(0,str(ROOT/part))
from local_qa import build_worker
from fixtures import make_game
from installer import build_package,install,restore,sidecar
from windows_acceptance import exact_originals,wait_worker_idle
from memory_evidence import read,reopened
def run(source,out):
    if os.name!="nt" or out.exists():raise ValueError("R33_WINDOWS_NEW_OUTPUT")
    with tempfile.TemporaryDirectory(prefix="unity-r33-live-") as d:
        root=Path(d);work=root/"work";work.mkdir()
        worker,engine,model=build_worker(source,work)
        exe,approval=make_game(root/"metadata-only",version="2022.3.62f1",fmt=22)
        before=exact_originals(exe.parent)
        package=root/"package.zip";pins=build_package(worker,engine,package)
        if install(exe,package,pins["package_sha256"],pins["manifest_sha256"],approval)!="installed":raise RuntimeError("R33_INSTALL")
        snapshots=[]
        try:
            for mode in ("first","reopen"):
                subprocess.run(["dotnet","run","--project",str(HERE/"LiveProbe.csproj"),"--configuration","Release","--",str(exe),approval,pins["manifest_sha256"],mode],check=True,timeout=420)
                wait_worker_idle(exe.parent)
                snapshots.append(read(sidecar(exe.parent)/"unity-r2.sqlite3"))
        finally:
            wait_worker_idle(exe.parent)
            if restore(exe.parent,pins["manifest_sha256"],approval)!="restored":raise RuntimeError("R33_RESTORE")
        if exact_originals(exe.parent)!=before:raise RuntimeError("R33_ORIGINALS")
        result={"schema":"unity-r33-live-worker-v1","pass":True,"real_opus_worker":True,
                "controlled_slots":True,"synthetic_player_metadata_only":True,
                "unity_native_render_certified":False,"owner_worker_stopped":True,
                "originals_unchanged":True,"memory":reopened(*snapshots)}
    with out.open("x",encoding="utf8") as stream:json.dump(result,stream,indent=2)
    print("UNITY_R33_LIVE_WORKER "+json.dumps(result),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--source",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    v=p.parse_args();run(v.source.resolve(strict=True),v.out)
