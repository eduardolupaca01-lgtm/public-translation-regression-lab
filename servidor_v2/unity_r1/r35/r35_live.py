"""Real OPUS owner-sidecar protocol across representative metadata layouts.
The synthetic game descriptors are not native Unity executables and never run.
"""
import argparse,json,os,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
for part in ("r2","r5","r8","r9","r11","r13","r33"):
    sys.path.insert(0,str(ROOT/part))
from local_qa import build_worker
from fixtures import make_game
from installer import build_package,sidecar
from windows_acceptance import exact_originals,wait_worker_idle
from memory_evidence import read,reopened
from r35_family import operate,diagnose
CASES=(("5.6.2f1","mono","x86",17),("2018.1.0f1","il2cpp","x86",17),
       ("2022.3.62f1","mono","x64",22),("6000.6.0f1","il2cpp","x64",22))
def probe(exe,pin,manifest,mode):
    subprocess.run(["dotnet","run","--project",str(ROOT/"r33/LiveProbe.csproj"),
        "--configuration","Release","--",str(exe),pin,manifest,mode],check=True,timeout=420)
    wait_worker_idle(exe.parent)
    return read(sidecar(exe.parent)/"unity-r2.sqlite3")
def one(root,case,package,pins):
    version,backend,arch,fmt=case;exe,pin=make_game(root/"original",version=version,backend=backend,arch=arch,fmt=fmt)
    # Header-only fixture for the exact new metadata revision; this is not
    # a native game or a substitute for publisher binary validation.
    if version.startswith("6000.6."):
        (exe.parent/"Game_Data/il2cpp_data/Metadata/global-metadata.dat").write_bytes(
            b"\xaf\x1b\xb1\xfa"+(108).to_bytes(4,"little")+b"\0"*128)
    before=exact_originals(exe.parent)
    if diagnose(exe)["owner_verified"] or diagnose(exe,pin)["route"]!="verified-owner-sidecar":
        raise ValueError("R35_OWNER_DIAGNOSIS")
    manifest=pins["manifest_sha256"];package_sha=pins["package_sha256"]
    if operate("install",exe,pin,manifest,package,package_sha)!="installed":raise RuntimeError("R35_INSTALL")
    try:first=probe(exe,pin,manifest,"first")
    finally:
        wait_worker_idle(exe.parent)
        if operate("restore",exe,pin,manifest)!="restored":raise RuntimeError("R35_RESTORE")
    if exact_originals(exe.parent)!=before:raise RuntimeError("R35_ORIGINALS")
    if read(sidecar(exe.parent)/"unity-r2.sqlite3")!=first:
        raise RuntimeError("R35_FIRST_RESTORE_MEMORY_DRIFT")
    moved=root/"relocated";exe.parent.rename(moved);exe=moved/exe.name
    if operate("reactivate",exe,pin,manifest,package_sha=package_sha)!="reactivated":raise RuntimeError("R35_REACTIVATE")
    try:second=probe(exe,pin,manifest,"reopen")
    finally:
        wait_worker_idle(exe.parent)
        if operate("restore",exe,pin,manifest)!="restored":raise RuntimeError("R35_FINAL_RESTORE")
    if exact_originals(exe.parent)!=before:raise RuntimeError("R35_FINAL_ORIGINALS")
    if read(sidecar(exe.parent)/"unity-r2.sqlite3")!=second:
        raise RuntimeError("R35_FINAL_RESTORE_MEMORY_DRIFT")
    return {"version":version,"backend":backend,"arch":arch,"pass":True,"metadata_fixture_only":True,
            "real_opus_worker":True,"relocated":True,"originals_unchanged":True,"worker_stopped":True,
            "restored":True,"memory":reopened(first,second),"memory_after_restore_verified":True,
            "native_render_certified":False}
def main():
    a=argparse.ArgumentParser();a.add_argument("--source",type=Path,required=True)
    a.add_argument("--out",type=Path,required=True);v=a.parse_args()
    if os.name!="nt" or v.out.exists():raise ValueError("R35_WINDOWS")
    report={"schema":"unity-r35-live-families-v1","pass":False,"cases":[],"native_render_certified":False}
    try:
        with tempfile.TemporaryDirectory(prefix="r35-live-") as d:
            root=Path(d);work=root/"work";work.mkdir();worker,engine,_=build_worker(v.source,work)
            package=root/"owner.zip";pins=build_package(worker,engine,package)
            for i,case in enumerate(CASES):
                report["failed_case"]={"version":case[0],"backend":case[1],"arch":case[2]}
                sub=root/str(i);sub.mkdir();item=one(sub,case,package,pins)
                report["cases"].append(item);print("UNITY_R35_LIVE_CASE "+json.dumps(item),flush=True)
                del report["failed_case"]
        report["pass"]=len(report["cases"])==4 and all(x["pass"] for x in report["cases"])
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        code=str(error)
        report["failure"]=code if code in ("UNITY_RUNTIME_MOVE_BUSY","UNITY_RUNTIME_MOVE_POSTCONDITION",
                "UNITY_SESSION_OR_OPERATION_ACTIVE","R35_FIRST_RESTORE_MEMORY_DRIFT",
                "R35_FINAL_RESTORE_MEMORY_DRIFT") else type(error).__name__
        raise
    finally:
        with v.out.open("x",encoding="utf8") as out:json.dump(report,out,indent=2)
    if not report["pass"]:raise RuntimeError("R35_LIVE_HELD")
if __name__=="__main__":main()
