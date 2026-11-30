"""Assemble only this project's own code into a disposable Unity SDK fixture."""
import argparse,json,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent
VERSIONS={"2021.3.45f1":{"com.unity.ugui":"1.0.0","com.unity.textmeshpro":"3.0.6","com.unity.test-framework":"1.1.33"},
          "2022.3.62f1":{"com.unity.ugui":"1.0.0","com.unity.textmeshpro":"3.0.6","com.unity.test-framework":"1.1.33"},
          "6000.0.62f1":{"com.unity.ugui":"2.0.0","com.unity.test-framework":"1.4.5"}}
def write_json(p,value):p.write_text(json.dumps(value,indent=2)+"\n",encoding="utf8")
def assemble(dest,version):
    dest=Path(dest)
    if version not in VERSIONS or dest.exists() or dest.is_symlink():raise ValueError("fixture destination or SDK")
    runtime=dest/"Assets"/"Runtime";tests=dest/"Assets"/"Tests";packages=dest/"Packages";settings=dest/"ProjectSettings"
    for folder in (runtime,tests,packages,settings):folder.mkdir(parents=True)
    for name in ("Flow.cs","FullTextLayout.cs","AtomicFrame.cs","ResidentWindow.cs"):
        shutil.copyfile(ROOT/name,runtime/name)
    source=(ROOT/"NativeSlots.cs").read_text(encoding="utf8")
    (runtime/"NativeSlots.cs").write_text("#define IA_UNITY_R5_NATIVE\n#define IA_UNITY_R5_TMP\n"+source,encoding="utf8")
    source=(ROOT/"LocalStore.cs").read_text(encoding="utf8")
    (runtime/"LocalStore.cs").write_text("#define IA_UNITY_R5_NATIVE\n"+source,encoding="utf8")
    write_json(runtime/"Servidor.UnityR5.asmdef",{"name":"Servidor.UnityR5","references":["UnityEngine.UI","Unity.TextMeshPro"],"autoReferenced":True})
    shutil.copyfile(ROOT/"NativeTests.cs",tests/"NativeTests.cs")
    write_json(tests/"Servidor.UnityR5.Tests.asmdef",{"name":"Servidor.UnityR5.Tests","references":["Servidor.UnityR5","UnityEngine.UI"],"optionalUnityReferences":["TestAssemblies"],"autoReferenced":False})
    write_json(packages/"manifest.json",{"dependencies":dict(VERSIONS[version], **{"com.unity.modules.unitywebrequest":"1.0.0"})})
    (settings/"ProjectVersion.txt").write_text("m_EditorVersion: "+version+"\n",encoding="utf8")
    return dest
if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--project",required=True,type=Path);parser.add_argument("--version",required=True,choices=sorted(VERSIONS));args=parser.parse_args()
    print("UNITY_NATIVE_FIXTURE_READY",assemble(args.project,args.version),args.version)
