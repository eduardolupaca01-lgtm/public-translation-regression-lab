"""Separate original-fixture generation for the transitional 2019/2020 SDKs.
Do not require TMP 3 or runtime UI Toolkit from these editors.
"""
import argparse,json,shutil
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
VERSIONS={"2019.4.40f1":"1.1.14","2020.3.48f1":"1.1.33"}
def write(p,data):p.write_text(json.dumps(data,indent=2)+"\n",encoding="utf8")
def source(runtime,folder,name,flags=()):
    text=(ROOT/folder/name).read_text(encoding="utf8")
    (runtime/name).write_text("".join("#define "+f+"\n" for f in flags)+text,encoding="utf8")
def assemble(dest,version):
    dest=Path(dest)
    if version not in VERSIONS or dest.exists() or dest.is_symlink():raise ValueError("legacy-profile")
    runtime=dest/"Assets/Runtime";tests=dest/"Assets/Tests";packages=dest/"Packages";settings=dest/"ProjectSettings"
    for d in (runtime,tests,packages,settings):d.mkdir(parents=True)
    for name in ("Flow.cs","FullTextLayout.cs","AtomicFrame.cs","ResidentWindow.cs"):
        source(runtime,"r5",name)
    for name in ("NativeSlots.cs","LocalStore.cs"):
        source(runtime,"r5",name,("IA_UNITY_R5_NATIVE",))
    for name in ("SceneFrame.cs","TextContract.cs"):
        source(runtime,"r9",name)
    source(runtime,"r9","UnityOwnedHost.cs",("IA_UNITY_R9_NATIVE",))
    source(runtime,"r8","OwnedRuntime.cs")
    source(runtime,"r2","Projection.cs")
    source(runtime,"r2","NativeSurfaces.cs",("IA_UNITY_TEXTMESH","IA_UNITY_IMGUI"))
    source(runtime,"r11","DialoguePager.cs")
    source(runtime,"r12","DynamicText.cs")
    shutil.copyfile(ROOT/"r12/NativeDynamicTests.cs",tests/"NativeDynamicTests.cs")
    for folder,name in (("r5","NativeTests.cs"),("r11","NativeR11PagingTests.cs"),("r11","TransitionalNativeTests.cs")):
        shutil.copyfile(ROOT/folder/name,tests/name)
    write(runtime/"Servidor.UnityLegacy.asmdef",{"name":"Servidor.UnityLegacy","references":["UnityEngine.UI"],"autoReferenced":True})
    write(tests/"Servidor.UnityLegacy.Tests.asmdef",{"name":"Servidor.UnityLegacy.Tests","references":["Servidor.UnityLegacy","UnityEngine.UI"],"optionalUnityReferences":["TestAssemblies"],"autoReferenced":False})
    write(packages/"manifest.json",{"dependencies":{"com.unity.ugui":"1.0.0","com.unity.test-framework":VERSIONS[version],
        "com.unity.modules.ui":"1.0.0","com.unity.modules.imgui":"1.0.0","com.unity.modules.unitywebrequest":"1.0.0","com.unity.modules.jsonserialize":"1.0.0"}})
    (settings/"ProjectVersion.txt").write_text("m_EditorVersion: "+version+"\n",encoding="utf8")
    return dest
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--project",required=True,type=Path);p.add_argument("--version",required=True,choices=sorted(VERSIONS));a=p.parse_args()
    print("UNITY_R11_TRANSITIONAL_FIXTURE",assemble(a.project,a.version),a.version)
