"""Native source contract for seven official Godot 3.x engines.

Uses the new classic GDScript candidate and actual independent Godot IPC,
with deterministic responses. No Windows export or OPUS certification.
"""
from contextlib import closing
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import time
import zipfile
import re

from godot_native_probe import FAKE, WORKER
BASE=Path(__file__).resolve().parents[1]
BRIDGE=BASE/"cmd/servidor/godot_assets/bridge_classic3.gd"
OVERRIDE='[autoload]\nIAGodotBridge="*res://ia_godot_bridge/bridge.gd"\n'
SIZES={"3.0.6":11280295,"3.1.2":11973505,"3.2.3":13097460,
       "3.3.4":12605769,"3.4.5":13444291,"3.5.3":14571130,"3.6.3":12456715}
EDITOR_SIZES={"3.0.6":22472237,"3.1.2":25055920,"3.2.3":28415882,
              "3.3.4":34378343,"3.4.5":36992516,"3.5.3":37119400,"3.6.3":32276678}
PAIRS={"Thank you for your help.":"Gracias por tu ayuda.","おはようございます。":"Buenos días.",
       "Continue please":"Continuar, por favor.","Next scene":"Siguiente escena"}
SCENE='''[gd_scene load_steps=2 format=2]
[ext_resource path="res://probe.gd" type="Script" id=1]
[node name="Probe" type="Control"]
script = ExtResource( 1 )
'''
SCRIPT='''extends Control
var en
var ja
var action
var entry
var protected_text
var existing
var original_catalog
var deadline=0
var choices=0

func check(value,reason):
    if not value:
        printerr("GODOT_CLASSIC_FAILURE: "+reason)
        OS.set_exit_code(1)
        get_tree().quit()
    return value

func label(s,y):
    var n=Label.new()
    n.text=s
    n.rect_position=Vector2(20,y)
    n.rect_size=Vector2(650,40)
    add_child(n)
    return n

func same_layout(n,s):
    var reference=Label.new()
    reference.set_message_translation(false)
    reference.text=s
    add_child(reference)
    reference.hide()
    var expected=reference.get_total_character_count()
    reference.queue_free()
    return n.get_total_character_count()==expected

func _ready():
    print("GODOT_CLASSIC_FIXTURE_READY")
    en=label("Thank you for your help.",20)
    ja=label("おはようございます。",60)
    protected_text=label("Hello %s",100)
    entry=LineEdit.new()
    entry.text="Player name"
    entry.rect_position=Vector2(20,150)
    add_child(entry)
    action=Button.new()
    action.text="Continue please"
    action.rect_position=Vector2(20,200)
    action.connect("pressed",self,"pressed")
    add_child(action)
    original_catalog=Translation.new()
    original_catalog.set_locale(TranslationServer.get_locale())
    original_catalog.add_message("Already localized","Texto ya traducido")
    TranslationServer.add_translation(original_catalog)
    existing=label("Already localized",250)
    deadline=OS.get_ticks_msec()+25000
    call_deferred("exercise")

func pressed():
    choices+=1

func dispatch_key(event):
    # Official 3.5/3.6 buffer input events by default; their server
    # main loop has no window event pump to flush the buffer.
    # Exercise the native input queue and normal _input path.
    Input.parse_input_event(event)
    if Input.has_method("flush_buffered_events"):
        Input.call("flush_buffered_events")

func exercise():
    print("GODOT_CLASSIC_FIXTURE_EXERCISE")
    # Godot 3.0 does not bind get_node_or_null. Check the real root
    # child using the original public Node APIs, not a fallback object.
    var root=get_tree().get_root()
    if not check(root.has_node("IAGodotBridge"),"autoload missing"):return
    var bridge=root.get_node("IAGodotBridge")
    if not check(bridge!=null and bridge.get_parent()==root,"invalid autoload"):return
    var version=Engine.get_version_info()
    if not check(str(version.major)+"."+str(version.minor)==OS.get_environment("IA_CLASSIC_FAMILY"),"wrong engine"):return
    if not check(TranslationServer.get_locale()=="en","wrong fixture locale"):return
    if not check(bridge._plain("Thank you.") and bridge._plain("おはようございます。") and not bridge._plain("Hello %s"),"legacy text filter"):return
    if OS.get_environment("IA_CLASSIC_MISSING")=="1":
        while bridge.phase=="Verificando" and OS.get_ticks_msec()<deadline:
            yield(get_tree().create_timer(0.1),"timeout")
        if not check(bridge.phase=="Motor no disponible","missing worker not detected"):return
        if not check(en.text=="Thank you for your help." and str(TranslationServer.translate(en.text))==en.text,"fail-open original changed"):return
        print("GODOT_CLASSIC_MISSING_WORKER_PASS")
        get_tree().quit()
        return
    while OS.get_ticks_msec()<deadline:
        if str(TranslationServer.translate(en.text))=="Gracias por tu ayuda." and str(TranslationServer.translate(ja.text))=="Buenos días." and str(TranslationServer.translate(action.text))=="Continuar, por favor.":break
        yield(get_tree().create_timer(0.1),"timeout")
    print("GODOT_CLASSIC_STATE phase=",bridge.phase," discovered=",bridge.discovered.size()," accepted=",bridge.accepted," applied=",bridge.applied," failed=",bridge.failed)
    if not check(str(TranslationServer.translate(en.text))=="Gracias por tu ayuda." and str(TranslationServer.translate(ja.text))=="Buenos días.","native translation missing"):return
    if not check(str(TranslationServer.translate(action.text))=="Continuar, por favor.","button translation missing"):return
    yield(get_tree(),"idle_frame")
    if not check(en.text=="Thank you for your help." and ja.text=="おはようございます。" and action.text=="Continue please","original text modified"):return
    if not check(same_layout(en,"Gracias por tu ayuda.") and same_layout(ja,"Buenos días."),"native layout mismatch"):return
    if not check(str(TranslationServer.translate(existing.text))=="Texto ya traducido" and existing.text=="Already localized","existing native translation changed"):return
    if not check(protected_text.text=="Hello %s" and str(TranslationServer.translate(protected_text.text))=="Hello %s" and entry.text=="Player name","protected control changed"):return
    action.emit_signal("pressed")
    if not check(choices==1,"button action broken"):return
    var rich=RichTextLabel.new()
    rich.rect_position=Vector2(20,290)
    rich.rect_size=Vector2(650,100)
    rich.set_use_bbcode(true)
    add_child(rich)
    var raw="[b]Thank you for your help.[/b]"
    rich.set_bbcode(raw)
    rich.set_visible_characters(3)
    yield(get_tree().create_timer(0.15),"timeout")
    if not check(rich.get_bbcode()==raw and rich.get_visible_characters()==3,"Fix4.2 partial rich reveal"):return
    rich.set_percent_visible(1.0)
    var expected="[b]"+str(TranslationServer.translate("Thank you for your help."))+"[/b]"
    while OS.get_ticks_msec()<deadline and rich.get_bbcode()!=expected:
        yield(get_tree().create_timer(0.05),"timeout")
    if not check(rich.get_bbcode()==expected and rich.get_text()==str(TranslationServer.translate("Thank you for your help.")),"Fix4.2 native RichTextLabel"):return
    rich.set_bbcode("[i]おはようございます。[/i]")
    var second="[i]"+str(TranslationServer.translate("おはようございます。"))+"[/i]"
    while OS.get_ticks_msec()<deadline and rich.get_bbcode()!=second:
        yield(get_tree().create_timer(0.05),"timeout")
    if not check(rich.get_bbcode()==second,"Fix4.2 dynamic rich text first view"):return
    print("GODOT_FIX42_NATIVE_RICH_AND_DYNAMIC_PASS")
    en.text="Next scene"
    while OS.get_ticks_msec()<deadline and str(TranslationServer.translate(en.text))!="Siguiente escena":
        yield(get_tree().create_timer(0.1),"timeout")
    yield(get_tree(),"idle_frame")
    if not check(en.text=="Next scene" and same_layout(en,"Siguiente escena") and str(TranslationServer.translate(en.text))=="Siguiente escena","dynamic layout"):return
    var key=InputEventKey.new()
    key.pressed=true
    key.scancode=KEY_F10
    dispatch_key(key)
    yield(get_tree(),"idle_frame")
    yield(get_tree(),"idle_frame")
    if not check(bridge.expanded and bridge.rows.size()==5,"F10 expansion"):return
    for i in range(1,5):
        if not check(bridge.rows[i].visible and bridge.rows[i].rect_global_position.y>bridge.rows[i-1].rect_global_position.y,"F10 vertical layout"):return
    key=InputEventKey.new()
    key.pressed=false
    key.scancode=KEY_F10
    dispatch_key(key)
    key=InputEventKey.new()
    key.pressed=true
    key.scancode=KEY_F10
    dispatch_key(key)
    yield(get_tree(),"idle_frame")
    if not check(not bridge.expanded and not bridge.rows[1].visible,"F10 collapse"):return
    # Force an incomplete preparation state in the same native adapter
    # to exercise the overlap even if the real inventory was already ready.
    # Do not alter the worker, SQLite or the earlier real F10 input checks.
    bridge._release_gate()
    var saved_progress=bridge.auto_progress.duplicate()
    var saved_deadline=bridge.warmup_until
    var saved_read=bridge.next_progress_read
    var saved_phase=bridge.phase
    bridge.next_progress_read=OS.get_ticks_msec()+60000
    bridge.warmup_until=OS.get_ticks_msec()+25000
    bridge.auto_progress={"state":"working","initial_total":48,"initial_done":2,"total":200,"done":2}
    bridge.phase="Traduciendo"
    bridge.gate_active=true
    get_tree().set_pause(true)
    bridge._update_hud()
    if not check(bridge.gate_button.visible and bridge.rows[0].visible and get_tree().is_paused(),"Fix4.3 active gate"):return
    var gate_key=InputEventKey.new()
    gate_key.pressed=true
    gate_key.scancode=KEY_F10
    bridge._input(gate_key)
    if not check(bridge.expanded and bridge.gate_active,"Fix4.3 F10 expand during preparation"):return
    for row_index in range(1,bridge.rows.size()):
        if not check(bridge.rows[row_index].visible,"Fix4.3 expanded diagnostic row"):return
    bridge._input(gate_key)
    if not check(not bridge.expanded and bridge.gate_active and bridge.gate_button.visible and get_tree().is_paused(),"Fix4.3 F10 collapse must not cancel preparation"):return
    for row_index in range(1,bridge.rows.size()):
        if not check(not bridge.rows[row_index].visible,"Fix4.3 collapsed diagnostic row"):return
    gate_key.scancode=KEY_F9
    bridge._input(gate_key)
    if not check(not bridge.gate_active and not bridge.gate_button.visible and not get_tree().is_paused(),"Fix4.3 F9 skip"):return
    # Exercise the owned button's real signal and release on readiness.
    bridge.gate_active=true
    get_tree().set_pause(true)
    bridge._update_hud()
    bridge.gate_button.emit_signal("pressed")
    if not check(not bridge.gate_active and not bridge.gate_button.visible and not get_tree().is_paused(),"Fix4.3 button skip"):return
    bridge.gate_active=true
    get_tree().set_pause(true)
    bridge.auto_progress["initial_done"]=48
    bridge._update_hud()
    if not check(not bridge.gate_active and not get_tree().is_paused(),"Fix4.3 initial ready before full inventory"):return
    bridge.gate_active=true
    get_tree().set_pause(true)
    bridge.auto_progress["initial_done"]=2
    bridge.warmup_until=OS.get_ticks_msec()-1
    bridge._update_hud()
    if not check(not bridge.gate_active and not get_tree().is_paused(),"Fix4.3 bounded timeout"):return
    bridge.gate_active=true
    get_tree().set_pause(true)
    bridge.warmup_until=OS.get_ticks_msec()+25000
    bridge.auto_progress["state"]="error"
    bridge._update_hud()
    if not check(not bridge.gate_active and not get_tree().is_paused(),"Fix4.3 fail open"):return
    # Releasing a gate we did not acquire must not unpause the game.
    get_tree().set_pause(true)
    bridge._release_gate()
    if not check(get_tree().is_paused(),"Fix4.3 original pause preserved"):return
    get_tree().set_pause(false)
    bridge.auto_progress=saved_progress
    bridge.warmup_until=saved_deadline
    bridge.next_progress_read=saved_read
    bridge.phase=saved_phase
    bridge._update_hud()
    print("GODOT_FIX43_F10_AND_START_GATE_INDEPENDENT_PASS")
    print("GODOT_CLASSIC_NATIVE_CONTRACT_PASS")
    get_tree().quit()
'''
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def download(version,work,editor=False):
    variant="linux_headless.64" if editor else "linux_server.64"
    name="Godot_v"+version+"-stable_"+variant+".zip"
    base="https://github.com/godotengine/godot-builds/releases/download/"+version+"-stable/"
    archive=work/name
    subprocess.run(["curl","--fail","-LsS","--retry","2","--max-time","180",base+name,"-o",str(archive)],check=True)
    if archive.stat().st_size!=(EDITOR_SIZES if editor else SIZES)[version]:raise RuntimeError("Official archive length differs")
    digest=hashlib.sha512(archive.read_bytes()).hexdigest()
    if version in ("3.5.3","3.6.3"):
        sums=work/"SHA512-SUMS.txt"
        subprocess.run(["curl","--fail","-LsS","--retry","2",base+sums.name,"-o",str(sums)],check=True)
        wanted=[m[1].lower() for line in sums.read_text("utf8").splitlines() if (m:=re.fullmatch(r"([0-9a-fA-F]{128})\s+\*?"+re.escape(name),line.strip()))]
        if wanted!=[digest]:raise RuntimeError("Official archive SHA512 differs")
    print("GODOT_CLASSIC_SDK",version,digest,"upstream SHA512" if version in ("3.5.3","3.6.3") else "official asset length; no published SHA512",flush=True)
    if editor and version=="3.0.6" and digest!="a5a09d1dc8d44b47e6188356e0f510a297a302ebd3400654cbf927cc0a4af0d16d671ae5f6e9473d4905d475670988416666316d1f00d8943b5d45ecfae5e632":
        raise RuntimeError("Official 3.0.6 editor differs from previously observed SHA512")
    binary=work/("godot-classic-editor" if editor else "godot-classic")
    with zipfile.ZipFile(archive) as z:
        matches=[x for x in z.infolist() if not x.is_dir() and Path(x.filename).name.startswith("Godot_v") and variant in x.filename]
        if len(matches)!=1:raise RuntimeError("Unexpected SDK layout")
        with z.open(matches[0]) as src,binary.open("xb") as dst:shutil.copyfileobj(src,dst)
    binary.chmod(0o700)
    result=subprocess.run([str(binary),"--version"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=30)
    actual=result.stdout.strip()
    # Some official 3.x server builds exit -1 (255 on Linux) for --version.
    # Only accept that specific exit with an exact matching version token.
    tokens=actual.split()
    if result.returncode not in (0,255) or not any(token==version+".stable" or token.startswith(version+".stable.") for token in tokens):
        raise RuntimeError("Wrong engine/version exit "+str(result.returncode)+": "+actual)
    print("GODOT_CLASSIC_VERSION",version,variant,"exit",result.returncode,flush=True)
    if editor:
        help_result=subprocess.run([str(binary),"--help"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=30)
        if "--export" not in help_result.stdout:raise RuntimeError("Official headless binary lacks tools support")
    return binary

def prepare(root,stress=False):
    root.mkdir()
    (root/"project.godot").write_text('config_version=3\n[application]\nconfig/name="Godot classic lab"\nrun/main_scene="res://probe.tscn"\n[display]\nwindow/size/width=1024\nwindow/size/height=576\n[locale]\ntest="en"\n',encoding="utf8")
    (root/"probe.tscn").write_text(SCENE,encoding="utf8")
    script=SCRIPT
    if stress:
        from godot_fix31_old_stress import classic_script
        script=classic_script(SCRIPT)
        (root/"qa-catalogues").mkdir()
    (root/"probe.gd").write_text(script,encoding="utf8")
    (root/"override.cfg").write_text(OVERRIDE,encoding="utf8")
    hook=root/"ia_godot_bridge";hook.mkdir()
    shutil.copyfile(BRIDGE,hook/"bridge.gd")
    side=root/"IA Traductora Godot";engine=side/"engine";engine.mkdir(parents=True)
    (side/".gdignore").touch()
    exe=engine/"IATraductora.exe"
    exe.write_text(FAKE.replace("WORKER_PATH",repr(str(WORKER))),encoding="utf8")
    exe.chmod(0o700)
    for lang in ("en","ja"):
        folder=engine/"models"/("opus_"+lang+"_es");folder.mkdir(parents=True)
        for name in ("model.bin","source.spm","target.spm","config.json"):
            (folder/name).write_bytes(b"classic deterministic fixture, not OPUS")
    files={p.relative_to(engine).as_posix():sha(p) for p in engine.rglob("*") if p.is_file()}
    (side/"owner-v1.json").write_text(json.dumps({"schema":"ia-servidor-godot-r1",
        "bridge_sha256":sha(hook/"bridge.gd"),"override_sha256":sha(root/"override.cfg"),"engine_sha256":files}),encoding="utf8")
    return side,exe

def launch(binary,root,family,missing=False,stress=False):
    # Old Linux Godot OS.execute(false) can inherit the parent's stdout.
    # A pipe-based communicate() waits for that descriptor to close, while
    # the worker waits for the parent to be reaped. A file plus wait()
    # observes the actual Godot process exit, not its child's pipe lifetime.
    log=root.parent/(root.name+"-classic.log")
    env=dict(os.environ,IA_CLASSIC_FAMILY=family,IA_CLASSIC_MISSING="1" if missing else "0",IA_GODOT_FIX31_STRESS="1" if stress else "0")
    timed_out=False
    with log.open("wb") as out:
        p=subprocess.Popen([str(binary),"--path",str(root),"--language","en","--verbose"],cwd=root,env=env,stdout=out,stderr=subprocess.STDOUT)
        try:
            code=p.wait(timeout=180 if stress else 45)
        except subprocess.TimeoutExpired:
            timed_out=True
            p.kill()
            code=p.wait(timeout=10)
    output=log.read_text("utf8",errors="replace")
    print(output,flush=True)
    marker="GODOT_CLASSIC_MISSING_WORKER_PASS" if missing else "GODOT_CLASSIC_NATIVE_CONTRACT_PASS"
    if timed_out:raise RuntimeError("Godot classic process timeout (full child log above)")
    if code or marker not in output or "SCRIPT ERROR" in output or "GODOT_CLASSIC_FAILURE" in output:
        raise RuntimeError("Native classic test failed before completion, engine exit="+str(code))
    if stress and "GODOT_FIX31_100000_CLASSIC_NATIVE_PASS" not in output:
        raise RuntimeError("Missing actual 100000-node classic regression")

def wait_memory(side,cold):
    until=time.monotonic()+10
    while time.monotonic()<until and ((side/"active.lock").exists() or list(side.glob("session-*.json"))):time.sleep(.1)
    if (side/"active.lock").exists() or list(side.glob("session-*.json")):raise RuntimeError("Worker not closed")
    db=side/"memory-v1.sqlite3"
    for suffix in ("-wal","-shm","-journal"):
        if (side/(db.name+suffix)).exists():raise RuntimeError("Memory not portable")
    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)) as con:
        rows=dict(con.execute("SELECT source,target FROM memory"))
        if rows!=PAIRS:raise RuntimeError("Cache mismatch: "+repr(rows))
    stats=json.loads((side/"worker-stats-v1.json").read_text("utf8"))
    if stats["model_calls"]!=({"en":3,"ja":1} if cold else {"en":0,"ja":0}) or stats["cache_hits"]!=(0 if cold else 4):raise RuntimeError("Cache reuse mismatch")
    return sha(db)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--version",choices=SIZES,required=True)
    p.add_argument("--catalogue-dir",type=Path)
    a=p.parse_args()
    family=".".join(a.version.split(".")[:2])
    with tempfile.TemporaryDirectory(prefix="godot-classic-") as tmp:
        work=Path(tmp)
        binary=download(a.version,work)
        root=work/"project";side,exe=prepare(root,stress=a.catalogue_dir is not None)
        if a.catalogue_dir is not None:
            from godot_fix31_old_stress import generate_classic_catalogues
            editor=download(a.version,work,editor=True)
            generate_classic_catalogues(editor,work,root)
        originals={n:sha(root/n) for n in ("project.godot","probe.gd","probe.tscn")}
        launch(binary,root,family,stress=a.catalogue_dir is not None)
        wait_memory(side,True)
        if a.catalogue_dir is not None:
            from godot_fix31_old_stress import copy_catalogues
            copy_catalogues(root,a.catalogue_dir)
        launch(binary,root,family)
        before=wait_memory(side,False)
        moved=work/"moved";shutil.copytree(root,moved)
        if sha(moved/"IA Traductora Godot/memory-v1.sqlite3")!=before:raise RuntimeError("Memory copy differs")
        launch(binary,moved,family)
        wait_memory(moved/"IA Traductora Godot",False)
        exe.rename(exe.with_suffix(".disabled"))
        launch(binary,root,family,True)
        if any(sha(root/n)!=h for n,h in originals.items()):raise RuntimeError("Original resources changed")
        print("GODOT_CLASSIC_FAMILY_SOURCE_ACCEPTANCE_PASS",a.version,flush=True)
if __name__=="__main__":main()
