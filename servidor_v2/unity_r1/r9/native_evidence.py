"""Release evidence is intentionally separate from CI success on controlled fixtures."""
import argparse,json,xml.etree.ElementTree as ET
from pathlib import Path
REQUIRED_NATIVE={"R11NativePagingTests.NativePageGeometryAndRestore","R9NativeTests.FirstViewNativeChoiceAndNotification","R9NativeTests.MaskPreventsFalseFullRender",
"R9NativeTests.TmpFullTextAndAnimatedReveal","R9NativeTests.ToolkitNativeLabelAndInput",
"R5NativeTests.CompleteNativeTextAndRestore","R5NativeTests.FailedNativeChoiceRollsBackGroup","R5NativeTests.NativeInputRemainsUntouched"}
FAMILIES=("1.x","2.x","3.x","4.0-4.5","4.6-5.x","2017","2018","2019","2020","2021","2022","2023","6000.x","7000.x-preview")
def verify_xml(paths):
    seen={}
    for path in paths:
        p=Path(path)
        if not p.is_file() or p.stat().st_size>32*1024*1024:raise ValueError("invalid-result-file")
        root=ET.parse(p).getroot()
        for case in root.iter("test-case"):
            name=case.get("fullname") or case.get("full-name") or case.get("name")
            if name in REQUIRED_NATIVE:
                if name in seen:raise ValueError("duplicate-native-case")
                seen[name]=case.get("result")
    missing=REQUIRED_NATIVE-set(seen)
    failed={k:v for k,v in seen.items() if v!="Passed"}
    if missing or failed:raise ValueError("UNITY_R9_NATIVE_EVIDENCE_INCOMPLETE")
    return {"required":len(REQUIRED_NATIVE),"passed":len(seen)}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--results",required=True,type=Path);a=p.parse_args()
    print("UNITY_R9_EDITOR_EVIDENCE_PASS",json.dumps(verify_xml(sorted(a.results.rglob("*.xml")))))
