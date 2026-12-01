"""Title-independent typed local StringTable candidate builder.

Scope: recognized Addressables JSON graph, plain English/Japanese shared
keys, explicit selected rows, local bundles only. No live game writes or
automatic admission of arbitrary games. The caller owns the native gate.
"""
import argparse,copy,hashlib,json,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r15","r19","r26","r27","r28","r29","r30","r34"):
    sys.path.insert(0,str(HERE.parent/part))
import r30_assets as baseline
import inventory_extension as inventory
import plan as r34
from catalog_graph import Catalog,local_bundle,updated_local_catalog
from player import inside,ordinary,relative_parts,digest,root_dir
from unity_pipeline import valid
tables=baseline.TABLES
labels=baseline.labels
MAX=64*1024*1024
PLAN_PIN="4441788a961bf1e2ede705ae6b9a14ca42921a7e6bd20a740a09d43b58e13f47"
TABLE_PIN="50c1411edefaf9ca3396b06255cdd4c1348be9a96766649372cdcf651a426b34"
CAT_PIN="249b43c3d973f10440cfc20c6cefb7bac5c497214bd59319ca5dc10fc0d233f5"

def bounded(path,maximum=MAX):
    if not ordinary(path) or path.stat().st_nlink!=1 or not 0<path.stat().st_size<=maximum:
        raise ValueError("r35-resource-file")
    return path.read_bytes()

def locate(graph,address):
    if not isinstance(address,str) or not 0<len(address)<=200 or address not in graph.string_keys:
        raise ValueError("r35-table-key")
    matches=[graph.location(i) for i in graph.buckets[graph.string_keys[address]]]
    matches=[x for x in matches if x["type"].split(".")[-1]=="StringTable"]
    if len(matches)!=1:raise ValueError("r35-table-location")
    item=matches[0];deps={}
    for dep in graph.dependencies(item["entry"]):
        value=dep["internal_id"]
        if not isinstance(value,str):raise ValueError("r35-dependency")
        if value.lower().endswith(".bundle"):
            rel=local_bundle(value)
            if rel in deps and deps[rel]!=dep["entry"]:raise ValueError("r35-bundle-alias")
            deps[rel]=dep["entry"]
    if not 1<=len(deps)<=64:raise ValueError("r35-local-dependencies")
    return item,deps

def address_tree(env,bundles,location,deps,name):
    internal=location["internal_id"].replace("\\","/").casefold()
    candidates=[v.deref() if hasattr(v,"deref") else v for key,v in env.container.items()
                if key.replace("\\","/").casefold()==internal]
    if len(candidates)!=1:raise ValueError("r35-container-address")
    obj=candidates[0]
    owners=[rel for rel in deps if any(x is obj.assets_file for x in bundles[rel].files.values())]
    if len(owners)!=1:raise ValueError("r35-container-owner")
    rel=owners[0];tree=tables.parse_tree(obj)
    locale=tree.get("m_LocaleId")
    if not isinstance(locale,dict) or locale.get("m_Code") not in ("en","ja") or tree.get("m_Name")!=name:
        raise ValueError("r35-table-locale")
    code=locale["m_Code"]
    shared=tables.parse_tree(tables.ptr(tree["m_SharedData"],obj.assets_file,env))
    collection=shared.get("m_TableCollectionName")
    if not isinstance(collection,str) or name!=collection+"_"+code or not isinstance(shared.get("m_Entries"),list):
        raise ValueError("r35-shared-collection")
    keys={}
    for row in shared["m_Entries"]:
        k=row.get("m_Id");v=row.get("m_Key")
        if type(k)!=int or k in keys or not isinstance(v,str) or not v:raise ValueError("r35-shared-key")
        keys[k]=v
    identity={"table":name,"bundle":rel,"asset":location["internal_id"],"path_id":int(obj.path_id)}
    entries,held=tables.inspect_rows(name,tree["m_TableData"],keys,identity)
    return {"object":obj,"tree":tree,"shared":shared,"entries":entries,"held":held,
            "locale":code,"bundle":rel,"bundle_entry":deps[rel]}

def load_tables(raw,paths,addresses):
    import UnityPy
    graph=Catalog(raw)
    env=UnityPy.load(*(str(p) for p in paths.values()));bundles={}
    for rel,path in paths.items():
        matches=[v for k,v in env.files.items() if Path(k).name.casefold()==path.name.casefold()]
        if len(matches)!=1:raise ValueError("r35-loaded-bundle")
        bundles[rel]=matches[0]
    records={}
    for name in addresses:
        loc,deps=locate(graph,name)
        if not set(deps)<=set(paths):raise ValueError("r35-dependency-missing")
        records[name]=address_tree(env,bundles,loc,deps,name)
        rec=records[name];opt=graph.options(rec["bundle_entry"]);raw_bundle=bounded(paths[rec["bundle"]])
        if opt["use_web_for_local"] or not opt["crc"] or (opt["size"],opt["crc"])!=(len(raw_bundle),baseline.m.crc(raw_bundle)):
            raise ValueError("r35-original-crc")
    return env,bundles,records

def plain(source,value):
    return (isinstance(source,str) and isinstance(value,str) and
            0<len(source)<=1000 and 0<len(value)<=2000 and
            source.strip() and value.strip() and not any(c in source+value for c in "\0\r\n{}<>%") and
            valid(source,value))

def selected(records,rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=2048:raise ValueError("r35-row-count")
    seen=set();expected={}
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"table","bundle","asset","path_id","id","key","source","answer"}:
            raise ValueError("r35-row-fields")
        name=row["table"];ident=row["id"];key=(name,ident)
        if key in seen or name not in records or type(ident)!=int:raise ValueError("r35-row-identity")
        seen.add(key);rec=records[name]
        hits=[r for r in rec["entries"] if r["id"]==ident]
        if len(hits)!=1 or hits[0]["plain"] is not True or {k:v for k,v in hits[0].items() if k!="plain"}!={k:v for k,v in row.items() if k!="answer"}:
            raise ValueError("r35-row-source-drift")
        if not plain(row["source"],row["answer"]):raise ValueError("r35-plain-text-contract")
        tree=expected.setdefault(name,copy.deepcopy(rec["tree"]))
        entries=[v for v in tree["m_TableData"] if v["m_Id"]==ident]
        if len(entries)!=1 or entries[0]["m_Localized"]!=row["source"]:raise ValueError("r35-row-tree-drift")
        entries[0]["m_Localized"]=row["answer"]
    return expected

def audit_scope(graph,rows,audit_addresses=()):
    """Separate the set that may change from the set that must be audited."""
    if not isinstance(rows,list) or not 1<=len(rows)<=2048:
        raise ValueError("r35-row-count")
    if not isinstance(audit_addresses,(list,tuple)) or any(
            not isinstance(name,str) or not 0<len(name)<=200 for name in audit_addresses):
        raise ValueError("r35-audit-addresses")
    if any(not isinstance(row,dict) or not isinstance(row.get("table"),str) or
            not 0<len(row["table"])<=200 for row in rows):
        raise ValueError("r35-edit-address")
    edited=sorted({row["table"] for row in rows})
    addresses=sorted(set(edited)|set(audit_addresses))
    if not 1<=len(addresses)<=64:raise ValueError("r35-table-count")
    deps=sorted({rel for name in addresses for rel in locate(graph,name)[1]})
    if not 1<=len(deps)<=64 or len({Path(x).name.casefold() for x in deps})!=len(deps):
        raise ValueError("r35-dependency-scope")
    return edited,addresses,deps

def verify_audited_trees(records,reopened,expected):
    if set(records)!=set(reopened) or not set(expected)<=set(records):
        raise ValueError("r35-audited-table-set")
    for name,item in records.items():
        if reopened[name]["tree"]!=expected.get(name,item["tree"]) or reopened[name]["shared"]!=item["shared"]:
            raise ValueError("r35-typed-drift")

def known_fixture_scope(proof):
    # The known combined fixture has a ten-table audit, of which only
    # three inventory tables may change. Keep the historical 28-object
    # gate; do not accept a smaller inventory merely because it roundtrips.
    expected=sorted(tables.previous.EXPECTED)
    modified=sorted({spec[0] for spec in inventory.SPECS})
    if (proof.get("rows"),proof.get("changed_objects"),proof.get("original_objects"),
        proof.get("preserved_objects"),proof.get("audited_tables"),proof.get("modified_tables"))!=(
        10,3,28,25,expected,modified):
        raise ValueError("r35-known-fixture-scope")
    deps=proof.get("audit_dependencies")
    if (not isinstance(deps,list) or not 1<=len(deps)<=64 or
        any(not isinstance(x,str) for x in deps) or deps!=sorted(set(deps)) or
        baseline.m.BUNDLE not in deps):
        raise ValueError("r35-known-fixture-dependencies")
    for dep in deps:relative_parts(dep)
    if any(proof.get(k) is not True for k in ("pass","typed_roundtrip",
        "unrelated_objects_unchanged","resource_streams_unchanged","shared_keys_unchanged")):
        raise ValueError("r35-known-fixture-integrity")
    return proof

def build(aa,raw,overrides,rows,out,audit_addresses=()):
    """Reconstruct an explicit candidate in a disposable output directory.
    The caller must supply separately approved row identities and restore
    evidence. No files under aa are modified, including unselected bundles."""
    aa=root_dir(aa);out=root_dir(out)
    if list(out.iterdir()):raise ValueError("r35-output-not-empty")
    graph=Catalog(raw);edited,addresses,deps=audit_scope(graph,rows,audit_addresses)
    if not set(overrides)<=set(deps):raise ValueError("r35-unused-override")
    paths={};total=0;staged=out/"input";staged.mkdir()
    for rel in deps:
        source=inside(aa,rel)
        data=overrides[rel] if rel in overrides else bounded(source)
        if not isinstance(data,bytes) or not 0<len(data)<=MAX:raise ValueError("r35-bundle-size")
        total+=len(data)
        if total>MAX:raise ValueError("r35-total-size")
        target=staged.joinpath(*relative_parts(rel));target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data);paths[rel]=target
    env,bundles,records=load_tables(raw,paths,addresses)
    expected=selected(records,rows)
    before=tables.objects(env,bundles)
    streams={rel:baseline.approval.scene_route.nonserialized_payloads(bundle) for rel,bundle in bundles.items()}
    objects=set();changed=set()
    for name,tree in expected.items():
        item=records[name];obj=item["object"];rel=item["bundle"]
        original_object=obj.get_raw_data()
        with baseline.m.legacy_typetrees():
            if obj.save_typetree(item["tree"])!=original_object:raise ValueError("r35-no-op-roundtrip")
            obj.save_typetree(tree)
        changed.add(rel)
        objects.add((rel,next(k for k,v in bundles[rel].files.items() if v is obj.assets_file),obj.path_id))
    payloads={rel:bundles[rel].save(packer="none") for rel in changed}
    if any(not 0<len(v)<=MAX or v==paths[k].read_bytes() for k,v in payloads.items()):
        raise ValueError("r35-candidate-bytes")
    reopened=out/"reopened";reopened.mkdir();new_paths={}
    updates={};proof=[]
    for rel,path in paths.items():
        original=path.read_bytes();data=payloads.get(rel,original)
        target=reopened.joinpath(*relative_parts(rel));target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data);new_paths[rel]=target
        if rel in changed:
            ids={item["bundle_entry"] for item in records.values() if item["bundle"]==rel}
            if len(ids)!=1:raise ValueError("r35-bundle-entry")
            entry=next(iter(ids));crc=baseline.m.crc(data)
            updates[entry]=(len(data),crc)
            proof.append({"target":rel,"old_sha256":labels.sha(original),"new_sha256":labels.sha(data),"crc":crc})
    revised=updated_local_catalog(raw,updates)
    after_env,after_bundles,after_records=load_tables(revised,new_paths,addresses)
    after=tables.objects(after_env,after_bundles)
    if set(before)!=set(after) or any(before[k]!=after[k] for k in before if k not in objects) or any(before[k]==after[k] for k in objects):
        raise ValueError("r35-object-drift")
    if streams!={rel:baseline.approval.scene_route.nonserialized_payloads(bundle) for rel,bundle in after_bundles.items()}:
        raise ValueError("r35-stream-drift")
    verify_audited_trees(records,after_records,expected)
    for i,item in enumerate(sorted(proof,key=lambda x:x["target"])):
        item["payload"]="%02d.bundle"%i
        (out/item["payload"]).write_bytes(payloads[item["target"]])
    (out/"catalog.json").write_bytes(revised)
    report={"schema":"unity-r35-typed-candidate-v1","pass":True,"rows":len(rows),
            "changed_objects":len(objects),"original_objects":len(before),
            "preserved_objects":len(before)-len(objects),
            "audited_tables":addresses,"modified_tables":edited,"audit_dependencies":deps,
            "typed_roundtrip":True,"unrelated_objects_unchanged":True,
            "resource_streams_unchanged":True,"shared_keys_unchanged":True,
            "catalog_before_sha256":labels.sha(raw),"catalog_after_sha256":labels.sha(revised),
            "files":sorted(proof,key=lambda x:x["target"]),"native_inventory_render_certified":False}
    return report

def main():
    p=argparse.ArgumentParser()
    for name in ("aa","catalog","table","discovery","plan","out"):p.add_argument("--"+name,type=Path,required=True)
    v=p.parse_args();doc=r34.discovery(r34.read(v.discovery));plan=r34.translated(doc,r34.read(v.plan))
    if r34.sha(plan)!=PLAN_PIN:raise ValueError("r35-r34-plan-pin")
    raw=bounded(v.catalog,16*1024*1024);table=bounded(v.table)
    if labels.sha(raw)!=CAT_PIN or labels.sha(table)!=TABLE_PIN:raise ValueError("r35-r30-pins")
    rows=[]
    for row in plan["il2cpp"]:
        inventory.answer(row,row["answer"])
        rows.append({k:x for k,x in row.items() if k not in ("role","priority")})
    # Match the complete R30/R34 inspection scope before applying only
    # the R34 inventory delta to the verified R30 candidate.
    audit=sorted(tables.previous.EXPECTED)
    graph=Catalog(raw)
    reference={name:graph.table(name) for name in audit}
    _,addresses,deps=audit_scope(graph,rows,audit)
    if addresses!=audit or deps!=sorted({rel for item in reference.values() for rel in item["dependencies"]}):
        raise ValueError("r35-prior-dependency-scope")
    report=build(v.aa,raw,{baseline.m.BUNDLE:table},rows,v.out,audit_addresses=audit)
    print("UNITY_R35_AUDIT_SCOPE "+json.dumps({k:report[k] for k in (
        "rows","changed_objects","original_objects","preserved_objects","audited_tables",
        "modified_tables","audit_dependencies")},ensure_ascii=True),flush=True)
    known_fixture_scope(report)
    report["r34_plan_sha256"]=PLAN_PIN
    labels.write(v.out/"proof.json",report)
    print("UNITY_R35_TYPED "+json.dumps(report,ensure_ascii=True),flush=True)
if __name__=="__main__":main()
