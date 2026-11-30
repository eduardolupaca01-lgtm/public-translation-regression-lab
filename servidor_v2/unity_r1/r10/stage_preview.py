"""Stage a pinned, disposable Servidor source tree for R10 preview compilation.
Original tracked files are never modified. Only the new slot, routing and theme
are changed in the copy. The Unity worker is embedded from this turn's build.
"""
import argparse,hashlib,shutil
from pathlib import Path
HERE=Path(__file__).resolve().parent
PINS={"ui_windows.go":"0919831679912351d3c01a532c01335b5cab4034","ui_renpy_windows.go":"8ddec3404dabb923ee9e0e5652ec21197d5e1618","ui_theme_windows.go":"01dbbdb171158abe41f0a00cf0aca29668853dc9"}
def blob(data):return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def once(s,old,new):
    if s.count(old)!=1:raise ValueError("unexpected-overlay-marker:"+old[:55])
    return s.replace(old,new,1)
def stage(source,dest,worker):
    source=Path(source).resolve(strict=True);dest=Path(dest).absolute();worker=Path(worker).resolve(strict=True)
    if dest.exists() or dest.is_symlink() or dest.is_relative_to(source):raise ValueError("unsafe-stage")
    if worker.stat().st_size<1024:raise ValueError("worker-size")
    with worker.open("rb") as f:
        if f.read(2)!=b"MZ":raise ValueError("worker-pe")
    src=source/"cmd/servidor"
    original={name:(src/name).read_bytes() for name in PINS}
    # Git may have checked the source out with CRLF; compare exact LF blobs.
    originals={name:data.replace(b"\r\n",b"\n") for name,data in original.items()}
    for name,data in originals.items():
        if blob(data)!=PINS[name]:raise ValueError("source-pin:"+name)
    ui=originals["ui_windows.go"].decode("utf8")
    ui=once(ui,"    godotBtn uintptr","    unityBtn uintptr\n    unityActive bool\n    unityInfo,unityInput,unityBrowse,unityCheck,unityInstall,unityLogs,unityStatus uintptr\n    unityFile,unityLogText,unityResult string\n    godotBtn uintptr")
    ui=once(ui,'\"Servidor R46 — cuatro motores (Godot piloto)\"','\"Servidor R47 — UNITY diagnóstico (QA)\"')
    ui=once(ui,'\"Servidor R46\",0,30,20','\"Servidor R47 · QA\",0,30,20')
    ui=once(ui,'[]string{\"REN\\'PY\",\"RPG\",\"WEB\",\"GODOT\",\"05\",\"+\"}','[]string{\"REN\\'PY\",\"RPG\",\"WEB\",\"GODOT\",\"UNITY\",\"+\"}')
    ui=once(ui,'label!=\"REN\\'PY\"&&label!=\"GODOT\"','label!=\"REN\\'PY\"&&label!=\"GODOT\"&&label!=\"UNITY\"')
    ui=once(ui,'if label==\"GODOT\"{ui.godotBtn=control}','if label==\"GODOT\"{ui.godotBtn=control}\n        if label==\"UNITY\"{ui.unityBtn=control}')
    ui=once(ui,"    iaCreateGodotControls(ui)\n","    iaCreateGodotControls(ui)\n    iaCreateUnityControls(ui)\n")
    ui=once(ui,"ui.godotActive||ui.gameFile==","ui.godotActive||ui.unityActive||ui.gameFile==")
    ui=once(ui,"ui.renpyActive || ui.godotActive{return 0}","ui.renpyActive || ui.godotActive || ui.unityActive{return 0}")
    ui=once(ui,"&&!ui.renpyActive&&!ui.godotActive{","&&!ui.renpyActive&&!ui.godotActive&&!ui.unityActive{")
    ui=once(ui,"        case 303:\n","        case 304:\n            if lparam!=0&&lparam==ui.unityBtn{iaSwitchProgram(ui,4)}\n        case iaCmdUnityBrowse:\n            if lparam!=0&&lparam==ui.unityBrowse{iaUnitySelect(ui)}\n        case iaCmdUnityInspect:\n            if lparam!=0&&lparam==ui.unityCheck{iaUnityStart(ui)}\n        case iaCmdUnityInstall:\n            // Release HOLD: no route can dispatch installation.\n            if lparam!=0&&lparam==ui.unityInstall&&ui.unityActive&&!ui.busy{iaUnityLog(ui,\"[\"+unityHold+\"]\")}\n        case 303:\n")
    ui=once(ui,"                if ui.godotActive{\n","                if ui.unityActive{\n                    if err:=iaCopyDiagnostics(hwnd,ui.unityLogText);err!=nil{iaUnityLog(ui,\"IA_UNITY_COPIAR_ERROR\")}else{iaSet(ui.unityStatus,\"Diagnóstico Unity copiado.\")}\n                }else if ui.godotActive{\n")
    ui=once(ui,"    case iaWMGodotDone:\n","    case iaWMUnityDone:\n        iaUnityFinish(ui);return 0\n    case iaWMGodotDone:\n")
    switch=originals["ui_renpy_windows.go"].decode("utf8")
    switch=once(switch,"if ui.busy{return};ui.renpyActive=section==0;ui.webActive=section==2;ui.godotActive=section==3",
        "if ui.busy||section<0||section>4{return};ui.renpyActive=section==0;ui.webActive=section==2;ui.godotActive=section==3;ui.unityActive=section==4")
    switch=once(switch,'[]string{\"REN\\'PY\",\"RPG\",\"WEB\",\"GODOT\"}[section]','[]string{\"REN\\'PY\",\"RPG\",\"WEB\",\"GODOT\",\"UNITY\"}[section]')
    switch=once(switch,"iaRefreshRenpy(ui);iaRefreshGodot(ui)","iaRefreshRenpy(ui);iaRefreshGodot(ui);iaRefreshUnity(ui)")
    switch=once(switch,"ui.webBtn,ui.godotBtn,ui.hwnd","ui.webBtn,ui.godotBtn,ui.unityBtn,ui.hwnd")
    theme=originals["ui_theme_windows.go"].decode("utf8")
    theme=once(theme,"if id==iaCmdGodotBrowse||","if id==iaCmdUnityBrowse||id==iaCmdUnityInspect||id==iaCmdUnityInstall||id==iaCmdGodotBrowse||")
    theme=once(theme,"window==ui.renpyStatus{","window==ui.renpyStatus||window==ui.unityStatus{")
    theme=once(theme,"window==ui.renpyLogs{","window==ui.renpyLogs||window==ui.unityInput||window==ui.unityLogs{")
    theme=once(theme,'case 304: text=\"05\"','case 304: text=\"UNITY\"\n    case iaCmdUnityBrowse: text=\"EXE\"\n    case iaCmdUnityInspect: text=\"2. ANALIZAR UNITY\"\n    case iaCmdUnityInstall: text=\"INSTALAR (PENDIENTE)\"')
    theme=once(theme,"&&!iaCurrentUI.godotActive)","&&!iaCurrentUI.godotActive&&!iaCurrentUI.unityActive)")
    theme=once(theme,"||(id==303&&iaCurrentUI.godotActive)","||(id==303&&iaCurrentUI.godotActive)||(id==304&&iaCurrentUI.unityActive)")
    theme=once(theme,"if id==iaCmdInstall||id==iaCmdClone","if id==iaCmdUnityBrowse||id==iaCmdUnityInspect||id==iaCmdUnityInstall||id==iaCmdInstall||id==iaCmdClone")
    theme=once(theme,"if data.ItemState&4!=0&&(id==iaCmdInstall","if data.ItemState&4!=0&&(id==iaCmdUnityBrowse||id==iaCmdUnityInspect||id==iaCmdUnityInstall||id==iaCmdInstall")
    # Only the existing Servidor module and sources in an ephemeral directory.
    shutil.copytree(source,dest,ignore=shutil.ignore_patterns("__pycache__","bin","obj",".git","*.pyc"))
    target=dest/"cmd/servidor"
    for name,data in (("ui_windows.go",ui),("ui_renpy_windows.go",switch),("ui_theme_windows.go",theme)):
        (target/name).write_bytes(data.encode("utf8"))
    for name in ("unity_ui_windows.go","unity_ui_windows_test.go"):
        shutil.copyfile(HERE/name,target/name)
    shutil.copyfile(worker,target/"unity_r10_runtime.exe")
    for name,data in original.items():
        if (src/name).read_bytes()!=data:raise RuntimeError("original-modified")
    print("UNITY_R10_STAGED_PINNED_UI_ONLY")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("source","dest","worker"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();stage(a.source,a.dest,a.worker)
