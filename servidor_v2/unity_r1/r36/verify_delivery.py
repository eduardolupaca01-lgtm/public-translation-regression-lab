"""Exact tested-package receipt, before encryption and publication."""
import argparse,json,os,sys
from pathlib import Path
import r36_approval as a
import r36_journal as j
import r32_transaction as t
from r36_router import cache_name
from player import digest
from installer import sidecar
from source_audit import verify
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r10"))
from combine_preview import payload

def need(ok,code):
    if not ok:raise ValueError("R36_DELIVERY_"+code)
def main():
    p=argparse.ArgumentParser()
    for k in ("exe","worker","approval","mono","mono-originals","il2cpp","live","source","out"):p.add_argument("--"+k,type=Path,required=True)
    v=p.parse_args();doc=a.validate(a.read_json(v.approval,2*1024*1024))
    sha=digest(v.exe);worker_sha=digest(v.worker)
    need(payload(v.exe)[2][8:40].hex()=="05a71cc4651418f4c693d9940634947b3be6a4bc0e83dc37f903dd28ffa8a48e","FOUR_ENGINE_PAYLOAD")
    need(verify(v.source)==318,"SOURCE")
    need(t.inventory(v.mono.parent)==a.read_json(v.mono_originals,2*1024*1024),"MONO_ORIGINALS")
    need(t.inventory(v.il2cpp.parent)==doc["base"]["base"]["inventory"],"IL2CPP_ORIGINALS")
    for exe,kind,targets in ((v.mono,"mono",a.MONO_TARGETS),(v.il2cpp,"il2cpp",a.IL_TARGETS)):
        cache=sidecar(exe.parent)/cache_name(kind)
        j.verify(cache,targets,a.pin(doc));need(j.state(exe.parent,targets,True)=="restored","RESTORE")
    live=a.read_json(v.live)
    need((live.get("schema"),live.get("pass"),live.get("preview_sha256"),live.get("worker_sha256"))==
         ("unity-r36-live-v1",True,sha,worker_sha),"LIVE_LINK")
    cases=live["cases"]
    need([(x["version"],x["backend"],x["arch"]) for x in cases]==[
       ("5.6.2f1","mono","x86"),("2018.1.0f1","il2cpp","x86"),
       ("2022.3.62f1","mono","x64"),("6000.6.0f1","il2cpp","x64")],"LIVE_SCOPE")
    for item in cases:
        need(all(item.get(k) is True for k in ("pass","same_embedded_worker","real_opus","originals_restored")) and
             item.get("native_render_certified") is False and item["memory"]["entries"]==3 and
             item["memory"]["same_completed_queue_records"] is True,"LIVE_EVIDENCE")
    result={"schema":"unity-r36-delivery-v1","pass":True,"run":os.environ["GITHUB_RUN_ID"],"commit":os.environ["GITHUB_SHA"],
            "exe_sha256":sha,"worker_sha256":worker_sha,"approval_sha256":a.pin(doc),
            "stable_source_blobs":318,"historical_four_engine_jobs":56,
            "prior_r32_run":a.R32_RUN,"prior_r34_run":"46560956324","prior_r35_run":a.R35_RUN,
            "real_read_only_builds":64,"exact_versions_recognized":28,"controlled_owner_opus_cases":4,
            "mono_x64_units":45,"mono_x86_legacy_units":42,"il2cpp_x64_units":30,
            "exact_previously_native_verified_memory_installed":True,"fresh_profile_inferences":0,
            "same_package_gui_install_restore":True,"cached_reinstall_twice":True,
            "mono_resources":{k:v[1] for k,v in a.MONO_TARGETS.items()},
            "il2cpp_resources":{k:v[1] for k,v in a.IL_TARGETS.items()},
            "native_inventory_render_certified":False,"native_render_inventory_certified":False,
            "native_render_runtime_certified":False,"native_render_certified":False,
            "coverage_complete":False,"general_install_supported":False,
            "all_versions_certified":False,"arbitrary_game_install_certified":False,
            "remaining_native_sdk_gate":"activated official editor required",
            "release_scope":"bounded Unity test delivery; unknown games diagnostics only"}
    with v.out.open("x",encoding="utf8") as stream:json.dump(result,stream,indent=2)
    print("UNITY_R36_PACKAGE_ACCEPTANCE "+json.dumps(result),flush=True)
if __name__=="__main__":main()
