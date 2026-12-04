#!/usr/bin/env python3
"""Compose Fix3-9 and apply the reviewed Fix10 delta with exact-context checks."""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path
import apply_ra08_live_fix9 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".ra08-fix10-source-state.json"
NEW_FILES=['tests/test_unity_ra08_fix10.py', 'tools/build_unity_ra10_il2cpp.py', 'unity_ra/boot_report.go', 'unity_ra/dialogue_json.go', 'unity_ra/live_fix10_test.go', 'unity_ra/typed_fields.go', 'unity_ra_native/boot/BootPatcher.cs', 'unity_ra_native/boot/UnityRA.Boot.csproj', 'unity_ra_native/common/BootRecord.cs', 'unity_ra_native/common/RuntimePreparation.cs', 'unity_ra_native/il2cpp/DynamicIl2Cpp.cs', 'unity_ra_native/tests/Fix10Contracts.cs', 'unity_ra_native/unity/ScriptDialoguePreparation.cs']

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def apply(root=ROOT):
    root=Path(root)
    receipt=root/STAMP
    if receipt.exists():
        expected=json.loads(receipt.read_text("utf-8"))
        if not expected or any(digest((root/p).read_bytes())!=h for p,h in expected.items()):
            raise RuntimeError("RA10_GENERATED_SOURCE_CHANGED")
        print("RA10_SOURCE_RECEIPT_VERIFIED")
        return
    previous.apply(root)
    old=json.loads((root/".ra08-fix9-source-state.json").read_text("utf-8"))
    patch=(root/"tools/ra08_fix10.patch").read_text("utf-8").splitlines(True)
    updates={};i=0
    while i<len(patch):
        if not patch[i].startswith("--- a/"):raise RuntimeError("RA10_PATCH_HEADER")
        path=patch[i][6:].strip();i+=1
        if path in updates or Path(path).is_absolute() or ".." in Path(path).parts or "\\" in path:
            raise RuntimeError("RA10_PATCH_PATH")
        if not path.startswith(("unity_ra/","unity_ra_native/","worker/unity_ra_","tools/")):
            raise RuntimeError("RA10_PATCH_SCOPE")
        if i>=len(patch) or patch[i]!="+++ b/"+path+"\n":raise RuntimeError("RA10_PATCH_TARGET")
        i+=1
        source=(root/path).read_text("utf-8").splitlines(True);out=[];cursor=0
        while i<len(patch) and patch[i].startswith("@@"):
            m=re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*\n",patch[i])
            if not m:raise RuntimeError("RA10_PATCH_HUNK")
            at=int(m[1])-1;oldn=int(m[2] or 1);newn=int(m[4] or 1);i+=1
            before=[];after=[]
            while i<len(patch) and not patch[i].startswith(("@@","--- a/")):
                line=patch[i];i+=1
                if line[:1] in (" ","-"):before.append(line[1:])
                if line[:1] in (" ","+"):after.append(line[1:])
                if line[:1] not in (" ","-","+"):raise RuntimeError("RA10_PATCH_LINE")
            if at<cursor or len(before)!=oldn or len(after)!=newn or source[at:at+oldn]!=before:
                raise RuntimeError("RA10_PATCH_CONTEXT:"+path)
            out.extend(source[cursor:at]);out.extend(after);cursor=at+oldn
        out.extend(source[cursor:]);updates[path]="".join(out)
    if not updates:raise RuntimeError("RA10_PATCH_EMPTY")
    # Doorstop hosts CoreCLR directly. The pinned upstream distribution has no
    # hostfxr; require the actual managed core library, not an unrelated host.
    profile=updates.get("unity_ra/profiles.go","")
    if profile.count('"dotnet/hostfxr.dll"')!=1:
        raise RuntimeError("RA10_CORECLR_LAYOUT_ANCHOR")
    updates["unity_ra/profiles.go"]=profile.replace('"dotnet/hostfxr.dll"','"dotnet/System.Private.CoreLib.dll"')
    # Generated IL2CPP wrappers are resolved lazily by BepInEx. Request only
    # known presentation assemblies; never load arbitrary game paths or types.
    il_path="unity_ra_native/il2cpp/DynamicIl2Cpp.cs"
    il=(root/il_path).read_text("utf-8")
    anchor='            return null;\n        }\n        public static object Cast(Il2CppObjectBase value,Type type)'
    replacement='            string assembly=null;\n            if(name.StartsWith("TMPro.",StringComparison.Ordinal))assembly="Unity.TextMeshPro";\n            else if(name.StartsWith("UnityEngine.UI.",StringComparison.Ordinal))assembly="UnityEngine.UI";\n            else if(name=="UnityEngine.TextMesh")assembly="UnityEngine.TextRenderingModule";\n            else if(name=="UnityEngine.GUI"||name=="UnityEngine.GUIUtility"||name=="UnityEngine.Event")assembly="UnityEngine.IMGUIModule";\n            else if(name=="Fungus.Say"||name=="Fungus.Menu")assembly="Fungus";\n            if(assembly!=null)\n            {\n                try{t=Assembly.Load(new AssemblyName(assembly)).GetType(name,false);if(t!=null){types[name]=t;return t;}}\n                catch(System.IO.FileNotFoundException){}\n                catch(System.IO.FileLoadException){}\n                catch(BadImageFormatException){}\n            }\n            return null;\n        }\n        public static object Cast(Il2CppObjectBase value,Type type)'
    if il.count(anchor)!=1:raise RuntimeError("RA10_INTEROP_RESOLUTION_ANCHOR")
    updates[il_path]=il.replace(anchor,replacement,1)
    for path in NEW_FILES:
        if not (root/path).is_file():raise RuntimeError("RA10_SOURCE_MISSING:"+path)
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf-8"))
    paths=set(old)|set(updates)|set(NEW_FILES)|{"tools/ra08_fix10.patch","tools/apply_ra08_live_fix10.py"}
    expected={p:digest((root/p).read_bytes()) for p in sorted(paths)}
    receipt.write_text(json.dumps(expected,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print("RA10_SOURCE_COMPOSED",len(expected))
if __name__=="__main__":apply()
