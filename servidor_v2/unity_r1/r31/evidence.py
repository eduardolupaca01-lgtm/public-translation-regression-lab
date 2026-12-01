"""Exact-scope evidence aggregation. A successful lab is never universal support."""
import argparse,json
from pathlib import Path
from collections import Counter
import matrix as m
import native_boot as boot

STAGES=["new-game-full-warning","extended-pause","extended-pause-reopened",
        "back-to-menu-full-warning","pause-after-cancel"]
ACTIONS={"native-new-game","native-new-game-confirmed","native-pause-full",
         "native-resume","native-pause-reopen","native-back-confirmation-cancel"}
RESOURCE={"schema":"unity-r30-resource-proof-v1","selected_rows":9,"baseline_rows":8,
          "changed_objects":3,"objects":28,"typed_roundtrip":True,
          "unselected_objects_unchanged":True,"nonserialized_resources_unchanged":True,
          "plan_sha256":"77c809add9c5b0ca84cb93741f967749c6633ff3c0adc04b86ee0b1888654fb7",
          "catalog_sha256":"249b43c3d973f10440cfc20c6cefb7bac5c497214bd59319ca5dc10fc0d233f5"}

def read(path):
    if not path.is_file() or not 0<path.stat().st_size<=2*1024*1024:raise ValueError("r31-evidence-file")
    return json.loads(path.read_text(encoding="utf8"))

def r30_gate(report,res):
    if (report.get("schema"),report.get("resolution"),report.get("r29_run"),report.get("save_files"),report.get("original_files"))!=(
        "unity-r30-native-v1",list(res),"46533088247",2,85):
        raise ValueError("r31-r30-identity")
    for name in ("pass","originals_unchanged","save_preserved"):
        if report.get(name) is not True:raise ValueError("r31-r30-"+name)
    proof=report.get("resource_proof",{})
    if any(proof.get(k)!=v for k,v in RESOURCE.items()):raise ValueError("r31-r30-resource")
    sessions=report.get("sessions",[])
    if [x.get("label") for x in sessions]!=["original","translated","restored"]:
        raise ValueError("r31-r30-sessions")
    for x in sessions:
        if x.get("pass") is not True or x.get("player_stopped") is not True:raise ValueError("r31-r30-session")
    for s in sessions[:2]:
        if not ACTIONS.issubset(s.get("actions",[])):raise ValueError("r31-r30-actions")
        receipts=s.get("extended_receipts",[])
        if [e.get("stage") for e in receipts]!=STAGES or not all(e.get("whole_words_on_same_frame") is True for e in receipts):
            raise ValueError("r31-r30-receipts")
    return {"resolution":list(res),"sessions":3,"original_files":85,"save_files":2,
            "native_contextual_text_certified":True,"source_run":m.R30_RUN,
            "source_commit":m.R30_COMMIT}

def collect(directory,schema,groups,rows):
    wanted={m.identity(x):x for x in rows}
    found={};shards=set()
    for path in sorted(directory.rglob("*.json")):
        doc=read(path)
        if doc.get("schema")!=schema:raise ValueError("r31-shard-schema")
        index=doc.get("shard")
        if type(index)!=int or index not in range(groups) or index in shards or doc.get("pass") is not True:
            raise ValueError("r31-shard-held-or-duplicate")
        shards.add(index)
        cases=doc.get("cases",[])
        expected=[m.identity(x) for x in rows[index*(len(rows)//groups):(index+1)*(len(rows)//groups)]]
        if [m.identity(x) for x in cases]!=expected:raise ValueError("r31-shard-case-identity")
        for c in cases:
            key=m.identity(c)
            if key in found or key not in wanted or c.get("archive_sha256")!=wanted[key]["sha256"] or c.get("pass") is not True:
                raise ValueError("r31-case-proof")
            if c.get("native_translation_certified") is not False:raise ValueError("r31-false-promotion")
            if schema==m.SCHEMA:
                if (c.get("detection",{}).get("pass") is not True
                    or c.get("scene",{}).get("native_text_certified") is not False
                    or set(c.get("scene",{}).get("root_roundtrips",{}))!={"Foo","SecondRoot"}
                    or not all(x.get("no_op_bytes_equal") is True for x in c["scene"]["root_roundtrips"].values())):
                    raise ValueError("r31-case-scene")
                if wanted[key]["version"]==m.LEGACY_SCENE_VERSION and c["scene"].get("distinct_root_serialized_files") is not True:
                    raise ValueError("r31-legacy-scene-distinctness")
                if wanted[key]["backend"]=="mono" and (c.get("api",{}).get("pass") is not True or
                    c["api"].get("owner_host",{}).get("success") is not True):
                    raise ValueError("r31-case-compile")
            else:
                if c.get("startup_observed") is not True or c.get("originals_unchanged") is not True or c.get("stopped") is not True:
                    raise ValueError("r31-case-start")
                attempts=c.get("attempts",[])
                if (not attempts or attempts[-1].get("pass") is not True
                        or c.get("accepted_mode")!=attempts[-1].get("mode")
                        or not all(a.get("stopped") is True and a.get("originals_unchanged") is True for a in attempts)
                        or not isinstance(c.get("owned_client_dimensions"),list)
                        or len(c["owned_client_dimensions"])!=2
                        or c["owned_client_dimensions"][0]<640 or c["owned_client_dimensions"][1]<400
                        or c.get("stable_seconds",0)<6):
                    raise ValueError("r31-native-attempt-proof")
            found[key]=c
    if shards!=set(range(groups)) or set(found)!=set(wanted):raise ValueError("r31-missing-evidence")
    return [found[m.identity(row)] for row in rows]

def summarize(matrix_rows,boot_rows,prior):
    per={}
    started={m.identity(r) for r in boot_rows}
    for r in matrix_rows:
        v=r["version"];item=per.setdefault(v,{"version":v,"builds":0,"mono_compiled":0,
                                             "il2cpp_serialized":0,"native_startup":0})
        item["builds"]+=1
        item["mono_compiled"]+=int(r["backend"]=="mono")
        item["il2cpp_serialized"]+=int(r["backend"]=="il2cpp")
        item["native_startup"]+=int(m.identity(r) in started)
    return {"schema":"unity-r31-coverage-v1","pass":True,"real_builds":len(matrix_rows),
            "exact_versions":len(per),"mono_compiled":sum(x["mono_compiled"] for x in per.values()),
            "il2cpp_serialized":sum(x["il2cpp_serialized"] for x in per.values()),
            "native_startups":len(boot_rows),"versions":list(per.values()),"r30_evidence":prior,
            "new_native_translation_profiles":0,"all_versions_certified":False,
            "full_game_certified":False,"production_install_enabled":False,
            "held_gaps":["Unity 1-4: no pinned publisher scene/player fixture",
                "Unity 7 previews and future or unlisted patches: no pinned fixture in this matrix",
                "Unity 6.4: absent in this pinned manifest",
                "Missing backend/architecture combinations and ARM64",
                "Actual owner integration with genuine OPUS and rendered 2x/3x strings across generations",
                "Unlisted game-specific text systems and protected/unknown builds"]}

def main():
    p=argparse.ArgumentParser()
    for key in ("r30-960","r30-1024","matrix-dir","native-dir","out"):p.add_argument("--"+key,type=Path,required=True)
    v=p.parse_args()
    prior=[r30_gate(read(v.r30_960),(960,720)),r30_gate(read(v.r30_1024),(1024,768))]
    rows=m.matrix();by={m.identity(x):x for x in rows}
    matrix_rows=collect(v.matrix_dir,m.SCHEMA,16,rows)
    boot_rows=collect(v.native_dir,boot.SCHEMA,4,[by[k] for k in m.BOOT_KEYS])
    result=summarize(matrix_rows,boot_rows,prior)
    v.out.write_text(json.dumps(result,indent=2),encoding="utf8")
    print("UNITY_R31_COVERAGE "+json.dumps({k:v for k,v in result.items() if k!="versions"},ensure_ascii=True),flush=True)

if __name__=="__main__":main()
