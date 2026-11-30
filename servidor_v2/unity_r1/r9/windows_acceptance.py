"""Local Windows SDK acceptance for an authorized, activated Unity editor.
Uses only this repository's fixture and previously verified R8 worker/models.
No editor/credentials download or game modification; no native evidence invented.
"""
import argparse,contextlib,json,os,shutil,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
from prepare_r9 import assemble,VERSIONS
sys.path.insert(0,str(HERE.parent/"r8"))
from installer import build_package,install,restore,sidecar,operation_lock
from player import inspect,digest

def make_player_project(project,version):
    assemble(project,version)
    folder=project/"Assets/Player";folder.mkdir()
    shutil.copyfile(HERE/"WindowsPlayerFixture.cs",folder/"WindowsPlayerFixture.cs")
    # Predefined Assembly-CSharp contains the authored fixture component;
    # it references the already autoReferenced presentation assembly.
    shutil.copyfile(HERE/"WindowsFixtureBuild.cs",project/"Assets/Editor/WindowsFixtureBuild.cs")

def build_args(editor,project,backend,exe,log):
    if backend not in ("mono","il2cpp"):raise ValueError("backend")
    return [str(editor),"-batchmode","-quit","-projectPath",str(project),"-buildTarget","Win64",
            "-executeMethod","WindowsFixtureBuild.Build","--ia-backend",backend,"--ia-output",str(exe),"-logFile",str(log)]
def player_args(exe,approval,manifest,receipt,reopened):
    return [str(exe),"-screen-width","1024","-screen-height","768","-screen-fullscreen","0",
            "--ia-fixture-exe",str(exe),"--ia-approval",approval,"--ia-manifest",manifest,
            "--ia-result",str(receipt),"--ia-reopen","1" if reopened else "0"]
def verify_receipt(path,version,backend,reopen):
    if not path.is_file() or path.stat().st_size>65536:raise RuntimeError("UNITY_R9_NATIVE_RECEIPT_ABSENT")
    data=json.loads(path.read_text(encoding="utf-8-sig"))
    if data.get("schema")!="ia-unity-r12-player-evidence-v1" or data.get("unity")!=version or data.get("backend")!=backend or data.get("reopened") is not reopen:
        raise RuntimeError("UNITY_R9_PLAYER_IDENTITY")
    for key in ("first_view_spanish","original_controls","choice_action","glyph_geometry","complete_rich_text","dynamic_values","dynamic_restore","framebuffer_visible"):
        if data.get(key) is not True:raise RuntimeError("UNITY_R9_NATIVE_RENDER_INCOMPLETE")
    return data
def exact_originals(root):
    return {f.relative_to(root).as_posix():digest(f) for f in root.rglob("*") if f.is_file() and "IA Traductora" not in f.relative_to(root).parts}
def wait_worker_idle(game,seconds=120):
    # The first player's EOF may close the worker asynchronously. Never start
    # the second player until the prior owned session releases its OS lock.
    deadline=time.monotonic()+seconds
    while True:
        try:
            with operation_lock(sidecar(game)):return
        except RuntimeError as error:
            if str(error)!="UNITY_SESSION_OR_OPERATION_ACTIVE" or time.monotonic()>=deadline:raise
            time.sleep(.25)
def run(editor,worker,engine,version,backend,evidence):
    if os.name!="nt":raise RuntimeError("UNITY_R9_WINDOWS_EDITOR_REQUIRED")
    if version not in VERSIONS or not editor.is_file() or not worker.is_file() or not engine.is_dir() or evidence.exists():
        raise ValueError("paths-or-version")
    with tempfile.TemporaryDirectory(prefix="ia-unity-r9-") as d:
        root=Path(d);project=root/"project";make_player_project(project,version)
        game=root/"game";game.mkdir();exe=game/"Game.exe"
        subprocess.run(build_args(editor,project,backend,exe,root/"editor.log"),check=True,timeout=3600)
        info=inspect(exe)
        if info["backend"]!=backend or info["arch"]!="x64" or info["version"]!=version or info["route"]=="hold":
            raise RuntimeError("UNITY_R9_NATIVE_DETECTION_MISMATCH")
        assembly="GameAssembly.dll" if backend=="il2cpp" else "Game_Data/Managed/Assembly-CSharp.dll"
        approval={"schema":"ia-unity-owner-v1","exe":exe.name,"exe_sha256":digest(exe),"backend":backend,
                  "adapter":assembly,"adapter_sha256":digest(game/assembly),"protocol":"ia-unity-mailbox-v1","launch":"native-owner","version":version}
        receipt=game/"unity-translation-owner.json";receipt.write_text(json.dumps(approval),encoding="utf8");pin=digest(receipt)
        # Ensure the original fixture/save bytes do not change during installation.
        save=game/"save.dat";save.write_bytes(b"fixture-save-original");before=exact_originals(game)
        package=root/"worker.zip";pins=build_package(worker,engine,package)
        if install(exe,package,pins["package_sha256"],pins["manifest_sha256"],pin)!="installed":raise RuntimeError("install")
        reports=[]
        try:
            for reopened in (False,True):
                path=root/("reopened.json" if reopened else "first.json")
                result=subprocess.run(player_args(exe,pin,pins["manifest_sha256"],path,reopened),timeout=420)
                if result.returncode!=0:raise RuntimeError("UNITY_R9_PLAYER_FAILED")
                reports.append(verify_receipt(path,version,backend,reopened))
                wait_worker_idle(game)
            cache=sidecar(game)/"unity-r2.sqlite3"
            # Wait for the owned worker lock to be released, not for an arbitrary PID.
            deadline=time.monotonic()+120
            while True:
                try:
                    if restore(game,pins["manifest_sha256"],pin)!="restored":raise RuntimeError("restore")
                    break
                except RuntimeError as error:
                    if str(error)!="UNITY_SESSION_OR_OPERATION_ACTIVE" or time.monotonic()>=deadline:raise
                    time.sleep(.25)
            with contextlib.closing(sqlite3.connect(cache)) as db:
                if db.execute("PRAGMA integrity_check").fetchone()!=("ok",) or db.execute("SELECT count(*) FROM queue WHERE state='done'").fetchone()[0]!=3 or db.execute("SELECT max(attempts) FROM queue").fetchone()!=(1,):
                    raise RuntimeError("UNITY_R9_NATIVE_MEMORY")
                expected={"<color=#f00>Thank you for your help.</color>","<b>おはようございます。</b> [Enter]","<color=red>Coins:</color> {count}"}
                if {row[0] for row in db.execute("SELECT source FROM queue")}!=expected:
                    raise RuntimeError("UNITY_R12_NATIVE_TEMPLATE_MEMORY")
            # Ignore nothing in the original game directory.
            if exact_originals(game)!=before:raise RuntimeError("UNITY_R9_ORIGINALS_CHANGED")
            moved=root/"relocated";game.rename(moved)
            if exact_originals(moved)!=before:raise RuntimeError("UNITY_R9_RELOCATED_ORIGINALS_CHANGED")
        except BaseException:
            # Do not declare certification if any of the native gates failed.
            raise
        result={"schema":"ia-unity-r12-windows-acceptance-v1","unity":version,"backend":backend,"reports":reports,"save_unchanged":True,"relocated":True}
    # Publication follows successful cleanup, never partial evidence.
    with evidence.open("x",encoding="utf8") as f:json.dump(result,f,indent=2)
    print("UNITY_R12_NATIVE_WINDOWS_ACCEPTANCE_PASS",version,backend)
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for name in ("editor","worker","engine","evidence"):a.add_argument("--"+name,required=True,type=Path)
    a.add_argument("--version",required=True,choices=sorted(VERSIONS));a.add_argument("--backend",required=True,choices=("mono","il2cpp"));v=a.parse_args()
    run(v.editor,v.worker,v.engine,v.version,v.backend,v.evidence)
