"""Only the exact R28-tested publisher build is admitted. Embed hashes/plans,
not game assets, translated bundles, executables, screenshots or saves."""
import argparse,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r15","r19","r26","r27","r28"):
    sys.path.insert(0,str(HERE.parent/part))
import materialize as m
import scene_route
from player import ordinary,inside,relative_parts,digest
PROFILE="chopchop-2020.3.12f1-08alpha-x64"
SCHEMA="ia-unity-r29-approval-v1"
R28_RUN="46530166287"
R28_COMMIT="75cd57506625bfb7bb73ead8198c2597028b1de8"
EXE="Chop Chop.exe"
AA="Chop Chop_Data/StreamingAssets/aa/"
SCENE_OLD="5276cf6b888739b8188bd847ecc30f681058b4cb96020a0fc081c70aa6cd4089"
SCENE_NEW="3edff8889fa8d8459abb7b25271bc53af5828cc1b1c9c0e3c620518ac6a0e687"
COMBINED="f41c004e7db73891de8ad400b9950c823b44c0e9d449560647cb782d54c40ebb"
TARGETS={AA+m.BUNDLE:(m.BEFORE,m.AFTER),
         AA+scene_route.SCENE_BUNDLE:(SCENE_OLD,SCENE_NEW),
         AA+"catalog.json":(m.labels.CATALOG_PIN,COMBINED)}
HASH=re.compile(r"[a-f0-9]{64}\Z")

def native_gate(report):
    if (report.get("schema"),report.get("source_run"),report.get("source_commit"),
        report.get("unity"),report.get("backend"),report.get("arch"),report.get("original_files"))!=(
        "unity-r28-native-il2cpp-v1",m.RUN,m.COMMIT,"2020.3.12f1","il2cpp","x64",85):
        raise ValueError("r29-native-identity")
    for k in ("pass","native_translation_certified","game_executed","exact_r27_bytes",
              "original_gameplay_baseline","only_approved_resources_changed",
              "exact_restore","save_preserved_through_restore","originals_unchanged"):
        if report.get(k) is not True:raise ValueError("r29-native-gate:"+k)
    if report.get("save_files_observed")!=2:raise ValueError("r29-native-save")
    sessions=report.get("sessions",[])
    if [s.get("label") for s in sessions]!=["original","translated","restored"]:
        raise ValueError("r29-native-sessions")
    for s in sessions:
        if s.get("pass") is not True or s.get("player_stopped") is not True:
            raise ValueError("r29-native-session")
    for s in sessions[:2]:
        if s.get("native_save_written") is not True or not {
            "native-new-game-confirmed","native-pause","native-resume","native-pause-reopen"
        }.issubset(s.get("actions",[])):raise ValueError("r29-native-gameplay")
    proof=report.get("main_menu_scene_roundtrip",{})
    if (proof.get("bundle"),proof.get("original_sha256"),proof.get("translated_sha256"),
        proof.get("combined_catalog_sha256"),proof.get("changed_objects"),
        proof.get("unrelated_objects_unchanged"),proof.get("nonserialized_resources_unchanged"))!=(
        scene_route.SCENE_BUNDLE,SCENE_OLD,SCENE_NEW,COMBINED,3,True,True):
        raise ValueError("r29-scene-evidence")

def validate(doc):
    if not isinstance(doc,dict) or set(doc)!={"schema","profile","native_run","native_commit","inventory","discovery","plan"}:
        raise ValueError("r29-approval-fields")
    if (doc["schema"],doc["profile"],doc["native_run"],doc["native_commit"])!=(SCHEMA,PROFILE,R28_RUN,R28_COMMIT):
        raise ValueError("r29-approval-identity")
    inv=doc["inventory"]
    if not isinstance(inv,dict) or len(inv)!=85 or EXE not in inv or "GameAssembly.dll" not in inv:
        raise ValueError("r29-inventory")
    seen=set()
    for name,value in inv.items():
        parts=relative_parts(name)
        if name.casefold() in seen or parts[0].casefold()=="ia traductora" or not isinstance(value,str) or not HASH.fullmatch(value):
            raise ValueError("r29-inventory-entry")
        seen.add(name.casefold())
    for name,(old,_) in TARGETS.items():
        if inv.get(name)!=old:raise ValueError("r29-original-pin")
    m.labels.validate_discovery(doc["discovery"],m.RUN,m.COMMIT)
    m.labels.validate_plan(doc["plan"],doc["discovery"])
    if len(doc["plan"]["rows"])!=8 or doc["plan"]["neural_calls"]!=8:
        raise ValueError("r29-plan-count")
    return doc

def load():
    base=Path(getattr(sys,"_MEIPASS",str(HERE)))
    return validate(m.labels.read(inside(base,"r29-approval.json")))

def create(discovery,plan,roundtrip,native,work,out):
    d,p=m.load_evidence(discovery,plan,roundtrip)
    native_gate(m.labels.read(native))
    work.mkdir()
    archive=work/"publisher.zip"
    if m.tables.previous.download(archive)!=m.labels.ARCHIVE_PIN:
        raise ValueError("r29-publisher-archive")
    exe,_=m.extract(archive,work/"player")
    if exe.name!=EXE:raise ValueError("r29-publisher-executable")
    doc=validate({"schema":SCHEMA,"profile":PROFILE,"native_run":R28_RUN,
                  "native_commit":R28_COMMIT,"inventory":m.snapshot(exe.parent),
                  "discovery":d,"plan":p})
    m.labels.write(out,doc)
    print("UNITY_R29_APPROVAL "+m.labels.sha(m.labels.encode(doc)),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("discovery","plan","roundtrip","native","work","out"):
        p.add_argument("--"+name,type=Path,required=True)
    v=p.parse_args()
    create(v.discovery,v.plan,v.roundtrip,v.native,v.work,v.out)
