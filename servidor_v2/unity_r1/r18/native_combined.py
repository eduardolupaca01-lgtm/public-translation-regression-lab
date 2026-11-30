"""Reproduce the exact installed menu from frozen-worker evidence, then run
the publisher game in a separate secretless CI job. No game binaries patched.
"""
import argparse,json,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for name in ("r16","r17"):sys.path.insert(0,str(HERE.parent/name))
from visual_probe import acquire
from native_probe import launch_capture
from menu_table import apply,KEYS,sha
from compare_pixels import comparison,validate_pair,save_evidence,diff
from player import digest
import numpy as np

def verify_both(baseline,translated,both,restored,evidence):
    # Require that the combined native screen matches each independently
    # changed label, and has no significant extra stable changes outside them.
    shape=baseline[0].size
    if any(f.size!=shape for f in baseline+both+restored+sum(list(translated.values()),[])):
        raise RuntimeError("UNITY_R18_FRAME_SHAPE")
    w,h=shape;mask=np.zeros((h,w),dtype=bool)
    for key,report in evidence.items():
        x0,y0,x1,y1=report["native_region"]
        x0=max(0,x0-3);x1=min(w,x1+3);y0=max(0,y0-3);y1=min(h,y1+3)
        mask[y0:y1,x0:x1]=True
        for index in (0,1):
            d=diff(both[index],translated[key][index])[y0:y1,x0:x1]
            if float(np.mean(d<=10))<.98:raise RuntimeError("UNITY_R18_COMBINED_LABEL_MISMATCH:"+key)
    for i in (0,1):
        if float(np.mean(diff(both[i],baseline[i])[~mask]<=10))<.98:raise RuntimeError("UNITY_R18_UNRELATED_CHANGE")
    if float(np.mean(diff(both[0],both[1])<=10))<.98:raise RuntimeError("UNITY_R18_UNSTABLE_COMBINED")
    return True

def main():
    p=argparse.ArgumentParser();p.add_argument("--platform",choices=("windows","linux"),required=True)
    p.add_argument("--installed",required=True,type=Path);p.add_argument("--output",required=True,type=Path);a=p.parse_args()
    plan=json.loads((a.installed/"menu-plan.json").read_text(encoding="utf8"))
    expected=(a.installed/"menu-sha256.txt").read_text(encoding="ascii").strip()
    a.output.mkdir()
    with tempfile.TemporaryDirectory(prefix="unity-r18-visual-") as d:
        root=Path(d);exe,menu=acquire(a.platform,root)
        original=menu.read_bytes();all_bytes=apply(original,plan)
        if sha(all_bytes)!=expected:raise RuntimeError("UNITY_R18_FROZEN_OUTPUT_HASH")
        exe_sha=digest(exe);assembly=exe.parent/"DaggerfallUnity_Data/Managed/Assembly-CSharp.dll";assembly_sha=digest(assembly)
        baseline=launch_capture(a.platform,exe,root,"original")
        translated={}
        try:
            for key in KEYS:
                menu.write_bytes(apply(original,plan,(key,)))
                translated[key]=launch_capture(a.platform,exe,root,key)
            menu.write_bytes(all_bytes)
            both=launch_capture(a.platform,exe,root,"combined")
        finally:menu.write_bytes(original)
        restored=launch_capture(a.platform,exe,root,"restored")
        evidence={};panels={}
        for key in KEYS:
            panels[key],evidence[key]=comparison(baseline,translated[key],restored,key)
        validate_pair(evidence)
        verify_both(baseline,translated,both,restored,evidence)
        for key in KEYS:evidence[key]=save_evidence(a.output,key,panels[key],evidence[key])
        if menu.read_bytes()!=original or digest(exe)!=exe_sha or digest(assembly)!=assembly_sha:raise RuntimeError("UNITY_R18_RESTORE")
        result={"schema":"ia-unity-r18-native-combined-v1","unity":"2019.4.40f1","backend":"mono","platform":a.platform,
            "actual_player_executed":True,"matches_frozen_installer_output":True,"both_labels_simultaneous":True,
            "originals_restored":True,"full_game_certified":False,"labels":evidence}
        (a.output/"result.json").write_text(json.dumps(result,indent=2),encoding="utf8")
        print("UNITY_R18_NATIVE_COMBINED_PASS "+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
