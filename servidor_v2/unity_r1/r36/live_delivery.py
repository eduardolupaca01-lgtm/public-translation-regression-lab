"""Exercise this exact packaged worker with real OPUS and authorized CLI."""
import argparse,json,os,subprocess,sys,tempfile
from pathlib import Path
import r36_approval as a
HERE=Path(__file__).resolve().parent
for part in ("r9","r11","r13","r33","r35"):
    sys.path.insert(0,str(HERE.parent/part))
from r35_live import CASES,probe
from fixtures import make_game
from windows_acceptance import exact_originals,wait_worker_idle
from memory_evidence import read,reopened
from installer import sidecar
from player import digest

def call(full,args):
    p=subprocess.run([str(full),"--unity-owner",*args],capture_output=True,timeout=900,check=True)
    if not 0<len(p.stdout)<=16384:raise ValueError("R36_OWNER_OUTPUT")
    return json.loads(p.stdout)
def one(root,case,full,worker):
    version,backend,arch,fmt=case
    exe,pin=make_game(root/"original",version=version,backend=backend,arch=arch,fmt=fmt)
    if version.startswith("6000.6."):
        (exe.parent/"Game_Data/il2cpp_data/Metadata/global-metadata.dat").write_bytes(b"\xaf\x1b\xb1\xfa"+(108).to_bytes(4,"little")+b"\0"*128)
    before=exact_originals(exe.parent)
    def args(verb):return [verb,"--exe",str(exe),"--approval-sha",pin]
    if call(full,args("diagnose"))["route"]!="verified-owner-sidecar":raise ValueError("R36_OWNER_DIAGNOSE")
    result=call(full,args("install"))
    if result["state"]!="installed":raise ValueError("R36_OWNER_INSTALL")
    manifest=result["manifest_sha256"];package=result["package_sha256"]
    def verified_worker():
        if digest(sidecar(exe.parent)/"r8-runtime"/"UnityRuntime.exe")!=digest(worker):
            raise ValueError("R36_OWNER_WORKER_DRIFT")
    verified_worker()
    try:first=probe(exe,pin,manifest,"first")
    finally:
        wait_worker_idle(exe.parent)
        if call(full,args("restore")+["--manifest-sha",manifest])["state"]!="restored":raise ValueError("R36_OWNER_RESTORE")
    if read(sidecar(exe.parent)/"unity-r2.sqlite3")!=first or exact_originals(exe.parent)!=before:raise ValueError("R36_OWNER_ORIGINALS")
    moved=root/"relocated";exe.parent.rename(moved);exe=moved/exe.name
    if call(full,args("reactivate")+["--manifest-sha",manifest,"--package-sha",package])["state"]!="reactivated":raise ValueError("R36_OWNER_REACTIVATE")
    verified_worker()
    try:second=probe(exe,pin,manifest,"reopen")
    finally:
        wait_worker_idle(exe.parent)
        if call(full,args("restore")+["--manifest-sha",manifest])["state"]!="restored":raise ValueError("R36_OWNER_FINAL_RESTORE")
    if exact_originals(exe.parent)!=before or read(sidecar(exe.parent)/"unity-r2.sqlite3")!=second:raise ValueError("R36_OWNER_FINAL_ORIGINALS")
    return {"version":version,"backend":backend,"arch":arch,"memory":reopened(first,second),
            "pass":True,"same_embedded_worker":True,"real_opus":True,"originals_restored":True,
            "native_render_certified":False}
def main():
    p=argparse.ArgumentParser()
    for name in ("exe","worker","out"):p.add_argument("--"+name,type=Path,required=True)
    v=p.parse_args();full=v.exe.resolve(strict=True);worker=v.worker.resolve(strict=True)
    report={"schema":"unity-r36-live-v1","pass":False,"cases":[],"preview_sha256":digest(full),"worker_sha256":digest(worker)}
    try:
        with tempfile.TemporaryDirectory(prefix="unity-r36-live-") as d:
            for i,case in enumerate(CASES):
                sub=Path(d)/str(i);sub.mkdir()
                item=one(sub,case,full,worker);report["cases"].append(item)
                print("UNITY_R36_LIVE "+json.dumps(item),flush=True)
        report["pass"]=len(report["cases"])==4 and all(x["pass"] for x in report["cases"])
    finally:
        with v.out.open("x",encoding="utf8") as stream:json.dump(report,stream,indent=2)
    if not report["pass"]:raise RuntimeError("R36_LIVE_HELD")
if __name__=="__main__":main()
