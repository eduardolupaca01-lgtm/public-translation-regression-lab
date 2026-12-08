"""Official Godot 4.6 editor, actual GDScript parser and native Label catalogue.
Neutral fixtures, no commercial game or model weights."""
import hashlib,os,re,shutil,subprocess,tempfile,time,zipfile
from contextlib import contextmanager
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
VERSION="4.6.3"
NAME="Godot_v"+VERSION+"-stable_win64.exe"
ARCHIVE=NAME+".zip"
ROOT="https://github.com/godotengine/godot-builds/releases/download/"+VERSION+"-stable/"
SCRIPT=r'''extends SceneTree
func _initialize():
    var bridge=load("res://bridge.gd").new()
    bridge.letters.compile("[A-Za-z\\p{Han}\\p{Hiragana}\\p{Katakana}]")
    bridge.keys.compile("^[A-Z0-9_]+$|^(res|user|https?):")
    bridge.digits.compile("\\d+(?:[.,]\\d+)*")
    bridge.color_tag.compile("^color=(red|blue)$")
    var source="図書館へ行く"
    var spanish="Ir a la biblioteca"
    bridge.cache_ready[source]=spanish
    for sample in [["["+source+"]","["+spanish+"]",false],
                   ["「"+source+"」","「"+spanish+"」",false],
                   ["【"+source+"】","【"+spanish+"】",false],
                   ["[b]["+source+"][/b]","[b]["+spanish+"][/b]",true]]:
        var raw=sample[0]
        var plan=bridge._plan(raw,sample[2])
        if plan.is_empty() or not plan.get("ja_literal",false):
            printerr("GODOT_FIX49_PLAN_DENIED");bridge.free();quit(1);return
        bridge._consider(raw,sample[2],true,true,plan.parsed)
        if bridge.proposed.get(raw,"")!=sample[1]:
            printerr("GODOT_FIX49_COMPOSITION_FAILED");bridge.free();quit(1);return
    for raw in ["[res://日本語.txt]","[id_日本語=1]","[日本語%name]","[日本語","[unknown]日本語[/unknown]"]:
        if not bridge._plan(raw,true).is_empty():
            printerr("GODOT_FIX49_UNSAFE_ADMITTED");bridge.free();quit(1);return
    var incomplete="「明日は休みです。\n図書館へ行く」"
    bridge.cache_ready["「明日は休みです。"]="「Mañana no hay clases."
    bridge.rejected_sources["図書館へ行く」"]=true
    bridge._consider(incomplete,false,true,true)
    if bridge.proposed.has(incomplete):
        printerr("GODOT_FIX50_PARTIAL_PAGE");bridge.free();quit(1);return
    bridge.rejected_sources.erase("図書館へ行く」")
    bridge.cache_ready["図書館へ行く」"]="Iré a la biblioteca」"
    bridge._consider(incomplete,false,true,true)
    if bridge.proposed.get(incomplete,"")!="「Mañana no hay clases.\nIré a la biblioteca」":
        printerr("GODOT_FIX50_COMPLETE_PAGE");bridge.free();quit(1);return
    var cat=Translation.new()
    cat.locale=TranslationServer.get_locale()
    cat.add_message("["+source+"]",bridge.proposed["["+source+"]"])
    TranslationServer.add_translation(cat)
    var label=Label.new()
    label.text="["+source+"]"
    root.add_child(label)
    if String(label.tr(label.text))!="["+spanish+"]" or label.text!="["+source+"]":
        printerr("GODOT_FIX49_NATIVE_CATALOG_FAILED");bridge.free();quit(1);return
    TranslationServer.remove_translation(cat)
    bridge.free()
    print("GODOT_FIX49_NATIVE_JAPANESE_PLAN_PASS")
    quit()
'''
def get_editor(folder):
    sums=folder/"SHA512-SUMS.txt";archive=folder/ARCHIVE
    for name,path in ((sums.name,sums),(ARCHIVE,archive)):
        subprocess.run(["curl.exe","--fail","-LsS","--retry","2","--max-time","180",ROOT+name,"-o",str(path)],check=True)
    if archive.stat().st_size!=79844616:raise RuntimeError("GODOT_FIX49_EDITOR_SIZE")
    hashes=[m[1].lower() for line in sums.read_text("utf8").splitlines()
            if (m:=re.fullmatch(r"([0-9a-fA-F]{128})\s+\*?(.+)",line.strip())) and m[2]==ARCHIVE]
    with archive.open("rb") as f:actual=hashlib.file_digest(f,"sha512").hexdigest()
    if hashes!=[actual]:raise RuntimeError("GODOT_FIX49_EDITOR_SHA")
    exe=folder/NAME
    with zipfile.ZipFile(archive) as z:
        entries=[v for v in z.infolist() if Path(v.filename).name==NAME]
        if len(entries)!=1:raise RuntimeError("GODOT_FIX49_EDITOR_LAYOUT")
        with z.open(entries[0]) as a,exe.open("xb") as b:shutil.copyfileobj(a,b)
    if not subprocess.check_output([str(exe),"--version"],text=True).strip().startswith(VERSION+".stable"):
        raise RuntimeError("GODOT_FIX49_EDITOR_VERSION")
    return exe
@contextmanager
def qa_directory():
    # A Windows editor/Crashpad file handle can outlive a completed
    # process. Cleanup is separate from the strict native assertions.
    folder=Path(tempfile.mkdtemp(prefix="godot49-",dir=os.environ.get("RUNNER_TEMP")))
    try:
        yield folder
    finally:
        for attempt in range(8):
            try:
                shutil.rmtree(folder)
                break
            except FileNotFoundError:
                break
            except PermissionError:
                time.sleep(.25*(attempt+1))
        else:
            # The hosted runner is discarded. Only this owned temporary
            # fixture may remain; never suppress a failed runtime assertion.
            print("GODOT_FIX49_EPHEMERAL_CLEANUP_DEFERRED",flush=True)
def main():
    with qa_directory() as tmp:
        folder=Path(tmp);exe=get_editor(folder)
        (folder/"project.godot").write_text('config_version=5\n[application]\nconfig/name="Japanese bracket QA"\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n',encoding="utf8")
        (folder/"probe.gd").write_text(SCRIPT,encoding="utf8")
        for name in ("bridge.gd","bridge_modern.gd","bridge_modern47.gd"):
            shutil.copyfile(BASE/"cmd/servidor/godot_assets"/name,folder/"bridge.gd")
            p=subprocess.run([str(exe),"--headless","--path",str(folder),"--script","res://probe.gd"],capture_output=True,text=True,encoding="utf8",errors="replace",timeout=45)
            output=p.stdout+p.stderr
            print(output,flush=True)
            if p.returncode or "GODOT_FIX49_NATIVE_JAPANESE_PLAN_PASS" not in output or "SCRIPT ERROR" in output:
                raise RuntimeError("GODOT_FIX49_NATIVE_PLAN_FAILED:"+name)
if __name__=="__main__":main()
