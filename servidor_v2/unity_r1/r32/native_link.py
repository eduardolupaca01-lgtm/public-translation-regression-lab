"""Match a fresh real native replay to the frozen worker's actual output."""
import argparse,os,re
from pathlib import Path
import r32_approval as a
from player import read_json
def verify(build,native,res):
    if (build.get("schema"),build.get("pass"),build.get("run"),build.get("commit"))!=(
        "unity-r32-integration-v1",True,os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"]):
        raise ValueError("r32-build-link")
    if build.get("resource_sha256")!={k:v[1] for k,v in a.TARGETS.items()} or build.get("r30_plan_sha256")!=a.PLAN_PIN:
        raise ValueError("r32-build-resources")
    a.native_gate(native,res)
    if not re.fullmatch(r"[a-f0-9]{64}",build.get("preview_sha256","")):raise ValueError("r32-preview-sha")
    return {"schema":"unity-r32-native-link-v1","pass":True,"run":build["run"],"commit":build["commit"],
            "preview_sha256":build["preview_sha256"],"resolution":list(res),"exact_resource_hashes_linked":True,
            "original_files":85,"save_files":2,"actual_native_sessions":3,"same_private_executable_on_native_runner":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("build","native","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--width",type=int,required=True);p.add_argument("--height",type=int,required=True);v=p.parse_args()
    doc=verify(read_json(v.build),read_json(v.native,2*1024*1024),(v.width,v.height))
    a.labels.write(v.out,doc);print("UNITY_R32_NATIVE_LINK "+a.labels.encode(doc).decode("ascii"),flush=True)
