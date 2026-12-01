"""Final R32 QA gate. Never infer release readiness from workflow success alone.

Use only the same-run bounded public reports. Verify their provenance,
observed resource hashes and native execution evidence. No binary or model
is read here, and universal certification remains deliberately false.
"""
import argparse
import json
import os
import re
from pathlib import Path
import r32_memory as memory

SHA=re.compile(r"[0-9a-f]{64}\Z")
COMMIT=re.compile(r"[0-9a-f]{40}\Z")
PROFILES=["dfu-2019.4.40f1-cve2025","chopchop-2020.3.12f1-08alpha-x64"]
PLAN="77c809add9c5b0ca84cb93741f967749c6633ff3c0adc04b86ee0b1888654fb7"
AA="Chop Chop_Data/StreamingAssets/aa/"
TARGETS={
    AA+"StandaloneWindows64/localization-string-tables-english(en)_assets_all.bundle":
        "50c1411edefaf9ca3396b06255cdd4c1348be9a96766649372cdcf651a426b34",
    AA+"StandaloneWindows64/menuscenes_scenes_assets/scenes/menus/mainmenu.unity_6b35390001874cc7cd930268526981e8.bundle":
        "3edff8889fa8d8459abb7b25271bc53af5828cc1b1c9c0e3c620518ac6a0e687",
    AA+"catalog.json":"249b43c3d973f10440cfc20c6cefb7bac5c497214bd59319ca5dc10fc0d233f5",
}
MAX=2*1024*1024

def require(condition,name):
    if not condition:raise ValueError("R32_FINAL_"+name)

def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError("R32_FINAL_DUPLICATE_KEY")
        result[k]=v
    return result

def read(path):
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=MAX,"FILE")
    value=json.loads(path.read_text(encoding="utf-8-sig"),object_pairs_hook=unique)
    require(isinstance(value,dict),"OBJECT")
    return value

def sha(v):return isinstance(v,str) and SHA.fullmatch(v) is not None

def verify(build,bridge,mono,links,run,commit):
    require(isinstance(run,str) and run.isdecimal() and isinstance(commit,str) and COMMIT.fullmatch(commit),"RUN")
    require(all(isinstance(v,dict) for v in [build,bridge,mono,*links]),"OBJECT")
    require((build.get("schema"),build.get("run"),build.get("commit"))==
            ("unity-r32-integration-v1",run,commit),"BUILD_ID")
    require(build.get("pass") is True and build.get("restored") is True and
            build.get("cached_reinstall_twice") is True,"BUILD_STATE")
    require((build.get("prior_base_run"),build.get("stable_source_blobs"),
             build.get("r31_run"),build.get("r30_run"),build.get("r30_plan_sha256"),
             build.get("profiles"),build.get("il2cpp_rows"),
             build.get("fresh_neural_calls"),build.get("original_files"))==
            ("46362976831",318,"46546873550","46541930993",PLAN,PROFILES,20,18,85),"BUILD_SCOPE")
    require(build.get("universal_release") is False and build.get("all_versions_certified") is False,"BUILD_SCOPE_PROMOTION")
    require(PLAN==memory.PLAN_PIN,"MEMORY_PLAN_PIN")
    memory.validate(build.get("context_memory"))
    require(sha(build.get("preview_sha256")) and sha(build.get("worker_sha256")) and
            build.get("resource_sha256")==TARGETS,"BUILD_HASHES")
    preview=build["preview_sha256"];worker=build["worker_sha256"]
    require((bridge.get("schema"),bridge.get("run"),bridge.get("commit"),bridge.get("profile"),
             bridge.get("preview_sha256"))==
            ("unity-r26-bridge-v1",run,commit,PROFILES[0],preview) and bridge.get("gui_pass") is True,"MONO_BRIDGE")
    proof=bridge.get("proof",{})
    require(isinstance(proof,dict) and proof.get("schema")=="unity-r26-frozen-hashes-v1" and
            proof.get("worker_sha256")==worker and proof.get("cached_reinstall_twice") is True,"MONO_WORKER")
    hashes=proof.get("installed_sha256",{})
    require(isinstance(hashes,dict) and set(hashes)=={"catalog","menu","quest"} and
            all(sha(v) for v in hashes.values()) and sha(proof.get("original_menu_sha256")) and
            hashes["menu"]!=proof["original_menu_sha256"],"MONO_HASHES")
    require((mono.get("schema"),mono.get("backend"),mono.get("unity"),mono.get("arch"),
             mono.get("preview_sha256"),mono.get("frozen_output_sha256"))==
            ("unity-r26-frozen-native-v1","mono","2019.4.40f1","x64",preview,hashes),"MONO_NATIVE_ID")
    require(all(mono.get(k) is True for k in ("pass","restored","originals_unchanged","exact_frozen_output_installed")) and
            mono.get("all_versions_certified") is False,"MONO_NATIVE_STATE")
    sessions=mono.get("sessions",[])
    require(isinstance(sessions,list) and all(isinstance(s,dict) for s in sessions) and
            [s.get("label") for s in sessions]==["translated","restored"] and
            all(s.get("pass") is True and s.get("player_stopped") is True for s in sessions),"MONO_SESSIONS")
    require(sessions[0].get("spanish_ids")==[1010,1013,1015,1020,1030] and
            sessions[1].get("observed_ids")==[1010] and sessions[1].get("spanish_ids")==[],"MONO_VISIBLE_TEXT")
    require(len(links)==2,"IL2CPP_COUNT")
    for v,res in zip(links,([960,720],[1024,768]),strict=True):
        require((v.get("schema"),v.get("run"),v.get("commit"),v.get("preview_sha256"),v.get("resolution"),
                 v.get("original_files"),v.get("save_files"),v.get("actual_native_sessions"))==
                ("unity-r32-native-link-v1",run,commit,preview,res,85,2,3),"IL2CPP_ID")
        require(v.get("pass") is True and v.get("exact_resource_hashes_linked") is True and
                v.get("same_private_executable_on_native_runner") is False,"IL2CPP_STATE")
    return {"schema":"unity-r32-final-qa-v1","pass":True,"stage":"R32","run":run,"commit":commit,
            "candidate_validation_completed":True,"historical_base_gates":56,
            "preview_sha256":preview,"worker_sha256":worker,"stable_source_blobs":318,
            "r31_builds":64,"r31_startups":12,"integration":build,"native_links":links,
            "mono_native":mono,"all_versions_certified":False,"universal_release":False,"binary_published":False}

def main():
    p=argparse.ArgumentParser()
    for name in ("build","bridge","mono","native960","native1024","out"):
        p.add_argument("--"+name,type=Path,required=True)
    v=p.parse_args()
    result=verify(read(v.build),read(v.bridge),read(v.mono),
                  [read(v.native960),read(v.native1024)],os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    with v.out.open("x",encoding="utf8") as f:json.dump(result,f,indent=2)
    print("UNITY_R32_FINAL_QA "+json.dumps({k:result[k] for k in
        ("pass","preview_sha256","worker_sha256","stable_source_blobs","all_versions_certified","binary_published")}),flush=True)
if __name__=="__main__":main()
