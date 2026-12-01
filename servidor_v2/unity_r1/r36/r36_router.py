"""Final bounded native profiles. Unrecognized games get diagnostics only."""
import argparse,os,subprocess,sys,tempfile
from pathlib import Path
import r36_approval as a
import r36_journal as journal
import r32_router as previous
import r32_il2cpp as prior_il
import r32_transaction as prior_tx
import integrated as mono
import quest_extension as quest
import r35_catalog as typed
import frozen_bridge as bridge
from player import inspect,inside,ordinary
from installer import sidecar,operation_lock
from closed_game import ensure_closed

SCHEMA="ia-unity-r36-pilot-v1"
MONO=previous.MONO
IL=previous.a.PROFILE
CODES=("UNITY_R36_APPROVAL","UNITY_R36_SOURCE_HELD","UNITY_R36_PARSER_HELD",
       "UNITY_R36_JOURNAL_HELD","UNITY_R36_RESTORE_LEGACY","UNITY_R36_OPERATION_HELD")
def choose(exe):
    info=inspect(exe)
    if info.get("route")=="hold" or info.get("steam"):return "none"
    p=previous.choose(exe)
    if p==MONO:return "mono" if info["arch"]=="x64" else "mono-legacy"
    if p==IL:return "il2cpp"
    return "none"
def targets(kind):return a.MONO_TARGETS if kind=="mono" else a.IL_TARGETS
def cache_name(kind):return "r36-"+kind
def registered(exe,doc,kind):
    if kind=="mono":
        root,_=mono.base.old.registered(exe)
        if inspect(exe)["arch"]!="x64" or quest.discover(quest.source_files(root))!=doc["discovery"]["mono"]:
            raise ValueError("UNITY_R36_SOURCE_HELD")
        return root
    if kind=="il2cpp":return prior_il.old.registered(exe,doc["base"]["base"])
    raise ValueError("UNITY_R36_SOURCE_HELD")
def verify_full(root,doc,kind,owned):
    if kind=="il2cpp":
        prior_tx.state_hashes(prior_tx.inventory(root),doc["base"]["base"]["inventory"],targets(kind),owned)
def checked_state(exe,doc,kind):
    root=registered(exe,doc,kind);side=mono.base.old.owned_side(root)
    cache=side/cache_name(kind) if side is not None else None
    owned=cache is not None and journal.present(cache)
    if owned:
        journal.verify(cache,targets(kind),a.pin(doc))
        verify_full(root,doc,kind,True)
        return journal.state(root,targets(kind),True)
    # An old owned installation must be restored by its own earlier receipt.
    # Never adopt unowned bytes or interpret a foreign story locale as ours.
    if kind=="mono" and journal.current(root,list(a.MONO_TARGETS)[-1]) is not None:
        raise ValueError("R36_FOREIGN_STORY")
    old=mono.status(exe)["state"] if kind=="mono" else prior_il.status(exe,doc["base"])
    if old in ("installed","pending","legacy"):return "legacy"
    if old not in ("available","restored"):raise ValueError("UNITY_R36_SOURCE_HELD")
    verify_full(root,doc,kind,False)
    journal.state(root,targets(kind),False)
    return old
def prepare_local(exe,out,doc,kind):
    root=registered(exe,doc,kind)
    if not ordinary(out,True) or list(out.iterdir()):raise ValueError("R36_CANDIDATE_DIRECTORY")
    verify_full(root,doc,kind,False);journal.state(root,targets(kind),False)
    if kind=="mono":
        values,_=bridge.rebuild(exe,doc["mono_bridge"])
        extended=quest.payloads(quest.source_files(root),doc["mono_bridge"]["plans"]["quest"],
                                values["quest"],doc["plan"]["mono"])
        data=[values["catalog"],values["menu"],extended["_TUTOR__"],extended["_BRISIEN"]]
    else:
        base=out/"base";base.mkdir();prior_il.prepare_local(exe,base,doc["base"])
        raw=inside(base,"02-new.bin").read_bytes();table=inside(base,"00-new.bin").read_bytes()
        rows=[]
        for row in doc["plan"]["il2cpp"]:
            typed.inventory.answer(row,row["answer"])
            rows.append({k:v for k,v in row.items() if k not in ("role","priority")})
        ext=out/"combined";ext.mkdir()
        proof=typed.build(root/a.old.AA,raw,{a.old.m.BUNDLE:table},rows,ext,
                          audit_addresses=sorted(typed.tables.previous.EXPECTED))
        a.proof_gate({**proof,"r34_plan_sha256":typed.PLAN_PIN})
        if {**proof,"r34_plan_sha256":typed.PLAN_PIN}!=doc["proof"]:raise ValueError("R36_TYPED_PROOF")
        data=[inside(ext,"00.bundle").read_bytes(),inside(base,"01-new.bin").read_bytes(),
              inside(ext,"catalog.json").read_bytes()]
    for i,(value,(_,(_,want))) in enumerate(zip(data,targets(kind).items(),strict=True)):
        if journal.sha(value)!=want:raise ValueError("R36_NATIVE_OUTPUT_HASH")
        with (out/journal.names(i)[1]).open("xb") as stream:stream.write(value)
def prepare_child(exe,out,kind):
    cmd=[sys.executable] if getattr(sys,"frozen",False) else [sys.executable,str(Path(__file__).with_name("entry.py"))]
    cmd+=["--r36-build","--exe",str(exe),"--out",str(out),"--kind",kind]
    try:
        proc=subprocess.run(cmd,check=False,timeout=720,stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            **({"creationflags":getattr(subprocess,"CREATE_NO_WINDOW",0)} if os.name=="nt" else {}))
        if proc.returncode:raise RuntimeError("UNITY_R36_PARSER_HELD")
    except (OSError,subprocess.TimeoutExpired):raise RuntimeError("UNITY_R36_PARSER_HELD") from None
def operate(action,exe,source,doc,kind,closed=ensure_closed,build=prepare_child):
    if kind=="mono-legacy":
        return previous.execute(action,exe,source)["state"]
    root=registered(exe,doc,kind);closed(exe)
    state=checked_state(exe,doc,kind)
    if state=="legacy":
        if action!="restore":raise ValueError("UNITY_R36_RESTORE_LEGACY")
        if kind=="mono":mono.restore(exe,closed=closed)
        else:prior_il.restore(exe,doc["base"],closed=closed)
        result=checked_state(exe,doc,kind)
        if result not in ("available","restored"):raise ValueError("UNITY_R36_RESTORE_LEGACY")
        return result
    if state not in ("available","restored","pending","installed") or (action=="restore" and state=="available"):
        raise ValueError("UNITY_R36_OPERATION_HELD")
    side=sidecar(root,action=="install");cache=side/cache_name(kind)
    with operation_lock(side):
        closed(exe);state=checked_state(exe,doc,kind)
        if state not in ("available","restored","pending","installed"):raise ValueError("UNITY_R36_OPERATION_HELD")
        if action=="install" and not journal.present(cache):
            with tempfile.TemporaryDirectory(prefix="unity-r36-candidate-") as d:
                out=Path(d);build(exe,out,kind);closed(exe)
                verify_full(root,doc,kind,False)
                journal.publish(root,side,cache,targets(kind),a.pin(doc),out)
        if not journal.present(cache):raise ValueError("UNITY_R36_JOURNAL_HELD")
        result=journal.transition(root,cache,targets(kind),a.pin(doc),action=="install",lambda:closed(exe))
        verify_full(root,doc,kind,True)
        return result
def report(kind,state):
    return {"schema":SCHEMA,"profile":MONO if kind.startswith("mono") else IL if kind=="il2cpp" else "none",
            "state":state,"rows":{"mono":45,"mono-legacy":42,"il2cpp":30}.get(kind,0),
            "native_certified":False,"full_install":False}
def execute(action,exe,source=None):
    exe=Path(exe).absolute()
    try:kind=choose(exe)
    except (OSError,ValueError,RuntimeError):kind="none"
    if kind=="none":
        if action=="status":return report(kind,"unsupported")
        raise ValueError("UNITY_R36_SOURCE_HELD")
    if kind=="mono-legacy":
        r=previous.execute(action,exe,source);return report(kind,r["state"])
    try:doc=a.load()
    except Exception:raise ValueError("UNITY_R36_APPROVAL") from None
    if action=="status":
        try:return report(kind,checked_state(exe,doc,kind))
        except (OSError,ValueError,RuntimeError,KeyError,TypeError):return report(kind,"conflict")
    if action=="install" and source is not None and ordinary(source) or action=="restore" and source is None:
        return report(kind,operate(action,exe,source,doc,kind))
    raise ValueError("UNITY_R36_OPERATION_HELD")
def main(argv):
    p=argparse.ArgumentParser();p.add_argument("action",choices=("status","install","restore"))
    p.add_argument("--exe",type=Path,required=True);p.add_argument("--source",type=Path)
    v=p.parse_args(argv)
    try:
        if v.action=="status" and v.source is not None:raise ValueError("UNITY_R36_OPERATION_HELD")
        result=execute(v.action,v.exe,v.source)
    except Exception as e:
        code=str(e)
        print(code if code in CODES or code in ("UNITY_R15_CLOSE_GAME_FIRST","UNITY_R15_PROCESS_QUERY","UNITY_R15_WINDOWS_REQUIRED","UNITY_SESSION_OR_OPERATION_ACTIVE") else "UNITY_R36_OPERATION_HELD",file=sys.stderr)
        return 2
    import json
    print(json.dumps(result,separators=(",",":")));return 0
