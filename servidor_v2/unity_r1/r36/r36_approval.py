"""Delivery admission from exact R32/R34/R35 native evidence, not CI color."""
import argparse,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r15","r19","r26","r27","r28","r29","r30","r32","r34","r35"):
    sys.path.insert(0,str(HERE.parent/part))
import r32_approval as old
import r35_catalog as typed
import quest_extension as quest
import plan as r34
import frozen_bridge as bridge
import pilot
from player import inside,read_json
from installer import canonical
from r35_catalog import known_fixture_scope

R35_RUN="46567908180"
R35_COMMIT="3566518e29dd354e59357674cbfcf86112d15504"
R32_RUN="46555510047"
R32_COMMIT="2a0975d2395e69ad5f60c2f3ad0b34107b6f1de2"
MONO_BASE={"catalog":"03e4d5c1ea6fcaf08fff91f668fd34f8dca5d5ce3a802978b48ea8781672b8e8",
           "menu":"74b735ceaf14504c2b9000378792bc77f01db16597c699f898467f30c7c32ae3",
           "quest":"fe36d28f972559bc20c18a38b407e0c582ae3c52a4b552c9614a3c6f9a1e73c9"}
MONO_EXTRA={"_BRISIEN":"b410b39c7478cc6cf9e79c60ceeb2c5c264fcfc1cddfb268e4900a9ab6a8ffc1",
            "_TUTOR__":"db6025187d2d5d8f174cf6b460e3dc4c5716657265c97d1badd85e1b884618ef"}
MONO_MENU_OLD="c1e3b941275df3dc3f565422a5801e716163f0f64fd534643c7cc0c2e37edf6f"
MONO_DIR="DaggerfallUnity_Data/StreamingAssets/Text/"
MONO_TARGETS={
    MONO_DIR+"Internal_Strings.csv":(None,MONO_BASE["catalog"]),
    MONO_DIR+"MainMenu.txt":(MONO_MENU_OLD,MONO_BASE["menu"]),
    MONO_DIR+"Quests/_TUTOR__-LOC.txt":(None,MONO_EXTRA["_TUTOR__"]),
    MONO_DIR+"Quests/_BRISIEN-LOC.txt":(None,MONO_EXTRA["_BRISIEN"]),
}
COMBINED_TABLE="51f30de2813afdc006838ad8f7706414bc8036e10f28c0f4482572f9683a59f3"
COMBINED_CATALOG="e29a1dd50d8eb4ee4a0183c1a3c3fee9926ad3a2d56dcde5f33ac16ddf127eb6"
IL_TARGETS={name:(before,COMBINED_TABLE if name==old.AA+old.m.BUNDLE else
                  COMBINED_CATALOG if name==old.AA+"catalog.json" else after)
            for name,(before,after) in old.TARGETS.items()}
SCHEMA="ia-unity-r36-approval-v1"

def need(value,code):
    if not value:raise ValueError("R36_"+code)

def proof_gate(proof):
    known_fixture_scope(proof)
    need(proof.get("schema")=="unity-r35-typed-candidate-v1" and
         proof.get("native_inventory_render_certified") is False and
         proof.get("r34_plan_sha256")==typed.PLAN_PIN and
         proof.get("catalog_before_sha256")==old.CATALOG_NEW and
         proof.get("catalog_after_sha256")==COMBINED_CATALOG and
         proof.get("files")==[{"target":old.m.BUNDLE,"old_sha256":old.TABLE_NEW,
             "new_sha256":COMBINED_TABLE,"crc":1866114210,"payload":"00.bundle"}],"COMBINED_PROOF")
    return proof

def validate(doc):
    need(isinstance(doc,dict) and set(doc)=={"schema","base","mono_bridge","discovery","plan","proof"} and
         doc["schema"]==SCHEMA,"APPROVAL_FIELDS")
    old.validate(doc["base"])
    b=bridge.validate_document(doc["mono_bridge"],R32_RUN,R32_COMMIT)
    need(b["proof"]["installed_sha256"]==MONO_BASE and b["proof"]["original_menu_sha256"]==MONO_MENU_OLD,"MONO_BRIDGE")
    plan=r34.translated(r34.discovery(doc["discovery"]),doc["plan"])
    need(r34.sha(plan)==typed.PLAN_PIN and plan["model"]=="r15-file-"+pilot.MODEL_PIN and
         plan["neural_calls"]=={"mono":24,"il2cpp":13},"R34_PLAN")
    proof_gate(doc["proof"])
    return doc

def history(r32,r34_native,r35,doc):
    validate(doc)
    b=doc["mono_bridge"]
    need((r32.get("schema"),r32.get("pass"),r32.get("run"),r32.get("commit"),r32.get("stable_source_blobs"),
          r32.get("preview_sha256"),r32.get("worker_sha256"),r32.get("all_versions_certified"))==
         ("unity-r32-final-qa-v1",True,R32_RUN,R32_COMMIT,318,b["preview_sha256"],
          b["proof"]["worker_sha256"],False),"R32_HISTORY")
    need(r32.get("mono_native",{}).get("frozen_output_sha256")==MONO_BASE,"R32_MONO_NATIVE")
    need((r34_native.get("schema"),r34_native.get("pass"),r34_native.get("plan_sha256"),
          r34_native.get("original_files"),r34_native.get("translated_locale_sha256"),
          r34_native.get("originals_restored"))==
         ("unity-r34-native-mono-v1",True,typed.PLAN_PIN,1569,MONO_EXTRA,True),"R34_NATIVE")
    sessions=r34_native["sessions"]
    need([s["label"] for s in sessions]==["original","translated","restored"] and
         all(s["pass"] is True and s["player_stopped"] is True for s in sessions) and
         sessions[1]["spanish_ids"]==[1010,1013,1015,1020,1025,1030],"R34_SESSIONS")
    says=r34_native["new_say_evidence"]
    need([s["message"] for s in says]==["_BRISIEN.1025","_TUTOR__.1012"] and
         all(s["accepted"] is True for s in says),"R34_SAY")
    need((r35.get("schema"),r35.get("pass"),r35.get("real_read_only_builds"),
          r35.get("exact_versions"),r35.get("controlled_real_worker_profiles"),
          r35.get("prior_native_mono_prompts"),r35.get("all_versions_certified"),
          r35.get("native_inventory_render_certified"))==
         ("unity-r35-coverage-v1",True,64,28,4,8,False,False),"R35_HISTORY")
    native=r35["combined_il2cpp_native_resolutions"]
    need([s["resolution"] for s in native]==[[960,720],[1024,768]] and
         all(proof_gate(s["proof"])==doc["proof"] for s in native),"R35_NATIVE")
    return doc

def pin(doc):return old.labels.sha(canonical(doc))
def load():
    return validate(read_json(inside(Path(getattr(sys,"_MEIPASS",str(HERE))),"r36-approval.json"),2*1024*1024))
def main():
    p=argparse.ArgumentParser()
    for name in ("base","mono-bridge","discovery","plan","r32","r34-native","r35","out"):
        p.add_argument("--"+name,type=Path,required=True)
    v=p.parse_args()
    r35=read_json(v.r35,2*1024*1024)
    doc={"schema":SCHEMA,"base":read_json(v.base),"mono_bridge":read_json(v.mono_bridge),
         "discovery":read_json(v.discovery),"plan":read_json(v.plan),
         "proof":r35["combined_il2cpp_native_resolutions"][0]["proof"]}
    history(read_json(v.r32,2*1024*1024),read_json(v.r34_native,2*1024*1024),r35,doc)
    with v.out.open("xb") as out:out.write(canonical(doc))
    print("UNITY_R36_EXACT_NATIVE_APPROVAL "+pin(doc),flush=True)
if __name__=="__main__":main()
