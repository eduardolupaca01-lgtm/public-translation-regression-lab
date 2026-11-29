"""Original Godot 4.7.2 Windows exports, actual OPUS, prep before game launch.
The fixture reproduces the user-reported dialogue/choice shapes without
including any of the user's game assets or scripts. QA package only.
"""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata
from godot_exported_probe import BASE, SIDE, build, export, extract_template, run, sha, verify_original, wait_closed, require_quiet_memory
from godot_real_probe import expected_engine

EN="Thank you for your help."
JA="おはようございます。"
DIALOGUE="Miss two Saturdays and I find a tenant who doesn't."
A='"You\'ll have your money."'
B='"Does the rent include the leak?"'
ACTION="Continue please"
DYNAMIC="Next scene"
PREPARED={EN,JA,DIALOGUE,A,B,ACTION}
ALL=PREPARED|{DYNAMIC}
PATTERNS={
    EN:r"\b(gracias|agradezco|ayuda|asistencia)\b",
    JA:r"\b(buenos|buen|días|día|hola)\b",
    DIALOGUE:r"\b(sábados|sabados|inquilino|arrendatario|inquilina)\b",
    A:r"\b(dinero|plata)\b",
    B:r"\b(alquiler|renta|arrendamiento|gotera|fuga|filtración)\b",
    ACTION:r"\b(continuar|continúe[n]?|continúa[n]?|seguir|sigue[n]?|siga[n]?|adelante|proceda[n]?)\b",
    DYNAMIC:r"\b(escena|escenario|secuencia)\b",
}
RESOURCE=json.dumps({"dialogues":[{"text":EN},{"text":JA},{"text":DIALOGUE},{"choices":[A,B]},{"text":ACTION},{"text":"[b]"+EN+"[/b]\n[i]"+JA+"[/i]"},{"text":"Hello %s"}],"id":"Untranslated identifier"},ensure_ascii=False)

SCRIPT='''extends Control
const EN=@@EN@@
const JA=@@JA@@
const DIALOGUE=@@DIALOGUE@@
const A=@@A@@
const B=@@B@@
const ACTION=@@ACTION@@
const DYNAMIC=@@DYNAMIC@@
var clicks:=0
var selections:=0
var deadline:=0
func receipt(s: String):
    var f=FileAccess.open(OS.get_environment("IA_GODOT_FIX1_RECEIPT"),FileAccess.WRITE)
    if f!=null:
        f.store_string(s)
        f.close()
func check(ok: bool, reason: String) -> bool:
    if not ok:
        receipt("FAIL:"+reason)
        printerr("GODOT_FIX1_FAIL "+reason)
        get_tree().quit(1)
    return ok
func translated(s: String) -> String:
    return String(TranslationServer.translate(s))
func ready(s: String) -> bool:
    return translated(s)!=s and not translated(s).strip_edges().is_empty()
func make_label(host: Node,s: String,y: int) -> Label:
    var n=Label.new()
    n.text=s
    n.position=Vector2(12,y)
    n.size=Vector2(900,30)
    host.add_child(n)
    return n
func _ready():
    call_deferred("probe")
func probe():
    var bridge=get_node_or_null("/root/IAGodotBridge")
    var data=JSON.parse_string(FileAccess.get_file_as_string("res://dialogue.json"))
    if not check(data is Dictionary and data.dialogues.size()==7,"original text resource"):return
    var version=Engine.get_version_info()
    if not check(str(version.major)+"."+str(version.minor)+"."+str(version.patch)==OS.get_environment("IA_GODOT_FIX2_EXPECT_VERSION") and OS.has_feature("template"),"official runtime"):return
    if OS.get_environment("IA_GODOT_FIX1_MODE")=="plain":
        if not check(bridge==null and translated(DIALOGUE)==DIALOGUE,"original activation"):return
        receipt("ORIGINAL_OK")
        get_tree().quit()
        return
    if not check(bridge!=null,"installed bridge"):return
    # Exercise priority without starting an extra worker or polluting memory.
    var detached=load("res://ia_godot_bridge/bridge.gd").new()
    detached._enqueue("Map background",false)
    detached._enqueue("Choice now",true)
    detached._enqueue("Map background",true)
    if not check(detached.urgent.size()==2 and detached.urgent[0]=="Choice now" and detached.urgent[1]=="Map background" and detached.pending.is_empty(),"choice priority"):return
    detached.free()
    # Deliberately outside current_scene, like an autoload dialogue manager.
    var host=Control.new()
    host.name="ExternalConversation"
    host.size=Vector2(1000,540)
    get_tree().root.add_child(host)
    var dialogue=make_label(host,DIALOGUE,10)
    dialogue.visible_characters=5
    var initial_ratio=dialogue.visible_ratio
    # Zero is a legitimate hidden/reveal-start state; never promote it
    # to full visibility even when the same source is in prepared memory.
    var zero=make_label(host,EN,495)
    zero.visible_characters=0
    var rich=RichTextLabel.new()
    rich.bbcode_enabled=true
    rich.text="[b]"+EN+"[/b]\\n[i]"+JA+"[/i]"
    rich.position=Vector2(12,55)
    rich.size=Vector2(900,80)
    host.add_child(rich)
    var a=Button.new()
    a.text=A
    a.position=Vector2(12,150)
    a.pressed.connect(func():clicks+=1)
    host.add_child(a)
    var b=Button.new()
    b.text=B
    b.position=Vector2(12,195)
    host.add_child(b)
    var options=OptionButton.new()
    options.add_item(ACTION,42)
    options.set_item_metadata(0,"choice-id")
    options.add_item("Hello %s",17)
    options.select(0)
    options.position=Vector2(12,240)
    options.item_selected.connect(func(_i):selections+=1)
    host.add_child(options)
    var list=ItemList.new()
    list.add_item(ACTION)
    list.set_item_metadata(0,"list-id")
    list.position=Vector2(12,280)
    list.size=Vector2(600,80)
    host.add_child(list)
    list.select(0)
    var protected=make_label(host,"Hello %s",370)
    var disabled=make_label(host,"Protected original text",410)
    if disabled.has_method("set_auto_translate_mode"):
        disabled.call("set_auto_translate_mode",2)
    else:
        disabled.call("set_auto_translate",false)
    var unsupported=RichTextLabel.new()
    unsupported.bbcode_enabled=true
    unsupported.text="[url=example]Do not change[/url]"
    unsupported.position=Vector2(12,450)
    unsupported.size=Vector2(500,35)
    host.add_child(unsupported)
    var input=LineEdit.new()
    input.text="Player name"
    host.add_child(input)
    deadline=Time.get_ticks_msec()+180000
    while Time.get_ticks_msec()<deadline:
        if bridge.prepared_count>=6 and ready(A) and ready(B) and ready(ACTION) and ready(rich.text) and bridge.cache_ready.has(DIALOGUE):
            break
        await get_tree().create_timer(0.05).timeout
    if not check(bridge.prepared_count>=6 and ready(A) and ready(B) and ready(ACTION) and ready(rich.text),"prepared native choices and rich text"):return
    if not check(dialogue.visible_characters==5 and abs(dialogue.visible_ratio-initial_ratio)<0.000001 and dialogue.text==DIALOGUE and translated(DIALOGUE)==DIALOGUE,"partial reveal must stay original"):return
    if not check(zero.visible_characters==0 and zero.visible_ratio==0.0 and zero.text==EN and translated(EN)==EN,"zero reveal must remain hidden"):return
    if not check(rich.get_parsed_text()==translated(EN)+"\\n"+translated(JA) or rich.get_parsed_text()==String(TranslationServer.translate(rich.text)).replace("[b]","").replace("[/b]","").replace("[i]","").replace("[/i]",""),"native rich layout"):return
    if not check(String(TranslationServer.translate(rich.text)).begins_with("[b]") and String(TranslationServer.translate(rich.text)).contains("[/b]\\n[i]") and String(TranslationServer.translate(rich.text)).ends_with("[/i]"),"format preserved"):return
    dialogue.visible_characters=-1
    # Retain the exact failing native transition. In 4.3 this sets a
    # negative ratio; do NOT fix it in the authored game or fake the result.
    var native_ratio=dialogue.visible_ratio
    if not check(dialogue.visible_characters==-1,"native full sentinel"):return
    if version.minor==3 and not check(native_ratio<0.0,"4.3 negative ratio reproduced"):return
    while Time.get_ticks_msec()<deadline and not ready(DIALOGUE):
        await get_tree().create_timer(0.05).timeout
    if not check(ready(DIALOGUE) and dialogue.text==DIALOGUE and dialogue.get_total_character_count()==translated(DIALOGUE).length(),"native completed dialogue"):return
    if not check(dialogue.visible_characters==-1 and abs(dialogue.visible_ratio-1.0)<0.000001,"native full sentinel after catalogue: chars="+str(dialogue.visible_characters)+" ratio="+str(dialogue.visible_ratio)):return
    if not check(zero.visible_characters==0 and zero.visible_ratio==0.0,"zero reveal after catalogue"):return
    if not check(a.text==A and b.text==B and rich.text=="[b]"+EN+"[/b]\\n[i]"+JA+"[/i]" and options.get_item_text(0)==ACTION and options.get_item_id(0)==42 and options.get_item_metadata(0)=="choice-id" and options.selected==0 and list.get_item_text(0)==ACTION and list.is_selected(0) and list.get_item_metadata(0)=="list-id","original control state"):return
    if not check(clicks==0 and selections==0,"unexpected original signal"):return
    a.emit_signal("pressed")
    options.emit_signal("item_selected",0)
    if not check(clicks==1 and selections==1,"original signal dispatch"):return
    if not check(protected.text=="Hello %s" and translated(protected.text)==protected.text and disabled.text=="Protected original text" and translated(disabled.text)==disabled.text and input.text=="Player name" and translated(input.text)==input.text and unsupported.get_parsed_text()=="Do not change","protected controls"):return
    var source_key=rich.text
    var combined=translated(source_key)
    var first=combined.substr(3,combined.find("[/b]")-3)
    var jp_start=combined.find("[i]")+3
    var second=combined.substr(jp_start,combined.find("[/i]")-jp_start)
    var observed={EN:first,JA:second,DIALOGUE:translated(DIALOGUE),A:translated(A),B:translated(B),ACTION:translated(ACTION)}
    dialogue.text=DYNAMIC
    # Same label, shorter unseen source. Previous Fix2 could recalculate
    # visible_characters as zero here despite the original full sentinel.
    if not check(dialogue.visible_characters==-1 and abs(dialogue.visible_ratio-1.0)<0.000001,"native next-line reveal: chars="+str(dialogue.visible_characters)+" ratio="+str(dialogue.visible_ratio)):return
    while Time.get_ticks_msec()<deadline and not ready(DYNAMIC):
        await get_tree().create_timer(0.05).timeout
    if not check(ready(DYNAMIC) and dialogue.text==DYNAMIC and dialogue.get_total_character_count()==translated(DYNAMIC).length(),"dynamic unseen line: chars="+str(dialogue.visible_characters)+" ratio="+str(dialogue.visible_ratio)+" pending="+str(bridge.pending.size()+bridge.urgent.size())+" rejected="+str(bridge.rejected_count)+" failed="+str(bridge.failed)):return
    if not check(dialogue.visible_characters==-1 and abs(dialogue.visible_ratio-1.0)<0.000001 and zero.visible_characters==0 and zero.visible_ratio==0.0,"native reveal guards after dynamic translation"):return
    # Exercise a real Godot control after a translation is already active:
    # replay the original script's fixed-length reveal counter.
    if translated(DYNAMIC).length()>DYNAMIC.length():
        dialogue.visible_characters=0
        await get_tree().create_timer(0.12).timeout
        if not check(dialogue.visible_characters==0,"Fix4 zero reveal must remain hidden"):return
        dialogue.visible_characters=DYNAMIC.length()-1
        await get_tree().create_timer(0.12).timeout
        if not check(dialogue.visible_characters==DYNAMIC.length()-1,"Fix4 partial reveal must remain partial"):return
        dialogue.visible_characters=DYNAMIC.length()
        while Time.get_ticks_msec()<deadline and dialogue.visible_ratio<0.999999:
            await get_tree().create_timer(0.05).timeout
        if not check(dialogue.visible_ratio>=0.999999 and dialogue.get_total_character_count()==translated(DYNAMIC).length() and dialogue.text==DYNAMIC,"Fix4 original length must not truncate translated dialogue"):return
        print("GODOT_FIX4_ORIGINAL_LENGTH_REVEAL_PASS")
    observed[DYNAMIC]=translated(DYNAMIC)
    print("GODOT_FIX21_FULL_SENTINEL_AND_SHORTER_DIALOGUE_PASS")
    var key=InputEventKey.new()
    key.pressed=true
    key.keycode=KEY_F10
    bridge._input(key)
    if not check(bridge.expanded and bridge.rows.size()==5,"F10 diagnostics"):return
    bridge._input(key)
    if not check(not bridge.expanded,"F10 collapse"):return
    receipt(JSON.stringify({"translations":observed,"prepared":bridge.prepared_count,"applied":bridge.applied}))
    get_tree().quit()
'''
for key,value in {"EN":EN,"JA":JA,"DIALOGUE":DIALOGUE,"A":A,"B":B,"ACTION":ACTION,"DYNAMIC":DYNAMIC}.items():
    SCRIPT=SCRIPT.replace("@@"+key+"@@",json.dumps(value,ensure_ascii=False))

def check_memory(root,identity,sources):
    require_quiet_memory(root)
    db=root/SIDE/"memory-v1.sqlite3"
    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)) as conn:
        if conn.execute("PRAGMA quick_check").fetchone()!=("ok",):raise RuntimeError("SQLite integrity")
        rows=conn.execute("SELECT model,source,target FROM memory").fetchall()
    observed={s:t for m,s,t in rows if m==identity}
    if len(rows)!=len(sources) or set(observed)!=sources:raise RuntimeError("Exact prepared sources differ: "+repr(set(observed)))
    for s,t in observed.items():
        if not isinstance(t,str) or t.strip()==s.strip() or not re.search(PATTERNS[s],unicodedata.normalize("NFC",t),re.I):
            raise RuntimeError("OPUS semantic smoke check: "+repr((s,t)))
    return observed

def launch(exe,work,tag,plain=False):
    receipt=work/(tag+".receipt")
    log=work/(tag+".log")
    env=dict(os.environ,IA_GODOT_FIX1_RECEIPT=str(receipt),IA_GODOT_FIX1_MODE="plain" if plain else "installed")
    p=subprocess.run([str(exe),"--headless","--language","en","--log-file",str(log)],cwd=exe.parent,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240)
    raw=receipt.read_text("utf8") if receipt.is_file() else ""
    out=p.stdout.decode("utf8","replace")+(log.read_text("utf8",errors="replace") if log.is_file() else "")
    if p.returncode or raw.startswith("FAIL:") or not raw or "SCRIPT ERROR" in out or "Parse Error" in out:
        raise RuntimeError(tag+" "+raw+"\n"+out[-12000:])
    if plain:
        if raw!="ORIGINAL_OK":raise RuntimeError("Original game receipt differs")
        return None
    wait_closed(exe.parent)
    record=json.loads(raw)
    if set(record.get("translations",{}))!=ALL or record.get("prepared",0)<6 or record.get("applied",0)<5:
        raise RuntimeError("Incomplete actual game native receipt")
    print(tag,"GODOT_FIX1_NATIVE_DIALOGUE_CHOICES_RICH_PASS",flush=True)
    return record["translations"]

def stats(root,want):
    data=json.loads((root/SIDE/"worker-stats-v1.json").read_text("utf8"))
    if data.get("model_calls")!=want or data.get("rejected")!=0:
        raise RuntimeError("Actual inference counts differ: "+repr(data))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--installer",type=Path,required=True)
    p.add_argument("--worker",type=Path,required=True)
    p.add_argument("--models",type=Path,required=True)
    p.add_argument("--version",choices=["4.0.4","4.1.4","4.2.2","4.3","4.4.1","4.5.1","4.6.3","4.7.2"],default="4.7.2")
    p.add_argument("--packaged",action="store_true")
    p.add_argument("--native-catalogue",action="store_true",help="Official native optimized catalogue and 37000-node field regression")
    a=p.parse_args()
    family=".".join(a.version.split(".")[:2])
    os.environ["IA_GODOT_FIX2_EXPECT_VERSION"]=a.version if a.version.count(".")==2 else a.version+".0"
    if sys.platform!="win32":raise RuntimeError("Actual Windows export required")
    worker=a.worker.resolve();models=a.models.resolve()
    expected=expected_engine(worker,models)
    identity=hashlib.sha256(json.dumps({k:v for k,v in expected.items() if k.startswith("models/")},sort_keys=True).encode()).hexdigest()
    editor=Path(os.environ["GODOT43"])
    templates=Path(os.environ["GODOT43_TEMPLATES"])
    with tempfile.TemporaryDirectory(prefix="godot-fix2-export-",ignore_cleanup_errors=True) as tmp:
        work=Path(tmp)
        bundle=a.installer.resolve() if a.packaged else work/"QA-ONLY.exe"
        if not a.packaged:
            build(a.installer.resolve(),worker,BASE/"plugin/IATraductora.js",models,bundle)
        package_sha=sha(bundle)
        template=extract_template(templates,work)
        fixture,resources=SCRIPT,{"dialogue.json":RESOURCE}
        if a.native_catalogue:
            from godot_fix3_catalogue_fixture import catalogue_fixture
            fixture,resources=catalogue_fixture(editor,work,SCRIPT,
                {"QA_DIALOGUE":DIALOGUE,"QA_EN":EN,"QA_CHOICE_A":A,"QA_CHOICE_B":B,"QA_ACTION":ACTION},
                {"QA_JA":JA})
        for embedded in (False,True):
            tag="embedded" if embedded else "external"
            sub=work/tag;sub.mkdir()
            exe=export(editor,template,sub,embedded,script=fixture,version=family,resources=resources)
            # Compile with an ASCII-only custom template path. Move the
            # entire original export before installation to retain Unicode QA.
            copied=sub/"copia 日本語"
            original_name=exe.name
            shutil.move(str(exe.parent),str(copied))
            exe=copied/original_name
            root=exe.parent;side=root/SIDE
            hashes={f.name:sha(f) for f in root.iterdir() if f.is_file()}
            launch(exe,sub,"plain",True)
            run([bundle,"--godot-install","--game",exe],timeout=240)
            if (side/"memory-v1.sqlite3").exists():raise RuntimeError("Installer seeded memory")
            if json.loads((side/"owner-v1.json").read_text("utf8")).get("engine_sha256")!=expected:raise RuntimeError("Actual model ownership differs")
            prepared=run([bundle,"--godot-prepare","--game",exe],timeout=300)
            if "IA_GODOT_PREPARACION_LISTA" not in prepared or "candidatos=6" not in prepared or "nuevas=6" not in prepared or "rechazadas=0" not in prepared:
                raise RuntimeError("Actual preparation did not finish: "+prepared)
            original=check_memory(root,identity,PREPARED)
            if (side/"active.lock").exists() or list(side.glob("session-*.json")) or not (side/"prepared-v1.json").is_file():
                raise RuntimeError("Preparation launched a game or left an active worker")
            second=run([bundle,"--godot-prepare","--game",exe],timeout=300)
            if "nuevas=0" not in second or "memoria=6" not in second or "rechazadas=0" not in second or check_memory(root,identity,PREPARED)!=original:
                raise RuntimeError("Repeated preparation inferred again: "+second)
            print(tag,"GODOT_FIX1_PREPARED_REAL_OPUS_BEFORE_GAME_PASS",flush=True)
            observed=launch(exe,sub,"cold")
            stats(root,{"en":1,"ja":0})
            if check_memory(root,identity,ALL)!=observed:raise RuntimeError("Actual displayed translations differ from SQLite")
            if launch(exe,sub,"warm")!=observed:raise RuntimeError("Warm native receipt changed")
            stats(root,{"en":0,"ja":0})
            moved=sub/"moved copy";shutil.copytree(root,moved)
            if launch(moved/exe.name,sub,"relocated")!=observed:raise RuntimeError("Relocated preparation changed")
            stats(moved,{"en":0,"ja":0})
            for folder in (root,moved):
                dbsha=sha(folder/SIDE/"memory-v1.sqlite3")
                run([bundle,"--godot-recover","--game",folder/exe.name])
                verify_original(folder,hashes)
                if sha(folder/SIDE/"memory-v1.sqlite3")!=dbsha or (folder/"override.cfg").exists() or (folder/"ia_godot_bridge").exists():raise RuntimeError("Restore modified original/cache")
            launch(exe,sub,"restored",True)
            print(tag,"GODOT_FIX1_REAL_RESTORE_AND_CACHE_PASS",a.version,flush=True)
        if sha(bundle)!=package_sha:raise RuntimeError("Full package changed during preparation validation")
        print("GODOT_FIX2_MODERN_PREPARATION_FAMILY_PASS",a.version,package_sha,flush=True)
        if a.native_catalogue:
            print("GODOT_FIX3_OFFICIAL_CATALOGUE_LARGE_WORLD_REAL_OPUS_PASS",a.version,package_sha,flush=True)

if __name__=="__main__":main()
