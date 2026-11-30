"""R22: one closed-game, recoverable R20 + native R21 tutorial install.

Reuse the R20 catalogue/menu plans and the R21 neural quest contract. All
three resources are validated before publishing; interruption is resumable.
Only the exact registered Daggerfall Unity publisher profile is admitted.
"""
import argparse,contextlib,hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r20","r21","r2","r5","r8","r14","r15","r16","r18","r19_catalog"):
    sys.path.insert(0,str(HERE.parent/part))
import unified as base
import quest_locale as quest
from player import inside,ordinary,read_json,digest
from installer import sidecar,operation_lock,canonical
from loose_catalog import _write_new
from closed_game import ensure_closed

SCHEMA="ia-unity-r22-pilot-v1"
PLAN="r22-quest-plan.json"
RECEIPT="r22-quest-receipt.json"
# Official v1.1.1-cve-2025 Assets/StreamingAssets/Quests/_TUTOR__.txt Git blob.
# Recognize only the publisher bytes (LF/CRLF packaging and optional UTF-8 BOM).
SOURCE_BLOB="694829e0c881dc867b3d502b22abf2e839c45446"

def verify_source(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=quest.MAX_BYTES:
        raise ValueError("r22-source-size")
    normalized=raw.removeprefix(b"\xef\xbb\xbf").replace(b"\r\n",b"\n")
    if b"\r" in normalized:raise ValueError("r22-source-newline")
    variants=(raw,normalized,normalized.replace(b"\n",b"\r\n"))
    if not any(hashlib.sha1(b"blob "+str(len(v)).encode("ascii")+b"\0"+v).hexdigest()==SOURCE_BLOB for v in variants):
        raise ValueError("r22-publisher-quest-pin")
    quest.parse(raw)

def one_file(path):
    return ordinary(path) and path.stat().st_nlink==1

def source_bytes(root):
    source=inside(root,quest.SUFFIX)
    if not one_file(source) or not 0<source.stat().st_size<=quest.MAX_BYTES:
        raise ValueError("r22-source-file")
    raw=source.read_bytes();verify_source(raw)
    return raw

def target_path(root):
    parent=inside(root,quest.DEST.rsplit("/",2)[0],True)/"Quests"
    if base.old.present(parent) and not ordinary(parent,True):
        raise ValueError("r22-quest-dir")
    return parent/(quest.QUEST+"-LOC.txt")

def proof(raw,data):
    return canonical({"schema":SCHEMA,"source":quest.sha(raw),"target":quest.DEST,"output":quest.sha(data)})

def quest_info(root):
    raw=source_bytes(root);target=target_path(root);side=base.old.owned_side(root)
    plan=None;data=None;owned=False
    if side is not None:
        if base.old.present(side/"r21-quest-receipt.json"):
            raise ValueError("r21-independent-ownership")
        p=side/PLAN;r=side/RECEIPT
        if base.old.present(p):
            if not one_file(p):raise ValueError("r22-plan-file")
            plan=read_json(p);data=quest.render(raw,plan)
        if base.old.present(r):
            if data is None or not one_file(r) or r.read_bytes()!=proof(raw,data):
                raise ValueError("r22-quest-receipt")
            owned=True
    if base.old.present(target):
        if not owned or not one_file(target) or digest(target)!=quest.sha(data):
            raise ValueError("r22-foreign-quest")
        state="installed"
    elif owned:state="restored"
    elif plan is not None:state="prepared"
    else:state="available"
    return state,target,plan,data,raw

def status(exe):
    r=base.status(exe)
    def report(state,known=True):
        return {"schema":SCHEMA,"profile":base.old.PROFILE if known else "none",
                "state":state,"rows":base.ROWS+len(quest.RULES) if known else 0,
                "native_certified":False,"full_install":False}
    if r["state"]=="unsupported":return report("unsupported",False)
    try:
        root,_=base.old.registered(exe)
        if r["state"]=="conflict":return report("conflict")
        q,*_=quest_info(root)
        if r["state"]=="installed" and q=="installed":return report("installed")
        if r["state"] in ("installed","pending") or q=="installed":return report("pending")
        if r["state"]=="available" and q in ("available","prepared"):return report("available")
        return report("restored")
    except (OSError,ValueError,RuntimeError,TypeError,KeyError):
        return report("conflict")

def accepted(exe):
    if status(exe)["state"] not in ("available","pending","restored","installed"):
        raise ValueError("r22-conflict")

def prepare_all(exe,source,root,pins,side,client_factory):
    # Share one verified OPUS instance; no model load for a complete cached plan.
    with contextlib.ExitStack() as stack:
        shared=None
        @contextlib.contextmanager
        def factory(_):
            nonlocal shared
            if shared is None:shared=stack.enter_context(client_factory(source))
            yield shared
        _,_,plan,data,raw=quest_info(root)
        if plan is None:
            with factory(source) as (client,model):
                plan,failed=quest.prepare(root,raw,client,"r22-dfu-quest-"+model)
            if failed:raise ValueError("r22-quest-incomplete")
            data=quest.render(raw,plan)
            _write_new(side/PLAN,base.ordered_json(plan))
        cp,csv,menu_raw,mp=base.prepare(exe,source,root,pins,side,factory)
    return cp,csv,menu_raw,mp,plan,data,raw

def install(exe,source,client_factory=base.old.verified_client,closed=ensure_closed):
    root,pins=base.old.registered(exe);closed(exe);accepted(exe)
    side=sidecar(root,True)
    with operation_lock(side):
        closed(exe);accepted(exe)
        cp,csv,menu_raw,mp,qp,qdata,qraw=prepare_all(exe,source,root,pins,side,client_factory)
        translated=base.apply(menu_raw,mp)
        closed(exe);accepted(exe)
        qs,target,checked,actual,raw=quest_info(root)
        if (checked,actual,raw)!=(qp,qdata,qraw):raise ValueError("r22-quest-plan-drift")
        # Both receipts persist before the first game-owned file is changed.
        for p,want in ((side/RECEIPT,proof(qraw,qdata)),(side/base.RECEIPT,base.receipt(cp))):
            if base.old.present(p):
                if not one_file(p) or p.read_bytes()!=want:raise ValueError("r22-receipt")
            else:_write_new(p,want)
        closed(exe)
        state,dst,current,_,prior=base.csv_info(exe,root)
        if current!=cp:raise ValueError("r22-catalog-plan-drift")
        if state=="legacy":base.menu.replace_exact(dst,prior,csv)
        elif state in ("available","restored"):_write_new(dst,csv)
        elif state!="installed":raise ValueError("r22-catalog-conflict")
        if base.catalog.read_table(dst)!=cp["rows"]:raise ValueError("r22-catalog-roundtrip")
        closed(exe)
        m,_,_=base.menu.menu_info(root)
        if m=="restored":base.menu.replace_exact(base.menu.menu_path(root),menu_raw,translated)
        elif m!="installed":raise ValueError("r22-menu-conflict")
        closed(exe)
        qs,target,checked,actual,raw=quest_info(root)
        if (checked,actual,raw)!=(qp,qdata,qraw):raise ValueError("r22-quest-plan-drift")
        if qs!="installed":
            if not base.old.present(target.parent):target.parent.mkdir()
            if not ordinary(target.parent,True):raise ValueError("r22-quest-dir")
            _write_new(target,qdata)
        if not one_file(target) or target.read_bytes()!=qdata:raise ValueError("r22-quest-postcondition")
    report=status(exe)
    if report["state"]!="installed":raise RuntimeError("r22-incomplete")
    return report

def restore(exe,closed=ensure_closed):
    root,_=base.old.registered(exe);closed(exe)
    if status(exe)["state"] not in ("installed","pending","restored"):raise ValueError("r22-conflict")
    side=sidecar(root)
    with operation_lock(side):
        closed(exe)
        if status(exe)["state"] not in ("installed","pending","restored"):raise ValueError("r22-conflict")
        # Preflight every resource before touching any.
        qs,target,qp,qdata,qraw=quest_info(root)
        state,dst,cp,_,prior=base.csv_info(exe,root)
        m,raw,mp=base.menu.menu_info(root)
        if qs=="installed":
            if not one_file(target) or target.read_bytes()!=qdata:raise ValueError("r22-quest-changed")
            target.unlink()
        closed(exe)
        if m=="installed":base.menu.replace_exact(base.menu.menu_path(root),base.apply(raw,mp),raw)
        closed(exe)
        state,dst,cp,_,prior=base.csv_info(exe,root)
        if state in ("legacy","installed"):
            expected=cp["payload_sha256"] if state=="installed" else base.catalog.sha(prior)
            if not one_file(dst) or digest(dst)!=expected:raise ValueError("r22-catalog-changed")
            dst.unlink()
    report=status(exe)
    if report["state"]!="restored":raise RuntimeError("r22-restore-incomplete")
    return report

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument("action",choices=("status","install","restore"))
    p.add_argument("--exe",type=Path,required=True);p.add_argument("--source",type=Path);a=p.parse_args(argv)
    try:
        if a.action=="status" and a.source is None:r=status(a.exe)
        elif a.action=="install" and a.source is not None:r=install(a.exe,a.source)
        elif a.action=="restore" and a.source is None:r=restore(a.exe)
        else:raise ValueError("action")
    except Exception as e:
        print(str(e) if str(e) in ("UNITY_R15_CLOSE_GAME_FIRST","UNITY_R15_PROCESS_QUERY","UNITY_R15_WINDOWS_REQUIRED") else "UNITY_R22_OPERATION_HELD",file=sys.stderr)
        return 2
    print(json.dumps(r,separators=(",",":")));return 0

if __name__=="__main__":raise SystemExit(main())
