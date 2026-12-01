"""Run only the newly authored Unity fixture on an already activated SDK.
No account/activation secrets, third-party game launches, or public binary output.
"""
import argparse,json,os,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
for part in ("r2","r5","r8","r9","r11","r13"):
    sys.path.insert(0,str(ROOT/part))
from local_qa import select_editor,run_activation,build_worker,diagnose,write_report
from prepare import assemble,VERSIONS,MODERN
from player import inspect,digest
from installer import build_package,install,restore,sidecar
from windows_acceptance import exact_originals,wait_worker_idle
from memory_evidence import read,reopened

FIELDS=("first_visible_complete","blank_before_reveal","original_controls","native_pointer_dispatch",
        "dynamic_values","exact_restore","ugui_2x","ugui_3x","late_original_preserved","real_framebuffer")

def verify_receipt(value,version,backend,reopen,res):
    if not isinstance(value,dict) or (value.get("schema"),value.get("unity"),value.get("backend"),value.get("reopened"),
        value.get("width"),value.get("height"))!=("unity-r33-owner-native-v1",version,backend,reopen,*res):
        raise ValueError("R33_NATIVE_IDENTITY")
    if any(value.get(k) is not True for k in FIELDS) or value.get("tmp_full_animation") is not (version in MODERN):
        raise ValueError("R33_NATIVE_GATE")
    for key,minimum in (("hidden_frames",1),("first_frame_pixels",80),("layout_2x_pixels",20),("layout_3x_pixels",20)):
        if type(value.get(key)) is not int or value[key]<minimum:raise ValueError("R33_NATIVE_PIXELS")
    return value

def run_backend(editor,version,backend,worker,engine,root):
    project=root/"project";assemble(project,version);game=root/"game";game.mkdir();exe=game/"Game.exe";log=root/"build.log"
    cmd=[str(editor),"-batchmode","-quit","-projectPath",str(project),"-buildTarget","Win64",
         "-executeMethod","R33Build.Run","--r33-version",version,"--r33-backend",backend,
         "--r33-output",str(exe),"-logFile",str(log)]
    rc=subprocess.run(cmd,check=False,timeout=3600).returncode
    if rc!=0 or not exe.is_file():raise RuntimeError(diagnose(log,False))
    info=inspect(exe)
    if (info["backend"],info["arch"],info["version"])!=(backend,"x64",version) or info["route"]=="hold":
        raise ValueError("R33_PLAYER_IDENTITY")
    adapter="GameAssembly.dll" if backend=="il2cpp" else "Game_Data/Managed/Assembly-CSharp.dll"
    approval=game/"unity-translation-owner.json"
    write_report(approval,{"schema":"ia-unity-owner-v1","exe":exe.name,"exe_sha256":digest(exe),
        "backend":backend,"adapter":adapter,"adapter_sha256":digest(game/adapter),
        "protocol":"ia-unity-mailbox-v1","launch":"native-owner","version":version})
    pin=digest(approval);(game/"save.dat").write_bytes(b"r33-original-qa-save")
    before=exact_originals(game)
    package=root/"worker.zip";pins=build_package(worker,engine,package)
    if install(exe,package,pins["package_sha256"],pins["manifest_sha256"],pin)!="installed":raise RuntimeError("R33_INSTALL")
    receipts=[];snapshots=[]
    try:
        for reopen,res in ((False,(960,720)),(True,(1024,768))):
            output=root/("reopened.json" if reopen else "first.json")
            args=[str(exe),"-screen-width",str(res[0]),"-screen-height",str(res[1]),"-screen-fullscreen","0",
                "-logFile",str(root/("reopen.log" if reopen else "first.log")),
                "--ia-fixture-exe",str(exe),"--ia-approval",pin,"--ia-manifest",pins["manifest_sha256"],
                "--r33-result",str(output),"--r33-reopen","1" if reopen else "0"]
            rc=subprocess.run(args,cwd=game,check=False,timeout=420).returncode
            if rc or not output.is_file() or output.stat().st_size>16384:raise RuntimeError("R33_NATIVE_HELD")
            receipts.append(verify_receipt(json.loads(output.read_text(encoding="utf-8-sig")),version,backend,reopen,res))
            wait_worker_idle(game)
            snapshots.append(read(sidecar(game)/"unity-r2.sqlite3"))
            if exact_originals(game)!=before:raise RuntimeError("R33_ORIGINALS")
    finally:
        wait_worker_idle(game)
        if restore(game,pins["manifest_sha256"],pin)!="restored":raise RuntimeError("R33_RESTORE")
    if exact_originals(game)!=before:raise RuntimeError("R33_FINAL_ORIGINALS")
    moved=root/"relocated";game.rename(moved)
    if exact_originals(moved)!=before:raise RuntimeError("R33_RELOCATED")
    return {"backend":backend,"pass":True,"sessions":receipts,"memory":reopened(*snapshots),
            "worker_stopped":True,"originals_unchanged":True,"save_unchanged":True,"relocated":True}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--version",choices=VERSIONS,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--editor",type=Path);p.add_argument("--source",type=Path)
    p.add_argument("--prepare-only",action="store_true")
    v=p.parse_args()
    if v.out.exists() or v.out.is_symlink():p.error("output must be new")
    if not v.prepare_only and not v.source:p.error("authorized exact R46 executable required")
    v.out=v.out.absolute();v.out.mkdir(parents=True)
    result={"schema":"unity-r33-local-native-v1","version":v.version,"pass":False,"native_render_certified":False,
            "all_versions_certified":False,"backends":[]}
    try:
        if v.prepare_only:
            assemble(v.out/"project",v.version);result["state"]="PREPARED_ONLY";return 0
        if os.name!="nt":result["state"]="HOLD_WINDOWS_EDITOR_REQUIRED";return 2
        try:editor=select_editor(v.version,v.editor)
        except ValueError:result["state"]="HOLD_EDITOR_NOT_INSTALLED";return 2
        activation=run_activation(editor,v.version,v.out)
        result["activation"]=activation
        if not activation["activated_editor_executed"]:result["state"]=activation["state"];return 2
        with tempfile.TemporaryDirectory(prefix="unity-r33-native-") as d:
            root=Path(d);work=root/"worker";work.mkdir()
            worker,engine,_=build_worker(v.source.resolve(strict=True),work)
            for backend in ("mono","il2cpp"):
                b=root/backend;b.mkdir()
                try:result["backends"].append(run_backend(editor,v.version,backend,worker,engine,b))
                except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):
                    result["backends"].append({"backend":backend,"pass":False,"state":"HOLD_NATIVE_BACKEND"})
        result["pass"]=len(result["backends"])==2 and all(x["pass"] for x in result["backends"])
        result["native_render_certified"]=result["pass"]
        result["state"]="PASS_EXACT_OWNER_FIXTURE" if result["pass"] else "HOLD_NATIVE_BACKEND"
        return 0 if result["pass"] else 2
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        result["state"]="HOLD_PREPARATION_OR_WORKER";return 2
    finally:
        write_report(v.out/"report.json",result)
        print("UNITY_R33_"+result.get("state","HOLD"),flush=True)
if __name__=="__main__":raise SystemExit(main())
