"""Release evidence is intentionally separate from CI success on controlled fixtures."""
import argparse,json,xml.etree.ElementTree as ET
from pathlib import Path
REQUIRED_NATIVE={"R12NativeDynamicTests.DynamicValueNativeGeometry","R11NativePagingTests.NativePageGeometryAndRestore","R9NativeTests.FirstViewNativeChoiceAndNotification","R9NativeTests.MaskPreventsFalseFullRender",
"R9NativeTests.TmpFullTextAndAnimatedReveal","R9NativeTests.ToolkitNativeLabelAndInput",
"R5NativeTests.CompleteNativeTextAndRestore","R5NativeTests.FailedNativeChoiceRollsBackGroup","R5NativeTests.NativeInputRemainsUntouched"}
FAMILIES=("1.x","2.x","3.x","4.0-4.5","4.6-5.x","2017","2018","2019","2020","2021","2022","2023","6000.x","7000.x-preview")
TRANSITIONAL_NATIVE={"R12NativeDynamicTests.DynamicValueNativeGeometry","R5NativeTests.CompleteNativeTextAndRestore","R5NativeTests.FailedNativeChoiceRollsBackGroup","R5NativeTests.NativeInputRemainsUntouched","R11NativePagingTests.NativePageGeometryAndRestore","TransitionalNativeTests.TextMeshOriginalWorldControl","TransitionalNativeTests.ImguiOriginalContentAndIconPreserved"}
def verify_xml(paths,required=REQUIRED_NATIVE):
    seen={}
    for path in paths:
        p=Path(path)
        if not p.is_file() or p.stat().st_size>32*1024*1024:raise ValueError("invalid-result-file")
        root=ET.parse(p).getroot()
        for case in root.iter("test-case"):
            name=case.get("fullname") or case.get("full-name") or case.get("name")
            if name in required:
                if name in seen:raise ValueError("duplicate-native-case")
                seen[name]=case.get("result")
    missing=required-set(seen)
    failed={k:v for k,v in seen.items() if v!="Passed"}
    if missing or failed:raise ValueError("UNITY_R9_NATIVE_EVIDENCE_INCOMPLETE")
    return {"required":len(required),"passed":len(seen)}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--results",required=True,type=Path);p.add_argument("--profile",choices=("modern","transitional"),default="modern");a=p.parse_args()
    required=TRANSITIONAL_NATIVE if a.profile=="transitional" else REQUIRED_NATIVE
    print("UNITY_R9_EDITOR_EVIDENCE_PASS",json.dumps(verify_xml(sorted(a.results.rglob("*.xml")),required)))
