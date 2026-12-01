"""Typed inventory row discovery and reversible staged IL2CPP roundtrip.

This lane does not execute a game or claim native inventory visibility.
No new production profile or R32 installer change is made.
"""
import copy,json,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r15","r19","r26","r27","r28","r29","r30"):
    sys.path.insert(0,str(HERE.parent/part))
import r30_assets as old
from unity_pipeline import Queue,valid
from segmented_queue import run_slice
m=old.m;tables=m.tables;labels=m.labels
NAMES="Inventory Item Name_en"
DESC="Inventory Item Description_en"
MISC="InventoryMisc_en"
# Exact public 0.8-alpha source IDs (not inferred from translated text).
# Long description remains an authored paragraph, not a set of fragments.
SPECS=(
 (NAMES,38507295636709376,"ginger","Ginger",(r"jengibre",)),
 (NAMES,38508915711795200,"lemonade","Lemonade",(r"limonada",)),
 (NAMES,40633530915479552,"pizza","Hawaiian Pizza",(r"pizza",r"hawa")),
 (DESC,38490832171425792,"ginger-description","This is ginger",(r"jengibre",)),
 (DESC,38492819038396416,"lemonade-description","This is a lemonade",(r"limonada",)),
 (DESC,40617814095028224,"pizza-description",None,(r"pizza",r"pin[aá]",r"tomate")),
 (MISC,9104777216,"use","Use",(r"us[ao]|utiliz",)),
 (MISC,40314593280,"equip","Equip",(r"equip",)),
 (MISC,5159170121654272,"cook","Cook",(r"cocin|prepar",)),
 (MISC,7281953546072064,"eat","Eat",(r"comer|come|consum",)),
)
SOURCE_BLOBS={"names":"feb19cd2c6024b89c5abb61f8e6e752f55dec1da",
              "descriptions":"c6b548a424bd9c4bd962b75933d9172edb78e12a",
              "misc":"8c4521997f034a6d49a0814b0d04a70fc9f14490"}
def source_ok(value,spec):
    table,ident,role,exact,_=spec
    if not isinstance(value,str) or not 0<len(value)<=600 or any(c in value for c in "\0\r\n{}<>%"):
        return False
    if exact is not None:return value==exact
    # Validate the exact pinned row's authored subject and distinctive
    # content before using the compiled game's full paragraph.
    return (role=="pizza-description" and value.startswith("Hawaiian Pizza is a very common dish on this island.")
            and "pineapple" in value and "tomato" in value)
def discover(records):
    rows=[]
    for spec in SPECS:
        table,ident,role,_,_=spec
        hits=[r for r in records[table]["entries"] if r["id"]==ident]
        if len(hits)!=1 or hits[0]["plain"] is not True or not source_ok(hits[0]["source"],spec):
            raise ValueError("r34-inventory-row-held:"+role)
        rows.append({**{k:v for k,v in hits[0].items() if k!="plain"},"role":role,"priority":2})
    return validate_rows(rows)
def validate_rows(rows):
    if not isinstance(rows,list) or len(rows)!=len(SPECS):raise ValueError("r34-inventory-count")
    for row,spec in zip(rows,SPECS,strict=True):
        if not isinstance(row,dict) or set(row)!={"table","bundle","asset","path_id","id","key","source","role","priority"}:
            raise ValueError("r34-inventory-fields")
        if (row["table"],row["id"],row["role"],row["priority"])!=(spec[0],spec[1],spec[2],2) or not source_ok(row["source"],spec):
            raise ValueError("r34-inventory-identity")
        if type(row["path_id"])!=int or not row["path_id"] or not isinstance(row["key"],str) or not row["key"]:
            raise ValueError("r34-inventory-key")
        old.relative_parts(row["bundle"])
        if not isinstance(row["asset"],str) or not 0<len(row["asset"])<=4096:raise ValueError("r34-inventory-asset")
    return rows
def answer(row,value):
    spec=next(s for s in SPECS if s[2]==row["role"])
    if not isinstance(value,str) or not 0<len(value)<=1000 or not valid(row["source"],value) or not all(
            re.search(p,old.folded(value),re.I) for p in spec[4]):
        raise ValueError("r34-inventory-answer:"+row["role"])
    return value
def translate(root,rows,client,model):
    validate_rows(rows);q=Queue(root);model=model+"-r34-inventory-v1"
    try:
        jobs=[]
        for row in rows:
            context=json.dumps(["r34-inventory",row["table"],row["id"]],separators=(",",":"))
            jobs.append(q.enqueue(context,"en",row["source"],model=model,priority=2))
        for _ in range(128):
            if run_slice(q,client,model=model)=="idle":break
        return [{**row,"answer":answer(row,q.get(key))} for row,key in zip(rows,jobs,strict=True)]
    finally:q.close()

def roundtrip(catalog,raw,mapping,paths,env,bundles,records,rows,report):
    original={p:p.read_bytes() for p in paths.values()};original[catalog]=raw
    before=tables.objects(env,bundles)
    streams={rel:old.approval.scene_route.nonserialized_payloads(bundle) for rel,bundle in bundles.items()}
    if discover(records)!=[{k:v for k,v in row.items() if k!="answer"} for row in rows]:
        raise ValueError("r34-inventory-local-identity")
    expected={};selected=set();changed=set()
    for row in rows:
        name=row["table"]
        tree=expected.setdefault(name,copy.deepcopy(records[name]["tree"]))
        hits=[v for v in tree["m_TableData"] if v["m_Id"]==row["id"]]
        if len(hits)!=1 or hits[0]["m_Localized"]!=row["source"]:raise ValueError("r34-inventory-row-drift")
        hits[0]["m_Localized"]=answer(row,row["answer"])
    for name,tree in expected.items():
        obj=records[name]["object"];old_bytes=obj.get_raw_data()
        with m.legacy_typetrees():
            if obj.save_typetree(records[name]["tree"])!=old_bytes:raise ValueError("r34-inventory-no-op")
            obj.save_typetree(tree)
        rel=mapping[name]["bundle"];changed.add(rel)
        selected.add((rel,next(k for k,v in bundles[rel].files.items() if v is obj.assets_file),obj.path_id))
    output={rel:bundles[rel].save(packer="none") for rel in changed}
    if any(not 0<len(v)<=tables.MAX or v==original[paths[k]] for k,v in output.items()):
        raise ValueError("r34-inventory-output")
    published=[]
    try:
        for rel in sorted(output):
            path=paths[rel];value=output[rel]
            tables.replace_exact(path,original[path],value);published.append((path,value))
        after_env,after_bundles,after_records=tables.read_tables(mapping,paths)
        after=tables.objects(after_env,after_bundles)
        if set(before)!=set(after) or any(before[k]!=after[k] for k in before if k not in selected) or any(before[k]==after[k] for k in selected):
            raise ValueError("r34-inventory-object-drift")
        if streams!={rel:old.approval.scene_route.nonserialized_payloads(bundle) for rel,bundle in after_bundles.items()}:
            raise ValueError("r34-inventory-resource-drift")
        for name,record in records.items():
            if after_records[name]["tree"]!=expected.get(name,record["tree"]) or after_records[name]["shared"]!=record["shared"]:
                raise ValueError("r34-inventory-tree-drift")
        updates={};proof={}
        graph=m.Catalog(raw)
        for rel,value in output.items():
            ids={r["bundle_entry"] for r in mapping.values() if r["bundle"]==rel}
            if len(ids)!=1:raise ValueError("r34-inventory-catalog-entry")
            index=next(iter(ids));opt=graph.options(index);previous=original[paths[rel]]
            new_crc=m.crc(value)
            if not new_crc or opt["crc"]!=m.crc(previous) or opt["size"]!=len(previous) or opt["use_web_for_local"]:
                raise ValueError("r34-inventory-crc")
            updates[index]=(len(value),new_crc)
            proof[rel]={"before":labels.sha(previous),"after":labels.sha(value),"crc":new_crc}
        revised=m.updated_local_catalog(raw,updates)
        tables.replace_exact(catalog,raw,revised);published.append((catalog,revised))
        report.update({"rows":len(rows),"changed_objects":len(selected),"original_objects":len(before),
                       "typed_roundtrip":True,"unrelated_objects_unchanged":True,
                       "resource_streams_unchanged":True,"catalog_sha256":labels.sha(revised),"bundle_proof":proof})
    finally:
        for path,value in reversed(published):tables.replace_exact(path,value,original[path])
        report["originals_restored"]=all(path.read_bytes()==value for path,value in original.items())
        if not report["originals_restored"]:raise RuntimeError("r34-inventory-restore")
