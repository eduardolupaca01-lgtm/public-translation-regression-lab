"""Assemble an isolated official SDK fixture from this repository's own sources."""
import argparse,json,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r5"))
from prepare_native import assemble as r5_assemble,VERSIONS as R5_VERSIONS
VERSIONS=dict(R5_VERSIONS)
VERSIONS["2023.2.20f1"]={"com.unity.ugui":"1.0.0","com.unity.textmeshpro":"3.0.6","com.unity.test-framework":"1.1.33"}
def assemble(dest,version):
    dest=Path(dest)
    if version not in VERSIONS or dest.exists():raise ValueError("version-or-destination")
    # Reuse only our own R5 fixture assembly, extending the explicit matrix.
    R5_VERSIONS[version]=VERSIONS[version]
    r5_assemble(dest,version)
    runtime=dest/"Assets/Runtime";tests=dest/"Assets/Tests"
    for name in ("SceneFrame.cs","TextContract.cs"):
        shutil.copyfile(HERE/name,runtime/name)
    for name in ("UnityOwnedHost.cs","ToolkitSlot.cs"):
        (runtime/name).write_text("#define IA_UNITY_R9_NATIVE\n"+(HERE/name).read_text(encoding="utf8"),encoding="utf8")
    shutil.copyfile(HERE.parent/"r8/OwnedRuntime.cs",runtime/"OwnedRuntime.cs")
    shutil.copyfile(HERE/"NativeR9Tests.cs",tests/"NativeR9Tests.cs")
    shutil.copyfile(HERE.parent/"r11/DialoguePager.cs",runtime/"DialoguePager.cs")
    shutil.copyfile(HERE.parent/"r12/DynamicText.cs",runtime/"DynamicText.cs")
    shutil.copyfile(HERE.parent/"r12/NativeDynamicTests.cs",tests/"NativeDynamicTests.cs")
    shutil.copyfile(HERE.parent/"r11/NativeR11PagingTests.cs",tests/"NativeR11PagingTests.cs")
    p=tests/"Servidor.UnityR5.Tests.asmdef";data=json.loads(p.read_text());data["references"].append("Unity.TextMeshPro");p.write_text(json.dumps(data),encoding="utf8")
    p=dest/"Packages/manifest.json";data=json.loads(p.read_text());data["dependencies"].update({"com.unity.modules.uielements":"1.0.0","com.unity.modules.imgui":"1.0.0","com.unity.modules.ui":"1.0.0","com.unity.modules.jsonserialize":"1.0.0"})
    p.write_text(json.dumps(data,indent=2),encoding="utf8")
    # Import official TMP essential resources only in the disposable fixture.
    editor=dest/"Assets/Editor";editor.mkdir()
    shutil.copyfile(HERE/"FixtureResources.cs",editor/"FixtureResources.cs")
    return dest
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--project",required=True,type=Path);p.add_argument("--version",required=True,choices=sorted(VERSIONS));a=p.parse_args()
    print("UNITY_R9_NATIVE_FIXTURE",assemble(a.project,a.version),a.version)
