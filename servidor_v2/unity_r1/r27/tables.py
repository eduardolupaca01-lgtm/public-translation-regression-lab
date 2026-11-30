"""Exact IL2CPP StringTable mapping and reversible staged edit of real bundles.

UnityPy is CI-only; no executable is launched, no original game is patched,
and no game archive/bundle is uploaded. A byte-exact restore is mandatory.
"""
import argparse,copy,json,os,stat,sys,tempfile,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r26"))
import il2cpp_catalog as previous
from catalog_graph import Catalog,updated_local_catalog
import labels
from bundle_crc import crc
from registry_v1 import legacy_typetrees
from player import relative_parts,digest
PINS={"localization-string-tables-english(en)_assets_all.bundle":"10abd535843dcde02c42c114f9b1bdfacbc8acc51b18429e219f79686fdb0c8e",
      "localization-string-tables-english_assets_all.bundle":"904086d355f5b111f6852f01bdc2b9f6065b3550c1a4ffb4ce80189f30b67f41"}
MAX=64*1024*1024

def acquire(root):
    archive=root/"publisher.zip"
    if previous.download(archive)!=labels.ARCHIVE_PIN:raise ValueError("r26-measured-archive-pin")
    out=root/"assets";out.mkdir()
    with zipfile.ZipFile(archive) as z:
        seen=set();entries={}
        for i in z.infolist():
            name=i.filename.rstrip("/");relative_parts(name)
            if name.casefold() in seen or stat.S_ISLNK(i.external_attr>>16) or i.flag_bits&1:
                raise ValueError("archive-entry")
            seen.add(name.casefold())
            if not i.is_dir():entries[name.casefold()]=i
        matches=[i for name,i in entries.items() if name.endswith("/streamingassets/aa/catalog.json")]
        if len(matches)!=1:raise ValueError("catalog-file")
        entry=matches[0];raw=z.read(entry)
        if labels.sha(raw)!=labels.CATALOG_PIN:raise ValueError("r26-catalog-pin")
        graph=Catalog(raw)
        mapping={a:graph.table(a) for a in sorted(previous.EXPECTED)}
        prefix=entry.filename.casefold().rsplit("/",1)[0]+"/"
        wanted=sorted({d for m in mapping.values() for d in m["dependencies"]})
        if not 1<=len(wanted)<=64:raise ValueError("local-dependency-count")
        total=0;paths={}
        for rel in wanted:
            i=entries.get(prefix+rel.casefold())
            if i is None:raise ValueError("missing-local-dependency:"+rel)
            total+=i.file_size
            if not 0<i.file_size<=MAX or total>MAX:raise ValueError("local-dependency-size")
            target=out.joinpath(*relative_parts(rel));target.parent.mkdir(parents=True,exist_ok=True)
            with target.open("xb") as f:f.write(z.read(i))
            if target.name in PINS and digest(target)!=PINS[target.name]:raise ValueError("r26-bundle-pin")
            paths[rel]=target
        catalog=out/"catalog.json";catalog.write_bytes(raw)
    return archive,catalog,raw,mapping,paths

def metadata_empty(v):
    if v is None or v==[] or v=={}:return True
    if isinstance(v,dict):return all(metadata_empty(x) for x in v.values())
    return False

def parse_tree(obj):
    if obj.type.name!="MonoBehaviour":raise ValueError("table-object-type")
    with legacy_typetrees():tree=obj.read_typetree()
    if not isinstance(tree,dict):raise ValueError("table-object-shape")
    return tree

def ptr(tree,asset,env):
    if not isinstance(tree,dict) or set(tree)!={"m_FileID","m_PathID"}:
        raise ValueError("shared-pointer-shape")
    fi,pi=tree["m_FileID"],tree["m_PathID"]
    if type(fi)!=int or type(pi)!=int or fi<0 or not pi:raise ValueError("shared-pointer-value")
    if fi==0:return asset.objects[pi]
    if fi>len(asset.externals):raise ValueError("shared-pointer-index")
    name=asset.externals[fi-1].path.replace("\\","/").rsplit("/",1)[-1].casefold()
    candidates=[a for a in env.assets if a.name.replace("\\","/").rsplit("/",1)[-1].casefold()==name]
    if len(candidates)!=1:raise ValueError("shared-pointer-dependency:"+name[:80])
    return candidates[0].objects[pi]

def inspect_rows(name,rows,keymap,identity):
    """Keep all decoded rows, but quarantine ambiguous authored IDs.

    Unresolved/duplicate entries are never passed to OPUS or rewritten.
    The complete source tree (not this filtered view) is used for exact
    no-op serialization and roundtrip equality.
    """
    if not isinstance(rows,list) or len(rows)>50000:
        raise ValueError("table-rows:"+name)
    counts={}
    for row in rows:
        if not isinstance(row,dict) or type(row.get("m_Id"))!=int or not isinstance(row.get("m_Localized"),str):
            raise ValueError("table-row-structure:"+name)
        i=row["m_Id"];counts[i]=counts.get(i,0)+1
    entries=[];held=[]
    for row in rows:
        i=row["m_Id"];value=row["m_Localized"]
        reasons=[]
        if counts[i]!=1:reasons.append("duplicate-id")
        if i not in keymap:reasons.append("missing-shared-key")
        if len(value)>100000:reasons.append("oversize-value")
        if reasons:
            held.append({"id":i,"reasons":reasons,"text_length":len(value)})
            continue
        entries.append({**identity,"id":i,"key":keymap[i],"source":value,
                        "plain":metadata_empty(row.get("m_Metadata"))})
    return entries,held

def read_tables(mapping,paths):
    import UnityPy
    env=UnityPy.load(*(str(p) for p in paths.values()))
    bundles={}
    for rel,path in paths.items():
        matches=[v for k,v in env.files.items() if Path(k).name.casefold()==path.name.casefold()]
        if len(matches)!=1:raise ValueError("loaded-bundle-identity:"+rel)
        bundles[rel]=matches[0]
    records={}
    for name,m in mapping.items():
        wanted=m["internal_id"].replace("\\","/").casefold()
        obj_candidates=[]
        for key,pointer in env.container.items():
            if key.replace("\\","/").casefold()==wanted:
                obj_candidates.append(pointer.deref() if hasattr(pointer,"deref") else pointer)
        if len(obj_candidates)!=1:
            raise ValueError("container-address:"+name+":"+wanted[:180])
        obj=obj_candidates[0]
        if not any(f is obj.assets_file for f in bundles[m["bundle"]].files.values()):
            raise ValueError("table-wrong-bundle:"+name)
        try:tree=parse_tree(obj)
        except Exception as error:
            raise ValueError("stringtable-typetree:"+name+":"+str(error)[:180]) from error
        locale=tree.get("m_LocaleId")
        if tree.get("m_Name")!=name or not isinstance(locale,dict) or locale.get("m_Code")!="en":
            raise ValueError("table-name-or-locale:"+name)
        shared_obj=ptr(tree.get("m_SharedData"),obj.assets_file,env)
        try:shared=parse_tree(shared_obj)
        except Exception as error:raise ValueError("shared-typetree:"+name+":"+str(error)[:180]) from error
        if shared.get("m_TableCollectionName")!=name[:-3] or not isinstance(shared.get("m_Entries"),list):
            raise ValueError("shared-table-identity:"+name)
        keymap={}
        for item in shared["m_Entries"]:
            i,k=item.get("m_Id"),item.get("m_Key")
            if type(i)!=int or not isinstance(k,str) or not k or i in keymap:raise ValueError("shared-entry")
            keymap[i]=k
        rows=tree.get("m_TableData")
        identity={"table":name,"bundle":m["bundle"],"asset":m["internal_id"],"path_id":obj.path_id}
        entries,held=inspect_rows(name,rows,keymap,identity)
        records[name]={"object":obj,"tree":tree,"shared":shared,"entries":entries,"held":held,
                       "total_rows":len(rows)}
    return env,bundles,records

def discovery(records,run,commit):
    candidates=[]
    for name in labels.TABLES:
        for row in records[name]["entries"]:
            if row["plain"] and labels.eligible(row):
                candidates.append({k:v for k,v in row.items() if k!="plain"})
    # Stable table/id order; no language names, actors or dynamic entries.
    selected=sorted(candidates,key=lambda r:(labels.TABLES.index(r["table"]),r["id"]))[:8]
    doc={"schema":labels.SCHEMA,"run":run,"commit":commit,"archive_sha256":labels.ARCHIVE_PIN,
         "catalog_sha256":labels.CATALOG_PIN,"labels":selected}
    return labels.validate_discovery(doc,run,commit)

def objects(env,bundles):
    # All serialized object payloads and object identities, including unrelated
    # assets in these bundles. Do not compare rewritten container offsets.
    out={}
    for rel,bundle in bundles.items():
        for name,sf in bundle.files.items():
            for i,obj in getattr(sf,"objects",{}).items():
                key=(rel,name,int(i))
                if key in out:raise ValueError("object-identity")
                out[key]=labels.sha(obj.get_raw_data())
    if not out:raise ValueError("no-serialized-objects")
    return out

def replace_exact(path,old,new):
    if path.is_symlink() or not path.is_file() or path.read_bytes()!=old:raise ValueError("staged-byte-conflict")
    # Exclusive sibling file, atomic replace; the entire tree is disposable.
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".r27-",delete=False) as f:
        tmp=Path(f.name);f.write(new);f.flush();os.fsync(f.fileno())
    try:
        if path.read_bytes()!=old:raise ValueError("staged-byte-race")
        os.replace(tmp,path)
        if path.read_bytes()!=new:raise ValueError("staged-postcondition")
    finally:tmp.unlink(missing_ok=True)

def staged_roundtrip(catalog,raw,mapping,paths,env,bundles,records,plan,report):
    before=objects(env,bundles)
    original={p:p.read_bytes() for p in paths.values()};original[catalog]=raw
    expected={};selected_objects=set();new_bundles={}
    for row in plan["rows"]:
        item=records[row["table"]]
        if row["table"] not in expected:expected[row["table"]]=copy.deepcopy(item["tree"])
        tree=expected[row["table"]]
        entries=[r for r in tree["m_TableData"] if r["m_Id"]==row["id"]]
        if len(entries)!=1 or entries[0]["m_Localized"]!=row["source"]:raise ValueError("selected-row-drift")
        entries[0]["m_Localized"]=labels.answer(row,row["answer"])
    for name,tree in expected.items():
        obj=records[name]["object"]
        # No-op encoding must reproduce the entire original object, including
        # its managed-reference registry and padding, before any mutation.
        original_object=obj.get_raw_data()
        with legacy_typetrees():
            if obj.save_typetree(records[name]["tree"])!=original_object:
                raise ValueError("no-op-object-serialization-drift:"+name)
            obj.save_typetree(tree)
        rel=mapping[name]["bundle"]
        selected_objects.add((rel,next(k for k,v in bundles[rel].files.items() if v is obj.assets_file),obj.path_id))
        new_bundles[rel]=None
    for rel in new_bundles:
        new_bundles[rel]=bundles[rel].save(packer="none")
        if not 0<len(new_bundles[rel])<=MAX or new_bundles[rel]==original[paths[rel]]:
            raise ValueError("bundle-write-output")
    report["selected_object_count"]=len(selected_objects)
    report["original_object_count"]=len(before)
    published=[]
    try:
        for rel,value in new_bundles.items():
            path=paths[rel];replace_exact(path,original[path],value);published.append((path,value))
        new_env,new_loaded,new_records=read_tables(mapping,paths)
        after=objects(new_env,new_loaded)
        if set(before)!=set(after) or any(before[k]!=after[k] for k in before if k not in selected_objects):
            raise ValueError("unselected-object-drift")
        if any(before[k]==after[k] for k in selected_objects):raise ValueError("selected-object-unchanged")
        for name,item in records.items():
            if new_records[name]["tree"]!=expected.get(name,item["tree"]) or new_records[name]["shared"]!=item["shared"]:
                raise ValueError("typed-table-drift:"+name)
        report["typed_roundtrip"]=True;report["unselected_objects_unchanged"]=True
        report["translated_labels"]=len(plan["rows"])
        report["bundle_crc"]={};replacements={}
        for rel,value in new_bundles.items():
            entries={m["bundle_entry"] for m in mapping.values() if m["bundle"]==rel}
            if len(entries)!=1:raise ValueError("bundle-catalog-location")
            entry=next(iter(entries));opt=Catalog(raw).options(entry)
            original_crc=crc(original[paths[rel]]);new_crc=crc(value)
            report["bundle_crc"][rel]={"original_catalog_crc":opt["crc"],"calculated_original_crc":original_crc,
                "calculated_translated_crc":new_crc,"old_sha256":labels.sha(original[paths[rel]]),
                "new_sha256":labels.sha(value),"local_direct":not opt["use_web_for_local"]}
            if opt["size"]!=len(original[paths[rel]]) or not opt["crc"] or opt["crc"]!=original_crc or opt["use_web_for_local"]:
                raise ValueError("original-catalog-crc-not-proven:"+rel)
            replacements[entry]=(len(value),new_crc)
        updated=updated_local_catalog(raw,replacements)
        replace_exact(catalog,raw,updated);published.append((catalog,updated))
        report["catalog_crc_updated"]=True;report["catalog_candidate_sha256"]=labels.sha(updated)
    finally:
        for path,edited in reversed(published):replace_exact(path,edited,original[path])
        report["exact_originals_restored"]=all(p.read_bytes()==v for p,v in original.items())
        if not report["exact_originals_restored"]:raise RuntimeError("staged-restore")

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--mode",choices=("discover","roundtrip"),required=True);a.add_argument("--out",type=Path,required=True)
    a.add_argument("--discovery",type=Path,required=True);a.add_argument("--plan",type=Path);v=a.parse_args()
    run=os.environ["GITHUB_RUN_ID"];commit=os.environ["GITHUB_SHA"]
    report={"schema":"unity-r27-il2cpp-tables-v1","mode":v.mode,"pass":False,"archive_sha256":labels.ARCHIVE_PIN,
        "game_executed":False,"native_translation_certified":False,"all_versions_certified":False}
    try:
        with tempfile.TemporaryDirectory(prefix="unity-r27-") as d:
            root=Path(d);archive,catalog,raw,mapping,paths=acquire(root)
            report["catalog_graph"]={k:{"entry":v["entry"],"bundle":v["bundle"],"dependency_count":len(v["dependencies"]),
                "type":v["type"],"internal_id":v["internal_id"]} for k,v in mapping.items()}
            print("UNITY_R27_GRAPH "+json.dumps(report["catalog_graph"],ensure_ascii=True),flush=True)
            env,bundles,records=read_tables(mapping,paths)
            report["typed_tables"]={k:{"entries":v["total_rows"],"resolved":len(v["entries"]),
                "plain":sum(x["plain"] for x in v["entries"]),"held":len(v["held"]),
                "held_examples":v["held"][:8]} for k,v in records.items()}
            report["total_table_entries"]=sum(x["entries"] for x in report["typed_tables"].values())
            report["unresolved_entries_excluded"]=sum(x["held"] for x in report["typed_tables"].values())
            # Small public UI label inventory helps diagnose selection without
            # dumping dialogue, names, entire bundles, or arbitrary game data.
            report["ui_label_inventory"]={k:[x["source"][:100] for x in records[k]["entries"] if len(x["source"])<=80][:40] for k in labels.TABLES}
            print("UNITY_R27_TYPED_TABLES "+json.dumps(report["typed_tables"]),flush=True)
            doc=discovery(records,run,commit)
            if v.mode=="discover":
                if v.plan is not None:raise ValueError("unexpected-plan")
                labels.write(v.discovery,doc)
                report["selected_labels"]=[{"table":x["table"],"id":x["id"],"key":x["key"],"source":x["source"]} for x in doc["labels"]]
            else:
                if labels.validate_discovery(labels.read(v.discovery),run,commit)!=doc:raise ValueError("discovery-drift")
                plan=labels.validate_plan(labels.read(v.plan),doc)
                staged_roundtrip(catalog,raw,mapping,paths,env,bundles,records,plan,report)
                if not report["catalog_crc_updated"] or not report["exact_originals_restored"]:raise ValueError("roundtrip-hold")
            if digest(archive)!=labels.ARCHIVE_PIN:raise ValueError("archive-drift")
            report["pass"]=True
    except Exception as e:
        report["failure"]=type(e).__name__+":"+str(e)[:300];raise
    finally:
        v.out.write_text(json.dumps(report,ensure_ascii=True,indent=2),encoding="utf8")
        print("UNITY_R27_IL2CPP_TABLES "+json.dumps(report,ensure_ascii=True),flush=True)
if __name__=="__main__":main()
