"""R15 autonomous, deliberately restricted file-localization QA pilot.
No user supplies authorization hashes. Only the exact published R14 profile.
No game execution, modification of existing files, injection or external UI.
"""
import argparse,contextlib,json,os,re,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14"):sys.path.insert(0,str(HERE.parent/part))
from player import inspect,ordinary,inside,root_dir,read_json,digest
from installer import operation_lock,sidecar
from loose_catalog import (EXE,DATA,TABLE,DEST,SELECTED,PUBLISHED_PINS,profile,prepare,
    _verify_plan,_write_new,expected_receipt,publish_locked,restore_locked)
from opus_source import extract_models
from closed_game import ensure_closed
PAYLOAD_PIN="05a71cc4651418f4c693d9940634947b3be6a4bc0e83dc37f903dd28ffa8a48e"
MODEL_PIN="d4ff5c0d62c1de4f790d5042e9f4c1fa7ecb9bdc6a613e2a53f91d4867cca4e1"
PROFILE="dfu-2019.4.40f1-cve2025"
PLAN="r15-pilot-plan.json"
ANCHORS={"saveGame":r"guard|salv","loadGame":r"carg","gameSaved":r"guard|salv","gameLoaded":r"carg",
    "youHaveNoArrows":r"flecha","thingJustDied":r"muri|morir|fallec"}

def registered(exe):
    exe=Path(exe).absolute()
    if exe.name!=EXE:raise ValueError("unregistered-player")
    info=inspect(exe);pins=PUBLISHED_PINS.get(info["arch"])
    if not pins:raise ValueError("unregistered-player")
    root,_=profile(exe,pins)
    return root,dict(pins)

def owned_side(root):
    path=root
    for name in ("IA Traductora",".local","Unity"):
        path=path/name
        if not path.exists() and not path.is_symlink():return None
        if not ordinary(path,True):raise ValueError("unsafe-sidecar")
    return path

def present(path):return path.exists() or path.is_symlink()
def checked_plan(exe,plan):
    _verify_plan(exe,plan)
    if set(plan["rows"])!=set(SELECTED):raise ValueError("partial-pilot")
    if any(not re.search(ANCHORS[key],plan["rows"][key],re.I) for key in SELECTED):
        raise ValueError("pilot-semantic-gate")
    return plan
def status(exe):
    def report(state,known=False):
        return {"schema":"ia-unity-r15-pilot-v1","profile":PROFILE if known else "none",
            "state":state,"rows":len(SELECTED) if known else 0,"native_certified":False,"full_install":False}
    try:root,pins=registered(exe)
    except (OSError,ValueError,RuntimeError):return report("unsupported")
    try:
        target=inside(root,DATA+"/StreamingAssets/Text",True)/TABLE
        side=owned_side(root)
        plan_path=side/PLAN if side else None
        receipt=side/"r14-loose-csv.json" if side else None
        if plan_path is None or not present(plan_path):
            return report("conflict" if present(target) or (receipt and present(receipt)) else "available",True)
        plan=checked_plan(exe,read_json(plan_path))
        if plan["pins"]!=pins:return report("conflict",True)
        if not present(receipt):
            return report("conflict" if present(target) else "pending",True)
        if not ordinary(receipt) or receipt.read_bytes()!=expected_receipt(plan):return report("conflict",True)
        if not present(target):return report("restored",True)
        return report("installed" if ordinary(target) and digest(target)==plan["payload_sha256"] else "conflict",True)
    except (OSError,ValueError,RuntimeError):return report("conflict",True)

@contextlib.contextmanager
def verified_client(source):
    from unity_runtime import NeuralClient
    with tempfile.TemporaryDirectory(prefix="unity-r15-opus-") as d:
        engine=Path(d)/"engine"
        identity=extract_models(Path(source),engine,None,payload_pin=PAYLOAD_PIN)
        if identity!=MODEL_PIN:raise ValueError("model-identity")
        yield NeuralClient(engine),"r15-file-"+identity

def install_pilot(exe,source,client_factory=verified_client,closed=ensure_closed):
    root,pins=registered(exe)
    closed(exe)
    if status(exe)["state"] not in ("available","pending","restored","installed"):raise ValueError("pilot-conflict")
    side=sidecar(root,True)
    with operation_lock(side):
        closed(exe)
        current=status(exe)["state"]
        if current not in ("available","pending","restored","installed"):raise ValueError("pilot-conflict")
        path=side/PLAN
        if present(path):plan=checked_plan(exe,read_json(path))
        else:
            with client_factory(source) as (client,model):
                plan=checked_plan(exe,prepare(exe,pins,client,model))
            # JSON insertion order is preserved; the CSV digest depends on it.
            _write_new(path,json.dumps(plan,ensure_ascii=True,separators=(",",":")).encode("utf8"))
        closed(exe)
        publish_locked(exe,plan,side)
    result=status(exe)
    if result["state"]!="installed":raise RuntimeError("pilot-postcondition")
    return result

def restore_pilot(exe,closed=ensure_closed):
    root,_=registered(exe);closed(exe)
    side=sidecar(root)
    with operation_lock(side):
        closed(exe)
        current=status(exe)["state"]
        if current not in ("installed","restored"):raise ValueError("pilot-conflict")
        plan=checked_plan(exe,read_json(side/PLAN))
        restore_locked(exe,plan,side)
    result=status(exe)
    if result["state"]!="restored":raise RuntimeError("pilot-postcondition")
    return result

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument("action",choices=("status","install","restore"))
    p.add_argument("--exe",type=Path,required=True);p.add_argument("--source",type=Path)
    a=p.parse_args(argv)
    try:
        if a.action=="status":result=status(a.exe)
        elif a.action=="install" and a.source is not None:result=install_pilot(a.exe,a.source)
        elif a.action=="restore" and a.source is None:result=restore_pilot(a.exe)
        else:raise ValueError("action")
    except Exception as error:
        # Only these fixed messages are safe to report; no game paths or text.
        fixed=str(error)
        print(fixed if fixed in ("UNITY_R15_CLOSE_GAME_FIRST","UNITY_R15_PROCESS_QUERY","UNITY_R15_WINDOWS_REQUIRED")
              else "UNITY_R15_OPERATION_HELD",file=sys.stderr)
        return 2
    print(json.dumps(result,separators=(",",":")));return 0
if __name__=="__main__":raise SystemExit(main())
