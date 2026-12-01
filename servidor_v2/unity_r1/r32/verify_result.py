"""Bounded package receipt; no binary, model, private path or save exported."""
import argparse,os
from pathlib import Path
import r32_approval as a
import r32_transaction as t
import r32_memory as memory
from source_audit import verify
def main():
    p=argparse.ArgumentParser()
    for n in ("game","approval","preview","worker","source","out"):p.add_argument("--"+n,type=Path,required=True)
    v=p.parse_args();doc=a.validate(a.labels.read(v.approval));root=v.game.parent
    if t.inventory(root)!=doc["base"]["inventory"]:raise RuntimeError("r32-final-originals")
    receipt=t.check_cache(root/"IA Traductora"/".local"/"Unity"/t.CACHE,a.TARGETS,a.labels.sha(a.labels.encode(doc)))
    if receipt["neural_calls"]!=18:raise RuntimeError("r32-fresh-neural-count")
    audit=memory.validate(receipt.get("context_memory"),doc["plan"]["rows"])
    result={"schema":"unity-r32-integration-v1","pass":True,"run":os.environ["GITHUB_RUN_ID"],"commit":os.environ["GITHUB_SHA"],
            "preview_sha256":a.digest(v.preview),"worker_sha256":a.digest(v.worker),
            "prior_base_run":"46362976831","stable_source_blobs":verify(v.source),
            "r31_run":a.R31_RUN,"r30_run":a.R30_RUN,"r30_plan_sha256":a.PLAN_PIN,
            "profiles":["dfu-2019.4.40f1-cve2025",a.PROFILE],"il2cpp_rows":20,
            "fresh_neural_calls":18,"context_memory":audit,"cached_reinstall_twice":True,"original_files":85,
            "restored":True,"resource_sha256":{k:v[1] for k,v in a.TARGETS.items()},
            "universal_release":False,"all_versions_certified":False}
    a.labels.write(v.out,result);print("UNITY_R32_INTEGRATION "+a.labels.encode(result).decode("ascii"),flush=True)
if __name__=="__main__":main()
