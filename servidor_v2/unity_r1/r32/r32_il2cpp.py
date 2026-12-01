"""Verified local contextual installer, separate durable journal, no game launch."""
import os,subprocess,sys,tempfile
from pathlib import Path
import r32_approval as a
import r32_transaction as t
import r29_il2cpp as old
import r30_translate as trans
from player import ordinary,inside
from installer import sidecar,operation_lock
from closed_game import ensure_closed

def approval_sha(doc):return a.labels.sha(a.labels.encode(doc))

def classify(actual,base,prior_owned,current_owned):
    if prior_owned:
        try:prior=old.t.state_hashes(actual,base["inventory"],a.previous.TARGETS,True)
        except ValueError:prior=None
        if prior in ("installed","pending"):return "legacy"
    return t.state_hashes(actual,base["inventory"],a.TARGETS,current_owned)

def status(exe,doc):
    root=old.registered(exe,doc["base"])
    side=old.pilot.owned_side(root)
    prior_owned=side is not None and t.present(side/old.t.CACHE)
    owned=side is not None and t.present(side/t.CACHE)
    if prior_owned:old.t.check_cache(side/old.t.CACHE,a.previous.TARGETS,old.approval_sha(doc["base"]))
    if owned:t.check_cache(side/t.CACHE,a.TARGETS,approval_sha(doc))
    return classify(t.inventory(root),doc["base"],prior_owned,owned)

def prepare_local(exe,out,doc):
    root=old.registered(exe,doc["base"])
    if t.inventory(root)!=doc["base"]["inventory"] or not ordinary(out,True) or list(out.iterdir()):
        raise ValueError("r32-candidate-preflight")
    base=out/"baseline";base.mkdir();old.prepare_local(exe,base,doc["base"])
    ext=out/"extended";ext.mkdir()
    a.extended.build(exe,ext,doc["discovery"],doc["plan"],doc["base"]["plan"],
                     (base/"02-new.bin").read_bytes())
    if a.labels.read(inside(ext,"proof.json"))!=a.PROOF:raise ValueError("r32-local-proof")
    sources=[ext/"00.bundle",base/"01-new.bin",ext/"catalog.json"]
    for i,((_,(_,pin)),p) in enumerate(zip(a.TARGETS.items(),sources,strict=True)):
        raw=t.file(p).read_bytes()
        if t.sha(raw)!=pin:raise ValueError("r32-candidate-pin")
        with (out/("%02d-new.bin"%i)).open("xb") as stream:stream.write(raw)

def prepare_child(exe,out):
    args=([sys.executable] if getattr(sys,"frozen",False)
          else [sys.executable,str(Path(__file__).with_name("entry.py"))])
    args+=["--r32-build","--exe",str(exe),"--out",str(out)]
    kw={"creationflags":getattr(subprocess,"CREATE_NO_WINDOW",0)} if os.name=="nt" else {}
    subprocess.run(args,check=True,timeout=600,stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**kw)

def install(exe,source,doc,closed=ensure_closed,client_factory=old.pilot.verified_client,build=prepare_child):
    exe=Path(exe).absolute();root=old.registered(exe,doc["base"]);closed(exe)
    if status(exe,doc) not in ("available","installed","pending","restored"):raise ValueError("r32-restore-legacy-first")
    side=sidecar(root,True)
    with operation_lock(side):
        closed(exe);current=status(exe,doc);cache=side/t.CACHE
        if current not in ("available","installed","pending","restored"):raise ValueError("r32-profile-held")
        if current=="available":
            with client_factory(source) as (client,model):
                if model!="r15-file-"+doc["base"]["plan"]["model_sha256"]:raise ValueError("r32-model-pin")
                counted=old.translate_labels.Counted(client)
                rows=old.translate_labels.prepare(root,doc["base"]["discovery"],counted,"r29-il2cpp-"+model)
                if rows!=doc["base"]["plan"]["rows"]:raise ValueError("r32-baseline-neural-output")
                new,_=trans.prepare(root,doc["discovery"],counted,"r30-surfaces-"+doc["plan"]["model_sha256"])
                if new!=doc["plan"]["rows"]:raise ValueError("r32-context-neural-output")
                calls=counted.calls
            closed(exe)
            with tempfile.TemporaryDirectory(prefix="r32-parser-") as d:
                out=Path(d);build(exe,out);closed(exe)
                if t.inventory(root)!=doc["base"]["inventory"]:raise ValueError("r32-prepublish-drift")
                t.publish_cache(root,side,a.TARGETS,out,approval_sha(doc),calls)
        return t.transition(root,cache,doc["base"]["inventory"],a.TARGETS,approval_sha(doc),True,lambda:closed(exe))

def restore(exe,doc,closed=ensure_closed):
    exe=Path(exe).absolute();root=old.registered(exe,doc["base"]);closed(exe)
    if status(exe,doc)=="legacy":
        old.restore(exe,doc["base"],closed=closed)
        result=status(exe,doc)
        if result not in ("available","restored"):raise ValueError("r32-legacy-restore-drift")
        return result
    side=sidecar(root)
    with operation_lock(side):
        closed(exe)
        if status(exe,doc) not in ("installed","pending","restored"):raise ValueError("r32-restore-held")
        return t.transition(root,side/t.CACHE,doc["base"]["inventory"],a.TARGETS,approval_sha(doc),False,lambda:closed(exe))
