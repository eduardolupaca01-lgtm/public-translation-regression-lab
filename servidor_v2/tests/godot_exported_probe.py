"""Official Windows 4.3 release templates, actual installer and native layout.

The fixture is authored here; no user game or third-party resources. The
worker uses the production Godot protocol with deterministic inference.
No model or executable from this preflight may be distributed as real OPUS.
"""
from contextlib import closing
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile

from godot_native_probe import PROJECT, SCENE, SCRIPT, BRIDGE, BASE, write_rtext_fixture
sys.path.insert(0,str(BASE/"tools"))
from pack import build, SUFFIX

SIDE="IA Traductora Godot"
MARKER="GODOT_R2_NATIVE_CONTRACT_OK"
PAIRS={
    "Thank you for your help.":"Gracias por tu ayuda.",
    "おはようございます。":"Buenos días.",
    "Continue please":"Continuar, por favor.",
    "Next scene":"Siguiente escena",
}

def replace_once(text,old,new):
    if text.count(old)!=1:raise RuntimeError("R1 fixture changed: "+old[:100])
    return text.replace(old,new,1)

def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def run(command,cwd=None,timeout=180,expected=0):
    p=subprocess.run([str(x) for x in command],cwd=cwd,stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT,timeout=timeout)
    output=p.stdout.decode("utf8","replace")
    if (expected==0 and p.returncode!=0) or (expected!=0 and p.returncode==0):
        raise RuntimeError("command result mismatch: "+repr(command[:2])+"\n"+output[-12000:])
    return output

def fixture_script(deadline_ms=60000):
    # Parameterize the dialogue deadline here. Do not search the generated
    # script for a clock expression shared by independent UI tests.
    if type(deadline_ms) is not int or deadline_ms not in (60000,180000):
        raise ValueError("Unsupported fixture dialogue deadline")
    text=replace_once(SCRIPT,"var deadline: int","var deadline: int\nvar choices := 0")
    text=replace_once(text,'    action.text = "Continue please"','    action.text = "Continue please"\n    action.pressed.connect(func(): choices += 1)')
    text=replace_once(text,'    deadline = Time.get_ticks_msec()+20000',f'    deadline = Time.get_ticks_msec()+{deadline_ms}')
    text=replace_once(text,'    var bridge = get_node_or_null("/root/IAGodotBridge")\n    if not check(bridge != null,"autoload missing"): return',
        '''    var bridge = get_node_or_null("/root/IAGodotBridge")
    var original = get_node_or_null("/root/OriginalGame")
    if not check(original != null and original.marker=="unchanged","original autoload lost"): return
    if not check(OS.has_feature("template"),"not running an exported template"): return
    var expected_version=OS.get_environment("IA_GODOT_TEST_FAMILY")
    if not expected_version.is_empty():
        var info=Engine.get_version_info()
        if not check(str(info.major)+"."+str(info.minor)==expected_version,"wrong original runtime version"): return
    if OS.get_environment("IA_GODOT_R2_MODE")=="plain":
        if not check(bridge==null,"foreign bridge active before install/after restore"): return
        if not check(String(TranslationServer.translate(en.text))==en.text,"original game translated without bridge"): return
        write_receipt("GODOT_R2_ORIGINAL_OK")
        get_tree().quit()
        return
    if not check(bridge != null,"autoload missing"): return
    if not check(bridge.root_dir==OS.get_executable_path().get_base_dir(),"incorrect portable sidecar root"): return''')
    text=replace_once(text,'    if not check(protected_text.text=="Hello %s"',
        '''    if not check(ja.get_total_character_count()=="Buenos días.".length(),"Japanese native layout did not translate"): return
    action.emit_signal("pressed")
    if not check(choices==1,"original button signal changed"): return
    if not check(protected_text.text=="Hello %s"''')
    text=replace_once(text,'    print("GODOT_R1_NATIVE_CONTRACT_OK")','    write_receipt("'+MARKER+'")')
    if text.count("    Input.parse_input_event(key)")!=3:raise RuntimeError("unexpected F10 fixture")
    text=text.replace("    Input.parse_input_event(key)","    dispatch_test_key(key)")
    text+='''
func dispatch_test_key(event: InputEventKey):
    # Early headless displays do not forward parsed events to their window.
    # Push through the actual viewport dispatch, not the bridge handler.
    if int(Engine.get_version_info().minor)<=2:
        get_viewport().push_input(event)
    else:
        Input.parse_input_event(event)

func write_receipt(value: String):
    var f=FileAccess.open(OS.get_environment("IA_GODOT_R2_RECEIPT"),FileAccess.WRITE)
    if f!=null:
        f.store_string(value)
        f.flush()
    print(value)
'''
    return text

def extract_template(archive,work):
    # Extract just the official Windows x64 release template. No arbitrary
    # archive paths are written and the workflow has already verified SHA512.
    target=work/"windows_release_x86_64.exe"
    with zipfile.ZipFile(archive) as z:
        matches=[i for i in z.infolist() if PurePosixPath(i.filename).name==target.name and not i.is_dir()]
        if len(matches)!=1:raise RuntimeError("Official Windows template missing")
        with z.open(matches[0]) as source,target.open("xb") as dest:
            shutil.copyfileobj(source,dest)
    return target

def export_preset(name,template,embedded):
    return f'''[preset.0]
name="{name}"
platform="Windows Desktop"
runnable=true
advanced_options=false
dedicated_server=false
custom_features=""
export_filter="all_resources"
include_filter=""
exclude_filter=""
export_path=""
patches=PackedStringArray()
encryption_include_filters=""
encryption_exclude_filters=""
encrypt_pck=false
encrypt_directory=false
script_export_mode=2

[preset.0.options]
custom_template/debug=""
custom_template/release={json.dumps(template.as_posix())}
debug/export_console_wrapper=0
binary_format/embed_pck={"true" if embedded else "false"}
binary_format/architecture="x86_64"
texture_format/s3tc_bptc=true
texture_format/etc2_astc=false
application/modify_resources=false
codesign/enable=false
'''

class ExportSafeSaveError(RuntimeError):
    """Explicit official Windows editor safe-save publication failure."""


def run_export_editor(command,timeout):
    # Godot 4.2.2's FileAccessWindows::_close can emit the safe-save
    # error even when the export process returns zero. Never accept that
    # attempt, including if some of its output files happen to exist.
    try:
        out=run(command,timeout=timeout)
    except RuntimeError as exc:
        detail=str(exc)
        if "Safe save failed." in detail and "Parse Error" not in detail and "SCRIPT ERROR" not in detail:
            raise ExportSafeSaveError(detail) from exc
        raise
    if "Parse Error" in out or "SCRIPT ERROR" in out:
        raise RuntimeError(out[-12000:])
    if "Safe save failed." in out:
        raise ExportSafeSaveError(out[-12000:])
    return out


def export(editor,template,work,embedded,script=None,version="4.3",resources=None):
    kind="embedded" if embedded else "external"
    # Retry only the specifically identified editor filesystem failure.
    # Each retry recreates the original authored project and export in
    # a NEW directory; never reuse a PCK, executable or .godot cache
    # from the failed attempt. No antivirus or safe-save setting changed.
    for attempt in range(1,4):
        attempt_work=work
        if attempt>1:
            attempt_work=work/("export-retry-"+kind+"-"+str(attempt))
            attempt_work.mkdir()
        try:
            launcher=_export_once(editor,template,attempt_work,embedded,script,version,resources)
        except ExportSafeSaveError as exc:
            print("GODOT_R10_EXPORT_SAFE_SAVE_FAILURE",version,kind,"attempt",attempt,str(exc)[-12000:],flush=True)
            if attempt==3:
                raise RuntimeError("Official Godot export safe save failed after three isolated attempts: "+version+" "+kind) from exc
            time.sleep(2*attempt)
            continue
        print("GODOT_R10_OFFICIAL_EXPORT_READY",version,kind,"attempt",attempt,flush=True)
        return launcher


def _export_once(editor,template,work,embedded,script=None,version="4.3",resources=None):
    kind="embedded" if embedded else "external"
    project=work/("source-"+kind);project.mkdir()
    game=work/("game "+kind);game.mkdir()
    (project/"project.godot").write_text(PROJECT.replace('PackedStringArray("4.3",','PackedStringArray("'+version+'",')+'\n[autoload]\nOriginalGame="*res://original.gd"\n',encoding="utf8")
    (project/"probe.tscn").write_text(SCENE,encoding="utf8")
    (project/"probe.gd").write_text(fixture_script() if script is None else script,encoding="utf8")
    write_rtext_fixture(project)
    (project/"original.gd").write_text('extends Node\nvar marker = "unchanged"\n',encoding="utf8")
    name="R2 "+kind
    preset=export_preset(name,template,embedded)
    if resources:
        for resource,data in resources.items():
            if re.fullmatch(r"[a-zA-Z0-9_-]+\.json",resource) and isinstance(data,str):
                (project/resource).write_text(data,encoding="utf8")
            elif re.fullmatch(r"[a-zA-Z0-9_-]+\.(en|ja|ru)\.translation",resource) and isinstance(data,bytes) and data.startswith(b"RSRC"):
                (project/resource).write_bytes(data)
            else:
                raise ValueError("QA resource name invalid")
        preset=preset.replace('include_filter=""','include_filter="*.json,*.translation"',1)
    (project/"export_presets.cfg").write_text(preset,encoding="utf8")
    launcher=game/"Game.exe"
    # These fixtures contain only textual .gd/.tscn resources, no assets
    # requiring an importer. Godot 4.0-4.2 older headless editor startup
    # has inconsistent exit semantics for the standalone --import command.
    # Use their documented direct export path; still require successful
    # export, exact engine version and every native installation assertion.
    if version not in ("4.0","4.1","4.2"):
        run_export_editor([editor,"--headless","--path",project,"--editor","--import"],timeout=180)
    out=run_export_editor([editor,"--headless","--path",project,"--export-release",name,launcher],timeout=240)
    if not launcher.is_file() or launcher.stat().st_size<10000000:raise RuntimeError("Export did not create original exe: "+out[-8000:])
    if (game/"Game.pck").exists()==embedded:raise RuntimeError("Wrong export format")
    if (game/"project.godot").exists() or (game/"probe.gd").exists() or (game/"override.cfg").exists():raise RuntimeError("Not an original export-only fixture")
    return launcher

def package(bootstrap,worker,root):
    # Synthetic package only. Exact production package parser and installer
    # are exercised; no real model is loaded or distributed.
    models=root/"fixture models";models.mkdir()
    for lang in ("opus_en_es","opus_ja_es"):
        d=models/lang;d.mkdir()
        for name in (*SUFFIX,"OPUS_LICENSE.txt"):
            (d/name).write_bytes(b"DETERMINISTIC QA FIXTURE - NOT AN OPUS MODEL\n")
    plugin=root/"fixture.js";plugin.write_text("// synthetic packaging fixture\n",encoding="utf8")
    out=root/"Servidor-R2-FIXTURE-DO-NOT-DISTRIBUTE.exe"
    build(bootstrap,worker,plugin,models,out)
    return out

def verify_original(root,hashes):
    if any(not (root/name).is_file() or sha(root/name)!=h for name,h in hashes.items()):
        raise RuntimeError("An original export resource changed")

def require_quiet_memory(root):
    side=root/SIDE
    for suffix in ("-wal","-shm","-journal"):
        p=side/("memory-v1.sqlite3"+suffix)
        if p.exists() or p.is_symlink():
            raise RuntimeError("SQLite journal still present after shutdown: "+suffix)

def wait_closed(root):
    side=root/SIDE
    until=time.monotonic()+30
    while time.monotonic()<until:
        if not (side/"active.lock").exists() and not list(side.glob("session-*.json")):
            code=json.loads((side/"worker-startup.json").read_text("utf8")).get("code")
            if code!="IA_GODOT_MEMORIA_CERRADA":
                raise RuntimeError("Worker stopped without a clean memory receipt: "+str(code))
            require_quiet_memory(root)
            return
        time.sleep(.2)
    raise RuntimeError("Worker session did not close with game")

def launch(exe,plain,work,tag):
    receipt=work/(tag+"-receipt.txt");log=work/(tag+"-game.log")
    env=dict(os.environ,IA_GODOT_R2_MODE="plain" if plain else "installed",
             IA_GODOT_R2_RECEIPT=str(receipt))
    # Launch the ORIGINAL exported EXE. No --path, --main-pack or editor.
    # Headless is for CI; the native Label layout is still exercised.
    proc=subprocess.run([str(exe),"--headless","--language","en","--log-file",str(log)],
                        cwd=exe.parent,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=110)
    output=proc.stdout.decode("utf8","replace")
    if log.is_file():output+="\n"+log.read_text("utf8",errors="replace")
    wanted="GODOT_R2_ORIGINAL_OK" if plain else MARKER
    if proc.returncode or not receipt.is_file() or receipt.read_text("utf8")!=wanted or "SCRIPT ERROR" in output or "GODOT_PROBE_FAILURE" in output:
        raise RuntimeError(f"{tag}: actual exported runtime failed\n"+output[-12000:])
    if not plain:wait_closed(exe.parent)
    print(tag,wanted,flush=True)

def memory(root):
    db=root/SIDE/"memory-v1.sqlite3"
    if not db.is_file():raise RuntimeError("Persistent memory missing")
    require_quiet_memory(root)
    # sqlite3.Connection.__exit__ commits/rolls back but does NOT close.
    # Read-only URI and explicit close prevent the verifier itself from
    # leaving a live handle or recreating WAL files during folder copy.
    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)) as con:
        if con.execute("PRAGMA journal_mode").fetchone()!=("delete",):
            raise RuntimeError("Closed memory is not in portable journal mode")
        rows=dict(con.execute("SELECT source,target FROM memory"))
    require_quiet_memory(root)
    if rows!=PAIRS:raise RuntimeError("Unexpected exact-key fixture memory: "+repr(rows))
    return sha(db)

def inference_count(root):
    return len((root/SIDE/"fixture-inference-count.txt").read_text("ascii").splitlines())

def verify_fixture(bootstrap,bundle,exe,work,embedded,version="4.3"):
    root=exe.parent;tag="embedded" if embedded else "external"
    hashes={p.name:sha(p) for p in root.iterdir() if p.is_file()}
    launch(exe,True,work,tag+"-before")
    inspect=run([bootstrap,"--godot-inspect","--game",exe])
    if "piloto_exportado=true" not in inspect or ("tipo=embedded-pck" if embedded else "tipo=external-pck") not in inspect:
        raise RuntimeError("Original export detection refused: "+inspect)
    if not embedded:
        pck=run([bootstrap,"--godot-inspect","--game",root/"Game.pck"])
        if "piloto_instalable=false" not in pck:raise RuntimeError("Standalone PCK incorrectly activated")
    override=root/"override.cfg"
    foreign=b'[application]\nconfig/name="foreign fixture"\n'
    override.write_bytes(foreign)
    run([bootstrap,"--godot-install","--game",exe,"--package",bundle],expected=1)
    if override.read_bytes()!=foreign or (root/SIDE).exists():raise RuntimeError("Foreign override modified")
    override.unlink()
    run([bootstrap,"--godot-install","--game",exe,"--package",bundle])
    verify_original(root,hashes)
    side=root/SIDE
    if list(side.glob("session-*.json")) or (side/"memory-v1.sqlite3").exists():raise RuntimeError("Installer opened game or seeded cache")
    receipt=json.loads((side/"owner-v1.json").read_text("utf8"))
    target=receipt["target"]
    if target["launcher"]!=exe.name or target["launcher_sha256"]!=hashes[exe.name] or target["pack_sha256"]!=hashes["Game.exe" if embedded else "Game.pck"]:
        raise RuntimeError("Installed ownership is not bound to the original export")
    extra_hashes={n:h for n,h in hashes.items() if n.lower().endswith(".pck") and n!=target["pack"]}
    if target.get("extras_sha256",{})!=extra_hashes:raise RuntimeError("Supplementary pack ownership differs")
    bridge_file=BRIDGE if version=="4.3" else BRIDGE.with_name("bridge_modern47.gd" if version=="4.7" else "bridge_modern.gd")
    if sha(root/"ia_godot_bridge"/"bridge.gd")!=sha(bridge_file):raise RuntimeError("Incorrect bridge embedded in Servidor")
    launch(exe,False,work,tag+"-cold")
    memory(root)
    if inference_count(root)!=4:raise RuntimeError("Cold launch did not exercise exactly four fixture translations")
    launch(exe,False,work,tag+"-reopen")
    memory(root)
    if inference_count(root)!=4:raise RuntimeError("Reopen retranslated cached text")
    moved=work/("moved copy "+tag)
    # Copy the ENTIRE closed folder; do not ignore, filter, delete or retry
    # disappearing journals. Require exact database bytes at the destination.
    before_copy=memory(root)
    require_quiet_memory(root)
    shutil.copytree(root,moved)
    require_quiet_memory(root)
    if memory(moved)!=before_copy or sha(root/SIDE/"memory-v1.sqlite3")!=before_copy:
        raise RuntimeError("Closed SQLite memory changed during relocation")
    moved_exe=moved/exe.name
    launch(moved_exe,False,work,tag+"-relocated")
    verify_original(moved,hashes)
    if inference_count(moved)!=4:raise RuntimeError("Relocated game lost its cache")
    for folder,selected,suffix in ((root,exe,"original"),(moved,moved_exe,"moved")):
        before=memory(folder)
        run([bootstrap,"--godot-recover","--game",selected])
        if (folder/"override.cfg").exists() or (folder/"ia_godot_bridge").exists():raise RuntimeError("Activation remained after restore")
        if memory(folder)!=before:raise RuntimeError("Memory modified by restoration")
        verify_original(folder,hashes)
        launch(selected,True,work,tag+"-restored-"+suffix)
    print("GODOT_R2_"+tag.upper()+"_EXE_NATIVE_F10_MEMORY_RELOCATE_RESTORE_PASS",flush=True)

def main():
    if sys.platform!="win32":raise RuntimeError("Windows export acceptance requires Windows")
    editor=Path(os.environ["GODOT43"]).resolve()
    templates=Path(os.environ["GODOT43_TEMPLATES"]).resolve()
    bootstrap=Path(os.environ["GODOT43_SERVIDOR"]).resolve()
    worker=Path(os.environ["GODOT43_FIXTURE_WORKER"]).resolve()
    with tempfile.TemporaryDirectory(prefix="godot-r2-export-",ignore_cleanup_errors=True) as tmp:
        work=Path(tmp)
        template=extract_template(templates,work)
        bundle=package(bootstrap,worker,work)
        for embedded in (False,True):
            exe=export(editor,template,work,embedded)
            verify_fixture(bootstrap,bundle,exe,work,embedded)
        print("GODOT_R2_OFFICIAL_WINDOWS_EXPORTS_PASS_DETERMINISTIC_NOT_OPUS",flush=True)
if __name__=="__main__":
    main()
