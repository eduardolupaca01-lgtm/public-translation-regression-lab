"""R18: combined, recoverable documented-file pilot. Exact known DFU release only.
Original MainMenu bytes are backed up before replacement. R15 CSV is added
without replacing any existing CSV. Both plans persist before publication.
Multi-file publication is recoverable, not a single filesystem transaction.
"""
import argparse,contextlib,json,os,stat,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r15","r16"):sys.path.insert(0,str(HERE.parent/part))
import pilot as r15
from menu_table import apply,translate,sha,KEYS,MENU_SUFFIX
from player import ordinary,inside,read_json,digest
from installer import sidecar,operation_lock
from loose_catalog import prepare,_write_new,publish_locked,restore_locked
from closed_game import ensure_closed

MENU_PIN="c1e3b941275df3dc3f565422a5801e716163f0f64fd534643c7cc0c2e37edf6f"
BACKUP="r18-mainmenu.original"
PLAN="r18-mainmenu-plan.json"
SCHEMA="ia-unity-r18-pilot-v1"
ROWS=6+len(KEYS)
PUBLISHED_LIMIT=256*1024

def menu_path(root):
    target=inside(root,MENU_SUFFIX)
    if target.stat().st_size>PUBLISHED_LIMIT or target.stat().st_nlink!=1:raise ValueError("menu-file")
    return target
def backup_bytes(path):
    if not ordinary(path) or not 0<path.stat().st_size<=PUBLISHED_LIMIT:raise ValueError("backup-file")
    raw=path.read_bytes()
    if sha(raw)!=MENU_PIN:raise ValueError("backup-pin")
    return raw
def menu_info(root):
    target=menu_path(root);current=digest(target);side=r15.owned_side(root)
    if side is None:return ("available" if current==MENU_PIN else "conflict",None,None)
    backup=side/BACKUP;planpath=side/PLAN
    if not r15.present(backup):
        if r15.present(planpath) or current!=MENU_PIN:return "conflict",None,None
        return "available",None,None
    raw=backup_bytes(backup)
    if not r15.present(planpath):
        return ("available" if current==MENU_PIN else "conflict",raw,None)
    plan=read_json(planpath)
    translated=apply(raw,plan)
    if current==sha(translated):return "installed",raw,plan
    if current==MENU_PIN:return "restored",raw,plan
    return "conflict",None,None

def status(exe):
    def result(state,known=True):
        return {"schema":SCHEMA,"profile":r15.PROFILE if known else "none","state":state,
                "rows":ROWS if known else 0,"native_certified":False,"full_install":False}
    try:root,_=r15.registered(exe)
    except (ValueError,OSError,RuntimeError):return result("unsupported",False)
    try:
        csv=r15.status(exe)["state"]
        menu,_,_=menu_info(root)
        if csv in ("unsupported","conflict") or menu=="conflict":return result("conflict")
        if csv=="installed" and menu=="installed":return result("installed")
        if csv=="installed" or menu=="installed":return result("pending")
        if csv=="available" and menu=="available":return result("available")
        return result("restored")
    except (ValueError,OSError,RuntimeError,TypeError,KeyError):return result("conflict")

def replace_exact(target,before,after):
    # Cooperative same-game lock and closed-game checks are held by caller.
    # Stage on the same volume and preserve ordinary permission bits.
    if not ordinary(target) or target.stat().st_nlink!=1 or digest(target)!=sha(before):raise ValueError("menu-changed")
    mode=stat.S_IMODE(target.stat().st_mode)
    fd,name=tempfile.mkstemp(prefix=".ia-r18-",suffix=".tmp",dir=target.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,"wb") as f:f.write(after);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,mode)
        if not ordinary(target) or target.stat().st_nlink!=1 or digest(target)!=sha(before):raise ValueError("menu-changed")
        os.replace(tmp,target)
        if digest(target)!=sha(after):raise RuntimeError("menu-postcondition")
    finally:tmp.unlink(missing_ok=True)

def prepare_both(exe,source,root,pins,side,client_factory):
    csvpath=side/r15.PLAN
    state,raw,plan=menu_info(root)
    if state=="conflict":raise ValueError("menu-conflict")
    if raw is None:
        raw=backup_bytes(menu_path(root))
        _write_new(side/BACKUP,raw)
    csv=r15.checked_plan(exe,read_json(csvpath)) if r15.present(csvpath) else None
    if csv is None or plan is None:
        with client_factory(source) as (client,model):
            if csv is None:
                csv=r15.checked_plan(exe,prepare(exe,pins,client,model))
                _write_new(csvpath,json.dumps(csv,ensure_ascii=True,separators=(",",":")).encode("utf8"))
            if plan is None:
                plan=translate(raw,client.infer)
                apply(raw,plan) # validate before journaling
                _write_new(side/PLAN,json.dumps(plan,ensure_ascii=True,separators=(",",":")).encode("utf8"))
    return csv,raw,plan

def install(exe,source,client_factory=r15.verified_client,closed=ensure_closed):
    root,pins=r15.registered(exe);closed(exe)
    if status(exe)["state"] not in ("available","restored","pending","installed"):raise ValueError("r18-conflict")
    side=sidecar(root,True)
    with operation_lock(side):
        closed(exe)
        if status(exe)["state"] not in ("available","restored","pending","installed"):raise ValueError("r18-conflict")
        csv,raw,plan=prepare_both(exe,source,root,pins,side,client_factory)
        translated=apply(raw,plan);closed(exe)
        if status(exe)["state"]=="conflict":raise ValueError("r18-conflict")
        publish_locked(exe,csv,side)
        closed(exe)
        state,_,_=menu_info(root)
        if state=="restored":replace_exact(menu_path(root),raw,translated)
        elif state!="installed":raise ValueError("menu-conflict")
    report=status(exe)
    if report["state"]!="installed":raise RuntimeError("r18-incomplete")
    return report

def restore(exe,closed=ensure_closed):
    root,_=r15.registered(exe);closed(exe)
    if status(exe)["state"] not in ("installed","pending","restored"):raise ValueError("r18-conflict")
    side=sidecar(root)
    with operation_lock(side):
        closed(exe)
        if status(exe)["state"] not in ("installed","pending","restored"):raise ValueError("r18-conflict")
        state,raw,plan=menu_info(root)
        if state=="installed":replace_exact(menu_path(root),apply(raw,plan),raw)
        closed(exe)
        if r15.status(exe)["state"]=="installed":
            restore_locked(exe,r15.checked_plan(exe,read_json(side/r15.PLAN)),side)
    report=status(exe)
    if report["state"]!="restored":raise RuntimeError("r18-restore-incomplete")
    return report

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument("action",choices=("status","install","restore"))
    p.add_argument("--exe",type=Path,required=True);p.add_argument("--source",type=Path);a=p.parse_args(argv)
    try:
        if a.action=="status":result=status(a.exe)
        elif a.action=="install" and a.source is not None:result=install(a.exe,a.source)
        elif a.action=="restore" and a.source is None:result=restore(a.exe)
        else:raise ValueError("action")
    except Exception as error:
        print(str(error) if str(error) in ("UNITY_R15_CLOSE_GAME_FIRST","UNITY_R15_PROCESS_QUERY","UNITY_R15_WINDOWS_REQUIRED")
              else "UNITY_R18_OPERATION_HELD",file=sys.stderr);return 2
    print(json.dumps(result,separators=(",",":")));return 0
if __name__=="__main__":raise SystemExit(main())
