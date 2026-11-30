"""Build explicit source-only QA kit. No models, binaries, secrets or other engines."""
import argparse,hashlib,json,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
FILES=["r2/unity_pipeline.py","r2/unity_worker_client.py","r2/segmented_queue.py","r2/opus_source.py","r2/Projection.cs","r2/NativeSurfaces.cs","r5/unity_bridge.py","r5/Flow.cs","r5/FullTextLayout.cs","r5/AtomicFrame.cs","r5/ResidentWindow.cs","r5/NativeSlots.cs","r5/LocalStore.cs","r5/NativeTests.cs","r5/prepare_native.py","r8/installer.py","r8/player.py","r8/unity_runtime.py","r8/OwnedRuntime.cs","r9/prepare_r9.py","r9/SceneFrame.cs","r9/TextContract.cs","r9/UnityOwnedHost.cs","r9/ToolkitSlot.cs","r9/NativeR9Tests.cs","r9/FixtureResources.cs","r9/WindowsPlayerFixture.cs","r9/WindowsFixtureBuild.cs","r9/windows_acceptance.py","r9/native_evidence.py","r11/prepare_transitional.py","r11/DialoguePager.cs","r11/NativeR11PagingTests.cs","r11/TransitionalNativeTests.cs","r12/DynamicText.cs","r12/NativeDynamicTests.cs","r13/local_qa.py","r13/EditorVersionTests.cs","r13/ActivationProbe.cs","r13/README.md"]
def build(out):
    if out.exists() or out.is_symlink():raise ValueError("existing-output")
    sources={"servidor_v2/unity_r1/"+name:ROOT/name for name in FILES}
    sources["servidor_v2/worker/IATraductora.py"]=ROOT.parent/"worker/IATraductora.py"
    sources["LEEME.md"]=HERE/"README.md"
    manifest={}
    with out.open("xb") as raw,zipfile.ZipFile(raw,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,source in sorted(sources.items()):
            if not source.is_file() or source.is_symlink() or source.suffix not in (".py",".cs",".md") or source.stat().st_size>4*1024*1024:
                raise ValueError("non-source-file")
            data=source.read_bytes();data.decode("utf8")
            manifest[name]=hashlib.sha256(data).hexdigest()
            z.writestr(name,data)
        z.writestr("source-sha256.json",json.dumps(manifest,indent=2,sort_keys=True))
    print("UNITY_R13_SOURCE_KIT",len(manifest),"files")
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",required=True,type=Path);build(a.parse_args().out)
