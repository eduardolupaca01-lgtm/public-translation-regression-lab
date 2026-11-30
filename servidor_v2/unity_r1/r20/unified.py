"""R20: one recoverable installation of the R19 catalogue + R18 native menu.
Exact documented publisher profile only. Never adopt a foreign CSV or overwrite
a changed original. No game code loading or modification.
"""
import argparse,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r15","r16","r18","r19_catalog"):sys.path.insert(0,str(HERE.parent/part))
import pilot as old
import combined as menu
import extended as catalog
from menu_table import translate,apply,KEYS
from player import inside,ordinary,read_json,digest
from installer import sidecar,operation_lock,canonical
from loose_catalog import DEST,encode_table,_write_new,expected_receipt
from closed_game import ensure_closed

SCHEMA="ia-unity-r20-pilot-v1"
PLAN="r20-catalog-plan.json"
RECEIPT="r20-catalog-receipt.json"
ROWS=34+len(KEYS)

def ordered_json(value):
    # Preserve CSV row order. A canonical sorted-key JSON plan alone does not
    # preserve the byte order of the actual language file.
    return json.dumps(value,ensure_ascii=True,separators=(",",":")).encode("utf8")

def checked_plan(exe,plan):
    if not isinstance(plan,dict) or set(plan)!={"schema","pins","rows","payload_sha256"} or plan["schema"]!=catalog.SCHEMA:raise ValueError("r20-plan")
    rebuilt=catalog.make_plan(exe,plan["pins"],plan["rows"])
    if rebuilt!=plan:raise ValueError("r20-plan-sha")
    # Reconstruct in the fixed, authored order even if JSON key order changes.
    raw=encode_table(rebuilt["rows"])
    if catalog.sha(raw)!=plan["payload_sha256"]:raise ValueError("r20-row-order")
    return rebuilt,raw

def receipt(plan):
    return canonical({"schema":"ia-unity-r20-catalog-receipt-v1","pins":plan["pins"],"target":DEST,"output":plan["payload_sha256"]})

def csv_info(exe,root):
    target=inside(root,DEST.rsplit("/",1)[0],True)/DEST.rsplit("/",1)[1]
    side=old.owned_side(root)
    prior=None;prior_raw=None;new=None;new_raw=None;authorized=False
    if side is not None:
        # R19 was an independent QA route. Never silently take its ownership.
        if any(old.present(side/n) for n in (catalog.PLAN,catalog.RECEIPT)):raise ValueError("r19-independent-ownership")
        p=side/old.PLAN;r=side/"r14-loose-csv.json"
        if old.present(p):
            prior=old.checked_plan(exe,read_json(p))
            if old.present(r):
                if not ordinary(r) or r.read_bytes()!=expected_receipt(prior):raise ValueError("prior-receipt")
                prior_raw=encode_table(prior["rows"])
        elif old.present(r):raise ValueError("prior-plan")
        p=side/PLAN;r=side/RECEIPT
        if old.present(p):
            new,new_raw=checked_plan(exe,read_json(p))
            if old.present(r):
                if not ordinary(r) or r.read_bytes()!=receipt(new):raise ValueError("r20-receipt")
                authorized=True
        elif old.present(r):raise ValueError("r20-plan-missing")
    if not old.present(target):
        state="restored" if (new is not None or prior is not None) else "available"
    else:
        if not ordinary(target) or target.stat().st_nlink!=1:raise ValueError("foreign-csv")
        current=digest(target)
        if authorized and current==new["payload_sha256"]:state="installed"
        elif prior_raw is not None and current==catalog.sha(prior_raw):state="legacy"
        else:raise ValueError("foreign-csv")
    return state,target,new,new_raw,prior_raw

def status(exe):
    def result(state,known=True):
        return {"schema":SCHEMA,"profile":old.PROFILE if known else "none","state":state,
                "rows":ROWS if known else 0,"native_certified":False,"full_install":False}
    try:root,_=old.registered(exe)
    except (OSError,ValueError,RuntimeError):return result("unsupported",False)
    try:
        state,_,_,_,_=csv_info(exe,root)
        m,_,_=menu.menu_info(root)
        if m=="conflict":return result("conflict")
        if state=="installed" and m=="installed":return result("installed")
        if state in ("installed","legacy") or m=="installed":return result("pending")
        if state=="available" and m=="available":return result("available")
        return result("restored")
    except (ValueError,OSError,RuntimeError,TypeError,KeyError):return result("conflict")

def prepare(exe,source,root,pins,side,client_factory):
    _,_,plan,_,_=csv_info(exe,root)
    m,raw,mp=menu.menu_info(root)
    if m=="conflict":raise ValueError("menu-conflict")
    if raw is None:
        raw=menu.backup_bytes(menu.menu_path(root))
        _write_new(side/menu.BACKUP,raw)
    if plan is None or mp is None:
        with client_factory(source) as (client,model):
            if plan is None:
                rows,failed=catalog.prepare(exe,pins,client,"r20-dfu-"+model)
                if failed:raise ValueError("r20-catalog-incomplete")
                plan=catalog.make_plan(exe,pins,rows)
                if len(plan["rows"])+len(KEYS)!=ROWS:raise ValueError("r20-row-count")
                _write_new(side/PLAN,ordered_json(plan))
            if mp is None:
                mp=translate(raw,client.infer)
                apply(raw,mp)
                _write_new(side/menu.PLAN,ordered_json(mp))
    plan,new_raw=checked_plan(exe,plan)
    return plan,new_raw,raw,mp

def install(exe,source,client_factory=old.verified_client,closed=ensure_closed):
    root,pins=old.registered(exe);closed(exe)
    if status(exe)["state"] not in ("available","pending","restored","installed"):raise ValueError("r20-conflict")
    side=sidecar(root,True)
    with operation_lock(side):
        closed(exe)
        if status(exe)["state"] not in ("available","pending","restored","installed"):raise ValueError("r20-conflict")
        plan,new_raw,raw,mp=prepare(exe,source,root,pins,side,client_factory)
        translated=apply(raw,mp)
        # Both plans and original menu backup exist before either resource
        # changes. Persist exact ownership before replacement; crash is resumable.
        r=side/RECEIPT
        if old.present(r):
            if not ordinary(r) or r.read_bytes()!=receipt(plan):raise ValueError("r20-receipt")
        else:_write_new(r,receipt(plan))
        closed(exe)
        state,target,current_plan,_,prior_raw=csv_info(exe,root)
        if current_plan!=plan:raise ValueError("r20-plan-drift")
        if state=="legacy":menu.replace_exact(target,prior_raw,new_raw)
        elif state in ("available","restored"):_write_new(target,new_raw)
        elif state!="installed":raise ValueError("r20-csv-conflict")
        if catalog.read_table(target)!=plan["rows"]:raise ValueError("r20-csv-roundtrip")
        closed(exe)
        m,_,_=menu.menu_info(root)
        if m=="restored":menu.replace_exact(menu.menu_path(root),raw,translated)
        elif m!="installed":raise ValueError("r20-menu-conflict")
    result=status(exe)
    if result["state"]!="installed":raise RuntimeError("r20-incomplete")
    return result

def restore(exe,closed=ensure_closed):
    root,_=old.registered(exe);closed(exe)
    if status(exe)["state"] not in ("installed","pending","restored"):raise ValueError("r20-conflict")
    side=sidecar(root)
    with operation_lock(side):
        closed(exe)
        if status(exe)["state"] not in ("installed","pending","restored"):raise ValueError("r20-conflict")
        # Preflight both resources before touching either.
        state,target,plan,_,prior_raw=csv_info(exe,root)
        m,raw,mp=menu.menu_info(root)
        if m=="installed":menu.replace_exact(menu.menu_path(root),apply(raw,mp),raw)
        closed(exe)
        state,target,plan,_,prior_raw=csv_info(exe,root)
        if state in ("legacy","installed"):
            wanted=plan["payload_sha256"] if state=="installed" else catalog.sha(prior_raw)
            if not ordinary(target) or target.stat().st_nlink!=1 or digest(target)!=wanted:raise ValueError("r20-csv-changed")
            target.unlink()
    result=status(exe)
    if result["state"]!="restored":raise RuntimeError("r20-restore-incomplete")
    return result

def main(argv=None):
    a=argparse.ArgumentParser();a.add_argument("action",choices=("status","install","restore"));a.add_argument("--exe",type=Path,required=True);a.add_argument("--source",type=Path);v=a.parse_args(argv)
    try:
        if v.action=="status":result=status(v.exe)
        elif v.action=="install" and v.source is not None:result=install(v.exe,v.source)
        elif v.action=="restore" and v.source is None:result=restore(v.exe)
        else:raise ValueError("action")
    except Exception as e:
        print(str(e) if str(e) in ("UNITY_R15_CLOSE_GAME_FIRST","UNITY_R15_PROCESS_QUERY","UNITY_R15_WINDOWS_REQUIRED") else "UNITY_R20_OPERATION_HELD",file=sys.stderr)
        return 2
    print(json.dumps(result,separators=(",",":")));return 0
if __name__=="__main__":raise SystemExit(main())
