#!/usr/bin/env python3
"""Compose Fix10, apply exact-context Fix11, and verify the complete receipt.

Patch hunks are anchored by unique context, not stale line numbers from older overlays.
"""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path
import apply_ra08_live_fix10 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".ra08-fix11-source-state.json"
NEW_FILES=['tests/test_unity_ra08_fix11.py', 'unity_ra/activation.go', 'unity_ra/live_fix11_test.go', 'unity_ra/metadata_diagnosis.go', 'unity_ra_native/common/StartupFailure.cs', 'unity_ra_native/tests/Fix11Contracts.cs']
CHANGED_FILES=['cmd/servidor/ui_unity_ra_windows.go', 'tools/probe_unity_ra07_package.py', 'unity_ra/boot_report.go', 'unity_ra/deployment.go', 'unity_ra/probe.go', 'unity_ra_native/common/BootRecord.cs', 'unity_ra_native/common/LiveState.cs', 'unity_ra_native/common/LocalBridge.cs', 'unity_ra_native/common/UsefulPreparation.cs', 'unity_ra_native/il2cpp/Il2CppPlugin.cs', 'unity_ra_native/mono/MonoPlugin.cs', 'unity_ra_native/tests/Contracts.csproj', 'unity_ra_native/tests/NativeShims.csproj', 'unity_ra_native/tests/Program.cs', 'worker/IATraductora.py', 'worker/unity_ra_runtime.py']

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def apply(root=ROOT):
    root=Path(root)
    receipt=root/STAMP
    if receipt.exists():
        expected=json.loads(receipt.read_text("utf-8"))
        if not expected or any(digest((root/p).read_bytes())!=h for p,h in expected.items()):
            raise RuntimeError("RA11_GENERATED_SOURCE_CHANGED")
        print("RA11_SOURCE_RECEIPT_VERIFIED")
        return
    previous.apply(root)
    old=json.loads((root/".ra08-fix10-source-state.json").read_text("utf-8"))
    patch=(root/"tools/ra08_fix11.patch").read_text("utf-8").splitlines(True)
    updates={};i=0
    while i<len(patch):
        if not patch[i].startswith("--- a/"):raise RuntimeError("RA11_PATCH_HEADER")
        path=patch[i][6:].strip();i+=1
        if path in updates or path not in CHANGED_FILES:
            raise RuntimeError("RA11_PATCH_SCOPE")
        if i>=len(patch) or patch[i]!="+++ b/"+path+"\n":raise RuntimeError("RA11_PATCH_TARGET")
        i+=1
        source=(root/path).read_text("utf-8").splitlines(True);out=[];cursor=0
        while i<len(patch) and patch[i].startswith("@@"):
            m=re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*\n",patch[i])
            if not m:raise RuntimeError("RA11_PATCH_HUNK")
            at=int(m[1])-1;oldn=int(m[2] or 1);newn=int(m[4] or 1);i+=1
            before=[];after=[]
            while i<len(patch) and not patch[i].startswith(("@@","--- a/")):
                line=patch[i];i+=1
                if line[:1] in (" ","-"):before.append(line[1:])
                if line[:1] in (" ","+"):after.append(line[1:])
                if line[:1] not in (" ","-","+"):raise RuntimeError("RA11_PATCH_LINE")
            if len(before)!=oldn or len(after)!=newn:
                raise RuntimeError("RA11_PATCH_HUNK_COUNTS:"+path)
            # Hunk line numbers belong to the patch's original source revision.
            # Later Unity/RPG overlays can add lines above a unique context block.
            # Locate the exact context after the previous hunk instead of assuming
            # the old absolute line number still points at the same source.
            matches=[index for index in range(cursor,len(source)-oldn+1)
                     if source[index:index+oldn]==before]
            if len(matches)!=1:
                raise RuntimeError("RA11_PATCH_CONTEXT:"+path)
            at=matches[0]
            out.extend(source[cursor:at]);out.extend(after);cursor=at+oldn
        out.extend(source[cursor:]);updates[path]="".join(out)
    if set(updates)!=set(CHANGED_FILES):raise RuntimeError("RA11_PATCH_INCOMPLETE")
    for path in NEW_FILES:
        if not (root/path).is_file():raise RuntimeError("RA11_SOURCE_MISSING:"+path)
    # No partial writes when an anchor or a required source file is missing.
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf-8"))
    paths=set(old)|set(updates)|set(NEW_FILES)|{"tools/ra08_fix11.patch","tools/apply_ra08_live_fix11.py"}
    expected={p:digest((root/p).read_bytes()) for p in sorted(paths)}
    receipt.write_text(json.dumps(expected,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print("RA11_SOURCE_COMPOSED",len(expected))
if __name__=="__main__":apply()
