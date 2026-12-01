"""Close R35 only after exact scoped receipts; do not equate CI with universality."""
import argparse,json,re
from pathlib import Path
from r35_matrix import rows
from r35_catalog import PLAN_PIN,known_fixture_scope
import plan as r34
def read(path):
    if not path.is_file() or path.is_symlink() or not 0<path.stat().st_size<=2*1024*1024:raise ValueError("r35-receipt-file")
    return json.loads(path.read_text(encoding="utf8"))
def need(ok,code):
    if not ok:raise ValueError("R35_"+code)
def main():
    a=argparse.ArgumentParser()
    for k in ("matrix","live","native960","native1024","r34-mono","out"):a.add_argument("--"+k,type=Path,required=True)
    v=a.parse_args();expected=rows();found={};shards=set()
    for path in sorted(v.matrix.rglob("r35-family.json")):
        d=read(path);i=d.get("shard");need(type(i)==int and i in range(8) and i not in shards and d.get("pass") is True and d.get("schema")=="unity-r35-family-shard-v1","SHARD")
        shards.add(i);cases=d["cases"]
        need(len(cases)==8,"COUNT")
        for case,row in zip(cases,expected[i*8:(i+1)*8],strict=True):
            key=(row["version"],row["variant"])
            need(key not in found and (case.get("version"),case.get("variant"),case.get("arch"),case.get("backend"),case.get("archive_sha256"))==
                 (row["version"],row["variant"],row["arch"],row["backend"],row["sha256"]) and case.get("pass") is True and case.get("metadata_only") is True and case.get("originals_unchanged") is True and case.get("native_translation_certified") is False,"CASE")
            found[key]=case
    need(shards==set(range(8)) and len(found)==64,"MATRIX")
    live=read(v.live);need(live.get("schema")=="unity-r35-live-families-v1" and live.get("pass") is True and live.get("native_render_certified") is False,"LIVE")
    cases=live["cases"];need([(x["version"],x["backend"],x["arch"]) for x in cases]==[
      ("5.6.2f1","mono","x86"),("2018.1.0f1","il2cpp","x86"),("2022.3.62f1","mono","x64"),("6000.6.0f1","il2cpp","x64")],"LIVE_SCOPE")
    for item in cases:
        need(all(item.get(k) is True for k in ("pass","metadata_fixture_only","real_opus_worker","relocated","originals_unchanged","worker_stopped","restored","memory_after_restore_verified")) and item["native_render_certified"] is False and item["memory"]["entries"]==3 and item["memory"]["same_completed_queue_records"] is True,"LIVE_PROOF")
    mono=read(v.r34_mono)
    need((mono.get("schema"),mono.get("pass"),mono.get("plan_sha256"),mono.get("original_files"),mono.get("originals_restored"))==("unity-r34-native-mono-v1",True,PLAN_PIN,1569,True),"MONO_PRIOR")
    need([s["label"] for s in mono["sessions"]]==["original","translated","restored"] and mono["sessions"][1]["spanish_ids"]==[1010,1013,1015,1020,1025,1030] and [x["message"] for x in mono["new_say_evidence"]]==["_BRISIEN.1025","_TUTOR__.1012"],"MONO_TEXT")
    native=[]
    for path,res in ((v.native960,[960,720]),(v.native1024,[1024,768])):
        d=read(path);need((d.get("schema"),d.get("pass"),d.get("resolution"),d.get("original_files"),d.get("save_files"),d.get("native_inventory_render_certified"))==("unity-r35-native-combined-v1",True,res,85,2,False),"NATIVE")
        need(d.get("originals_unchanged") is True and d.get("save_preserved") is True and [s["label"] for s in d["sessions"]]==["original","translated","restored"] and all(s["pass"] and s["player_stopped"] for s in d["sessions"]),"NATIVE_RESTORE")
        proof=known_fixture_scope(d["combined_proof"]);need((proof.get("rows"),proof.get("changed_objects"),proof.get("original_objects"),proof.get("r34_plan_sha256"))==(10,3,28,PLAN_PIN),"COMBINED")
        need(all(proof.get(k) is True for k in ("pass","typed_roundtrip","unrelated_objects_unchanged","resource_streams_unchanged","shared_keys_unchanged")),"COMBINED_PROOF")
        native.append({"resolution":res,"proof":proof})
    need(native[0]["proof"]==native[1]["proof"],"CANDIDATE_DRIFT")
    result={"schema":"unity-r35-coverage-v1","pass":True,"real_read_only_builds":64,
        "exact_versions":len({r["version"] for r in expected}),"controlled_real_worker_profiles":4,
        "prior_native_mono_prompts":8,"combined_il2cpp_native_resolutions":native,
        "new_generic_owner_sidecar_route":True,"arbitrary_game_install_certified":False,
        "native_inventory_render_certified":False,"all_versions_certified":False,
        "release_ready":False,"remaining_native_sdk_gate":"R33 requires activated official editor"}
    v.out.write_text(json.dumps(result,indent=2),encoding="utf8")
    print("UNITY_R35_COVERAGE "+json.dumps(result,ensure_ascii=True),flush=True)
if __name__=="__main__":main()
