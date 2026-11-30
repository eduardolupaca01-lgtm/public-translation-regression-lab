"""Bounded R30 public fixture discovery and local typed resource extension.

R29 is unchanged. This lab extends the exact R28/R29 native candidate with
selected authored display rows. No guessed IDs, game code, or binary assets
are exported. The parser runs separately from the real Windows player.
"""
import argparse,copy,json,os,shutil,subprocess,sys,tempfile,unicodedata,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r15","r19","r26","r27","r28","r29"):
    sys.path.insert(0,str(HERE.parent/part))
import r29_approval as approval
import r29_transaction as txn
from player import inside,ordinary,relative_parts,digest
from unity_pipeline import valid
m=approval.m
labels=m.labels
TABLES=m.tables
R29_RUN="46533088247"
R29_COMMIT="cc765c99687fe19ffc41e0a09ff0e2e2b8b118e5"
# The 0.8-alpha public publisher source and compiled StringTable must agree.
# Inventory tab labels are data coverage only (the stock tabs use icons).
# The seven/eight prior rows and their exact outputs remain untouched.
SPECS=(
 ("UI Misc_en",932216561664,"warning","Do you want to start a new game or continue the previous one? If you start a new game all previous progress will be erased.",
  (r"juego|partida",r"continu|seguir",r"anterior|previ",r"progres|avance",r"borr|elimin|perd|suprim"),0),
 ("UI Misc_en",342818437455872,"pause-title","Hold on !",(r"esper|aguard|moment|alto|deten|pausa|manten|sujet",),1),
 ("UI Misc_en",344204675899392,"pause-message","Take your time.",(r"tiempo|prisa|calma|despacio|tranquil",),1),
 ("UI Misc_en",360002618384384,"back","Back to Menu",(r"menu",r"volv|regres|retorn|atras|vuelv"),1),
 ("UI Misc_en",1402275795820544,"back-title","Already?",(r"ya|ahora|pronto",),1),
 ("UI Misc_en",1402374143860736,"back-warning","Are you sure you want to go back to the main menu?",(r"segur|certeza",r"menu",r"principal",r"volv|regres|retorn|vuelv"),1),
 ("InventoryMisc_en",9515819008,"customization","Customization",(r"personaliz|adaptacion|configur",),2),
 ("InventoryMisc_en",63681060864,"ingredients","Ingredients",(r"ingrediente",),2),
 ("InventoryMisc_en",19204661248,"recipes","Recipes",(r"receta",),2),
)
BY_ROLE={s[2]:s for s in SPECS}
SCHEMA="unity-r30-public-surfaces-v1"
PLAN="unity-r30-opus-surfaces-v1"
MAX=64*1024**2

def normal(s):
    return " ".join(s.split()).casefold()
def folded(s):
    return "".join(c for c in unicodedata.normalize("NFD",s.casefold()) if not unicodedata.combining(c))
def check_answer(row,answer):
    if not isinstance(answer,str) or not 0<len(answer)<=600 or not valid(row["source"],answer):
        raise ValueError("r30-answer-shape:"+row["role"])
    if not all(re.search(p,folded(answer)) for p in BY_ROLE[row["role"]][4]):
        raise ValueError("r30-answer-semantics:"+row["role"])
    return answer
def validate_r29(report):
    if (report.get("schema"),report.get("profiles"),report.get("il2cpp_original_files"),
        report.get("il2cpp_fresh_neural_calls"),report.get("r28_native_run"))!=(
        "unity-r29-integration-v1",["dfu-2019.4.40f1-cve2025",approval.PROFILE],
        85,8,approval.R28_RUN):
        raise ValueError("r30-r29-identity")
    for k in ("pass","cached_reinstall_twice","exact_originals_restored"):
        if report.get(k) is not True:raise ValueError("r30-r29-gate:"+k)
    if report.get("il2cpp_cached_output_sha256")!={k:v[1] for k,v in approval.TARGETS.items()}:
        raise ValueError("r30-r29-byte-identity")

def discover_rows(records):
    rows=[]
    for table,ident,role,source,_,priority in SPECS:
        hits=[v for v in records[table]["entries"] if v["id"]==ident]
        if len(hits)!=1 or hits[0]["plain"] is not True or normal(hits[0]["source"])!=normal(source):
            raise ValueError("r30-source-id-held:"+role)
        row={k:v for k,v in hits[0].items() if k!="plain"}
        row.update(role=role,priority=priority)
        rows.append(row)
    return rows

def validate_doc(doc,baseline):
    if not isinstance(doc,dict) or set(doc)!={"schema","r29_run","r29_commit","archive_sha256","baseline_sha256","rows"}:
        raise ValueError("r30-discovery-fields")
    if (doc["schema"],doc["r29_run"],doc["r29_commit"],doc["archive_sha256"],doc["baseline_sha256"])!=(
        SCHEMA,R29_RUN,R29_COMMIT,labels.ARCHIVE_PIN,labels.sha(labels.encode(baseline))):
        raise ValueError("r30-discovery-provenance")
    rows=doc["rows"]
    if not isinstance(rows,list) or len(rows)!=len(SPECS):raise ValueError("r30-discovery-count")
    old={(v["table"],v["id"]) for v in baseline["rows"]}
    for row,spec in zip(rows,SPECS,strict=True):
        table,ident,role,source,_,priority=spec
        if not isinstance(row,dict) or set(row)!={"table","bundle","asset","path_id","id","key","source","role","priority"}:
            raise ValueError("r30-discovery-row")
        if (row["table"],row["id"],row["role"],row["priority"])!=(table,ident,role,priority) or normal(row["source"])!=normal(source):
            raise ValueError("r30-discovery-identity")
        if (table,ident) in old or type(row["path_id"])!=int or not row["path_id"]:
            raise ValueError("r30-discovery-overlap")
        if not isinstance(row["key"],str) or not 0<len(row["key"])<=200:
            raise ValueError("r30-shared-key")
        relative_parts(row["bundle"])
        if not isinstance(row["asset"],str) or not 0<len(row["asset"])<=4096:
            raise ValueError("r30-asset")
    return doc

def validate_plan(plan,doc,baseline):
    validate_doc(doc,baseline)
    if not isinstance(plan,dict) or set(plan)!={"schema","discovery_sha256","model_sha256","rows","neural_calls","cache_reopen_calls","priority_order"}:
        raise ValueError("r30-plan-fields")
    if (plan["schema"],plan["discovery_sha256"],plan["model_sha256"],plan["cache_reopen_calls"])!=(
        PLAN,labels.sha(labels.encode(doc)),baseline["model_sha256"],0):
        raise ValueError("r30-plan-pin")
    if type(plan["neural_calls"])!=int or not 1<=plan["neural_calls"]<=40:
        raise ValueError("r30-plan-neural-calls")
    if not isinstance(plan["rows"],list) or [{k:v for k,v in row.items() if k!="answer"} for row in plan["rows"]]!=doc["rows"]:
        raise ValueError("r30-plan-rows")
    for row in plan["rows"]:check_answer(row,row["answer"])
    if plan["priority_order"]!=sorted(plan["priority_order"]) or not plan["priority_order"] or plan["priority_order"][0]!=0 or plan["priority_order"][-1]!=2:
        raise ValueError("r30-queue-priority")
    return plan

def discover(prior_discovery,prior_plan,prior_report,r29,out):
    _,baseline=m.load_evidence(prior_discovery,prior_plan,prior_report)
    validate_r29(labels.read(r29))
    with tempfile.TemporaryDirectory(prefix="r30-discovery-") as d:
        root=Path(d)
        archive,_,_,mapping,paths=TABLES.acquire(root)
        env,bundles,records=TABLES.read_tables(mapping,paths)
        doc={"schema":SCHEMA,"r29_run":R29_RUN,"r29_commit":R29_COMMIT,
             "archive_sha256":labels.ARCHIVE_PIN,"baseline_sha256":labels.sha(labels.encode(baseline)),
             "rows":discover_rows(records)}
        validate_doc(doc,baseline)
        if digest(archive)!=labels.ARCHIVE_PIN:raise ValueError("r30-archive-drift")
        labels.write(out,doc)
    print("UNITY_R30_DISCOVER "+json.dumps({"rows":len(doc["rows"]),"roles":[r["role"] for r in doc["rows"]]}),flush=True)

def local_tables(player,out):
    root=player.parent
    catalog=inside(root,approval.AA+"catalog.json")
    raw=catalog.read_bytes()
    if labels.sha(raw)!=labels.CATALOG_PIN:raise ValueError("r30-original-catalog")
    graph=m.Catalog(raw)
    mapping={name:graph.table(name) for name in sorted(TABLES.previous.EXPECTED)}
    deps=sorted({d for v in mapping.values() for d in v["dependencies"]})
    if not 1<=len(deps)<=64:raise ValueError("r30-dependencies")
    assets=out/"assets";assets.mkdir()
    paths={};total=0
    for rel in deps:
        src=txn.file(inside(root,approval.AA+rel))
        data=src.read_bytes();total+=len(data)
        if total>MAX:raise ValueError("r30-dependency-size")
        opt=[graph.options(i) for i in {v["bundle_entry"] for v in mapping.values() if v["bundle"]==rel}]
        if opt and (len(opt)!=1 or opt[0]["size"]!=len(data) or opt[0]["crc"]!=m.crc(data) or opt[0]["use_web_for_local"]):
            raise ValueError("r30-local-bundle-crc")
        path=assets.joinpath(*relative_parts(rel));path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as f:f.write(data)
        paths[rel]=path
    return raw,mapping,paths

def build(player,out,doc,plan,baseline,baseline_catalog):
    if not ordinary(out,True) or list(out.iterdir()):raise ValueError("r30-build-directory")
    validate_plan(plan,doc,baseline)
    if labels.sha(baseline_catalog)!=approval.COMBINED:raise ValueError("r30-baseline-catalog")
    raw,mapping,paths=local_tables(player,out)
    env,bundles,records=TABLES.read_tables(mapping,paths)
    if discover_rows(records)!=doc["rows"]:raise ValueError("r30-local-discovery")
    if TABLES.discovery(records,m.RUN,m.COMMIT)["labels"]!=[{k:v for k,v in row.items() if k!="answer"} for row in baseline["rows"]]:
        raise ValueError("r30-baseline-rows")
    before=TABLES.objects(env,bundles)
    resources={rel:approval.scene_route.nonserialized_payloads(bundle) for rel,bundle in bundles.items()}
    expected={};selected=set();changed=set()
    for row in baseline["rows"]+plan["rows"]:
        name=row["table"];record=records[name]
        tree=expected.setdefault(name,copy.deepcopy(record["tree"]))
        hits=[v for v in tree["m_TableData"] if v["m_Id"]==row["id"]]
        if len(hits)!=1 or hits[0]["m_Localized"]!=row["source"]:
            raise ValueError("r30-row-drift")
        hits[0]["m_Localized"]=check_answer(row,row["answer"]) if "role" in row else labels.answer(row,row["answer"])
    for name,tree in expected.items():
        obj=records[name]["object"];original=obj.get_raw_data()
        with m.legacy_typetrees():
            if obj.save_typetree(records[name]["tree"])!=original:raise ValueError("r30-no-op")
            obj.save_typetree(tree)
        rel=mapping[name]["bundle"];changed.add(rel)
        selected.add((rel,next(k for k,v in bundles[rel].files.items() if v is obj.assets_file),obj.path_id))
    payloads={rel:bundles[rel].save(packer="none") for rel in changed}
    if any(not 0<len(v)<=MAX or v==paths[k].read_bytes() for k,v in payloads.items()):
        raise ValueError("r30-bundle-output")
    reopened=out/"reopen";reopened.mkdir()
    new_paths={}
    for rel,path in paths.items():
        dest=reopened.joinpath(*relative_parts(rel));dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(payloads[rel] if rel in payloads else path.read_bytes());new_paths[rel]=dest
    new_env,new_bundles,new_records=TABLES.read_tables(mapping,new_paths)
    after=TABLES.objects(new_env,new_bundles)
    if set(before)!=set(after) or any(before[k]!=after[k] for k in before if k not in selected):
        raise ValueError("r30-unselected-object-drift")
    if any(before[k]==after[k] for k in selected):raise ValueError("r30-selected-object-unchanged")
    if resources!={rel:approval.scene_route.nonserialized_payloads(b) for rel,b in new_bundles.items()}:
        raise ValueError("r30-nonserialized-resource-drift")
    for name,record in records.items():
        if new_records[name]["tree"]!=expected.get(name,record["tree"]) or new_records[name]["shared"]!=record["shared"]:
            raise ValueError("r30-typed-roundtrip")
    files=[];updates={};graph=m.Catalog(raw)
    for i,rel in enumerate(sorted(changed)):
        entries={v["bundle_entry"] for v in mapping.values() if v["bundle"]==rel}
        if len(entries)!=1:raise ValueError("r30-catalog-entry")
        entry=next(iter(entries));opt=graph.options(entry);old=paths[rel].read_bytes();new=payloads[rel]
        crc=m.crc(new)
        if not crc or opt["crc"]!=m.crc(old) or opt["size"]!=len(old) or opt["use_web_for_local"]:
            raise ValueError("r30-crc-proof")
        updates[entry]=(len(new),crc)
        name="%02d.bundle"%i;(out/name).write_bytes(new)
        files.append({"target":approval.AA+rel,"payload":name,"old":labels.sha(old),"new":labels.sha(new),"crc":crc})
    catalog=m.updated_local_catalog(baseline_catalog,updates)
    (out/"catalog.json").write_bytes(catalog)
    proof={"schema":"unity-r30-resource-proof-v1","selected_rows":len(plan["rows"]),
           "baseline_rows":len(baseline["rows"]),"objects":len(before),"changed_objects":len(selected),
           "unselected_objects_unchanged":True,"nonserialized_resources_unchanged":True,"typed_roundtrip":True,
           "catalog_sha256":labels.sha(catalog),"files":files,"plan_sha256":labels.sha(labels.encode(plan))}
    labels.write(out/"proof.json",proof)

def extend(root,player,changes,docpath,planpath,baselinepath):
    # R28 prepared scene stays byte-exact; replace its approved table candidate
    # with a newly verified superset, and recalculate only affected catalog CRCs.
    baseline=labels.read(baselinepath);doc=labels.read(docpath);plan=validate_plan(labels.read(planpath),doc,baseline)
    if len(changes)!=3 or labels.sha(changes[1][2])!=approval.SCENE_NEW or labels.sha(changes[-1][2])!=approval.COMBINED:
        raise ValueError("r30-baseline-candidate")
    out=root/"r30-extension";out.mkdir();basecat=root/"r30-baseline-catalog.json"
    basecat.write_bytes(changes[-1][2])
    cmd=[sys.executable,str(Path(__file__).resolve()),"build","--player",str(player),"--out",str(out),
         "--discovery",str(Path(docpath).resolve()),"--plan",str(Path(planpath).resolve()),
         "--baseline",str(Path(baselinepath).resolve()),"--baseline-catalog",str(basecat)]
    subprocess.run(cmd,check=True,timeout=360,stdin=subprocess.DEVNULL)
    proof=labels.read(inside(out,"proof.json"))
    if (proof.get("schema"),proof.get("plan_sha256"),proof.get("selected_rows"),proof.get("baseline_rows"))!=(
        "unity-r30-resource-proof-v1",labels.sha(labels.encode(plan)),len(SPECS),8):
        raise ValueError("r30-extension-receipt")
    if any(proof.get(k) is not True for k in ("unselected_objects_unchanged","nonserialized_resources_unchanged","typed_roundtrip")):
        raise ValueError("r30-extension-roundtrip")
    expected={approval.AA+r["bundle"] for r in baseline["rows"]+plan["rows"]}
    entries=proof["files"]
    if not isinstance(entries,list) or len(entries)!=len(expected) or {e["target"] for e in entries}!=expected:
        raise ValueError("r30-extension-scope")
    graph=m.Catalog(changes[-1][1]);mapping={n:graph.table(n) for n in sorted(TABLES.previous.EXPECTED)}
    result=[];updates={}
    for i,e in enumerate(entries):
        if e["payload"]!="%02d.bundle"%i:raise ValueError("r30-payload-name")
        p=inside(player.parent,e["target"]);old=txn.file(p).read_bytes();new=txn.file(inside(out,e["payload"])).read_bytes()
        if (labels.sha(old),labels.sha(new),m.crc(new))!=(e["old"],e["new"],e["crc"]):
            raise ValueError("r30-extension-hash")
        rel=e["target"][len(approval.AA):]
        ids={v["bundle_entry"] for v in mapping.values() if v["bundle"]==rel}
        if len(ids)!=1:raise ValueError("r30-extension-entry")
        index=next(iter(ids));opt=graph.options(index)
        if opt["crc"]!=m.crc(old) or opt["size"]!=len(old) or opt["use_web_for_local"]:
            raise ValueError("r30-extension-original-crc")
        updates[index]=(len(new),m.crc(new));result.append((p,old,new))
    combined=txn.file(inside(out,"catalog.json")).read_bytes()
    if labels.sha(combined)!=proof["catalog_sha256"] or combined!=m.updated_local_catalog(changes[-1][2],updates):
        raise ValueError("r30-extension-catalog")
    result.extend([changes[1],(changes[-1][0],changes[-1][1],combined)])
    if len({p for p,_,_ in result})!=len(result):raise ValueError("r30-duplicate-resource")
    return result,proof

def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=("discover","build"))
    for key in ("prior-discovery","prior-plan","prior-report","r29","out","player","discovery","plan","baseline","baseline-catalog"):
        p.add_argument("--"+key,type=Path)
    v=p.parse_args()
    if v.mode=="discover":discover(v.prior_discovery,v.prior_plan,v.prior_report,v.r29,v.out)
    else:build(v.player,v.out,labels.read(v.discovery),labels.read(v.plan),labels.read(v.baseline),v.baseline_catalog.read_bytes())
if __name__=="__main__":main()
