"""Official Godot 4.3 native layout/IPC pilot with deterministic fixture only.
Does not claim real OPUS inference, export compatibility or pixel screenshots.
"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

BASE = Path(__file__).resolve().parents[1]
BRIDGE = BASE / "cmd/servidor/godot_assets/bridge.gd"
WORKER = BASE / "worker"
OVERRIDE = '[autoload]\nIAGodotBridge="*res://ia_godot_bridge/bridge.gd"\n'
SCENE = '''[gd_scene load_steps=2 format=3]
[ext_resource type="Script" path="res://probe.gd" id="1"]
[node name="Probe" type="Control"]
script = ExtResource("1")
'''
PROJECT = '''config_version=5
[application]
config/name="Independent Godot R1 probe"
run/main_scene="res://probe.tscn"
config/features=PackedStringArray("4.3", "GL Compatibility")
[display]
window/size/viewport_width=1024
window/size/viewport_height=576
[rendering]
renderer/rendering_method="gl_compatibility"
renderer/rendering_method.mobile="gl_compatibility"
'''
SCRIPT = '''extends Control
var en: Label
var ja: Label
var action: Button
var protected_text: Label
var entry: LineEdit
var deadline: int
func make_label(s: String, y: int) -> Label:
    var label = Label.new()
    label.text = s
    label.position = Vector2(20,y)
    label.size = Vector2(650,40)
    add_child(label)
    return label

func check(ok: bool, reason: String) -> bool:
    if not ok:
        printerr("GODOT_PROBE_FAILURE: " + reason)
        get_tree().quit(1)
    return ok

func check_arrow_key(n: RichTextLabel) -> bool:
    # Discover the native bitfield at runtime. The class member does not
    # exist on 4.0/4.1 and a static reference breaks parsing even in a guard.
    if not check(ClassDB.class_has_integer_constant("RichTextLabel","UPDATE_SIZE"),"Fix4.5 keyed image size capability"):return false
    var mask=ClassDB.class_get_integer_constant("RichTextLabel","UPDATE_SIZE")
    var old_width=n.get_content_width()
    n.call("update_image","next_arrow",mask,null,80,80)
    var new_width=n.get_content_width()
    return check(new_width>old_width+10,"Fix4.5 original keyed image must remain updateable: "+str(old_width)+" -> "+str(new_width))

func _ready():
    en = make_label("Thank you for your help.",20)
    ja = make_label("おはようございます。",65)
    protected_text = make_label("Hello %s",110)
    entry = LineEdit.new()
    entry.text = "Player name"
    entry.position = Vector2(20,155)
    add_child(entry)
    action = Button.new()
    action.text = "Continue please"
    action.position = Vector2(20,210)
    add_child(action)
    deadline = Time.get_ticks_msec()+20000
    call_deferred("run_probe")

func run_probe():
    var bridge = get_node_or_null("/root/IAGodotBridge")
    if not check(bridge != null,"autoload missing"): return
    while Time.get_ticks_msec()<deadline:
        if String(TranslationServer.translate(en.text))=="Gracias por tu ayuda." and String(TranslationServer.translate(ja.text))=="Buenos días." and String(TranslationServer.translate(action.text))=="Continuar, por favor.":
            break
        await get_tree().create_timer(0.1).timeout
    if not check(String(TranslationServer.translate(en.text))=="Gracias por tu ayuda.","English catalog"): return
    if not check(String(TranslationServer.translate(ja.text))=="Buenos días.","Japanese catalog"): return
    if not check(String(TranslationServer.translate(action.text))=="Continuar, por favor.","button catalog"): return
    await get_tree().process_frame
    await get_tree().process_frame
    if not check(en.text=="Thank you for your help." and ja.text=="おはようございます。" and action.text=="Continue please","original surface mutated"): return
    # Godot 4.3-stable label.cpp returns xl_text.length(), including spaces.
    print("NATIVE_LAYOUT_COUNT=",en.get_total_character_count()," EXPECTED=","Gracias por tu ayuda.".length())
    if not check(en.get_total_character_count()=="Gracias por tu ayuda.".length(),"native Label layout did not translate"): return
    if not check(protected_text.text=="Hello %s" and String(TranslationServer.translate(protected_text.text))=="Hello %s","placeholder changed"): return
    if not check(entry.text=="Player name" and String(TranslationServer.translate(entry.text))=="Player name","editable input changed"): return
    en.text="Next scene"
    while Time.get_ticks_msec()<deadline:
        if String(TranslationServer.translate(en.text))=="Siguiente escena": break
        await get_tree().create_timer(0.1).timeout
    await get_tree().process_frame
    if not check(en.text=="Next scene" and en.get_total_character_count()=="Siguiente escena".length(),"dynamic native label"): return
    var custom_script=load("res://scripts/ui/rtext.gd")
    if not check(custom_script!=null,"Fix4.4 custom display resource"):return
    var custom=custom_script.new()
    custom.set_text("Next scene")
    custom.set_visible_chars(2)
    add_child(custom)
    await get_tree().create_timer(0.15).timeout
    if not check(bridge.surface_index.has(custom.get_instance_id()) and custom.text=="Next scene" and custom.visible_chars==2,"Fix4.4 custom partial reveal"):return
    var expected_custom=String(TranslationServer.translate("Next scene"))
    custom.set_visible_chars(custom.char_total())
    while Time.get_ticks_msec()<deadline and custom.text!=expected_custom:
        await get_tree().create_timer(0.05).timeout
    if not check(custom.text==expected_custom and custom.visible_chars==-1,"Fix4.4 custom native display translation"):return
    var legend=make_label("[Space] Next scene",440)
    var expected_legend="[Space] "+expected_custom
    while Time.get_ticks_msec()<deadline and String(TranslationServer.translate(legend.text))!=expected_legend:
        await get_tree().create_timer(0.05).timeout
    if not check(String(TranslationServer.translate(legend.text))==expected_legend and legend.text=="[Space] Next scene","Fix4.4 literal key legend"):return
    if not check(bridge._plain("Gain 25% more points.") and bridge._plain("Finish 3/3.") and not bridge._plain("Hello %s"),"Fix4.4 numeric guards"):return
    if not check(not bridge._plan("[color=purple]Next scene[/color]",true).is_empty() and bridge._plan("[url=unsafe]Next scene[/url]",true).is_empty(),"Fix4.4 color guards"):return
    var styled=RichTextLabel.new()
    styled.bbcode_enabled=true
    styled.text="[b][i]Next scene"
    styled.size=Vector2(650,40)
    add_child(styled)
    while Time.get_ticks_msec()<deadline and styled.get_parsed_text()!=expected_custom:
        await get_tree().create_timer(0.05).timeout
    if not check(styled.text=="[b][i]Next scene" and styled.get_parsed_text()==expected_custom,"Fix4.5 implicit native styles: "+JSON.stringify({"source":styled.text,"parsed":styled.get_parsed_text(),"catalogue":String(TranslationServer.translate(styled.text))})):return
    if int(Engine.get_version_info().minor)==0:
        if not check(bridge.legacy_rich_owned.has(styled.get_instance_id()),"Fix4.5 Godot 4.0 styled presentation was not refreshed by installed adapter"):return
        # A warmed plain RichTextLabel must retain its original text and
        # partial reveal even though the same key is already in the catalogue.
        var early_rich=RichTextLabel.new()
        early_rich.size=Vector2(650,80)
        early_rich.text="Next scene"
        early_rich.visible_characters=2
        add_child(early_rich)
        await get_tree().create_timer(0.15).timeout
        if not check(early_rich.text=="Next scene" and early_rich.get_parsed_text()=="Next scene" and early_rich.visible_characters==2,"Fix4.5 Godot 4.0 warm partial rich text"):return
        early_rich.visible_characters="Next scene".length()
        while Time.get_ticks_msec()<deadline and early_rich.get_parsed_text()!=expected_custom:
            await get_tree().create_timer(0.05).timeout
        if not check(early_rich.text=="Next scene" and early_rich.get_parsed_text()==expected_custom and early_rich.visible_characters==-1,"Fix4.5 Godot 4.0 full original count and source"):return
        early_rich.bbcode_enabled=true
        early_rich.text="[color=purple]Thank you for your help.[/color]"
        var next_expected=String(TranslationServer.translate("Thank you for your help."))
        while Time.get_ticks_msec()<deadline and early_rich.get_parsed_text()!=next_expected:
            await get_tree().create_timer(0.05).timeout
        if not check(early_rich.text=="[color=purple]Thank you for your help.[/color]" and early_rich.get_parsed_text()==next_expected,"Fix4.5 Godot 4.0 new dynamic colored text"):return
        # The same warm key with an externally appended stack must NOT be
        # reconstructed. The non-property text is not ours to replace.
        var foreign_stack=RichTextLabel.new()
        foreign_stack.text="Next scene"
        foreign_stack.add_text(" extra")
        foreign_stack.size=Vector2(650,80)
        add_child(foreign_stack)
        await get_tree().create_timer(0.15).timeout
        if not check(foreign_stack.text=="Next scene" and foreign_stack.get_parsed_text()=="Next scene extra","Fix4.5 Godot 4.0 foreign stack untouched"):return
        print("GODOT_FIX45_LEGACY40_RICH_PRESENTATION_PASS")
    if styled.has_method("update_image"):
        var suffix="\u00a0\u00a0 "
        # Warm native state: Next scene is already in the real catalogue.
        # Assert the rendered Spanish, not an unnecessary property rewrite.
        var dialogue_owner=load("res://2_CutsceneSystem/DialogueCanvas.gd").new()
        add_child(dialogue_owner)
        dialogue_owner.build("Next scene")
        var dialogue_label=dialogue_owner.dialogue_label
        if not check(not bridge._conversation_arrow_contract(dialogue_label).is_empty(),"Fix4.5 verified arrow contract"):return
        if not check(dialogue_label.get_parsed_text()==expected_custom+suffix,"Fix4.5 native warm initial parsed="+JSON.stringify(dialogue_label.get_parsed_text())):return
        await get_tree().create_timer(0.15).timeout
        if not check(dialogue_label.text=="Next scene" and dialogue_label.visible_characters==2,"Fix4.5 warm arrow preserves partial reveal"):return
        dialogue_label.visible_characters=-1
        await get_tree().create_timer(0.15).timeout
        if not check(dialogue_label.text=="Next scene" and dialogue_label.get_parsed_text()==expected_custom+suffix and dialogue_label.visible_characters==-1,"Fix4.5 warm native arrow display"):return
        if not check_arrow_key(dialogue_label):return
        print("GODOT_FIX45_NATIVE_WARM_ARROW_PASS")

        # Late presentation state: use a new full BBCode source whose
        # segment is already in memory, but whose complete key is absent
        # from the native catalogue. This exercises the actual rebuild,
        # not only a previously translated native control.
        var late_owner=load("res://2_CutsceneSystem/DialogueCanvas.gd").new()
        add_child(late_owner)
        var late_source="[b]Next scene[/b]"
        var late_target="[b]"+expected_custom+"[/b]"
        if not check(String(TranslationServer.translate(late_source))==late_source,"Fix4.5 late fixture requires untranslated full key"):return
        late_owner.build(late_source)
        var late_label=late_owner.dialogue_label
        if not check(late_label.get_parsed_text()=="Next scene"+suffix,"Fix4.5 late initial parsed="+JSON.stringify(late_label.get_parsed_text())):return
        await get_tree().create_timer(0.15).timeout
        if not check(late_label.text==late_source and late_label.visible_characters==2 and late_label.get_parsed_text()=="Next scene"+suffix,"Fix4.5 late arrow preserves partial reveal"):return
        late_label.visible_characters=-1
        while Time.get_ticks_msec()<deadline and late_label.text!=late_target:
            await get_tree().create_timer(0.05).timeout
        if not check(late_label.text==late_target and late_label.get_parsed_text()==expected_custom+suffix and late_label.visible_characters==-1,"Fix4.5 late arrow display: "+JSON.stringify({"source":late_label.text,"parsed":late_label.get_parsed_text(),"visible":late_label.visible_characters})):return
        if not check(bridge.arrow_owned.has(late_label.get_instance_id()),"Fix4.5 rebuild was not performed by the installed adapter"):return
        if not check_arrow_key(late_label):return
        print("GODOT_FIX45_NATIVE_LATE_ARROW_PASS")
        print("GODOT_FIX45_NATIVE_ARROW_DISPLAY_PASS")
    else:
        # The keyed native image API is absent on early 4.x. The normal
        # rich text and custom controls above still have to pass.
        if not check(int(Engine.get_version_info().minor)<2,"Fix4.5 missing required native keyed image API"):return
        print("GODOT_FIX45_NATIVE_KEYED_IMAGE_UNAVAILABLE_EARLY4")
    var link=LinkButton.new()
    link.text="Next scene"
    link.position=Vector2(10,470)
    add_child(link)
    var tabs=TabBar.new()
    tabs.add_tab("Next scene")
    tabs.position=Vector2(10,500)
    add_child(tabs)
    await get_tree().create_timer(0.15).timeout
    if not check(bridge.surface_index.has(link.get_instance_id()) and link.text=="Next scene","Fix4.7 LinkButton indexed without changing source"):return
    if not check(bridge.surface_index.has(tabs.get_instance_id()) and tabs.get_tab_title(0)=="Next scene","Fix4.7 TabBar indexed without changing source"):return
    if TranslationServer.has_method("get_or_add_domain") and TranslationServer.get_locale().begins_with("en"):
        var native_name="qa.native.localized"
        var original_domain=TranslationServer.call("get_or_add_domain",native_name)
        if not check(bridge._domain_usable(original_domain),"Fix4.7 native domain capability check"):return
        if int(Engine.get_version_info().minor)==4:
            if not check(not original_domain.has_method("is_enabled"),"Fix4.7 official 4.4 domain API"):return
            print("GODOT_FIX47_44_DOMAIN_WITHOUT_ENABLED_PASS")
        var native_catalog=Translation.new()
        native_catalog.locale=TranslationServer.get_locale()
        native_catalog.add_message("QA_ROLE_KEY","Next scene")
        native_catalog.add_message("QA_NEXT_KEY","Thank you for your help.")
        original_domain.call("add_translation",native_catalog)
        var parent=Control.new()
        add_child(parent)
        parent.call("set_translation_domain",native_name)
        var localized=Button.new()
        localized.text="QA_ROLE_KEY"
        localized.position=Vector2(20,540)
        parent.add_child(localized)
        while Time.get_ticks_msec()<deadline and String(localized.tr(localized.text))!=expected_custom:
            await get_tree().create_timer(0.05).timeout
        if not check(localized.text=="QA_ROLE_KEY" and String(localized.tr(localized.text))==expected_custom and String(original_domain.call("translate","QA_ROLE_KEY"))=="Next scene","Fix4.7 native localized option and original catalogue: "+JSON.stringify({"domain":String(localized.call("get_translation_domain")),"source":localized.text,"rendered":String(localized.tr(localized.text)),"original":String(original_domain.call("translate","QA_ROLE_KEY")),"enabled_api":original_domain.has_method("is_enabled")})):return
        localized.text="QA_NEXT_KEY"
        var expected_next=String(TranslationServer.translate("Thank you for your help."))
        while Time.get_ticks_msec()<deadline and String(localized.tr(localized.text))!=expected_next:
            await get_tree().create_timer(0.05).timeout
        if not check(localized.text=="QA_NEXT_KEY" and String(localized.tr(localized.text))==expected_next and String(original_domain.call("translate","QA_NEXT_KEY"))=="Thank you for your help.","Fix4.7 dynamic localized option"):return
        if not check(String(TranslationServer.translate("QA_ROLE_KEY"))=="QA_ROLE_KEY","Fix4.7 private native domain must not alter main domain"):return
        var blocked=Button.new()
        blocked.text="QA_ROLE_KEY"
        blocked.call("set_auto_translate_mode",2)
        parent.add_child(blocked)
        await get_tree().create_timer(0.15).timeout
        if not check(not bridge.display_domains.has(blocked.get_instance_id()) and blocked.text=="QA_ROLE_KEY","Fix4.7 explicit auto-disable protected"):return
        if original_domain.has_method("set_enabled"):
            original_domain.call("set_enabled",false)
            while Time.get_ticks_msec()<deadline and bridge.display_domains.has(localized.get_instance_id()):
                await get_tree().create_timer(0.05).timeout
            if not check(not bridge.display_domains.has(localized.get_instance_id()) and String(localized.call("get_translation_domain"))==native_name and localized.text=="QA_NEXT_KEY" and String(localized.tr(localized.text))=="QA_NEXT_KEY","Fix4.7 disabled original domain respected"):return
            original_domain.call("set_enabled",true)
            while Time.get_ticks_msec()<deadline and String(localized.tr(localized.text))!=expected_next:
                await get_tree().create_timer(0.05).timeout
            if not check(bridge.display_domains.has(localized.get_instance_id()) and String(localized.tr(localized.text))==expected_next,"Fix4.7 reenabled domain resumes translation"):return
            print("GODOT_FIX47_DOMAIN_ENABLE_TRANSITIONS_PASS")
        var owned_name=String(localized.call("get_translation_domain"))
        localized.queue_free()
        await get_tree().process_frame
        await get_tree().process_frame
        if not check(not TranslationServer.call("has_domain",owned_name),"Fix4.7 removed control releases private domain"):return
        parent.queue_free()
        await get_tree().process_frame
        TranslationServer.call("remove_domain",native_name)
        print("GODOT_FIX47_LOCALIZED_NATIVE_CHOICES_PASS")
    print("GODOT_FIX44_CUSTOM_DISPLAY_AND_FORMAT_PASS")
    var key=InputEventKey.new()
    key.pressed=true
    key.keycode=KEY_F10
    Input.parse_input_event(key)
    await get_tree().process_frame
    await get_tree().process_frame
    if not check(bridge.expanded and bridge.rows.size()==5,"F10 expansion"): return
    for i in range(1,bridge.rows.size()):
        if not check(bridge.rows[i].visible and bridge.rows[i].global_position.y>bridge.rows[i-1].global_position.y,"vertical HUD layout"): return
    key=InputEventKey.new()
    key.pressed=false
    key.keycode=KEY_F10
    Input.parse_input_event(key)
    key=InputEventKey.new()
    key.pressed=true
    key.keycode=KEY_F10
    Input.parse_input_event(key)
    await get_tree().process_frame
    if not check(not bridge.expanded and not bridge.rows[1].visible,"F10 collapse"): return
    # Force an incomplete preparation state in the same native adapter
    # to exercise the overlap even if the real inventory was already ready.
    # Do not alter the worker, SQLite or the earlier real F10 input checks.
    bridge._release_gate()
    var saved_progress=bridge.auto_progress.duplicate()
    var saved_deadline=bridge.warmup_until
    var saved_read=bridge.next_progress_read
    var saved_phase=bridge.phase
    bridge.next_progress_read=Time.get_ticks_msec()+60000
    bridge.warmup_until=Time.get_ticks_msec()+25000
    bridge.auto_progress={"state":"working","initial_total":48,"initial_done":2,"total":200,"done":2}
    bridge.phase="Traduciendo"
    bridge.gate_active=true
    get_tree().paused=true
    bridge._show()
    if not check(bridge.gate_button.visible and bridge.rows[0].visible and get_tree().paused,"Fix4.3 active gate"):return
    var gate_key=InputEventKey.new()
    gate_key.pressed=true
    gate_key.keycode=KEY_F10
    bridge._input(gate_key)
    if not check(bridge.expanded and bridge.gate_active,"Fix4.3 F10 expand during preparation"):return
    for row_index in range(1,bridge.rows.size()):
        if not check(bridge.rows[row_index].visible,"Fix4.3 expanded diagnostic row"):return
    bridge._input(gate_key)
    if not check(not bridge.expanded and bridge.gate_active and bridge.gate_button.visible and get_tree().paused,"Fix4.3 F10 collapse must not cancel preparation"):return
    for row_index in range(1,bridge.rows.size()):
        if not check(not bridge.rows[row_index].visible,"Fix4.3 collapsed diagnostic row"):return
    gate_key.keycode=KEY_F9
    bridge._input(gate_key)
    if not check(not bridge.gate_active and not bridge.gate_button.visible and not get_tree().paused,"Fix4.3 F9 skip"):return
    # Exercise the owned button's real signal and release on readiness.
    bridge.gate_active=true
    get_tree().paused=true
    bridge._show()
    bridge.gate_button.emit_signal("pressed")
    if not check(not bridge.gate_active and not bridge.gate_button.visible and not get_tree().paused,"Fix4.3 button skip"):return
    bridge.gate_active=true
    get_tree().paused=true
    bridge.auto_progress["initial_done"]=48
    bridge._show()
    if not check(not bridge.gate_active and not get_tree().paused,"Fix4.3 initial ready before full inventory"):return
    bridge.gate_active=true
    get_tree().paused=true
    bridge.auto_progress["initial_done"]=2
    bridge.warmup_until=Time.get_ticks_msec()-1
    bridge._show()
    if not check(not bridge.gate_active and not get_tree().paused,"Fix4.3 bounded timeout"):return
    bridge.gate_active=true
    get_tree().paused=true
    bridge.warmup_until=Time.get_ticks_msec()+25000
    bridge.auto_progress["state"]="error"
    bridge._show()
    if not check(not bridge.gate_active and not get_tree().paused,"Fix4.3 fail open"):return
    # Releasing a gate we did not acquire must not unpause the game.
    get_tree().paused=true
    bridge._release_gate()
    if not check(get_tree().paused,"Fix4.3 original pause preserved"):return
    get_tree().paused=false
    bridge.auto_progress=saved_progress
    bridge.warmup_until=saved_deadline
    bridge.next_progress_read=saved_read
    bridge.phase=saved_phase
    bridge._show()
    print("GODOT_FIX43_F10_AND_START_GATE_INDEPENDENT_PASS")
    print("GODOT_R1_NATIVE_CONTRACT_OK")
    get_tree().quit()
'''
FAKE = '''#!/usr/bin/env python3
import argparse, os, sys, threading, time
from pathlib import Path
sys.path.insert(0, WORKER_PATH)
from godot_runtime import run_godot
p=argparse.ArgumentParser()
p.add_argument("--godot-root",type=Path,required=True)
p.add_argument("--godot-session",required=True)
p.add_argument("--parent-pid",type=int,required=True)
p.add_argument("--diagnostic-file",type=Path)
a=p.parse_args()
class Deterministic:
    def translate(self,lang,s):
        return {"Thank you for your help.":"Gracias por tu ayuda.","おはようございます。":"Buenos días.","Continue please":"Continuar, por favor.","Next scene":"Siguiente escena"}.get(s,s)
def monitor(server,pid):
    def watch():
        while True:
            try: os.kill(pid,0)
            except ProcessLookupError: break
            time.sleep(.1)
        server.shutdown()
    threading.Thread(target=watch,daemon=True).start()
run_godot(a.godot_root,Path(__file__).resolve().parent,a.godot_session,a.parent_pid,lambda _:Deterministic(),lambda *args:None,monitor)
'''
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_rtext_fixture(root):
    folder=root/"2_CutsceneSystem"
    folder.mkdir(parents=True,exist_ok=True)
    (folder/"next_arrow.tres").write_text('''[gd_resource type="GradientTexture2D" load_steps=2 format=3]
[sub_resource type="Gradient" id="Gradient_qa"]
[resource]
gradient = SubResource("Gradient_qa")
width = 12
height = 12
''',encoding="utf8")
    (folder/"DialogueCanvas.gd").write_text('''extends Node
const NEXT_ARROW=preload("res://2_CutsceneSystem/next_arrow.tres")
const MAX_WIDTH=700.0
var dialogue_label
func build(value):
    dialogue_label=RichTextLabel.new()
    dialogue_label.bbcode_enabled=true
    dialogue_label.size=Vector2(650,100)
    add_child(dialogue_label)
    dialogue_label.text=value
    dialogue_label.append_text("  ")
    dialogue_label.call("add_image",NEXT_ARROW,0,0,Color.WHITE,INLINE_ALIGNMENT_CENTER,Rect2(),"next_arrow")
    dialogue_label.visible_characters=2
''',encoding="utf8")
    folder=root/"scripts"/"ui"
    folder.mkdir(parents=True,exist_ok=True)
    (folder/"rtext.gd").write_text('''class_name RText
extends Control
var text := ""
var visible_chars := -1
func _init():
    mouse_filter=Control.MOUSE_FILTER_IGNORE
func set_text(value: String):
    text=value
    queue_redraw()
func set_visible_chars(value: int):
    visible_chars=value
    queue_redraw()
func char_total() -> int:
    return text.length()
func _draw():
    var shown=text if visible_chars<0 else text.substr(0,visible_chars)
    draw_string(get_theme_default_font(),Vector2(0,24),shown)
''',encoding="utf8")

def main():
    godot=os.environ["GODOT43"]
    version=subprocess.check_output([godot,"--version"],text=True).strip()
    if not version.startswith("4.3.stable"): raise RuntimeError(version)
    with tempfile.TemporaryDirectory(prefix="godot r1 ") as tmp:
        root=Path(tmp)
        (root/"project.godot").write_text(PROJECT,encoding="utf8")
        (root/"probe.tscn").write_text(SCENE,encoding="utf8")
        (root/"probe.gd").write_text(SCRIPT,encoding="utf8")
        write_rtext_fixture(root)
        original={p.name:digest(p) for p in (root/"project.godot",root/"probe.tscn",root/"probe.gd")}
        (root/"override.cfg").write_text(OVERRIDE,encoding="utf8")
        hook=root/"ia_godot_bridge"
        hook.mkdir()
        shutil.copyfile(BRIDGE,hook/"bridge.gd")
        side=root/"IA Traductora Godot"
        engine=side/"engine"
        engine.mkdir(parents=True)
        (side/".gdignore").touch()
        exe=engine/"IATraductora.exe"
        exe.write_text(FAKE.replace("WORKER_PATH",repr(str(WORKER))),encoding="utf8")
        exe.chmod(0o700)
        for lang in ("en","ja"):
            folder=engine/"models"/("opus_"+lang+"_es")
            folder.mkdir(parents=True)
            for name in ("model.bin","source.spm","target.spm","config.json"):
                (folder/name).write_bytes(b"deterministic test fixture, not OPUS")
        files={str(p.relative_to(engine).as_posix()):digest(p) for p in engine.rglob("*") if p.is_file()}
        manifest={"schema":"ia-servidor-godot-r1","bridge_sha256":digest(hook/"bridge.gd"),"override_sha256":digest(root/"override.cfg"),"engine_sha256":files}
        (side/"owner-v1.json").write_text(json.dumps(manifest),encoding="utf8")
        for i in range(2):
            log=root/f"probe-{i}.log"
            with log.open("w",encoding="utf8") as f:
                proc=subprocess.run([godot,"--headless","--path",str(root),"--language","en"],stdout=f,stderr=subprocess.STDOUT,timeout=45)
            output=log.read_text(encoding="utf8",errors="replace")
            print(output,flush=True)
            if proc.returncode or "GODOT_R1_NATIVE_CONTRACT_OK" not in output or "SCRIPT ERROR" in output:
                raise RuntimeError("Native contract failed")
            until=time.monotonic()+10
            while (side/"active.lock").exists() and time.monotonic()<until: time.sleep(.1)
            if (side/"active.lock").exists() or list(side.glob("session-*.json")): raise RuntimeError("worker did not clean up")
            memory=side/"memory-v1.sqlite3"
            journals=[side/("memory-v1.sqlite3"+x) for x in ("-wal","-shm","-journal")]
            if any(p.exists() for p in journals):raise RuntimeError("Worker left a SQLite journal after close")
            with closing(sqlite3.connect(memory.resolve().as_uri()+"?mode=ro",uri=True)) as db:
                if db.execute("PRAGMA journal_mode").fetchone()!=("delete",):raise RuntimeError("Closed memory not portable")
                n=db.execute("select count(*) from memory").fetchone()[0]
                if n!=4: raise RuntimeError(f"Expected 4 exact translations, got {n}")
            if any(p.exists() for p in journals):raise RuntimeError("Verifier left a SQLite journal")
            if any(digest(root/name)!=h for name,h in original.items()): raise RuntimeError("original changed")
        print("GODOT_R1_REOPEN_AND_MEMORY_OK",flush=True)
if __name__=="__main__": main()
