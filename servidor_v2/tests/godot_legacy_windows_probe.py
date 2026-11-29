"""Godot R9: original official legacy Windows export and genuine OPUS QA.

The Linux editor exports a self-authored scene to data.pck. Only the pack
and its receipt cross jobs. The Windows runtime is extracted again from
the same official template archive, checked against that receipt. No
Servidor distribution or model bytes are uploaded.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unicodedata
import zipfile

from godot_legacy12_probe import ASSETS, BRIDGE, PAIRS, SIDE, download, sha
from godot_exported_probe import BASE, build, run, verify_original
from godot_real_probe import PATTERNS, expected_engine, read_memory
from godot_classic_windows_probe import prepare_software_gl, install_test_gl
from godot_legacy_controls_fixture import controls_game

TEMPLATES={
    "1.0":("Godot_v1.0_stable_export_templates.tpz",78340694,"683f8b5b67916ef04a4158359a6099355c2cd7acca3157322d16f9aa6c360775"),
    "1.1":("Godot_v1.1_stable_export_templates_portable.tpz",145923922,"716f15254938e55907acd2983072329f507dd2eea0c163e78e0b6b303461c74a"),
    "2.0":("Godot_v2.0_stable_export_templates.tpz",161199259,"a3473fcdd838c248e2054c70376e075983cf3c0cae0fec7eb1cd760a76b797ba"),
    "2.1.6":("Godot_v2.1.6-stable_export_templates.tpz",245334792,None),
}
SCHEMA="ia-godot-legacy-r9-official-export-v1"
EMBEDDED_SCHEMA="ia-godot-legacy-r12-official-embedded-v1"
GENERATOR='''extends SceneTree
var done=false
func init():
    make_scene()
func _initialize():
    make_scene()
func make_scene():
    if done:
        return
    done=true
    var script=load("res://game.gd")
    if script==null or not script.can_instance():
        print("R9_GENERATE_SCRIPT_FAIL")
        quit()
        return
    var n=Node.new()
    n.set_name("LegacyFixture")
    n.set_script(script)
    var packed=PackedScene.new()
    if packed.pack(n)!=OK:
        print("R9_GENERATE_PACK_FAIL")
        quit()
        return
    if ResourceSaver.save("res://probe.scn",packed)!=OK:
        print("R9_GENERATE_SAVE_FAIL")
        quit()
        return
    print("R9_GENERATE_SCENE_OK")
    n.free()
    quit()
'''
GAME='''extends Node

var bridge=null
var en=null
var ja=null
var guarded=null
var untouched=null
var existing=null
var input=null
var button=null
var original_catalog=null
var stage=0
var deadline=0
var clicks=0
var observed={}

func label(s,y,marked):
    var n=Label.new()
    n.set_text(s)
    n.set_pos(Vector2(12,y))
    n.set_size(Vector2(550,36))
    if marked:
        n.set_meta("ia_legacy_display_only",true)
    add_child(n)
    return n

func receipt(value):
    var f=File.new()
    if f.open(OS.get_environment("IA_GODOT_R9_RECEIPT"),File.WRITE)==OK:
        f.store_string(value)
        f.close()

func fail(reason):
    receipt("FAIL:"+reason)
    print("GODOT_R9_FAILURE "+reason)
    stage=99
    get_tree().quit()

func _ready():
    var root=get_tree().get_root()
    if not root.has_node("OriginalGame"):
        fail("original autoload missing")
        return
    if root.get_node("OriginalGame").marker!="unchanged":
        fail("original autoload changed")
        return
    original_catalog=Translation.new()
    original_catalog.set_locale(TranslationServer.get_locale())
    original_catalog.add_message("Already localized","Texto ya traducido")
    TranslationServer.add_translation(original_catalog)
    en=label("Thank you for your help.",20,true)
    ja=label("おはようございます。",60,true)
    guarded=label("Hello %s",100,true)
    untouched=label("Unmarked display",140,false)
    existing=label("Already localized",180,false)
    input=LineEdit.new()
    input.set_text("Player name")
    add_child(input)
    button=Button.new()
    button.set_text("Continue please")
    button.connect("pressed",self,"button_pressed")
    add_child(button)
    if OS.get_environment("IA_GODOT_R9_MODE")=="plain":
        if root.has_node("IAGodotBridge") or en.get_text()!="Thank you for your help." or ja.get_text()!="おはようございます。":
            fail("original changed")
            return
        receipt("GODOT_R9_ORIGINAL_OK")
        get_tree().quit()
        return
    if not root.has_node("IAGodotBridge"):
        fail("owned autoload missing")
        return
    bridge=root.get_node("IAGodotBridge")
    deadline=OS.get_ticks_msec()+180000
    set_process(true)

func button_pressed():
    clicks+=1

func layout_ok(n):
    var ref=Label.new()
    ref.set_message_translation(false)
    ref.set_text(n.get_text())
    add_child(ref)
    ref.hide()
    var count=ref.get_total_character_count()
    ref.queue_free()
    return n.get_total_character_count()==count

func _process(delta):
    if stage==99 or bridge==null:
        return
    if OS.get_ticks_msec()>deadline:
        fail("deadline "+bridge.phase)
        return
    if existing.get_text()!="Texto ya traducido" or guarded.get_text()!="Hello %s" or untouched.get_text()!="Unmarked display" or input.get_text()!="Player name" or button.get_text()!="Continue please":
        fail("protected original controls")
        return
    if OS.get_environment("IA_GODOT_R9_MODE")=="missing":
        if bridge.connected or en.get_text()!="Thank you for your help." or ja.get_text()!="おはようございます。":
            fail("missing worker changed original")
            return
        receipt("GODOT_R9_MISSING_OK")
        stage=99
        get_tree().quit()
        return
    if not bridge.connected:
        fail("mailbox "+bridge.phase+" accepted="+str(bridge.accepted)+" applied="+str(bridge.applied))
        return
    if stage==0:
        if en.get_text()=="Thank you for your help." or ja.get_text()=="おはようございます。":
            return
        if not layout_ok(en) or not layout_ok(ja):
            fail("native layout")
            return
        button.emit_signal("pressed")
        if clicks!=1:
            fail("original button signal")
            return
        observed["Thank you for your help."]=en.get_text()
        observed["おはようございます。"]=ja.get_text()
        en.set_text("Next scene")
        stage=1
        return
    if stage==1:
        if en.get_text()=="Next scene":
            return
        if not layout_ok(en):
            fail("dynamic native layout")
            return
        if bridge.accepted!=3 or bridge.applied<3:
            fail("missing real bridge evidence")
            return
        observed["Next scene"]=en.get_text()
        receipt(observed.to_json())
        stage=99
        get_tree().quit()
'''
ORIGINAL='extends Node\nvar marker="unchanged"\n'
def digest_text(value):
    return hashlib.sha256(value.encode("utf8")).hexdigest()

ARCH_PE={"x86":(0x014c,0x010b),"x64":(0x8664,0x020b)}

def require_pe_arch(path,architecture):
    # Bounded read of the PE/COFF machine and optional header magic. The
    # original templates are still authenticated separately by SHA-256.
    if architecture not in ARCH_PE:
        raise ValueError("Unknown Windows architecture")
    with path.open("rb") as stream:
        dos=stream.read(64)
        if len(dos)!=64 or dos[:2]!=b"MZ":
            raise RuntimeError("Original Windows template is not PE: "+path.name)
        offset=struct.unpack_from("<I",dos,60)[0]
        if not 64<=offset<=min(1048576,path.stat().st_size-26):
            raise RuntimeError("Invalid PE offset: "+path.name)
        stream.seek(offset)
        header=stream.read(26)
    if len(header)!=26 or header[:4]!=b"PE\0\0" or struct.unpack_from("<H",header,20)[0]<2:
        raise RuntimeError("Invalid PE header: "+path.name)
    actual=(struct.unpack_from("<H",header,4)[0],struct.unpack_from("<H",header,24)[0])
    if actual!=ARCH_PE[architecture]:
        raise RuntimeError("PE architecture differs: "+path.name+" expected "+architecture)
    return actual[0]


def download_templates(version,work,all_windows=False,architecture="x64"):
    name,size,pin=TEMPLATES[version]
    archive=work/name
    url="https://github.com/godotengine/godot-builds/releases/download/"+version+"-stable/"+name
    subprocess.run(["curl.exe" if sys.platform=="win32" else "curl","--fail","-LsS","--retry","2","--max-time","240",url,"-o",str(archive)],check=True,timeout=260)
    actual=sha(archive)
    if archive.stat().st_size!=size or (pin and actual!=pin):
        raise RuntimeError("Official legacy template archive size/SHA mismatch")
    folder=work/"templates";folder.mkdir()
    if architecture not in ARCH_PE:raise ValueError("Unknown Windows architecture")
    selected="windows_"+("32" if architecture=="x86" else "64")+"_release.exe"
    names=("windows_32_release.exe","windows_32_debug.exe","windows_64_release.exe","windows_64_debug.exe") if all_windows else (selected,)
    with zipfile.ZipFile(archive) as z:
        for target in names:
            choices=[i for i in z.infolist() if not i.is_dir() and Path(i.filename).name.lower()==target]
            if len(choices)!=1 or not 1000000<choices[0].file_size<100000000:
                raise RuntimeError("Official template entry differs: "+target)
            with z.open(choices[0]) as src,(folder/target).open("xb") as dst:
                shutil.copyfileobj(src,dst)
    template=folder/selected
    require_pe_arch(template,architecture)
    print("GODOT_R9_OFFICIAL_TEMPLATES",version,actual,sha(template),architecture,flush=True)
    return template,actual

def download_216_server_exporter(work):
    """Official server editor, only for isolated 2.1.6 export QA."""
    name="Godot_v2.1.6-stable_linux_server.64.zip"
    archive=work/name
    url="https://github.com/godotengine/godot-builds/releases/download/2.1.6-stable/"+name
    subprocess.run(["curl","--fail","-LsS","--retry","2","--max-time","120",url,"-o",str(archive)],check=True,timeout=140)
    if archive.stat().st_size!=16884729:
        raise RuntimeError("Official 2.1.6 server archive size differs")
    binary=work/"godot-216-server-exporter"
    with zipfile.ZipFile(archive) as z:
        candidates=[i for i in z.infolist() if not i.is_dir() and "server" in Path(i.filename).name.lower() and not Path(i.filename).suffix.lower() in (".txt",".md",".zip")]
        if len(candidates)!=1 or not 1000000<candidates[0].file_size<100000000:
            raise RuntimeError("Official server archive layout differs")
        with z.open(candidates[0]) as src,binary.open("xb") as dst:
            shutil.copyfileobj(src,dst)
    binary.chmod(0o700)
    help_result=subprocess.run([str(binary),"-h"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=20)
    help_text=help_result.stdout.decode("utf8","replace")
    if "2.1.6.stable" not in help_text or "-export " not in help_text:
        raise RuntimeError("Official server binary is not the required 2.1.6 tools exporter: "+help_text[-3000:])
    print("GODOT_R9_216_SERVER_EXPORTER",sha(archive),sha(binary),flush=True)
    return binary


def native_editor_command(editor,project,env,args,timeout):
    # Always preserve diagnostics, including when the editor never exits.
    command=["stdbuf","-oL","-eL",str(editor),"-path",str(project),"-v",*map(str,args)]
    try:
        p=subprocess.run(command,cwd=project,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        partial=exc.stdout or b""
        if isinstance(partial,bytes):
            partial=partial.decode("utf8","replace")
        print("GODOT_R9_EDITOR_TIMEOUT",Path(editor).name,timeout,partial[-18000:],flush=True)
        raise
    output=p.stdout.decode("utf8","replace")
    print(output[-18000:],flush=True)
    if p.returncode or "Parse Error" in output or "SCRIPT ERROR" in output:
        raise RuntimeError("Official native editor failed: "+Path(editor).name+" exit="+str(p.returncode))
    return output


def embedded_tail(exe,template,version):
    """Verify the unmodified official template and exact appended v0 pack.
    Only authored appended bytes, never the template EXE, cross CI jobs.
    """
    prefix=template.stat().st_size
    size=exe.stat().st_size
    if not 100<=size-prefix<=64*1024*1024:
        raise RuntimeError("Embedded original size differs")
    with exe.open("rb") as stream,template.open("rb") as source:
        remaining=prefix
        while remaining:
            take=min(remaining,1024*1024)
            if stream.read(take)!=source.read(take):
                raise RuntimeError("Embedded export changed the original template")
            remaining-=take
        tail=stream.read(64*1024*1024+1)
    if len(tail)!=size-prefix or tail[-4:]!=b"GDPC" or struct.unpack_from("<Q",tail,len(tail)-12)[0]!=len(tail)-12:
        raise RuntimeError("Embedded export footer differs")
    family=tuple(map(int,version.split(".")[:2]))
    if struct.unpack_from("<4I",tail)!=(0x43504447,0,*family) or struct.unpack_from("<I",tail,84)[0]==0:
        raise RuntimeError("Wrong original embedded v0 PCK header")
    return tail


def export_payload(exe,template,version,embedded):
    if not exe.is_file():
        raise RuntimeError("Official Windows executable missing")
    pack=exe.parent/"data.pck"
    if embedded:
        if any(x.suffix.lower()==".pck" for x in exe.parent.iterdir()):
            raise RuntimeError("Unexpected external PCK alongside embedded export")
        return embedded_tail(exe,template,version)
    if sha(exe)!=sha(template) or not pack.is_file():
        raise RuntimeError("Official separate Windows export did not match its release template")
    return None


PREP_TEXT="Thank you for your help.\nおはようございます。\n"

def export_fixture(version,out,architecture="x64",embedded=False,controls=False):
    if sys.platform!="linux":raise RuntimeError("Official isolated Linux exporter required")
    out=out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="godot-legacy-r9-export-") as name:
        work=Path(name)
        editor=download(version,work)
        template,archive_hash=download_templates(version,work,all_windows=True,architecture=architecture)
        home=work/"home";home.mkdir()
        # The original 1.0 editor also checks the default template folder
        # even with a custom binary. Use only the isolated runner HOME.
        installed=home/".godot/templates"
        installed.mkdir(parents=True)
        for item in template.parent.iterdir():shutil.copyfile(item,installed/item.name)
        env=dict(os.environ,HOME=str(home),XDG_CONFIG_HOME=str(home/".config"),LIBGL_ALWAYS_SOFTWARE="1",GALLIUM_DRIVER="llvmpipe",LP_NUM_THREADS="2")
        env.pop("APPDATA",None)
        project=work/"source";project.mkdir()
        files={
            "engine.cfg":'[application]\nname="Legacy exported QA"\nmain_scene="res://probe.scn"\n[autoload]\nOriginalGame="res://original.gd"\n[display]\nwidth=1024\nheight=576\n[locale]\ntest="en"\n',
            "game.gd":controls_game(GAME) if controls else GAME,"original.gd":ORIGINAL,
        }
        if controls:files["dialogue.txt"]=PREP_TEXT
        for path,value in files.items():(project/path).write_text(value,encoding="utf8")
        (project/"generate.gd").write_text(GENERATOR,encoding="utf8")
        def command(*args,timeout=180):
            return native_editor_command(editor,project,env,args,timeout)
        result=command("-script","res://generate.gd")
        if "R9_GENERATE_SCENE_OK" not in result or not (project/"probe.scn").is_file():
            raise RuntimeError("Official editor did not produce the native scene")
        (project/"generate.gd").unlink()
        debug=template.with_name(template.name.replace("_release.exe","_debug.exe"))
        require_pe_arch(debug,architecture)
        bits="true" if architecture=="x64" else "false"
        preset='[export_filter]\nfilter=""\ntype="all"\n[platform:Windows Desktop]\ncustom_binary/release='+json.dumps(template.as_posix())+'\ncustom_binary/debug='+json.dumps(debug.as_posix())+'\nresources/pack_mode=1\nbinary/64_bits='+bits+'\n[script]\naction="none"\n'
        if embedded:
            # Official 1.0/1.1/2.0/2.1.6 EditorExportPlatformPC enum:
            # 0 is single EXE, 1 is separate data.pck.
            preset=preset.replace("resources/pack_mode=1","resources/pack_mode=0",1)
        if version=="2.1.6":
            # This release added these keys to its export config reader.
            preset=preset.replace('filter=""\n','filter=""\nfilter_exclude=""\nfilter_exclude_dir=""\n',1)
        if controls:preset=preset.replace('filter=""\n','filter="*.txt"\n',1)
        (project/"export.cfg").write_text(preset,encoding="utf8")
        original=work/"export";original.mkdir()
        exe=original/"Game.exe"
        exporter_kind="official-x11"
        if version=="2.1.6":
            # Run the matching official tools/server build, eliminating
            # dependence on X11 editor rendering during export. If unavailable
            # or unsuccessful, retry the original graphical editor in a fresh
            # QA export directory with a deterministic rendering/audio setup.
            try:
                exporter=download_216_server_exporter(work)
                native_editor_command(exporter,project,env,("-export","Windows Desktop",exe),120)
                export_payload(exe,template,version,embedded)
                exporter_kind="official-server"
            except (OSError,RuntimeError,subprocess.SubprocessError,zipfile.BadZipFile) as error:
                print("GODOT_R9_216_SERVER_EXPORT_FAILED",repr(error),flush=True)
                # Never accept files from a failed attempt.
                original=work/"export-x11-retry";original.mkdir()
                exe=original/"Game.exe"
                alsa=work/"alsa-null.conf"
                alsa.write_text("pcm.!default { type null }\n",encoding="ascii")
                fallback_env=dict(env,ALSA_CONFIG_PATH=str(alsa))
                native_editor_command(editor,project,fallback_env,("-rthread","unsafe","-ad","ALSA","-w","-r","1024x576","-export","Windows Desktop",exe),180)
                exporter_kind="official-x11-retry"
        else:
            command("-export","Windows Desktop",exe,timeout=240)
        tail=export_payload(exe,template,version,embedded)
        require_pe_arch(exe,architecture)
        if embedded:
            pack=out/"embedded-tail.bin"
            pack.write_bytes(tail)
        else:
            original_pack=original/"data.pck"
            with original_pack.open("rb") as f:header=f.read(88)
            family=tuple(map(int,version.split(".")[:2]))
            if len(header)!=88 or struct.unpack_from("<4I",header)!=(0x43504447,0,*family) or struct.unpack_from("<I",header,84)[0]==0:
                raise RuntimeError("Wrong original version-0 PCK header")
            pack=out/"data.pck"
            shutil.copyfile(original_pack,pack)
        receipt={"schema":EMBEDDED_SCHEMA if embedded else SCHEMA,"layout":"embedded-pck" if embedded else "external-pck","controls":controls,
                 "version":version,"architecture":architecture,"commit":os.environ["GITHUB_SHA"],
                 "template_archive_sha256":archive_hash,"template_sha256":sha(template),"exporter":exporter_kind,
                 "template_size":template.stat().st_size,"exported_exe_sha256":sha(exe),"exported_exe_size":exe.stat().st_size,
                 "pack_sha256":sha(pack),"pack_size":pack.stat().st_size,
                 "source":{p:digest_text(v) for p,v in files.items()},"scene_sha256":sha(project/"probe.scn")}
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True),encoding="utf8")
        print("GODOT_R12_OFFICIAL_EMBEDDED_EXPORT_PASS" if embedded else "GODOT_R9_OFFICIAL_WINDOWS_EXPORT_PASS",version,exporter_kind,architecture,flush=True)

def native_receipt(result,controls=False):
    """Validate actual game-side evidence independently of GUI stdout."""
    payload=json.loads(result)
    expected_sources=set(PAIRS)|({"Continue please"} if controls else set())
    if controls:
        if not isinstance(payload,dict) or set(payload)!={"schema","translations","proof"} or payload["schema"]!="ia-godot-r13-native-controls-v1":
            raise RuntimeError("Missing native controls receipt schema")
        observed=payload["translations"]
        proof=payload["proof"]
        if not isinstance(observed,dict) or set(observed)!=expected_sources or not isinstance(proof,dict):
            raise RuntimeError("Incomplete native controls receipt")
        expected={
            "accepted":4,"button_clicks":1,"action_clicks":1,"menu_id":42,
            "action_text":observed["Continue please"],
            "toggle_text":observed["おはようございます。"],
            "menu_text":observed["Thank you for your help."],
            "popup_action":observed["Continue please"],
            "popup_greeting":observed["おはようございます。"],
            "popup_next":observed["Next scene"],
            "unmarked_duplicate":"Continue please",
            "typewriter_text":"Next scene",
            "protected_state":"unchanged",
        }
        if set(proof)!=set(expected)|{"applied"}:
            raise RuntimeError("Incomplete native controls proof")
        for key,value in expected.items():
            if proof[key]!=value or isinstance(proof[key],bool):
                raise RuntimeError("Native controls proof differs: "+key)
        applied=proof["applied"]
        if type(applied) not in (int,float) or not 9<=applied<=4096 or int(applied)!=applied:
            raise RuntimeError("Native controls application count differs")
    else:
        observed=payload
    if not isinstance(observed,dict) or set(observed)!=expected_sources:
        raise RuntimeError("Incomplete native source coverage")
    for source,target in observed.items():
        if not isinstance(target,str) or target.strip()==source or not re.search(PATTERNS[source],unicodedata.normalize("NFC",target),re.I) or re.search(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9d\ufffd]",target):
            raise RuntimeError("Actual Spanish semantic check failed: "+repr((source,target)))
    return observed


def launch(installer,bundle,root,work,tag,mode,embedded=False,controls=False):
    receipt=work/(tag+".receipt")
    log=work/(tag+".log")
    env=dict(os.environ,IA_GODOT_R9_RECEIPT=str(receipt),IA_GODOT_R9_MODE=mode)
    for key in ("IA_GODOT_LEGACY_MAILBOX","IA_GODOT_LEGACY_TOKEN","IA_GODOT_R14_SAVE_PATH","IA_GODOT_R14_EXPECT_SAVE","IA_GODOT_R14_ADVANCE_SAVE"):
        env.pop(key,None)
    save=None
    save_after=None
    if controls and os.environ.get("IA_GODOT_R14_SAVE_QA")=="1":
        save=root/"qa-saves"/"progress.bin"
        if tag=="plain":
            save.parent.mkdir(exist_ok=False)
            expected=0
            save_after=7
        else:
            expected=7 if tag=="cold" else 8
            save_after=8
            if save.read_bytes()!=struct.pack("<3I",305419896,expected,42):
                raise RuntimeError("Original game save differed before "+tag)
        env.update(IA_GODOT_R14_SAVE_PATH=save.as_posix(),
                   IA_GODOT_R14_EXPECT_SAVE=str(expected),
                   IA_GODOT_R14_ADVANCE_SAVE="1" if tag=="cold" else "0")
    exe=root/"Game.exe"
    command=([exe] if embedded else [exe,"-main_pack",root/"data.pck"]) if mode in ("plain","missing") else [installer,"--godot-legacy-play","--game",exe]
    if mode not in ("plain","missing") and bundle is not None:command+=["--package",bundle]
    started=time.monotonic()
    with log.open("wb") as output:
        p=subprocess.Popen([str(x) for x in command],cwd=root,env=env,stdout=output,stderr=subprocess.STDOUT)
        try:code=p.wait(timeout=240)
        except subprocess.TimeoutExpired:
            if p.poll() is None:
                subprocess.run(["taskkill","/PID",str(p.pid),"/T","/F"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20)
                p.wait(timeout=20)
            raise RuntimeError("Original legacy Windows process timed out: "+tag)
    result=receipt.read_text("utf8") if receipt.is_file() else ""
    output=log.read_text("utf8",errors="replace")
    if code or not result or result.startswith("FAIL:") or "SCRIPT ERROR" in output or "Parse Error" in output:
        side=root/SIDE
        for name in ("worker-startup.json","worker-stats-v1.json"):
            path=side/name
            if path.is_file():
                data=json.loads(path.read_text("utf8"))
                print("GODOT_R9_FAILURE_DIAGNOSTIC",name,{k:data[k] for k in ("code","schema","model_calls","cache_hits","accepted","rejected") if k in data},flush=True)
        raise RuntimeError(tag+" exit="+str(code)+" receipt="+result+"\n"+output[-12000:])
    if save is not None:
        if not save.is_file() or save.read_bytes()!=struct.pack("<3I",305419896,save_after,42):
            raise RuntimeError("Original game save differed after "+tag)
        print("GODOT_R14_GAME_SAVE_PASS",tag,save_after,sha(save),flush=True)
    if controls and os.environ.get("IA_GODOT_R14_SAVE_QA")=="1":
        print("GODOT_R14_SESSION_SECONDS",tag,round(time.monotonic()-started,3),flush=True)
    if mode in ("plain","missing"):
        wanted="GODOT_R9_ORIGINAL_OK" if mode=="plain" else "GODOT_R9_MISSING_OK"
        if result!=wanted:raise RuntimeError("Original native receipt differs: "+result)
        print(tag,wanted,flush=True)
        return None
    observed=native_receipt(result,controls=controls)
    if controls:print(tag,"GODOT_R13_NATIVE_CONTROLS_RECEIPT_PASS",flush=True)
    side=root/SIDE
    if (side/"active.lock").exists() or list(side.glob("legacy-session-*")):
        raise RuntimeError("Legacy session did not close")
    if json.loads((side/"worker-startup.json").read_text("utf8")).get("code")!="IA_GODOT_MEMORIA_CERRADA":
        raise RuntimeError("No clean worker shutdown receipt")
    print(tag,"GODOT_R9_REAL_NATIVE_PASS",json.dumps(observed,ensure_ascii=False),flush=True)
    return observed

def stats(root,cold,previous=None,controls=False,prepared=False):
    data=json.loads((root/SIDE/"worker-stats-v1.json").read_text("utf8"))
    session=data.get("session","")
    count=4 if controls else 3
    calls=({"en":count-2,"ja":0} if prepared else {"en":count-1,"ja":1}) if cold else {"en":0,"ja":0}
    hits=(2 if prepared else 0) if cold else count
    accepted=count-hits if cold else 0
    if data.get("schema")!="ia-godot-worker-stats-v1" or not re.fullmatch(r"[a-f0-9]{32}",session) or session==previous or data.get("model_calls")!=calls or data.get("cache_hits")!=hits or data.get("accepted")!=accepted or data.get("rejected")!=0:
        raise RuntimeError("Legacy real inference/cache contract: "+repr(data))
    return session

def accept(artifact_root,installer,worker,models,packaged=False,architecture="x64",embedded=False,controls=False,versions=None):
    if sys.platform!="win32":raise RuntimeError("Actual Windows runtime required")
    expected=expected_engine(worker,models)
    identity=hashlib.sha256(json.dumps({k:v for k,v in expected.items() if k.startswith("models/")},sort_keys=True).encode()).hexdigest()
    with tempfile.TemporaryDirectory(prefix="godot-legacy-r9-windows-",ignore_cleanup_errors=True) as tmp:
        work=Path(tmp)
        drivers=prepare_software_gl(work,architecture=architecture)
        for dll in drivers:require_pe_arch(dll,architecture)
        os.environ.update(GALLIUM_DRIVER="llvmpipe",LIBGL_ALWAYS_SOFTWARE="1",LP_NUM_THREADS="2")
        package_sha=sha(installer) if packaged else None
        bundle=None
        if not packaged:
            bundle=work/"QA-ONLY.exe"
            build(installer,worker,BASE/"plugin/IATraductora.js",models,bundle)
        else:
            print("GODOT_R10_LEGACY_SELF_PACKAGE_SHA256",package_sha,flush=True)
        failures=[]
        for version in (versions if versions is not None else ASSETS):
            try:
                with tempfile.TemporaryDirectory(prefix="family-"+version+"-",dir=work,ignore_cleanup_errors=True) as case:
                    sub=Path(case)
                    kind="embedded" if embedded else "external"
                    fixture=artifact_root/(("godot-legacy-r13-"+version+"-"+architecture+"-"+kind) if controls else (("godot-legacy-r12-"+version+"-"+architecture) if embedded else ("godot-legacy-r9-"+version+("-x86" if architecture=="x86" else ""))))
                    r=json.loads((fixture/"receipt.json").read_text("utf8"))
                    pack=fixture/("embedded-tail.bin" if embedded else "data.pck")
                    if r.get("schema")!=(EMBEDDED_SCHEMA if embedded else SCHEMA) or r.get("layout","external-pck")!=("embedded-pck" if embedded else "external-pck") or r.get("version")!=version or r.get("architecture")!=architecture or r.get("commit")!=os.environ["GITHUB_SHA"] or r.get("controls",False)!=controls or r.get("source",{}).get("game.gd")!=digest_text(controls_game(GAME) if controls else GAME) or r.get("source",{}).get("original.gd")!=digest_text(ORIGINAL) or r.get("pack_size")!=pack.stat().st_size or r.get("pack_sha256")!=sha(pack):
                        raise RuntimeError("Wrong same-run original export receipt")
                    template,archive_hash=download_templates(version,sub,architecture=architecture)
                    if archive_hash!=r["template_archive_sha256"] or sha(template)!=r["template_sha256"]:
                        raise RuntimeError("Actual original template differs between jobs")
                    root=sub/"Game copy";root.mkdir()
                    exe=root/"Game.exe"
                    shutil.copyfile(template,exe)
                    if embedded:
                        if r.get("template_size")!=template.stat().st_size or not 100<=pack.stat().st_size<=64*1024*1024:
                            raise RuntimeError("Embedded receipt bounds differ")
                        with exe.open("ab") as dst,pack.open("rb") as src:
                            shutil.copyfileobj(src,dst)
                        if exe.stat().st_size!=r["exported_exe_size"] or sha(exe)!=r["exported_exe_sha256"] or hashlib.sha256(embedded_tail(exe,template,version)).hexdigest()!=r["pack_sha256"]:
                            raise RuntimeError("Original embedded export reconstruction differs")
                        if any(x.suffix.lower()==".pck" for x in root.iterdir()):
                            raise RuntimeError("Unexpected PCK in embedded fixture")
                    else:
                        shutil.copyfile(pack,root/"data.pck")
                        if sha(exe)!=r["template_sha256"] or sha(root/"data.pck")!=r["pack_sha256"]:
                            raise RuntimeError("Original architecture fixture copy differs")
                    require_pe_arch(exe,architecture)
                    install_test_gl(drivers,root)
                    # Mesa is laboratory-only and must match the game process,
                    # not the architecture of the separate OPUS worker.
                    require_pe_arch(root/"opengl32.dll",architecture)
                    originals={p.name:sha(p) for p in root.iterdir() if p.is_file()}
                    launch(installer,bundle,root,sub,"plain","plain",embedded=embedded,controls=controls)
                    report=run([installer,"--godot-inspect","--game",exe])
                    kind="embedded-pck" if embedded else "external-pck"
                    if "piloto_antiguo_cli=true" not in report or "formato_pck=0" not in report or "tipo="+kind not in report:
                        raise RuntimeError("Original legacy export rejected: "+report)
                    install=[installer,"--godot-legacy-install","--game",exe]
                    if bundle is not None:install+=["--package",bundle]
                    recover=[installer,"--godot-recover","--game",exe]
                    cfg=root/"override.cfg"
                    cfg.write_bytes(b"foreign configuration")
                    run(install,expected=1)
                    if cfg.read_bytes()!=b"foreign configuration" or (root/SIDE).exists():
                        raise RuntimeError("Foreign original activation changed")
                    cfg.unlink()
                    run(install,timeout=240)
                    verify_original(root,originals)
                    side=root/SIDE
                    owner=json.loads((side/"owner-v1.json").read_text("utf8"))
                    if owner.get("engine_sha256")!=expected or owner.get("bridge_sha256")!=sha(BRIDGE) or owner.get("target",{}).get("launcher_sha256")!=originals["Game.exe"] or owner.get("target",{}).get("kind")!=kind or owner.get("target",{}).get("launcher")!="Game.exe" or owner.get("target",{}).get("pack")!=("Game.exe" if embedded else "data.pck") or owner.get("target",{}).get("pack_sha256")!=originals["Game.exe" if embedded else "data.pck"]:
                        raise RuntimeError("Original export/model ownership differs")
                    if (side/"memory-v1.sqlite3").exists():raise RuntimeError("Installer seeded translation memory")
                    prepared=controls and os.environ.get("IA_GODOT_FIX2_PREPARE_QA")=="1"
                    if prepared:
                        if r.get("source",{}).get("dialogue.txt")!=digest_text(PREP_TEXT):
                            raise RuntimeError("Official preparation fixture missing")
                        command=[installer,"--godot-prepare","--game",exe]
                        if bundle is not None:command+=["--package",bundle]
                        first=run(command,timeout=300)
                        if "IA_GODOT_PREPARACION_LISTA" not in first or "candidatos=2" not in first or "nuevas=2" not in first or "rechazadas=0" not in first:
                            raise RuntimeError("Legacy preparation failed: "+first)
                        second=run(command,timeout=300)
                        if "nuevas=0" not in second or "memoria=2" not in second or "rechazadas=0" not in second:
                            raise RuntimeError("Legacy prepared memory failed: "+second)
                        if (side/"active.lock").exists() or list(side.glob("legacy-session-*")):
                            raise RuntimeError("Preparation launched original game")
                        verify_original(root,originals)
                        print("GODOT_FIX2_LEGACY_PREPARED_BEFORE_GAME_PASS",version,architecture,flush=True)
                    observed=launch(installer,bundle,root,sub,"cold","installed",embedded=embedded,controls=controls)
                    session=stats(root,True,controls=controls,prepared=prepared)
                    read_memory(root,identity,observed)
                    if launch(installer,bundle,root,sub,"warm","installed",embedded=embedded,controls=controls)!=observed:
                        raise RuntimeError("Warm cache changed native translation")
                    session=stats(root,False,session,controls=controls)
                    prior=read_memory(root,identity,observed)
                    moved=sub/"Relocated copy"
                    shutil.copytree(root,moved)
                    if read_memory(moved,identity,observed)!=prior:raise RuntimeError("Portable memory changed")
                    if launch(installer,bundle,moved,sub,"relocated","installed",embedded=embedded,controls=controls)!=observed:
                        raise RuntimeError("Relocated native result differs")
                    stats(moved,False,session,controls=controls)
                    prior_moved=read_memory(moved,identity,observed)
                    run([installer,"--godot-recover","--game",moved/"Game.exe"])
                    verify_original(moved,originals)
                    if read_memory(moved,identity,observed)!=prior_moved:raise RuntimeError("Relocated restore changed memory")
                    launch(installer,bundle,moved,sub,"relocated-restored","plain",embedded=embedded,controls=controls)
                    launch(installer,bundle,root,sub,"missing","missing",embedded=embedded,controls=controls)
                    if read_memory(root,identity,observed)!=prior:raise RuntimeError("Missing mailbox changed memory")
                    run(recover)
                    verify_original(root,originals)
                    if cfg.exists() or (root/"ia_godot_bridge").exists() or read_memory(root,identity,observed)!=prior:
                        raise RuntimeError("Restore left activation or changed memory")
                    launch(installer,bundle,root,sub,"restored","plain",embedded=embedded,controls=controls)
                    if controls:print("GODOT_R13_REAL_CONTROLS_FAMILY_PASS",version,architecture,"embedded" if embedded else "external",flush=True)
                    print("GODOT_R9_REAL_WINDOWS_FAMILY_PASS",version,flush=True)
                    if embedded:
                        if any(x.suffix.lower()==".pck" for x in root.iterdir()) or any(x.suffix.lower()==".pck" for x in moved.iterdir()):
                            raise RuntimeError("Embedded activation created a separate pack")
                        print("GODOT_R12_EMBEDDED_REAL_PASS",version,architecture,r["exported_exe_sha256"],flush=True)
                    else:
                        print("GODOT_R11_LEGACY_ARCH_PASS",version,architecture,flush=True)
            except Exception as error:
                print("GODOT_R9_REAL_WINDOWS_FAMILY_FAIL",version,repr(error),flush=True)
                failures.append(version)
        if failures:
            raise RuntimeError("Legacy Windows acceptance failed: "+", ".join(failures))
        if packaged:
            if sha(installer)!=package_sha:raise RuntimeError("Full Servidor package changed during legacy acceptance")
            print("GODOT_R10_LEGACY_PACKAGED_PASS",package_sha,flush=True)
            print("GODOT_R11_LEGACY_ARCH_PACKAGED_PASS",architecture,package_sha,flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--export",choices=ASSETS)
    p.add_argument("--out",type=Path)
    p.add_argument("--accept",type=Path)
    p.add_argument("--installer",type=Path)
    p.add_argument("--worker",type=Path)
    p.add_argument("--models",type=Path)
    p.add_argument("--packaged",action="store_true",help="Use the full Servidor.exe itself, without a QA-only payload")
    p.add_argument("--architecture",choices=sorted(ARCH_PE),default="x64")
    p.add_argument("--embedded",action="store_true",help="Use official single-EXE export with appended PCK v0")
    p.add_argument("--controls",action="store_true",help="R13 native controls fixture")
    p.add_argument("--versions",nargs="+",choices=ASSETS,help="Limit acceptance to explicit versions")
    a=p.parse_args()
    if a.versions and (not a.accept or len(set(a.versions))!=len(a.versions)):
        p.error("--versions requires acceptance and distinct versions")
    if a.export and a.out and not a.accept and not a.packaged:
        export_fixture(a.export,a.out,architecture=a.architecture,embedded=a.embedded,controls=a.controls)
    elif a.accept and a.installer and a.worker and a.models and not a.export:
        accept(*(x.resolve() for x in (a.accept,a.installer,a.worker,a.models)),packaged=a.packaged,architecture=a.architecture,embedded=a.embedded,controls=a.controls,versions=a.versions)
    else:
        p.error("Specify --export VERSION --out DIR or --accept DIR --installer EXE --worker EXE --models DIR")

if __name__=="__main__":
    main()
