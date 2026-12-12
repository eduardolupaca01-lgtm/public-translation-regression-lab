#!/usr/bin/env python3
"""Compose accepted Unity Fix11 and the independent Flash RA01 integration.

Patch hunks are matched by unique context after preceding overlays.
"""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path
import apply_ra08_live_fix11 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".flash-ra01-source-state.json"
NEW_FILES=['cmd/servidor/flash_process_other.go', 'cmd/servidor/flash_process_windows.go', 'cmd/servidor/flash_ra.go', 'cmd/servidor/ui_flash_windows.go', 'flash_ra/catalog.go', 'flash_ra/detect.go', 'flash_ra/detect_test.go', 'flash_ra/haxe/FlashRA.hx', 'flash_ra/install.go', 'flash_ra/links_other.go', 'flash_ra/links_windows.go', 'flash_ra/session_other.go', 'flash_ra/session_windows.go', 'flash_ra/testdata/Fixture.hx', 'tests/test_flash_ra.py', 'tools/flash_ra_build.py', 'tools/probe_flash_ra01_package.py', 'tools/test_flash_native.py', 'worker/flash_ra_format.py', 'worker/flash_ra_runtime.py']
CHANGED_FILES=['cmd/servidor/main.go', 'cmd/servidor/ui_windows.go', 'cmd/servidor/ui_renpy_windows.go', 'cmd/servidor/ui_theme_windows.go', 'cmd/servidor/ui_theme_windows_test.go', 'worker/IATraductora.py', 'tools/pack.py']

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def apply(root=ROOT):
    root=Path(root)
    receipt=root/STAMP
    if receipt.exists():
        expected=json.loads(receipt.read_text("utf-8"))
        if not expected or any(digest((root/p).read_bytes())!=h for p,h in expected.items()):
            raise RuntimeError("FLASH_RA01_GENERATED_SOURCE_CHANGED")
        print("FLASH_RA01_SOURCE_RECEIPT_VERIFIED")
        return
    previous.apply(root)
    old=json.loads((root/".ra08-fix11-source-state.json").read_text("utf-8"))
    patch=(root/"tools/flash_ra01.patch").read_text("utf-8").splitlines(True)
    updates={};i=0
    while i<len(patch):
        if not patch[i].startswith("--- a/"):raise RuntimeError("FLASH_RA01_PATCH_HEADER")
        path=patch[i][6:].strip();i+=1
        if path in updates or path not in CHANGED_FILES:
            raise RuntimeError("FLASH_RA01_PATCH_SCOPE")
        if i>=len(patch) or patch[i]!="+++ b/"+path+"\n":raise RuntimeError("FLASH_RA01_PATCH_TARGET")
        i+=1
        source=(root/path).read_text("utf-8").splitlines(True);out=[];cursor=0
        preintegrated={
            "cmd/servidor/ui_windows.go":(
                "flashActive bool","iaCmdFlashBrowse","iaCreateFlashControls(ui)","iaFlashFinish(ui)"),
            "cmd/servidor/ui_renpy_windows.go":(
                "ui.flashActive=section==5","iaRefreshFlash(ui)","ui.flashInfo","ui.flashBtn"),
            "cmd/servidor/ui_theme_windows.go":(
                "case iaCmdMenuFlash","iaIsFlashButton(id)","ui.flashStatus","iaCmdFlashRestore"),
            "cmd/servidor/ui_theme_windows_test.go":(
                'iaCmdMenuFlash: "FLASH"',"TestNavigationCaptionAndActiveState","rightOrder := []string"),
        }.get(path,())
        if preintegrated:
            present="".join(source)
            missing=[marker for marker in preintegrated if marker not in present]
            if missing:
                raise RuntimeError("FLASH_RA01_PREINTEGRATED_UI_MISSING:"+path+":"+missing[0])
        while i<len(patch) and patch[i].startswith("@@"):
            m=re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*\n",patch[i])
            if not m:raise RuntimeError("FLASH_RA01_PATCH_HUNK")
            at=int(m[1])-1;oldn=int(m[2] or 1);newn=int(m[4] or 1);i+=1
            before=[];after=[]
            while i<len(patch) and not patch[i].startswith(("@@","--- a/")):
                line=patch[i];i+=1
                if line[:1] in (" ","-"):before.append(line[1:])
                if line[:1] in (" ","+"):after.append(line[1:])
                if line[:1] not in (" ","-","+"):raise RuntimeError("FLASH_RA01_PATCH_LINE")
            if len(before)!=oldn or len(after)!=newn:
                raise RuntimeError("FLASH_RA01_PATCH_HUNK_COUNTS:"+path)
            # These Flash UI changes are already integrated with the newer
            # SRPG/SIGLUS menu. Verify their markers above and preserve them.
            if preintegrated:
                continue
            # Older overlays add lines above these patch hunks. Apply by exact,
            # unique context after the previous hunk, not by stale line numbers.
            matches=[index for index in range(cursor,len(source)-oldn+1)
                     if source[index:index+oldn]==before]
            if len(matches)!=1:
                raise RuntimeError("FLASH_RA01_PATCH_CONTEXT:"+path)
            at=matches[0]
            out.extend(source[cursor:at]);out.extend(after);cursor=at+oldn
        out.extend(source[cursor:]);updates[path]="".join(out)
    if set(updates)!=set(CHANGED_FILES):raise RuntimeError("FLASH_RA01_PATCH_INCOMPLETE")
    for path in NEW_FILES:
        if not (root/path).is_file():raise RuntimeError("FLASH_RA01_SOURCE_MISSING:"+path)
    # No partial writes when an anchor or a required source file is missing.
    for path,value in updates.items():(root/path).write_bytes(value.encode("utf-8"))
    paths=set(old)|set(updates)|set(NEW_FILES)|{"tools/flash_ra01.patch","tools/apply_flash_ra01.py"}
    expected={p:digest((root/p).read_bytes()) for p in sorted(paths)}
    receipt.write_text(json.dumps(expected,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print("FLASH_RA01_SOURCE_COMPOSED",len(expected))
if __name__=="__main__":apply()
