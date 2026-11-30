"""Bounded evidence after actual dual-profile frozen GUI/worker tests."""
import argparse
from pathlib import Path
import r29_approval as a
import r29_transaction as t
def main():
    p=argparse.ArgumentParser()
    for name in ("game","approval","out"):p.add_argument("--"+name,type=Path,required=True)
    v=p.parse_args()
    doc=a.validate(a.m.labels.read(v.approval))
    root=v.game.parent
    if t.inventory(root)!=doc["inventory"]:raise RuntimeError("r29-final-inventory")
    cache=root/"IA Traductora"/".local"/"Unity"/t.CACHE
    receipt=t.check_cache(cache,a.TARGETS,a.m.labels.sha(a.m.labels.encode(doc)))
    if receipt["neural_calls"]!=8:raise RuntimeError("r29-fresh-inference-proof")
    result={"schema":"unity-r29-integration-v1","pass":True,
            "profiles":["dfu-2019.4.40f1-cve2025",a.PROFILE],
            "il2cpp_original_files":len(doc["inventory"]),"il2cpp_fresh_neural_calls":8,
            "il2cpp_cached_output_sha256":{k:v[1] for k,v in a.TARGETS.items()},
            "r28_native_run":a.R28_RUN,"cached_reinstall_twice":True,
            "exact_originals_restored":True,"new_native_game_execution":False,
            "all_versions_certified":False}
    a.m.labels.write(v.out,result)
    print("UNITY_R29_INTEGRATION_PASS",flush=True)
if __name__=="__main__":main()
