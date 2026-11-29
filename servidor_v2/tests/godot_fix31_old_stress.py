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
        return false
    return ResourceSaver.save("res://qa-catalogues/"+name,compressed)==OK

func fix31_catalogues():
    if not fix31_save("en","Thank you for your help.","qa.en.translation"):
        return false
    if not fix31_save("ja","おはようございます。","qa.ja.translation"):
        return false
    return fix31_save("ru","Foreign language fixture.","qa.ru.translation")

func fix31_world(root):
    var world=Node.new()
    root.add_child(world)
    for i in range(400):
        var branch=Node.new()
        world.add_child(branch)
        for j in range(250):
            branch.add_child(Node.new())
'''

def legacy_script(script):
    script=insert_once(script,"func _start_fixture():",GENERATOR+"\nfunc _start_fixture():")
    script=insert_once(script,'    TranslationServer.set_locale("en")','''    TranslationServer.set_locale("en")
    if OS.get_environment("IA_GODOT_FIX31_STRESS")=="1":
        if not fix31_catalogues():
            fail("native PHashTranslation save")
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
    script=insert_once(script,"func _ready():",GENERATOR+"\nfunc _ready():")
    script=insert_once(script,'    print("GODOT_CLASSIC_FIXTURE_READY")','''    print("GODOT_CLASSIC_FIXTURE_READY")
    if OS.get_environment("IA_GODOT_FIX31_STRESS")=="1":
        if not check(fix31_catalogues(),"native PHashTranslation save"):return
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

def copy_catalogues(root,destination):
    destination=Path(destination)
    destination.mkdir(parents=True,exist_ok=False)
    for name in ("qa.en.translation","qa.ja.translation","qa.ru.translation"):
        source=root/"qa-catalogues"/name
        raw=source.read_bytes()
        if not raw.startswith(b"RSRC") or len(raw)>2*1024*1024:
            raise RuntimeError("Official native catalogue missing or invalid")
        shutil.copyfile(source,destination/name)
