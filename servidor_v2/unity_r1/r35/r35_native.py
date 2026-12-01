"""Real combined R30+R34 local localization replay on the existing stock player.

The generic typed builder runs separately to release serialized readers.
Inventory bytes are validated; this test does not assert inventory pixels.
"""
import argparse,json,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r15","r19","r26","r27","r28","r29","r30","r32","r34"):
    sys.path.insert(0,str(HERE.parent/part))
import r30_native as n
import r32_approval as approved
import plan as r34
from player import inside,ordinary
from r35_catalog import PLAN_PIN,TABLE_PIN,CAT_PIN,known_fixture_scope
a=n.a;m=n.m

def prior_inventory(report,plan):
    if (report.get("schema"),report.get("pass"),report.get("plan_sha256"),report.get("rows"),
        report.get("changed_objects"),report.get("original_objects"))!=(
        "unity-r34-il2cpp-inventory-v1",True,PLAN_PIN,10,3,28):
        raise ValueError("r35-r34-receipt")
    if r34.sha(plan)!=PLAN_PIN or any(report.get(k) is not True for k in
        ("typed_roundtrip","originals_restored","unrelated_objects_unchanged","resource_streams_unchanged")):
        raise ValueError("r35-r34-proof")
    if report.get("native_inventory_render_certified") is not False:raise ValueError("r35-r34-scope")

def extend(root,player,changes,v):
    if len(changes)!=3:raise ValueError("r35-r30-changes")
    by={p.relative_to(player.parent).as_posix():(p,old,new) for p,old,new in changes}
    if set(by)!=set(approved.TARGETS) or any((a.labels.sha(old),a.labels.sha(new))!=approved.TARGETS[rel] for rel,(p,old,new) in by.items()):
        raise ValueError("r35-r30-native-byte-pin")
    aa=approved.AA;table=by[aa+m.BUNDLE];catalog=by[aa+"catalog.json"]
    src_table=root/"r35-baseline.bundle";src_table.write_bytes(table[2])
    src_cat=root/"r35-baseline-catalog.json";src_cat.write_bytes(catalog[2])
    dest=root/"r35-candidate";dest.mkdir()
    subprocess.run([sys.executable,str(HERE/"r35_catalog.py"),"--aa",str(player.parent/aa),
        "--catalog",str(src_cat),"--table",str(src_table),"--discovery",str(v.r34_discovery.resolve()),
        "--plan",str(v.r34_plan.resolve()),"--out",str(dest)],check=True,timeout=360,stdin=subprocess.DEVNULL)
    proof=known_fixture_scope(a.labels.read(inside(dest,"proof.json")))
    if (proof.get("schema"),proof.get("pass"),proof.get("rows"),proof.get("changed_objects"),
        proof.get("original_objects"),proof.get("r34_plan_sha256"),proof.get("catalog_before_sha256"))!=(
        "unity-r35-typed-candidate-v1",True,10,3,28,PLAN_PIN,CAT_PIN):
        raise ValueError("r35-candidate-proof")
    if any(proof.get(k) is not True for k in ("typed_roundtrip","unrelated_objects_unchanged","resource_streams_unchanged","shared_keys_unchanged")):
        raise ValueError("r35-candidate-integrity")
    files=proof["files"]
    if len(files)!=1 or files[0]["target"]!=m.BUNDLE or files[0]["old_sha256"]!=TABLE_PIN:
        raise ValueError("r35-candidate-scope")
    new=inside(dest,files[0]["payload"]).read_bytes()
    new_catalog=inside(dest,"catalog.json").read_bytes()
    if (a.labels.sha(new),m.crc(new),a.labels.sha(new_catalog))!=(files[0]["new_sha256"],files[0]["crc"],proof["catalog_after_sha256"]):
        raise ValueError("r35-candidate-hash")
    graph=m.Catalog(catalog[2])
    reference={name:graph.table(name) for name in proof["audited_tables"]}
    if proof["audit_dependencies"]!=sorted({rel for item in reference.values() for rel in item["dependencies"]}):
        raise ValueError("r35-native-audit-dependencies")
    ids={reference[name]["bundle_entry"] for name in proof["modified_tables"]}
    if len(ids)!=1 or new_catalog!=m.updated_local_catalog(catalog[2],{next(iter(ids)):(len(new),m.crc(new))}):
        raise ValueError("r35-catalog-replay")
    return [(p,old,new if rel==aa+m.BUNDLE else new_catalog if rel==aa+"catalog.json" else prior)
            for rel,(p,old,prior) in by.items()],proof

def run(v,report):
    doc34=r34.discovery(r34.read(v.r34_discovery));plan34=r34.translated(doc34,r34.read(v.r34_plan))
    prior_inventory(r34.read(v.r34_report),plan34)
    if not n.qa_profile.hosted_windows() or n.prior.save_state():raise RuntimeError("r35-hosted-profile-only")
    _,base=m.load_evidence(v.prior_discovery,v.prior_plan,v.prior_report)
    doc=a.labels.read(v.discovery);plan=a.validate_plan(a.labels.read(v.plan),doc,base)
    with tempfile.TemporaryDirectory(prefix="unity-r35-combined-") as d:
        root=Path(d);report["ocr_preflight"]=n.preflight(n.VisualReader(root,n.prior.os.environ))
        player,changes=m.prepare_isolated(root,v.prior_discovery,v.prior_plan,v.prior_report)
        changes,_=n.approval_scene(root,changes,v)
        original=m.snapshot(player.parent)
        changes,proof=a.extend(root,player,changes,v.discovery,v.plan,v.prior_plan)
        if proof!=approved.PROOF or len(original)!=85:raise ValueError("r35-r30-provenance")
        changes,report["combined_proof"]=extend(root,player,changes,v)
        report["original_files"]=len(original)
        if m.snapshot(player.parent)!=original:raise RuntimeError("r35-preflight-drift")
        report["fixture_seed"]=n.qa_profile.provision(changes[-1][1]);seed=report["fixture_seed"]["initial_save_hashes"]
        try:
            n.session(player,root,base,plan,"original",report,v.width,v.height)
            if m.snapshot(player.parent)!=original:raise RuntimeError("r35-original-drift")
            n.qa_profile.reset_baseline_seed(n.qa_profile.current_profile(False),seed,report["sessions"][0]["native_start_save_hashes"])
            with m.installed(changes):
                n.session(player,root,base,plan,"translated",report,v.width,v.height)
                expected=dict(original)
                for path,_,new in changes:expected[path.relative_to(player.parent).as_posix()]=a.labels.sha(new)
                if m.snapshot(player.parent)!=expected:raise RuntimeError("r35-translated-drift")
                saves=n.qa_profile.actual_save()
            if m.snapshot(player.parent)!=original or n.prior.save_state()!=saves:raise RuntimeError("r35-restore-drift")
            n.session(player,root,base,plan,"restored",report,v.width,v.height)
            report["save_preserved"]=n.prior.save_state()==saves;report["save_files"]=len(saves)
        finally:report["originals_unchanged"]=m.snapshot(player.parent)==original
        report["pass"]=(report["originals_unchanged"] and report.get("save_preserved") is True and report.get("save_files")==2
             and [s["label"] for s in report["sessions"]]==["original","translated","restored"]
             and all(s["pass"] and s["player_stopped"] for s in report["sessions"])
             and all(len(s.get("extended_receipts",[]))==5 and "native-back-confirmation-cancel" in s["actions"] for s in report["sessions"][:2]))
        if not report["pass"]:raise RuntimeError("r35-native-held")

def main():
    p=argparse.ArgumentParser()
    for name in ("prior-discovery","prior-plan","prior-report","discovery","plan","r34-discovery","r34-plan","r34-report","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--width",type=int,required=True);p.add_argument("--height",type=int,required=True);v=p.parse_args()
    if (v.width,v.height) not in ((960,720),(1024,768)):raise ValueError("r35-resolution")
    report={"schema":"unity-r35-native-combined-v1","pass":False,"resolution":[v.width,v.height],"sessions":[],
            "native_inventory_render_certified":False,"runtime_neural_inference":False,"all_versions_certified":False}
    try:run(v,report)
    except BaseException as e:report["failure"]=type(e).__name__+":"+str(e)[:200];raise
    finally:
        v.out.write_text(json.dumps(report,ensure_ascii=True,indent=2),encoding="utf8")
        print("UNITY_R35_NATIVE "+json.dumps({k:x for k,x in report.items() if k not in ("sessions","fixture_seed")}|
             {"sessions":[{k:x for k,x in s.items() if k in ("label","pass","player_stopped","actions","failure")} for s in report["sessions"]]},ensure_ascii=True),flush=True)
if __name__=="__main__":main()
