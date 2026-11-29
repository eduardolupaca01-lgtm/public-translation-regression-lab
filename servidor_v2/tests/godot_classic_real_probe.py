"""Godot 3.x actual OPUS acceptance — temporary QA only, never a release.

Uses the exact R5 official runtime fixtures in real mode, including
the same-run official Godot 3.0 PCK, and the production model/worker checks.
No seed cache, deterministic worker, or replacement of a game original.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from godot_classic_windows_probe import (
    BRIDGE, SIDE, SIZES, download, prepare_software_gl, install_test_gl,
    prepare_source, export, launch, run, sha, verify_original,
)
from godot_real_probe import expected_engine, read_memory, read_stats
from godot_exported_probe import BASE, build, require_quiet_memory


def assert_install(root, expected, original, selected):
    side=root/SIDE
    verify_original(root,original)
    owner=json.loads((side/"owner-v1.json").read_text("utf8"))
    if sha(root/"ia_godot_bridge"/"bridge.gd")!=sha(BRIDGE) or owner["bridge_sha256"]!=sha(BRIDGE):
        raise RuntimeError("Wrong classic native bridge")
    if owner["engine_sha256"]!=expected:
        raise RuntimeError("Actual installer did not use the freshly built worker and exact real model files")
    for name,digest in expected.items():
        if sha(side/"engine"/name)!=digest:
            raise RuntimeError("Installed worker/model bytes differ: "+name)
    if selected.suffix==".exe":
        target=owner["target"]
        embedded="Game.pck" not in original
        pack=selected.name if embedded else "Game.pck"
        extras={n:original[n] for n in ("Dialogues.pck","Scenes.pck")}
        if target["kind"]!=("embedded-pck" if embedded else "external-pck") or target["launcher"]!=selected.name or target["pack"]!=pack or target["launcher_sha256"]!=original[selected.name] or target["pack_sha256"]!=original[pack] or target.get("extras_sha256")!=extras:
            raise RuntimeError("Ownership differs from original executable and PCK inventory")
    elif owner.get("target") is not None:
        raise RuntimeError("Wrong source installation ownership")


def exercise(editor,installer,bundle,root,selected,family,work,tag,expected,identity):
    side=root/SIDE
    original={f.name:sha(f) for f in root.iterdir() if f.is_file()}
    launch(editor,root,selected,family,work,tag+"-before",plain=True,real=True)
    inspect=run([installer,"--godot-inspect","--game",selected])
    if "piloto_instalable=true" not in inspect:
        raise RuntimeError(inspect)
    if selected.suffix==".exe" and "pck_adicionales=2" not in inspect:
        raise RuntimeError("Original extra PCKs not detected: "+inspect)
    install=[installer,"--godot-install","--game",selected]
    if bundle is not None:install+=["--package",bundle]
    recover=[installer,"--godot-recover","--game",selected]
    cfg=root/"override.cfg"
    foreign=b'[application]\nconfig/name="foreign original"\n'
    cfg.write_bytes(foreign)
    run(install,expected=1)
    if cfg.read_bytes()!=foreign or side.exists():
        raise RuntimeError("Foreign configuration touched")
    cfg.unlink()
    run(install,timeout=240)
    assert_install(root,expected,original,selected)
    for name in ("memory-v1.sqlite3","worker-stats-v1.json","worker-startup.json","active.lock"):
        if (side/name).exists():raise RuntimeError("Install started worker or seeded cache")
    if list(side.glob("session-*.json")):raise RuntimeError("Unexpected installer session")
    prepared=selected.suffix.lower()==".exe" and os.environ.get("IA_GODOT_FIX2_PREPARE_QA")=="1"
    if prepared:
        command=[installer,"--godot-prepare","--game",selected]
        if bundle is not None:command+=["--package",bundle]
        first=run(command,timeout=300)
        if "IA_GODOT_PREPARACION_LISTA" not in first or "candidatos=2" not in first or "nuevas=2" not in first or "rechazadas=0" not in first:
            raise RuntimeError("Classic preparation failed: "+first)
        second=run(command,timeout=300)
        if "nuevas=0" not in second or "memoria=2" not in second or "rechazadas=0" not in second:
            raise RuntimeError("Classic prepared memory failed: "+second)
        if (side/"active.lock").exists() or list(side.glob("session-*.json")):
            raise RuntimeError("Preparation launched game or left active worker")
        require_quiet_memory(root)
        verify_original(root,original)
        print("GODOT_FIX2_CLASSIC_PREPARED_BEFORE_GAME_PASS",family,tag,flush=True)
    observed=launch(editor,root,selected,family,work,tag+"-cold",real=True)
    session=read_stats(root,None,True,prepared=prepared)
    read_memory(root,identity,observed)
    warm=launch(editor,root,selected,family,work,tag+"-warm",real=True)
    if warm!=observed:raise RuntimeError("Reopened translation differs")
    session=read_stats(root,session,False)
    before=read_memory(root,identity,observed)
    moved=work/"Relocated real copy"
    require_quiet_memory(root)
    shutil.copytree(root,moved)
    moved_selected=moved/selected.name
    if read_memory(moved,identity,observed)!=before:raise RuntimeError("Relocation changed SQLite bytes")
    if launch(editor,moved,moved_selected,family,work,tag+"-relocated",real=True)!=observed:
        raise RuntimeError("Relocated translations differ")
    read_stats(moved,session,False)
    copy_before=read_memory(moved,identity,observed)
    run([installer,"--godot-recover","--game",moved_selected])
    if read_memory(moved,identity,observed)!=copy_before:raise RuntimeError("Restore changed copied memory")
    verify_original(moved,original)
    launch(editor,moved,moved_selected,family,work,tag+"-relocated-restored",plain=True,real=True)

    # Missing worker and missing original PCK: fail-open, exact owned restore,
    # repair with the identical verified payload, then prove no new inference.
    worker=side/"engine"/"IATraductora.exe"
    worker.rename(worker.with_suffix(".disabled"))
    launch(editor,root,selected,family,work,tag+"-missing-worker",missing=True,real=True)
    if read_memory(root,identity,observed)!=before:raise RuntimeError("Missing worker changed memory")
    pack=root/"Game.pck"
    held=None
    if pack.is_file():
        held=work/"Game.pck.hold"
        pack.rename(held)
    try:run(recover)
    finally:
        if held is not None:held.rename(pack)
    if cfg.exists() or (root/"ia_godot_bridge").exists():raise RuntimeError("Restore left own activation")
    verify_original(root,original)
    run(install,timeout=240)
    assert_install(root,expected,original,selected)
    if not list(side.glob("retired-engine-*")) or read_memory(root,identity,observed)!=before:
        raise RuntimeError("Repair changed memory or failed to preserve old engine")
    if launch(editor,root,selected,family,work,tag+"-repaired",real=True)!=observed:
        raise RuntimeError("Repair changed translation")
    read_stats(root,session,False)
    before=read_memory(root,identity,observed)
    run(recover)
    if read_memory(root,identity,observed)!=before:raise RuntimeError("Final restore changed memory")
    if cfg.exists() or (root/"ia_godot_bridge").exists():raise RuntimeError("Final restore left activation")
    verify_original(root,original)
    launch(editor,root,selected,family,work,tag+"-restored",plain=True,real=True)
    print("GODOT_CLASSIC_R6_REAL_OPUS_PASS",family,tag,flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--version",choices=SIZES,required=True)
    p.add_argument("--installer",type=Path,required=True)
    p.add_argument("--worker",type=Path,required=True)
    p.add_argument("--models",type=Path,required=True)
    p.add_argument("--packaged",action="store_true",help="Use the installed full Servidor package itself, without a QA-only payload")
    a=p.parse_args()
    if sys.platform!="win32":raise RuntimeError("Actual classic Windows acceptance required")
    family=".".join(a.version.split(".")[:2])
    installer,worker,models=(v.resolve() for v in (a.installer,a.worker,a.models))
    expected=expected_engine(worker,models)
    identity=hashlib.sha256(json.dumps({k:v for k,v in expected.items() if k.startswith("models/")},sort_keys=True).encode()).hexdigest()
    with tempfile.TemporaryDirectory(prefix="godot-classic-real-QA-",ignore_cleanup_errors=True) as tmp:
        work=Path(tmp)
        editor,template=download(a.version,work)
        drivers=prepare_software_gl(work)
        install_test_gl(drivers,editor.parent)
        os.environ.update(GALLIUM_DRIVER="llvmpipe",LIBGL_ALWAYS_SOFTWARE="1",LP_NUM_THREADS="2")
        # Test-only package with genuine weights and the production installer.
        # It lives in runner scratch, is never uploaded or encrypted for release.
        package_sha=sha(installer) if a.packaged else None
        bundle=None
        if not a.packaged:
            bundle=work/"PRIVATE-QA-ONLY.exe"
            build(installer,worker,BASE/"plugin/IATraductora.js",models,bundle)
        else:
            print("GODOT_R10_CLASSIC_SELF_PACKAGE_SHA256",package_sha,flush=True)
        cases=["source","external"]+(["embedded"] if int(a.version.split(".")[1])>=2 else [])
        for tag in cases:
            with tempfile.TemporaryDirectory(prefix=tag+"-",dir=work,ignore_cleanup_errors=True) as case:
                sub=Path(case)
                if tag=="source":
                    root=sub/"project"
                    prepare_source(root,a.version)
                    selected=root/"project.godot"
                else:
                    root,selected=export(editor,template,sub,a.version,tag=="embedded")
                    install_test_gl(drivers,root)
                exercise(editor,installer,bundle,root,selected,family,sub,tag,expected,identity)
        if a.packaged and sha(installer)!=package_sha:
            raise RuntimeError("Full Servidor package changed during classic acceptance")
        print("GODOT_CLASSIC_R6_ALL_REAL_WINDOWS_CASES_PASS",a.version,flush=True)
        if a.packaged:print("GODOT_R10_CLASSIC_PACKAGED_PASS",a.version,package_sha,flush=True)

if __name__=="__main__":
    main()
