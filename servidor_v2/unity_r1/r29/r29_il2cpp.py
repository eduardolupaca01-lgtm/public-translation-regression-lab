"""Exact R28 profile. No game execution, network, global writes or save access."""
import copy,os,subprocess,sys,tempfile
from pathlib import Path
import r29_approval as a
import r29_transaction as t
from player import inspect,root_dir,inside,ordinary,digest,relative_parts
from installer import sidecar,operation_lock
from closed_game import ensure_closed
import pilot
import translate_labels

def registered(exe,approval):
    exe=Path(exe).absolute();root=root_dir(exe.parent)
    if exe.name!=a.EXE or digest(inside(root,exe.name))!=approval["inventory"][a.EXE]:
        raise ValueError("r29-unregistered-player")
    info=inspect(exe)
    if (info.get("version"),info.get("backend"),info.get("arch"),info.get("route"),info.get("steam"))!=(
        "2020.3.12f1","il2cpp","x64","owner-adapter-required",False):
        raise ValueError("r29-unregistered-profile")
    return root

def approval_sha(approval):return a.m.labels.sha(a.m.labels.encode(approval))

def status(exe,approval):
    root=registered(exe,approval);side=pilot.owned_side(root)
    cache=side/t.CACHE if side else None
    owned=cache is not None and t.present(cache)
    if owned:t.check_cache(cache,a.TARGETS,approval_sha(approval))
    return t.state_hashes(t.inventory(root),approval["inventory"],a.TARGETS,owned)

def prepare_local(exe,out,approval):
    """Parser child; only local verified assets, no model, no game writes."""
    root=registered(exe,approval)
    if not ordinary(out,True) or list(out.iterdir()):raise ValueError("r29-candidate-directory")
    if t.inventory(root)!=approval["inventory"]:raise ValueError("r29-build-requires-originals")
    raw=t.file(inside(root,a.AA+"catalog.json")).read_bytes()
    graph=a.m.Catalog(raw)
    mapping={n:graph.table(n) for n in sorted(a.m.tables.previous.EXPECTED)}
    deps=sorted({d for v in mapping.values() for d in v["dependencies"]})
    if not 1<=len(deps)<=64:raise ValueError("r29-dependency-count")
    assets=out/"assets";assets.mkdir();paths={};total=0
    for rel in deps:
        data=t.file(inside(root,a.AA+rel)).read_bytes()
        total+=len(data)
        if total>t.MAX or t.sha(data)!=approval["inventory"].get(a.AA+rel):
            raise ValueError("r29-dependency-pin")
        path=assets.joinpath(*relative_parts(rel));path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as f:f.write(data)
        paths[rel]=path
    env,bundles,records=a.m.tables.read_tables(mapping,paths)
    if a.m.tables.discovery(records,a.m.RUN,a.m.COMMIT)!=approval["discovery"]:
        raise ValueError("r29-local-discovery")
    plan=approval["plan"];expected={}
    for row in plan["rows"]:
        name=row["table"]
        if row["bundle"]!=a.m.BUNDLE:raise ValueError("r29-table-scope")
        tree=expected.setdefault(name,copy.deepcopy(records[name]["tree"]))
        hits=[r for r in tree["m_TableData"] if r["m_Id"]==row["id"]]
        if len(hits)!=1 or hits[0]["m_Localized"]!=row["source"]:raise ValueError("r29-table-row")
        hits[0]["m_Localized"]=a.m.labels.answer(row,row["answer"])
    for name,tree in expected.items():
        obj=records[name]["object"];original=obj.get_raw_data()
        with a.m.legacy_typetrees():
            if obj.save_typetree(records[name]["tree"])!=original:raise ValueError("r29-no-op-drift")
            obj.save_typetree(tree)
    bundle=bundles[a.m.BUNDLE].save(packer="none")
    if t.sha(bundle)!=a.m.AFTER or a.m.crc(bundle)!=a.m.TRANSLATED_CRC:raise ValueError("r29-table-output")
    entries={v["bundle_entry"] for v in mapping.values() if v["bundle"]==a.m.BUNDLE}
    if len(entries)!=1:raise ValueError("r29-table-entry")
    catalog=a.m.updated_local_catalog(raw,{next(iter(entries)):(len(bundle),a.m.TRANSLATED_CRC)})
    if t.sha(catalog)!=a.m.CATALOG_AFTER:raise ValueError("r29-table-catalog")
    i,rel,option=a.scene_route.scene_bundle(graph)
    scene_raw=t.file(inside(root,a.AA+rel)).read_bytes()
    if t.sha(scene_raw)!=a.SCENE_OLD or a.m.crc(scene_raw)!=option["crc"] or len(scene_raw)!=option["size"]:
        raise ValueError("r29-scene-original")
    scene,proof=a.scene_route.typed_menu(scene_raw,plan)
    if t.sha(scene)!=a.SCENE_NEW or proof["changed_objects"]!=3:raise ValueError("r29-scene-output")
    combined=a.m.updated_local_catalog(catalog,{i:(len(scene),a.m.crc(scene))})
    values={a.AA+a.m.BUNDLE:bundle,a.AA+rel:scene,a.AA+"catalog.json":combined}
    for i,(name,(_,pin)) in enumerate(a.TARGETS.items()):
        data=values[name]
        if t.sha(data)!=pin:raise ValueError("r29-final-output")
        with (out/("%02d-new.bin"%i)).open("xb") as f:f.write(data)

def prepare_child(exe,out):
    args=([sys.executable] if getattr(sys,"frozen",False)
          else [sys.executable,str(Path(__file__).with_name("entry.py"))])
    args+=["--r29-build","--exe",str(exe),"--out",str(out)]
    kw={"creationflags":getattr(subprocess,"CREATE_NO_WINDOW",0)} if os.name=="nt" else {}
    subprocess.run(args,check=True,timeout=420,stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**kw)

def install(exe,source,approval,closed=ensure_closed,client_factory=pilot.verified_client,build=prepare_child):
    exe=Path(exe).absolute();root=registered(exe,approval)
    closed(exe);side=sidecar(root,True)
    with operation_lock(side):
        closed(exe);current=status(exe,approval);cache=side/t.CACHE
        if current=="available":
            with client_factory(source) as (client,model):
                counted=translate_labels.Counted(client)
                rows=translate_labels.prepare(root,approval["discovery"],counted,"r29-il2cpp-"+model)
                calls=counted.calls
            # Only the exact previously rendered answers are admitted.
            if rows!=approval["plan"]["rows"]:raise ValueError("r29-neural-output")
            closed(exe)
            with tempfile.TemporaryDirectory(prefix="r29-parser-") as d:
                out=Path(d);build(exe,out)
                closed(exe)
                if t.inventory(root)!=approval["inventory"]:raise ValueError("r29-prepublish")
                t.publish_cache(root,side,a.TARGETS,out,approval_sha(approval),calls)
        return t.transition(root,cache,approval["inventory"],a.TARGETS,
                            approval_sha(approval),True,lambda:closed(exe))

def restore(exe,approval,closed=ensure_closed):
    exe=Path(exe).absolute();root=registered(exe,approval)
    closed(exe);side=sidecar(root)
    with operation_lock(side):
        closed(exe)
        if status(exe,approval) not in ("installed","pending","restored"):raise ValueError("r29-restore-not-owned")
        return t.transition(root,side/t.CACHE,approval["inventory"],a.TARGETS,
                            approval_sha(approval),False,lambda:closed(exe))
