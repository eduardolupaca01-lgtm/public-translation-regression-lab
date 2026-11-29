"""Actual Windows classic integration preflight, never a release build.

Official source/editor and export templates, original synthetic games only.
The same local worker protocol is tested with controlled inference responses.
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
import struct
import subprocess
import tempfile
import time
import zipfile

from godot_classic_probe import BRIDGE, SCENE, SCRIPT, PAIRS, wait_memory
from godot_exported_probe import package, run, sha, verify_original, wait_closed, inference_count, replace_once

SIDE="IA Traductora Godot"
SIZES={
    "3.0.6":(19139628,378178554),
    "3.1.2":(23728888,428803595),
    "3.2.3":(28784854,462726034),
    "3.3.4":(35562720,516114728),
    "3.4.5":(38246749,534515254),
    "3.5.3":(38236617,575689292),
    "3.6.3":(35756983,530863170),
}

def download(version,work):
    prefix="Godot_v"+version+"-stable"
    base="https://github.com/godotengine/godot-builds/releases/download/"+version+"-stable/"
    names=(prefix+"_win64.exe.zip",prefix+"_export_templates.tpz")
    expected={}
    if version in ("3.5.3","3.6.3"):
        sums=work/"SHA512-SUMS.txt"
        subprocess.run(["curl.exe","--fail","-LsS","--retry","2",base+sums.name,"-o",str(sums)],check=True)
        for line in sums.read_text("utf8").splitlines():
            m=re.fullmatch(r"([0-9a-fA-F]{128})\s+\*?(.+)",line.strip())
            if m and m[2] in names:
                if m[2] in expected:raise RuntimeError("Duplicate official hash")
                expected[m[2]]=m[1].lower()
        if set(expected)!=set(names):raise RuntimeError("Official checksum missing")
    for name,size in zip(names,SIZES[version]):
        dst=work/name
        subprocess.run(["curl.exe","--fail","-LsS","--retry","2","--max-time","900",base+name,"-o",str(dst)],check=True)
        if dst.stat().st_size!=size:raise RuntimeError("Official asset size differs")
        with dst.open("rb") as f:digest=hashlib.file_digest(f,"sha512").hexdigest()
        if name in expected and digest!=expected[name]:raise RuntimeError("Official SHA512 differs")
        print("GODOT_CLASSIC_WINDOWS_ASSET",version,name,digest,"upstream SHA512" if name in expected else "official release size; no upstream checksum",flush=True)
    editor=work/(prefix+"_win64.exe")
    template=work/"windows_64_release.exe"
    for archive,target in ((work/names[0],editor),(work/names[1],template)):
        with zipfile.ZipFile(archive) as z:
            members=[x for x in z.infolist() if not x.is_dir() and Path(x.filename).name==target.name]
            if len(members)!=1:raise RuntimeError("Official archive layout missing: "+target.name)
            with z.open(members[0]) as src,target.open("xb") as dst:shutil.copyfileobj(src,dst)
    # Exact runtime version also checked inside every scene. Older Windows
    # GUI builds can return 255 on --version and omit console output;
    # the actual runtime assertion is mandatory, not an assumed version.
    p=subprocess.run([str(editor),"--version"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
    version_text=p.stdout.decode("utf8","replace")
    if p.returncode not in (0,255) or (version_text.strip() and version+".stable" not in version_text):
        raise RuntimeError("Editor version mismatch: "+version_text)
    return editor,template

def prepare_software_gl(work,architecture="x64"):
    if architecture not in ("x86","x64"):raise ValueError("Unknown QA GL architecture")
    # Test-only, per-application Mesa DLLs; no system installation and no
    # DLL is ever bundled into a Servidor release or a real player game.
    name="mesa3d-25.2.8-release-msvc.7z"
    url="https://github.com/pal1000/mesa-dist-win/releases/download/25.2.8/"+name
    archive=work/name
    subprocess.run(["curl.exe","--fail","-LsS","--retry","2","--max-time","180",url,"-o",str(archive)],check=True)
    expected="e47cfe0be35f0c40c3d488c0e965d10656154ed55cfdfe4f4d79d4395672dc02"
    if archive.stat().st_size!=66540000 or sha(archive)!=expected:
        raise RuntimeError("Software GL archive SHA256 mismatch")
    target=work/"software-gl";target.mkdir()
    seven=shutil.which("7z") or str(Path(os.environ["ProgramFiles"])/"7-Zip"/"7z.exe")
    subprocess.run([seven,"x",str(archive),"-o"+str(target),"-y"],check=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
    choices=[p.parent for p in target.rglob("opengl32.dll") if p.parent.name.lower()==architecture]
    if len(choices)!=1:raise RuntimeError("Expected one "+architecture+" OpenGL driver directory")
    drivers=sorted(p for p in choices[0].glob("*.dll") if p.is_file())
    if not drivers or not any(p.name.lower()=="opengl32.dll" for p in drivers):raise RuntimeError("Software GL driver missing")
    print("GODOT_CLASSIC_QA_MESA_SHA256",expected,architecture,"DLLs",len(drivers),flush=True)
    return drivers

def install_test_gl(drivers,folder):
    for source in drivers:
        dst=folder/source.name
        if dst.exists():raise RuntimeError("Refusing to replace original fixture file: "+dst.name)
        shutil.copy2(source,dst)
        if sha(dst)!=sha(source):raise RuntimeError("QA DLL copy mismatch")

def script_for(embedded=False,exported=False):
    text=SCRIPT
    text=replace_once(text,'        printerr("GODOT_CLASSIC_FAILURE: "+reason)','        write_receipt("FAIL:"+reason)\n        printerr("GODOT_CLASSIC_FAILURE: "+reason)')
    text=replace_once(text,'    deadline=OS.get_ticks_msec()+25000','    deadline=OS.get_ticks_msec()+180000 if OS.get_environment("IA_CLASSIC_REAL")=="1" else OS.get_ticks_msec()+60000')
    old='    var root=get_tree().get_root()\n    if not check(root.has_node("IAGodotBridge"),"autoload missing"):return'
    text=replace_once(text,old,'''    var root=get_tree().get_root()
    var info=Engine.get_version_info()
    if not check(str(info.major)+"."+str(info.minor)==OS.get_environment("IA_CLASSIC_FAMILY"),"wrong engine"):return
    if not check(root.has_node("OriginalGame") and root.get_node("OriginalGame").marker=="unchanged","original autoload lost"):return
    if OS.get_environment("IA_CLASSIC_PLAIN")=="1":
        if not check(not root.has_node("IAGodotBridge"),"bridge active after restore"):return
        if not check(str(TranslationServer.translate(en.text))==en.text,"uninstalled game changed"):return
        write_receipt("GODOT_CLASSIC_ORIGINAL_PASS")
        OS.set_exit_code(0)
        get_tree().quit()
        return
    if not check(root.has_node("IAGodotBridge"),"autoload missing"):return''')
    text=replace_once(text,'        print("GODOT_CLASSIC_MISSING_WORKER_PASS")','        write_receipt("GODOT_CLASSIC_MISSING_WORKER_PASS")\n        print("GODOT_CLASSIC_MISSING_WORKER_PASS")')
    # Deterministic R5 assertions remain exact. Real mode requires a native
    # translated value plus semantic checks and exact model-keyed DB evidence.
    for expr,target,count in (("en.text","Gracias por tu ayuda.",2),
                              ("ja.text","Buenos días.",2),
                              ("action.text","Continuar, por favor.",2),
                              ("en.text","Siguiente escena",1)):
        old='str(TranslationServer.translate('+expr+'))=="'+target+'"'
        if text.count(old)!=count:raise RuntimeError("Classic fixture equality changed: "+old)
        text=text.replace(old,'translation_ok('+expr+',"'+target+'")')
    text=replace_once(text,'str(TranslationServer.translate(en.text))!="Siguiente escena"','not translation_ok(en.text,"Siguiente escena")')
    for expr,target in (("en","Gracias por tu ayuda."),("ja","Buenos días."),("en","Siguiente escena")):
        old='same_layout('+expr+',"'+target+'")'
        text=replace_once(text,old,'same_layout('+expr+',expected_layout('+expr+'.text,"'+target+'"))')
    text=replace_once(text,'    en.text="Next scene"','    var observed={en.text:str(TranslationServer.translate(en.text)),ja.text:str(TranslationServer.translate(ja.text)),action.text:str(TranslationServer.translate(action.text))}\n    en.text="Next scene"')
    text=replace_once(text,'    print("GODOT_CLASSIC_NATIVE_CONTRACT_PASS")','    observed[en.text]=str(TranslationServer.translate(en.text))\n    if OS.get_environment("IA_CLASSIC_REAL")=="1":\n        write_receipt(to_json(observed))\n    else:\n        write_receipt("GODOT_CLASSIC_NATIVE_CONTRACT_PASS")\n    print("GODOT_CLASSIC_NATIVE_CONTRACT_PASS")')
    if exported:
        text=replace_once(text,'    ja=label("おはようございます。",60)', '''    var extra=OS.get_executable_path().get_base_dir().plus_file("Dialogues.pck")
    if not check(ProjectSettings.load_resource_pack(extra),"original extra PCK not loaded"):return
    var dialogue=read_text("res://extra_dialogue.txt")
    if not check(dialogue=="おはようございます。","extra PCK contents changed"):return
    ja=label(dialogue,60)''')
        text=replace_once(text,'    en.text="Next scene"', '''    var extra=OS.get_executable_path().get_base_dir().plus_file("Scenes.pck")
    if not check(ProjectSettings.load_resource_pack(extra),"second original PCK not loaded"):return
    en.text=read_text("res://next_dialogue.txt")
    if not check(en.text=="Next scene","second PCK contents changed"):return''')
    text+='''
func translation_ok(source,fixture_value):
    var target=str(TranslationServer.translate(source))
    if OS.get_environment("IA_CLASSIC_REAL")=="1":
        return target!=source and not target.strip_edges().empty()
    return target==fixture_value

func expected_layout(source,fixture_value):
    if OS.get_environment("IA_CLASSIC_REAL")=="1":
        return str(TranslationServer.translate(source))
    return fixture_value

func read_text(path):
    var f=File.new()
    if f.open(path,File.READ)!=OK:
        return ""
    var value=f.get_as_text().strip_edges()
    f.close()
    return value

func write_receipt(value):
    var f=File.new()
    if f.open(OS.get_environment("IA_CLASSIC_RECEIPT"),File.WRITE)==OK:
        f.store_string(value)
        f.close()
'''
    return text

def prepare_source(project,version,exported=False):
    project.mkdir()
    minor=int(version.split(".")[1])
    cfg=3 if minor==0 else 4
    (project/"project.godot").write_text(f'''config_version={cfg}
[application]
config/name="Classic independent laboratory"
run/main_scene="res://probe.tscn"
[autoload]
OriginalGame="*res://original.gd"
[display]
window/size/width=1024
window/size/height=576
[locale]
test="en"
[rendering]
quality/driver/driver_name="{"GLES3" if minor==0 else "GLES2"}"
''',encoding="utf8")
    (project/"probe.tscn").write_text(SCENE,encoding="utf8")
    (project/"probe.gd").write_text(script_for(exported=exported),encoding="utf8")
    (project/"original.gd").write_text('extends Node\nvar marker="unchanged"\n',encoding="utf8")

def extra_pack(path,version,name,text):
    # Original synthetic supplementary pack, independent v1 writer.
    # The official game itself must load it via ProjectSettings.
    major,minor,patch=map(int,version.split("."))
    raw=("res://"+name).encode("utf8")
    raw+=b"\0"*((-len(raw))%4)
    data=text.encode("utf8")
    header=struct.pack("<5I",0x43504447,1,major,minor,patch)+bytes(64)+struct.pack("<I",1)
    offset=len(header)+4+len(raw)+32
    entry=struct.pack("<I",len(raw))+raw+struct.pack("<QQ",offset,len(data))+hashlib.md5(data).digest()
    path.write_bytes(header+entry+data)

def fixture_source_fingerprint(project):
    # Canonical text fingerprint: check same authored fixture on Linux and
    # Windows without treating CRLF/LF as a different source.
    names=("project.godot","probe.tscn","probe.gd","original.gd")
    return {name:hashlib.sha256((project/name).read_text("utf8").encode("utf8")).hexdigest() for name in names}

def install_official_30_export(project,template,root,exe):
    # Godot 3.0 official headless editor has produced the original PCK in
    # the Linux job of THIS run. Pair it with the unmodified 3.0.6 Windows
    # release template, the documented separate-PCK deployment.
    folder=Path(os.environ["GODOT_CLASSIC30_PCK_DIR"])
    pack=folder/"Game.pck"
    receipt=json.loads((folder/"receipt.json").read_text("utf8"))
    if receipt.get("schema")!="ia-godot-30-official-qa-pack-v1" or receipt.get("version")!="3.0.6" or receipt.get("commit")!=os.environ["GITHUB_SHA"]:
        raise RuntimeError("Wrong 3.0 official PCK receipt or commit")
    if receipt.get("sources")!=fixture_source_fingerprint(project):
        raise RuntimeError("Official export fixture source differs")
    if not pack.is_file() or sha(pack)!=receipt.get("pck_sha256") or pack.stat().st_size!=receipt.get("pck_size"):
        raise RuntimeError("Official 3.0 exported PCK checksum/size differs")
    with pack.open("rb") as f:header=f.read(88)
    if len(header)!=88 or struct.unpack_from("<4I",header)!=(0x43504447,1,3,0) or not struct.unpack_from("<I",header,84)[0]:
        raise RuntimeError("Invalid official 3.0 PCK format")
    shutil.copyfile(template,exe)
    shutil.copyfile(pack,root/"Game.pck")
    if sha(exe)!=sha(template) or sha(root/"Game.pck")!=receipt["pck_sha256"]:
        raise RuntimeError("Original template/pack copy differs")
    return "GODOT_30_OFFICIAL_LINUX_PCK_WINDOWS_TEMPLATE_READY"

def export(editor,template,work,version,embedded):
    project=work/"export-source"
    prepare_source(project,version,exported=True)
    minor=int(version.split(".")[1])
    embed_option='binary_format/embed_pck='+("true" if embedded else "false") if minor>=2 else ""
    preset=f'''[preset.0]
name="Classic"
platform="Windows Desktop"
runnable=true
custom_features=""
export_filter="all_resources"
include_filter=""
exclude_filter=""
export_path=""
[preset.0.options]
binary_format/64_bits=true
{embed_option}
custom_template/debug={json.dumps(template.as_posix())}
custom_template/release={json.dumps(template.as_posix())}
texture_format/s3tc=true
texture_format/etc=false
texture_format/etc2=false
application/modify_resources=false
codesign/enable=false
'''
    (project/"export_presets.cfg").write_text(preset,encoding="utf8")
    root=work/"Game copy";root.mkdir()
    exe=root/"Game.exe"
    if version=="3.0.6":
        if embedded:raise RuntimeError("Godot 3.0 editor has no official embedded export option")
        out=install_official_30_export(project,template,root,exe)
        print(out,flush=True)
    else:
        out=run([editor,"--no-window","--path",project,"--export","Classic",exe],timeout=240)
    if not exe.is_file() or exe.stat().st_size<1000000:
        raise RuntimeError("Official classic export did not produce its original EXE\n"+out[-12000:])
    if (root/"Game.pck").is_file()==embedded:raise RuntimeError("Wrong original export format")
    if (root/"project.godot").exists() or (root/"probe.gd").exists():raise RuntimeError("Not export-only")
    extra_pack(root/"Dialogues.pck",version,"extra_dialogue.txt","おはようございます。")
    extra_pack(root/"Scenes.pck",version,"next_dialogue.txt","Next scene")
    return root,exe

def launch(editor,root,selected,family,work,tag,plain=False,missing=False,real=False):
    receipt=work/(tag+".receipt")
    log=work/(tag+".log")
    receipt.unlink(missing_ok=True)
    env=dict(os.environ,GALLIUM_DRIVER="llvmpipe",LIBGL_ALWAYS_SOFTWARE="1",LP_NUM_THREADS="2",
             IA_CLASSIC_FAMILY=family,IA_CLASSIC_PLAIN="1" if plain else "0",
             IA_CLASSIC_MISSING="1" if missing else "0",IA_CLASSIC_RECEIPT=str(receipt),
             IA_CLASSIC_REAL="1" if real else "0")
    if selected.suffix==".exe":
        cmd=[str(selected),"--no-window","--language","en","--verbose"]
    else:
        cmd=[str(editor),"--no-window","--path",str(root),"--language","en","--verbose"]
    # The original process can inherit the worker's output handles.
    with log.open("wb") as f:
        p=subprocess.Popen(cmd,cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT)
        try:code=p.wait(timeout=240 if real else 105)
        except subprocess.TimeoutExpired:
            p.kill();p.wait(timeout=10)
            raise RuntimeError("Native classic Windows timeout\n"+log.read_text("utf8",errors="replace")[-12000:])
    output=log.read_text("utf8",errors="replace")
    expected="GODOT_CLASSIC_ORIGINAL_PASS" if plain else "GODOT_CLASSIC_MISSING_WORKER_PASS" if missing else "GODOT_CLASSIC_NATIVE_CONTRACT_PASS"
    observed=receipt.read_text("utf8") if receipt.is_file() else ""
    real_result=real and not plain and not missing
    if code!=0 or (not real_result and observed!=expected) or "SCRIPT ERROR" in output or "GODOT_CLASSIC_FAILURE" in output:
        raise RuntimeError(f"{tag}: exit={code}, receipt={observed}\n"+output[-12000:])
    if not plain and not missing:wait_closed(root)
    if real_result:
        from godot_real_probe import validate_spanish
        result=validate_spanish(json.loads(observed))
        print(tag,"GODOT_CLASSIC_REAL_NATIVE_PASS",json.dumps(result,ensure_ascii=False),flush=True)
        return result
    print(tag,expected,flush=True)

def exercise(editor,bootstrap,bundle,root,selected,family,work,tag):
    original={p.name:sha(p) for p in root.iterdir() if p.is_file()}
    launch(editor,root,selected,family,work,tag+"-plain",plain=True)
    out=run([bootstrap,"--godot-inspect","--game",selected])
    if "piloto_instalable=true" not in out:raise RuntimeError(out)
    if selected.suffix==".exe" and "pck_adicionales=2" not in out:raise RuntimeError("Mixed inventory missing: "+out)
    cfg=root/"override.cfg"
    foreign=b'[application]\nconfig/name="foreign original"\n'
    cfg.write_bytes(foreign)
    run([bootstrap,"--godot-install","--game",selected,"--package",bundle],expected=1)
    if cfg.read_bytes()!=foreign or (root/SIDE).exists():raise RuntimeError("Foreign config was touched")
    cfg.unlink()
    install=[bootstrap,"--godot-install","--game",selected,"--package",bundle]
    recover=[bootstrap,"--godot-recover","--game",selected]
    run(install,timeout=240)
    verify_original(root,original)
    side=root/SIDE
    owner=json.loads((side/"owner-v1.json").read_text("utf8"))
    if sha(root/"ia_godot_bridge"/"bridge.gd")!=sha(BRIDGE):raise RuntimeError("Wrong classic bridge installed")
    if owner["bridge_sha256"]!=sha(BRIDGE):raise RuntimeError("Bridge receipt mismatch")
    if selected.suffix==".exe":
        extras={n:h for n,h in original.items() if n in ("Dialogues.pck","Scenes.pck")}
        if owner["target"].get("extras_sha256")!=extras:raise RuntimeError("Mixed PCK ownership missing")
    if (side/"memory-v1.sqlite3").exists():raise RuntimeError("Installer seeded cache or started game")
    launch(editor,root,selected,family,work,tag+"-cold")
    before=wait_memory(side,True)
    if inference_count(root)!=4:raise RuntimeError("Cold inference count")
    launch(editor,root,selected,family,work,tag+"-warm")
    before=wait_memory(side,False)
    if inference_count(root)!=4:raise RuntimeError("Warm inference count")
    moved=work/"Relocated copy"
    shutil.copytree(root,moved)
    if sha(moved/SIDE/"memory-v1.sqlite3")!=before:raise RuntimeError("Portable cache differs")
    launch(editor,moved,moved/selected.name,family,work,tag+"-relocated")
    wait_memory(moved/SIDE,False)
    if inference_count(moved)!=4:raise RuntimeError("Relocated cache repeated inference")
    run([bootstrap,"--godot-recover","--game",moved/selected.name])
    verify_original(moved,original)
    launch(editor,moved,moved/selected.name,family,work,tag+"-moved-restored",plain=True)
    # Fail-open when the installed local worker disappears.
    worker=side/"engine"/"IATraductora.exe"
    worker.rename(worker.with_suffix(".disabled"))
    launch(editor,root,selected,family,work,tag+"-missing-worker",missing=True)
    if sha(side/"memory-v1.sqlite3")!=before:raise RuntimeError("Missing worker changed cache")
    # An original PCK may disappear. Only remove owned activation; then
    # restore the same original pack and repair the owned worker.
    pack=root/"Game.pck"
    held=None
    if pack.is_file():
        held=work/"Game.pck.hold";pack.rename(held)
    run(recover)
    if held is not None:held.rename(pack)
    verify_original(root,original)
    if cfg.exists() or (root/"ia_godot_bridge").exists():raise RuntimeError("Restore left activation")
    run(install,timeout=240)
    if not worker.is_file() or not list(side.glob("retired-engine-*")):raise RuntimeError("Missing worker was not safely repaired")
    if sha(side/"memory-v1.sqlite3")!=before:raise RuntimeError("Repair changed persisted memory")
    launch(editor,root,selected,family,work,tag+"-repaired")
    wait_memory(side,False)
    if inference_count(root)!=4:raise RuntimeError("Repair lost exact memory")
    before=sha(side/"memory-v1.sqlite3")
    run(recover)
    if sha(side/"memory-v1.sqlite3")!=before:raise RuntimeError("Final restore changed memory")
    verify_original(root,original)
    launch(editor,root,selected,family,work,tag+"-restored",plain=True)
    print("GODOT_CLASSIC_WINDOWS_R5_PASS",family,tag,flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--version",choices=SIZES,required=True)
    a=p.parse_args()
    family=".".join(a.version.split(".")[:2])
    bootstrap=Path(os.environ["GODOT43_SERVIDOR"]).resolve()
    worker=Path(os.environ["GODOT43_FIXTURE_WORKER"]).resolve()
    with tempfile.TemporaryDirectory(prefix="godot-classic-windows-",ignore_cleanup_errors=True) as tmp:
        work=Path(tmp)
        editor,template=download(a.version,work)
        drivers=prepare_software_gl(work)
        install_test_gl(drivers,editor.parent)
        os.environ.update(GALLIUM_DRIVER="llvmpipe",LIBGL_ALWAYS_SOFTWARE="1",LP_NUM_THREADS="2")
        bundle=package(bootstrap,worker,work)
        source_work=work/"source-contract";source_work.mkdir()
        source=source_work/"project";prepare_source(source,a.version)
        exercise(editor,bootstrap,bundle,source,source/"project.godot",family,source_work,"source")
        # Official exporter introduced embed_pck in Godot 3.2. Earlier
        # families are tested with their actual supported export layout.
        for embedded in (False,True) if int(a.version.split(".")[1])>=2 else (False,):
            tag="embedded" if embedded else "external"
            sub=work/tag;sub.mkdir()
            root,exe=export(editor,template,sub,a.version,embedded)
            install_test_gl(drivers,root)
            exercise(editor,bootstrap,bundle,root,exe,family,sub,tag)
        print("GODOT_CLASSIC_WINDOWS_FAMILY_PREFLIGHT_PASS",a.version,flush=True)
if __name__=="__main__":main()
