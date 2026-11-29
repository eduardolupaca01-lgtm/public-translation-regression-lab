"""Version-compatible, authored stress fixtures for original Godot 1.x–3.x.

The SDK, rather than this test, serializes PHashTranslation to native RSRC.
Only synthetic sentences/keys are used. No user game is involved.
"""
from pathlib import Path
import shutil

def insert_once(script,old,new):
    if script.count(old)!=1:raise RuntimeError("Native QA fixture anchor changed: "+old[:80])
    return script.replace(old,new,1)

GENERATOR='''func fix31_save(locale,source,name):
    var plain=Translation.new()
    plain.set_locale(locale)
    plain.add_message("QA_NATIVE_MESSAGE",source)
    var compressed=PHashTranslation.new()
    compressed.generate(plain)
    if compressed.get_locale()!=locale or str(compressed.get_message("QA_NATIVE_MESSAGE"))!=source:
        print("GODOT_FIX32_CATALOGUE_GENERATE_FAILED "+name)
        return false
    var result=ResourceSaver.save("res://qa-catalogues/"+name,compressed)
    if result!=OK:
        print("GODOT_FIX32_CATALOGUE_SAVE_FAILED ",name," code=",result)
        return false
    print("GODOT_FIX32_CATALOGUE_SAVED "+name)
    return true

func fix31_catalogues():
    if not fix31_save("en","Thank you for your help.","qa.en.translation"):
        return false
    if not fix31_save("ja","おはようございます。","qa.ja.translation"):
        return false
    return fix31_save("ru","Foreign language fixture.","qa.ru.translation")

'''

LOADER='''func fix32_read(locale,source,name):
    var native=load("res://qa-catalogues/"+name)
    if native==null:
        print("GODOT_FIX32_CATALOGUE_LOAD_FAILED "+name)
        return false
    if native.get_locale()!=locale or str(native.get_message("QA_NATIVE_MESSAGE"))!=source:
        print("GODOT_FIX32_CATALOGUE_CONTENT_FAILED "+name)
        return false
    print("GODOT_FIX32_CATALOGUE_READ "+name)
    return true

func fix32_catalogues():
    if not fix32_read("en","Thank you for your help.","qa.en.translation"):
        return false
    if not fix32_read("ja","おはようございます。","qa.ja.translation"):
        return false
    return fix32_read("ru","Foreign language fixture.","qa.ru.translation")
'''

WORLD='''func fix31_world(root):
    var world=Node.new()
    root.add_child(world)
    for i in range(400):
        var branch=Node.new()
        world.add_child(branch)
        for j in range(250):
            branch.add_child(Node.new())
'''

def legacy_script(script):
    script=insert_once(script,"func _start_fixture():",GENERATOR.replace(".translation",".xl")+LOADER.replace(".translation",".xl")+WORLD+"\nfunc _start_fixture():")
    script=insert_once(script,'    TranslationServer.set_locale("en")','''    TranslationServer.set_locale("en")
    if OS.get_environment("IA_GODOT_FIX31_STRESS")=="1":
        if not fix31_catalogues():
            fail("native PHashTranslation generation or save")
            return
        if not fix32_catalogues():
            fail("native PHashTranslation reload")
            return
        fix31_world(get_root())''')
    script=insert_once(script,"    deadline=OS.get_ticks_msec()+20000",'''    deadline=OS.get_ticks_msec()+20000
    if OS.get_environment("IA_GODOT_FIX31_STRESS")=="1":
        deadline=OS.get_ticks_msec()+150000''')
    script=insert_once(script,'''        if not native_layout(en,"Gracias por tu ayuda.")''','''        if OS.get_environment("IA_GODOT_FIX31_STRESS")=="1":
            if not bridge.index_ready:
                return false
            if bridge.indexed_world_nodes<100000 or bridge.MAX_INDEXED_SURFACES!=100000 or bridge.index_overflow!=0 or not bridge.surface_index.has(en.get_instance_ID()) or bridge.surface_index.size()>=100:
                fail("100000-node initial legacy scan")
                return false
            print("GODOT_FIX31_100000_LEGACY_NATIVE_PASS")
        if not native_layout(en,"Gracias por tu ayuda.")''')
    return script

def classic_script(script):
    script=insert_once(script,"func _ready():",LOADER+WORLD+"\nfunc _ready():")
    script=insert_once(script,'    print("GODOT_CLASSIC_FIXTURE_READY")','''    print("GODOT_CLASSIC_FIXTURE_READY")
    if OS.get_environment("IA_GODOT_FIX31_STRESS")=="1":
        if not check(fix32_catalogues(),"native PHashTranslation reload"):return
        fix31_world(self)''')
    script=insert_once(script,"    deadline=OS.get_ticks_msec()+25000",'''    deadline=OS.get_ticks_msec()+25000
    if OS.get_environment("IA_GODOT_FIX31_STRESS")=="1":
        deadline=OS.get_ticks_msec()+150000''')
    script=insert_once(script,'''    while OS.get_ticks_msec()<deadline:
        if str(TranslationServer.translate(en.text))''','''    if OS.get_environment("IA_GODOT_FIX31_STRESS")=="1":
        if not check(bridge.surface_index.has(en.get_instance_id()),"new classic control not indexed"):return
        bridge._begin_index()
        while not bridge.index_ready and OS.get_ticks_msec()<deadline:
            yield(get_tree().create_timer(0.05),"timeout")
        if not check(bridge.index_ready and bridge.indexed_world_nodes>=100000 and bridge.MAX_INDEXED_SURFACES==100000 and bridge.index_overflow==0 and bridge.surface_index.size()<100,"100000-node initial classic scan"):return
        print("GODOT_FIX31_100000_CLASSIC_NATIVE_PASS")
    while OS.get_ticks_msec()<deadline:
        if str(TranslationServer.translate(en.text))''')
    return script

def copy_catalogues(root,destination,extension=".translation"):
    if extension not in (".translation",".xl"):raise ValueError("Unsupported native catalogue extension")
    destination=Path(destination)
    destination.mkdir(parents=True,exist_ok=False)
    for locale in ("en","ja","ru"):
        name="qa."+locale+extension
        source=root/"qa-catalogues"/name
        raw=source.read_bytes()
        if not raw.startswith(b"RSRC") or len(raw)>2*1024*1024:
            raise RuntimeError("Official native catalogue missing or invalid")
        shutil.copyfile(source,destination/name)

def generate_classic_catalogues(editor,work,root):
    """Run a separate tools-enabled official editor; never generate in a server export."""
    import os
    import subprocess
    project=work/"catalogue-project"
    project.mkdir()
    (project/"qa-catalogues").mkdir()
    (project/"project.godot").write_text('config_version=3\n[application]\nconfig/name="Classic native catalogue QA"\n',encoding="utf8")
    source="extends SceneTree\n"+GENERATOR+"""
func _init():
    call_deferred("generate_catalogues")

func generate_catalogues():
    if fix31_catalogues():
        print("GODOT_FIX32_EDITOR_NATIVE_CATALOGUES_PASS")
    else:
        print("GODOT_FIX32_EDITOR_NATIVE_CATALOGUES_FAIL")
    quit()
"""
    (project/"generate.gd").write_text(source,encoding="utf8")
    env=dict(os.environ)
    for key,sub in (("HOME","editor-home"),("XDG_CONFIG_HOME","editor-config"),("XDG_DATA_HOME","editor-data"),("XDG_CACHE_HOME","editor-cache")):
        folder=work/sub
        folder.mkdir()
        env[key]=str(folder)
    result=subprocess.run([str(editor),"--path",str(project),"--language","en","--script","res://generate.gd"],cwd=project,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=90)
    print(result.stdout,flush=True)
    if result.returncode!=0 or "GODOT_FIX32_EDITOR_NATIVE_CATALOGUES_PASS" not in result.stdout or "SCRIPT ERROR" in result.stdout or "Parse Error" in result.stdout or "GODOT_FIX32_EDITOR_NATIVE_CATALOGUES_FAIL" in result.stdout:
        raise RuntimeError("Official classic editor catalogue generation failed")
    for locale in ("en","ja","ru"):
        name="qa."+locale+".translation"
        source_path=project/"qa-catalogues"/name
        raw=source_path.read_bytes()
        if not raw.startswith(b"RSRC") or len(raw)>2*1024*1024:
            raise RuntimeError("Invalid official editor catalogue: "+name)
        shutil.copyfile(source_path,root/"qa-catalogues"/name)
