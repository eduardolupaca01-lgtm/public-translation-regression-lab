"""Exact evidence-bound R30 resources and R31 coverage for the R32 preview."""
import argparse,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r15","r19","r26","r27","r28","r29","r30"):
    sys.path.insert(0,str(HERE.parent/part))
import r29_approval as previous
import r30_assets as extended
from player import inside,read_json,digest
m=previous.m
labels=m.labels
PROFILE=previous.PROFILE
EXE=previous.EXE
AA=previous.AA
R31_RUN="46546873550"
R31_COMMIT="109dccc5a1c9f365ea0b8a219810de85d3d810b7"
R30_RUN="46541930993"
R30_COMMIT="f7127c2fc4c413c04701e613de6f23c21402f540"
PLAN_PIN="77c809add9c5b0ca84cb93741f967749c6633ff3c0adc04b86ee0b1888654fb7"
TABLE_NEW="50c1411edefaf9ca3396b06255cdd4c1348be9a96766649372cdcf651a426b34"
CATALOG_NEW="249b43c3d973f10440cfc20c6cefb7bac5c497214bd59319ca5dc10fc0d233f5"
TARGETS={AA+m.BUNDLE:(m.BEFORE,TABLE_NEW),
         AA+previous.scene_route.SCENE_BUNDLE:(previous.SCENE_OLD,previous.SCENE_NEW),
         AA+"catalog.json":(labels.CATALOG_PIN,CATALOG_NEW)}
PROOF={"schema":"unity-r30-resource-proof-v1","baseline_rows":8,"selected_rows":9,
       "changed_objects":3,"objects":28,"typed_roundtrip":True,
       "unselected_objects_unchanged":True,"nonserialized_resources_unchanged":True,
       "plan_sha256":PLAN_PIN,"catalog_sha256":CATALOG_NEW,
       "files":[{"crc":3748539994,"new":TABLE_NEW,"old":m.BEFORE,
                 "payload":"00.bundle","target":AA+m.BUNDLE}]}
STAGES=["new-game-full-warning","extended-pause","extended-pause-reopened",
        "back-to-menu-full-warning","pause-after-cancel"]
ACTIONS={"native-new-game","native-new-game-confirmed","native-pause-full","native-resume",
         "native-pause-reopen","native-back-confirmation-cancel"}

def coverage_gate(c):
    if (c.get("schema"),c.get("pass"),c.get("real_builds"),c.get("exact_versions"),
        c.get("mono_compiled"),c.get("il2cpp_serialized"),c.get("native_startups"))!=(
        "unity-r31-coverage-v1",True,64,28,36,28,12):raise ValueError("r32-r31-coverage")
    if any(c.get(k) is not False for k in ("all_versions_certified","full_game_certified","production_install_enabled")):
        raise ValueError("r32-false-certification")
    if c.get("new_native_translation_profiles")!=0 or len(c.get("versions",[]))!=28 or not c.get("held_gaps"):
        raise ValueError("r32-r31-scope")
    es=c.get("r30_evidence",[])
    if [v.get("resolution") for v in es]!=[[960,720],[1024,768]]:raise ValueError("r32-r31-resolutions")
    for v in es:
        if (v.get("source_run"),v.get("source_commit"),v.get("sessions"),v.get("original_files"),
            v.get("save_files"),v.get("native_contextual_text_certified"))!=(R30_RUN,R30_COMMIT,3,85,2,True):
            raise ValueError("r32-r31-native-source")
    return c

def native_gate(r,res):
    if (r.get("schema"),r.get("resolution"),r.get("r29_run"),r.get("original_files"),r.get("save_files"))!=(
        "unity-r30-native-v1",list(res),"46533088247",85,2):raise ValueError("r32-native-identity")
    if any(r.get(k) is not True for k in ("pass","originals_unchanged","save_preserved")):
        raise ValueError("r32-native-held")
    if r.get("resource_proof")!=PROOF:raise ValueError("r32-resource-pin")
    sessions=r.get("sessions",[])
    if [s.get("label") for s in sessions]!=["original","translated","restored"]:raise ValueError("r32-sessions")
    if not all(s.get("pass") is True and s.get("player_stopped") is True for s in sessions):raise ValueError("r32-session-held")
    for s in sessions[:2]:
        if not ACTIONS.issubset(s.get("actions",[])):raise ValueError("r32-actions")
        e=s.get("extended_receipts",[])
        if [v.get("stage") for v in e]!=STAGES or not all(v.get("whole_words_on_same_frame") is True for v in e):
            raise ValueError("r32-native-receipts")
    return r

def validate(d):
    if not isinstance(d,dict) or set(d)!={"schema","base","discovery","plan","coverage_run","coverage_commit"}:
        raise ValueError("r32-approval-fields")
    if (d["schema"],d["coverage_run"],d["coverage_commit"])!=("ia-unity-r32-approval-v1",R31_RUN,R31_COMMIT):
        raise ValueError("r32-approval-identity")
    b=previous.validate(d["base"])
    extended.validate_plan(d["plan"],d["discovery"],b["plan"])
    if labels.sha(labels.encode(d["plan"]))!=PLAN_PIN or d["plan"]["neural_calls"]!=10:raise ValueError("r32-plan-pin")
    if any(b["inventory"].get(k)!=v[0] for k,v in TARGETS.items()):raise ValueError("r32-original-pin")
    return d

def load():
    return validate(labels.read(inside(Path(getattr(sys,"_MEIPASS",str(HERE))),"r32-approval.json")))

def create(base,discovery,plan,coverage,native960,native1024,out):
    coverage_gate(read_json(coverage,2*1024*1024))
    native_gate(read_json(native960,2*1024*1024),(960,720))
    native_gate(read_json(native1024,2*1024*1024),(1024,768))
    doc=validate({"schema":"ia-unity-r32-approval-v1","base":labels.read(base),
                  "discovery":labels.read(discovery),"plan":labels.read(plan),
                  "coverage_run":R31_RUN,"coverage_commit":R31_COMMIT})
    labels.write(out,doc)
    print("UNITY_R32_APPROVAL "+labels.sha(labels.encode(doc)),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("base","discovery","plan","coverage","native960","native1024","out"):p.add_argument("--"+n,type=Path,required=True)
    v=p.parse_args();create(v.base,v.discovery,v.plan,v.coverage,v.native960,v.native1024,v.out)
